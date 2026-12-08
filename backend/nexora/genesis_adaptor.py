"""G12-3 GENESIS → Scalping İZOLE araştırma adaptörü — yalnız standart kütüphane; GERÇEK EMİR YOK, icra kararı her zaman WAIT.

Bu modül GENESIS model çıktısını ÜRETMEZ; GENESIS'in ürettiği özellik vektörünü/olasılığını SÖZLEŞMEYE göre doğrular, zaman
sözleşmesini Scalping ile karşılaştırır ve yalnız AYRI bir araştırma SQLite dosyasına gölge öneri yazar.
  * Özellik: sözleşmedeki 14 ad ve sıra. Eksik özellik SIFIRLA DOLDURULMAZ → BLOCKED. NaN/inf → BLOCKED.
  * Mum: yalnız kapanmış mum (t + tf ≤ şimdi). Üst zaman diliminde tamamlanmamış mum kullanılmaz. Boşluklar ayrı işaretlenir.
  * Sızıntı: özellik zaman damgası mum kapanışından sonra olamaz; öneri üretim anı hedef başlangıcından sonraysa
    'gecikmeli_teshis' etiketlenir (bağımsız test SAYILMAZ).
  * Hedef: GENESIS 'next_bar_direction' (bar kapanışından bar kapanışına) ≠ Scalping sabit vade (giriş sonrası ilk BBO ortası →
    vade anındaki son fiyat). Ufuk eşit olsa bile referans fiyat farklıdır → en iyi durumda KISMI; karar için kullanılamaz.
  * Araştırma önerisi (oneri_yon, olasılık) ve icra kararı (icra_karar='WAIT', CHECK kısıtlı) ayrı alanlardır.
  * Üretim sm_islem tablosuna yazılmaz: araştırma defteri sm_islem içeren dosyayı reddeder.
  * Kayıtlar yalnız eklenir; üretim anı/olasılık/model kimliği değiştirilemez (trigger); sonuç bir kez ve hedef bitince yazılır.
"""
import hashlib, json, math, os, sqlite3, time

SEMA_SURUM = "g12.1"                    # araştırma API alanları şema sürümü (mevcut latest.json 'schema': 1 korunur)
API_SCHEMA = 1
COINLER = ("BTC", "ETH", "SOL")
TF_DK = (1, 3, 5, 15)
PROFILLER = tuple(f"{c}_{tf}m" for c in COINLER for tf in TF_DK)
OZELLIK_SAYISI = 14
HEDEF_TURLERI = ("next_bar_direction",)
SCALP_VADE_SN = (60, 180, 300)
LOG_KIRP = 1e-6                         # log-loss olasılık kırpma sözleşmesi: p ∈ [1e-6, 1-1e-6]
ICRA = "WAIT"


class SozlesmeHatasi(ValueError):
    pass


def _hex64(x):
    return isinstance(x, str) and len(x) == 64 and all(ch in "0123456789abcdef" for ch in x)


def _sonlu(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def kanonik_sha(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def sozlesme_dogrula(s):
    """Profil özellik sözleşmesini doğrular; dönüş: (sözleşme kopyası, sözleşme SHA256). Hata → SozlesmeHatasi (neden kodlu)."""
    if not isinstance(s, dict): raise SozlesmeHatasi("SOZLESME_BICIM")
    for k in ("profil", "coin", "tf_dk", "ozellikler", "hedef", "model_sha256", "ozellik_surumu", "warmup_bar"):
        if k not in s: raise SozlesmeHatasi(f"SOZLESME_EKSIK:{k}")
    if s["coin"] not in COINLER or s["tf_dk"] not in TF_DK: raise SozlesmeHatasi("PROFIL_BILINMIYOR")
    if s["profil"] != f"{s['coin']}_{s['tf_dk']}m": raise SozlesmeHatasi("PROFIL_AD_UYUMSUZ")
    oz = s["ozellikler"]
    if not isinstance(oz, list) or len(oz) != OZELLIK_SAYISI or len(set(oz)) != len(oz) or not all(isinstance(x, str) and x for x in oz):
        raise SozlesmeHatasi("OZELLIK_LISTESI")
    n = s.get("normalizasyon")
    if n is not None:
        if not isinstance(n, dict) or set(n) != set(oz): raise SozlesmeHatasi("NORMALIZASYON_KAPSAM")
        for ad, v in n.items():
            if not (isinstance(v, dict) and _sonlu(v.get("ortalama")) and _sonlu(v.get("std")) and v["std"] > 0):
                raise SozlesmeHatasi(f"NORMALIZASYON_DEGER:{ad}")
    h = s["hedef"]
    if not isinstance(h, dict) or h.get("tur") not in HEDEF_TURLERI or not isinstance(h.get("ufuk_bar"), int) or h["ufuk_bar"] < 1:
        raise SozlesmeHatasi("HEDEF_SOZLESMESI")
    if not _hex64(s["model_sha256"]): raise SozlesmeHatasi("MODEL_SHA")
    if s.get("veri_sha256") is not None and not _hex64(s["veri_sha256"]): raise SozlesmeHatasi("VERI_SHA")
    if not isinstance(s["warmup_bar"], int) or s["warmup_bar"] < 1: raise SozlesmeHatasi("WARMUP")
    k = json.loads(json.dumps(s))
    return k, kanonik_sha(k)


# ---------------------------------------------------------------------------------------------------------------- mumlar
def kapali_mumlar(mumlar, tf_dk, now):
    """mumlar: [(t_bas_epoch_sn, o, h, l, c, v), ...] artan sırada. Dönüş: (kapalı mumlar, boşluklar [(önceki_t, sonraki_t)]).
    Tamamlanmamış (t + tf > now) mum atılır. Sıra bozuk / tekrar → SozlesmeHatasi."""
    adim = tf_dk * 60; out, bosluk = [], []
    for i, m in enumerate(mumlar):
        t = m[0]
        if t % adim: raise SozlesmeHatasi("MUM_HIZALAMA")
        if i and t <= mumlar[i - 1][0]: raise SozlesmeHatasi("MUM_SIRA")
        if not all(_sonlu(x) for x in m[1:6]): raise SozlesmeHatasi("MUM_DEGER")
        if t + adim > now: break                                         # tamamlanmamış: kullanılmaz
        if out and t - out[-1][0] != adim: bosluk.append((out[-1][0], t))
        out.append(tuple(m))
    return out, bosluk


def ust_zaman_dilimi(mumlar_1dk, tf_dk, now):
    """1 dk kapalı mumlardan tf mumu: yalnız TÜM alt mumları mevcut ve kapanmış tf mumları (eksik alt mum → o tf mumu yok)."""
    kapali, _ = kapali_mumlar(mumlar_1dk, 1, now)
    grup = {}
    for m in kapali: grup.setdefault(m[0] // (tf_dk * 60) * tf_dk * 60, []).append(m)
    out = []
    for t in sorted(grup):
        g = grup[t]
        if len(g) != tf_dk or t + tf_dk * 60 > now: continue
        out.append((t, g[0][1], max(x[2] for x in g), min(x[3] for x in g), g[-1][4], sum(x[5] for x in g)))
    return out


def profil_durumu(soz, mumlar, now):
    """(durum, neden kodları, son kapanış ts). durum: HAZIR | BLOCKED."""
    kapali, bosluk = kapali_mumlar(mumlar, soz["tf_dk"], now)
    neden = []
    if len(kapali) < soz["warmup_bar"]: neden.append(f"GECMIS_YETERSIZ:{len(kapali)}/{soz['warmup_bar']}")
    else:
        pencere_bas = kapali[-soz["warmup_bar"]][0]
        if any(b[1] > pencere_bas for b in bosluk): neden.append("WARMUP_PENCERESINDE_BOSLUK")
    son = kapali[-1][0] + soz["tf_dk"] * 60 if kapali else None
    if son is not None and now - son > 2 * soz["tf_dk"] * 60: neden.append("MUM_BAYAT")
    return ("BLOCKED" if neden else "HAZIR"), neden, son


def ozellik_vektoru(soz, degerler, mum_kapanis_ts, ozellik_ts=None):
    """Sözleşme sırasında vektör. (vektör | None, neden kodları). Eksik özellik sıfırla doldurulmaz."""
    neden = []
    eksik = [a for a in soz["ozellikler"] if a not in degerler]
    if eksik: neden.append("EKSIK_OZELLIK:" + ",".join(eksik[:5]))
    fazla = sorted(set(degerler) - set(soz["ozellikler"]))
    if fazla: neden.append("BILINMEYEN_OZELLIK:" + ",".join(fazla[:5]))
    bozuk = [a for a in soz["ozellikler"] if a in degerler and not _sonlu(degerler[a])]
    if bozuk: neden.append("NAN_INF:" + ",".join(bozuk[:5]))
    if ozellik_ts:
        siz = [a for a, t in ozellik_ts.items() if t is None or t > mum_kapanis_ts]
        if siz: neden.append("SIZINTI_ZAMAN:" + ",".join(sorted(siz)[:5]))
    if neden: return None, neden
    n = soz.get("normalizasyon")
    v = [float(degerler[a]) for a in soz["ozellikler"]]
    if n: v = [(x - n[a]["ortalama"]) / n[a]["std"] for x, a in zip(v, soz["ozellikler"])]
    if not all(math.isfinite(x) for x in v): return None, ["NORMALIZASYON_TASMA"]
    return v, []


def hedef_uyumu(soz, vade_sn):
    """GENESIS hedefi ile Scalping sabit vadesi. Dönüş dict(durum UYUMSUZ|KISMI, karar_icin_kullanilabilir=False, neden)."""
    ufuk = soz["hedef"]["ufuk_bar"] * soz["tf_dk"] * 60
    if vade_sn not in SCALP_VADE_SN: return dict(durum="UYUMSUZ", karar_icin_kullanilabilir=False, neden="SCALP_VADE_BILINMIYOR")
    if ufuk != vade_sn: return dict(durum="UYUMSUZ", karar_icin_kullanilabilir=False, neden=f"UFUK_FARKLI:{ufuk}sn≠{vade_sn}sn")
    return dict(durum="KISMI", karar_icin_kullanilabilir=False,
                neden="REFERANS_FIYAT_FARKLI: GENESIS bar kapanışı→bar kapanışı; Scalping giriş sonrası ilk BBO ortası→vade fiyatı")


def aile_tekil(sinyaller):
    """[(strateji, aile, yon)] → {aile: yon} — aynı gösterge ailesi birden çok kez oy/ağırlık almaz; ailede çelişki → 0."""
    out = {}
    for _s, aile, yon in sinyaller:
        if aile in out and out[aile] != yon: out[aile] = 0
        else: out.setdefault(aile, yon)
    return out


def olasilik_gosterimi(p):
    """Olasılık kesin işlem sinyali olarak gösterilmez."""
    ok = _sonlu(p) and 0.0 <= p <= 1.0
    return dict(probability_diagnostic=p if ok else None, karar=ICRA, not_="araştırma yön olasılığı; işlem sinyali değil",
                gecerli=ok)


def guvenli(fn, *a, **k):
    """GENESIS hatası eski motoru etkilemez: istisna yükselmez, BLOCKED döner."""
    try:
        return dict(durum="OK", deger=fn(*a, **k))
    except Exception as e:
        return dict(durum="BLOCKED", neden=f"{type(e).__name__}:{str(e)[:80]}", deger=None)


# ---------------------------------------------------------------------------------------------------------------- araştırma defteri
DEFTER_SEMA = """
CREATE TABLE IF NOT EXISTS ga_meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS ga_oneri(
  id INTEGER PRIMARY KEY AUTOINCREMENT, profil TEXT NOT NULL, coin TEXT NOT NULL, tf_dk INTEGER NOT NULL,
  model_sha256 TEXT NOT NULL, ozellik_surumu TEXT NOT NULL, sozlesme_sha256 TEXT NOT NULL, veri_sha256 TEXT,
  uretim_ts REAL NOT NULL, mum_kapanis_ts REAL NOT NULL, gecikme_ms REAL NOT NULL,
  hedef_bas_ts REAL NOT NULL, hedef_bit_ts REAL NOT NULL, olasilik REAL NOT NULL CHECK(olasilik >= 0 AND olasilik <= 1),
  oneri_yon INTEGER NOT NULL CHECK(oneri_yon IN (-1, 0, 1)), icra_karar TEXT NOT NULL DEFAULT 'WAIT' CHECK(icra_karar = 'WAIT'),
  bagimsizlik TEXT NOT NULL CHECK(bagimsizlik IN ('on_kayit', 'gecikmeli_teshis')),
  strateji_ref_yon INTEGER, uyum TEXT, rejim TEXT,
  sonuc_yon INTEGER, sonuc_ts REAL, sema TEXT NOT NULL,
  UNIQUE(profil, mum_kapanis_ts, model_sha256));
CREATE TRIGGER IF NOT EXISTS ga_oneri_silinmez BEFORE DELETE ON ga_oneri BEGIN SELECT RAISE(ABORT, 'ga_oneri silinemez'); END;
CREATE TRIGGER IF NOT EXISTS ga_oneri_degismez BEFORE UPDATE ON ga_oneri
  WHEN NEW.uretim_ts IS NOT OLD.uretim_ts OR NEW.olasilik IS NOT OLD.olasilik OR NEW.model_sha256 IS NOT OLD.model_sha256
    OR NEW.mum_kapanis_ts IS NOT OLD.mum_kapanis_ts OR NEW.oneri_yon IS NOT OLD.oneri_yon OR NEW.hedef_bas_ts IS NOT OLD.hedef_bas_ts
    OR NEW.hedef_bit_ts IS NOT OLD.hedef_bit_ts OR NEW.profil IS NOT OLD.profil OR NEW.bagimsizlik IS NOT OLD.bagimsizlik
    OR (OLD.sonuc_yon IS NOT NULL) OR (NEW.sonuc_ts IS NOT NULL AND NEW.sonuc_ts < OLD.hedef_bit_ts)
  BEGIN SELECT RAISE(ABORT, 'ga_oneri değişmez / sonuç bir kez ve hedef bitince'); END;
"""


class ArastirmaDefteri:
    """Ayrı SQLite (ör. genesis_arastirma.sqlite3). Üretim scalping DB'sini (sm_islem) reddeder."""

    def __init__(self, yol, saat=time.time):
        if os.path.basename(yol).startswith("nexora_scalp_master"): raise SozlesmeHatasi("URETIM_DB_REDDEDILDI")
        if os.path.exists(yol):
            c = sqlite3.connect(f"file:{os.path.abspath(yol)}?mode=ro", uri=True)
            try:
                if c.execute("SELECT 1 FROM sqlite_master WHERE name='sm_islem'").fetchone(): raise SozlesmeHatasi("URETIM_DB_REDDEDILDI")
            finally: c.close()
        self.yol, self.saat = yol, saat
        self.db = sqlite3.connect(yol, timeout=10); self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL"); self.db.executescript(DEFTER_SEMA)
        self.db.execute("INSERT OR IGNORE INTO ga_meta VALUES('sema', ?)", (SEMA_SURUM,)); self.db.commit()

    def oneri_yaz(self, soz, soz_sha, olasilik, mum_kapanis_ts, strateji_ref_yon=None, rejim=None, uretim_ts=None):
        """Gölge öneri. Hedef = bir sonraki ufuk_bar bar (kapanıştan kapanışa). Dönüş: (id | None, neden)."""
        if not (_sonlu(olasilik) and 0 <= olasilik <= 1): return None, "OLASILIK_GECERSIZ"
        t = self.saat() if uretim_ts is None else uretim_ts
        if t < mum_kapanis_ts: return None, "URETIM_KAPANISTAN_ONCE"
        hb = mum_kapanis_ts; hs = mum_kapanis_ts + soz["hedef"]["ufuk_bar"] * soz["tf_dk"] * 60
        yon = 1 if olasilik > 0.5 else -1 if olasilik < 0.5 else 0
        bag = "on_kayit" if t <= hb else "gecikmeli_teshis"
        uyum = None if strateji_ref_yon is None else ("uyumlu" if strateji_ref_yon == yon else "notr" if 0 in (yon, strateji_ref_yon) else "celiski")
        try:
            c = self.db.execute(
                """INSERT INTO ga_oneri(profil, coin, tf_dk, model_sha256, ozellik_surumu, sozlesme_sha256, veri_sha256, uretim_ts,
                   mum_kapanis_ts, gecikme_ms, hedef_bas_ts, hedef_bit_ts, olasilik, oneri_yon, bagimsizlik, strateji_ref_yon, uyum, rejim, sema)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (soz["profil"], soz["coin"], soz["tf_dk"], soz["model_sha256"], soz["ozellik_surumu"], soz_sha, soz.get("veri_sha256"),
                 t, mum_kapanis_ts, round(1000 * (t - mum_kapanis_ts), 3), hb, hs, float(olasilik), yon, bag, strateji_ref_yon, uyum,
                 rejim, SEMA_SURUM))
            self.db.commit(); return c.lastrowid, bag
        except sqlite3.IntegrityError:
            self.db.rollback(); return None, "TEKRAR"

    def sonuc_yaz(self, oneri_id, sonuc_yon, sonuc_ts):
        """Hedef bitince bir kez. sonuc_yon: 1 yukarı, -1 aşağı, 0 eşit (beraberlik: olasılık ölçümünden dışarıda)."""
        if sonuc_yon not in (-1, 0, 1): return False, "SONUC_GECERSIZ"
        try:
            c = self.db.execute("UPDATE ga_oneri SET sonuc_yon=?, sonuc_ts=? WHERE id=?", (sonuc_yon, sonuc_ts, oneri_id))
            self.db.commit(); return c.rowcount == 1, None if c.rowcount == 1 else "YOK"
        except sqlite3.IntegrityError as e:
            self.db.rollback(); return False, str(e)

    def olcum(self, profil=None, yalniz_bagimsiz=False):
        """Brier, log-loss (kırpmalı), yön doğruluğu (finansal kazanç DEĞİL), sabit 0.5 ve taban oran referansı. Beraberlik hariç."""
        q = "SELECT olasilik, sonuc_yon, bagimsizlik, uyum, rejim FROM ga_oneri WHERE sonuc_yon IN (-1, 1)"
        a = []
        if profil: q += " AND profil=?"; a.append(profil)
        if yalniz_bagimsiz: q += " AND bagimsizlik='on_kayit'"
        r = self.db.execute(q, a).fetchall()
        berabere = self.db.execute("SELECT COUNT(*) FROM ga_oneri WHERE sonuc_yon=0" + (" AND profil=?" if profil else ""), a[:1]).fetchone()[0]
        n = len(r)
        if n == 0: return dict(n=0, berabere=berabere, durum="ORNEK_YOK")
        y = [1.0 if x["sonuc_yon"] == 1 else 0.0 for x in r]; p = [x["olasilik"] for x in r]
        taban = sum(y) / n
        brier = sum((pi - yi) ** 2 for pi, yi in zip(p, y)) / n
        ll = -sum(yi * math.log(min(max(pi, LOG_KIRP), 1 - LOG_KIRP)) + (1 - yi) * math.log(1 - min(max(pi, LOG_KIRP), 1 - LOG_KIRP))
                  for pi, yi in zip(p, y)) / n
        dog = sum(1 for pi, yi in zip(p, y) if (pi > 0.5) == (yi == 1.0) and pi != 0.5) / n
        uyum = {}
        for x in r:
            if x["uyum"]: k = (x["rejim"] or "bilinmiyor", x["uyum"]); uyum[f"{k[0]}:{k[1]}"] = uyum.get(f"{k[0]}:{k[1]}", 0) + 1
        return dict(n=n, berabere=berabere, brier=round(brier, 6), log_loss=round(ll, 6), yon_dogrulugu=round(dog, 4),
                    sabit_05_brier=0.25, taban_oran=round(taban, 4), taban_oran_brier=round(taban * (1 - taban), 6),
                    referanstan_iyi=brier < min(0.25, taban * (1 - taban)),
                    bagimsiz_n=sum(1 for x in r if x["bagimsizlik"] == "on_kayit"), uyum_rejim=uyum,
                    not_="yön doğruluğu finansal kazanç değildir; gecikmeli teşhis bağımsız test değildir")

    def ornek_sayilari(self):
        return {x[0]: dict(toplam=x[1], sonuclu=x[2]) for x in self.db.execute(
            "SELECT profil, COUNT(*), SUM(sonuc_yon IS NOT NULL) FROM ga_oneri GROUP BY profil ORDER BY profil")}

    def kapat(self):
        self.db.close()


# ---------------------------------------------------------------------------------------------------------------- API
ESKI_ZORUNLU = dict(schema=API_SCHEMA, activation=False, financial_approval=False, independent_validation=False, mode="RESEARCH_ONLY")


def api_ek(latest, g12_ozet):
    """Mevcut latest.json sözleşmesi (Android GenesisLive: schema=1, mode=RESEARCH_ONLY, activation/financial_approval/
    independent_validation=False, research/memory/archive/ages) DEĞİŞMEDEN kalır; G12 alanları yalnız 'g12' altına eklenir."""
    if not isinstance(latest, dict): raise SozlesmeHatasi("LATEST_BICIM")
    for k, v in ESKI_ZORUNLU.items():
        if latest.get(k) != v: raise SozlesmeHatasi(f"LATEST_GUVENLIK_ALANI:{k}")
    if "g12" in latest: raise SozlesmeHatasi("LATEST_G12_CAKISMA")
    out = json.loads(json.dumps(latest))
    out["g12"] = dict(schema_version=SEMA_SURUM, karar=ICRA, arastirma=g12_ozet)
    return out
