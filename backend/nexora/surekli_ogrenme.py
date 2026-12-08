"""G12-5 Sürekli öğrenme ADAYI — standart kütüphane; ayrı SQLite; otomatik ağırlık terfisi YOK; güvenlik kilidi değiştirilemez.

Sıra zorunlu: TAHMİN (hedef başlamadan, ağırlık sürümüyle) → SONUÇ (hedef bittikten sonra) → ÖĞRENME (her olay bir kez).
  * Prequential: kayıp, olaydan ÖNCEKİ tahminle ölçülür; sonra güncellenir. Sabit 0,5 ve koşan taban oran referansı.
  * Beraberlik (y=0) ve geçersiz (y=None) öğrenmeye girmez; sayılır.
  * Aynı piyasa olayı (olay_anahtari: coin|hedef_bit_ts) bir kez öğrenilir; diğer profiller tekrar sayılmaz.
  * Öğrenme oranı üst sınırlı, ağırlık kırpılır, NaN/inf güncellemesi reddedilir.
  * Checkpoint atomik (geçici dosya + fsync + os.replace) ve SHA'lı; yeniden başlatmada deterministik devam.
  * Başlangıç ağırlıkları değişmez arşiv; yeni ağırlıklar yalnız ADAY sürümüdür. Drift alarmı terfiden ayrıdır.
  * Dondurma manifesti: dondurma anı + ağırlık SHA; bağımsız holdout dondurmadan SONRA başlar ve en az 7 TAM UTC günü + örnek eşiği.
  * CPU/RAM sınırı aşılırsa öğrenme durur. River bağımlılığı üretime kurulmaz (yalnız izole araştırma).
"""
import hashlib, json, math, os, sqlite3, time
from types import MappingProxyType

KILIT = MappingProxyType(dict(icra="WAIT", otomatik_terfi=False, paper_aktivasyon=False, gercek_emir=False))
LR_MAKS = 0.05
W_MAKS = 10.0
L2 = 1e-4
LOG_KIRP = 1e-6
HOLDOUT_GUN = 7
HOLDOUT_MIN_ORNEK = 200
RAM_MB_MAKS = 120
SEMA = """
CREATE TABLE IF NOT EXISTS og_meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS og_tahmin(olay_id TEXT PRIMARY KEY, olay_anahtari TEXT NOT NULL, model_surum TEXT NOT NULL, x TEXT NOT NULL,
  p REAL NOT NULL CHECK(p >= 0 AND p <= 1), uretim_ts REAL NOT NULL, hedef_bas_ts REAL NOT NULL, hedef_bit_ts REAL NOT NULL,
  CHECK(uretim_ts <= hedef_bas_ts AND hedef_bas_ts < hedef_bit_ts));
CREATE TABLE IF NOT EXISTS og_sonuc(olay_id TEXT PRIMARY KEY REFERENCES og_tahmin(olay_id), y INTEGER CHECK(y IN (-1, 0, 1)),
  gozlem_ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS og_ogrenme(olay_id TEXT PRIMARY KEY, olay_anahtari TEXT NOT NULL, sira INTEGER NOT NULL UNIQUE,
  loss_brier REAL, loss_log REAL, ref_brier REAL, taban_brier REAL, durum TEXT NOT NULL, ts REAL NOT NULL);
CREATE TABLE IF NOT EXISTS og_aday(surum TEXT PRIMARY KEY, w TEXT NOT NULL, sha256 TEXT NOT NULL, n INTEGER NOT NULL, ts REAL NOT NULL,
  tur TEXT NOT NULL CHECK(tur IN ('baslangic', 'aday')));
CREATE TRIGGER IF NOT EXISTS og_tahmin_degismez BEFORE UPDATE ON og_tahmin BEGIN SELECT RAISE(ABORT, 'tahmin değişmez'); END;
CREATE TRIGGER IF NOT EXISTS og_tahmin_silinmez BEFORE DELETE ON og_tahmin BEGIN SELECT RAISE(ABORT, 'tahmin silinmez'); END;
CREATE TRIGGER IF NOT EXISTS og_sonuc_degismez BEFORE UPDATE ON og_sonuc BEGIN SELECT RAISE(ABORT, 'sonuç değişmez'); END;
CREATE TRIGGER IF NOT EXISTS og_aday_degismez BEFORE UPDATE ON og_aday BEGIN SELECT RAISE(ABORT, 'aday sürümü değişmez'); END;
"""


def _sonlu(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def sha_agirlik(w, b):
    return hashlib.sha256(json.dumps(dict(w=[round(x, 12) for x in w], b=round(b, 12)), separators=(",", ":")).encode()).hexdigest()


class OnlineLR:
    """Online lojistik regresyon (SGD, L2, sınırlı öğrenme oranı, ağırlık kırpma)."""

    def __init__(self, w, b=0.0, lr=0.01):
        if not 0 < lr <= LR_MAKS: raise ValueError(f"LR sınırı: 0 < lr ≤ {LR_MAKS}")
        if not all(_sonlu(v) for v in list(w) + [b]): raise ValueError("NAN_INF_AGIRLIK")
        self.w, self.b, self.lr = [float(v) for v in w], float(b), lr

    def p(self, x):
        z = self.b + sum(a * v for a, v in zip(self.w, x)); z = max(-60.0, min(60.0, z))
        return 1.0 / (1.0 + math.exp(-z))

    def guncelle(self, x, y01):
        """y01 ∈ {0,1}. Güncelleme sonlu değilse reddedilir (ağırlık değişmez)."""
        if len(x) != len(self.w) or not all(_sonlu(v) for v in x): return False
        g = self.p(x) - y01
        yw = [max(-W_MAKS, min(W_MAKS, a - self.lr * (g * v + L2 * a))) for a, v in zip(self.w, x)]
        yb = max(-W_MAKS, min(W_MAKS, self.b - self.lr * g))
        if not all(math.isfinite(v) for v in yw + [yb]): return False
        self.w, self.b = yw, yb; return True

    def sha(self):
        return sha_agirlik(self.w, self.b)


class PageHinkley:
    """Kayıp akışında artış (kötüleşme) alarmı. Alarm terfiyi/geri çekmeyi TETİKLEMEZ; yalnız kaydedilir."""

    def __init__(self, delta=0.005, esik=2.0, min_n=30):
        self.delta, self.esik, self.min_n = delta, esik, min_n; self.n = 0; self.ort = 0.0; self.m = 0.0; self.M = 0.0

    def ekle(self, x):
        self.n += 1; self.ort += (x - self.ort) / self.n
        self.m += x - self.ort - self.delta; self.M = min(self.M, self.m)
        return self.n >= self.min_n and self.m - self.M > self.esik


def atomik_yaz(yol, veri):
    tmp = f"{yol}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(veri, sort_keys=True)); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, yol)
    try:
        fd = os.open(os.path.dirname(os.path.abspath(yol)), os.O_RDONLY); os.fsync(fd); os.close(fd)
    except OSError:
        pass


def checkpoint_oku(yol):
    with open(yol, encoding="utf-8") as f: d = json.load(f)
    if d.get("sha256") != sha_agirlik(d["w"], d["b"]): raise ValueError("CHECKPOINT_SHA")
    return d


def rss_mb():
    try:
        with open("/proc/self/status") as f:
            for s in f:
                if s.startswith("VmRSS:"): return int(s.split()[1]) / 1024
    except OSError:
        return None
    return None


class Ogrenici:
    """Ayrı SQLite hafıza + checkpoint. research_memory.sqlite3 (sunucudaki mevcut hafıza) burada AÇILMAZ ve yazılmaz."""

    def __init__(self, yol, checkpoint, baslangic_w, baslangic_b=0.0, lr=0.01, saat=time.time, ram=rss_mb, ram_maks=RAM_MB_MAKS):
        if os.path.basename(yol) == "research_memory.sqlite3" or os.path.basename(yol).startswith("nexora_scalp_master"):
            raise PermissionError("MEVCUT_HAFIZA_YA_DA_URETIM_DB_YAZILMAZ")
        self.yol, self.cp, self.saat, self.ram, self.ram_maks = yol, checkpoint, saat, ram, ram_maks
        self.db = sqlite3.connect(yol, timeout=10); self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL"); self.db.executescript(SEMA)
        bas_sha = sha_agirlik(baslangic_w, baslangic_b)
        self.db.execute("INSERT OR IGNORE INTO og_aday VALUES('baslangic', ?, ?, 0, ?, 'baslangic')",
                        (json.dumps(dict(w=baslangic_w, b=baslangic_b)), bas_sha, saat()))
        self.db.commit()
        if os.path.exists(checkpoint):
            d = checkpoint_oku(checkpoint); self.m = OnlineLR(d["w"], d["b"], lr); self.cursor = d["cursor"]; self.n = d["n"]
            self.taban_say = d.get("taban_say", [0, 0])
        else:
            self.m = OnlineLR(baslangic_w, baslangic_b, lr); self.cursor = 0; self.n = 0; self.taban_say = [0, 0]
        self.drift = PageHinkley(); self.alarmlar = []

    # -- kayıt
    def tahmin_kaydet(self, olay_id, olay_anahtari, x, hedef_bas_ts, hedef_bit_ts, uretim_ts=None):
        """Hedef başlamadan önce, GÜNCEL ağırlık sürümüyle. Dönüş (p | None, neden)."""
        t = self.saat() if uretim_ts is None else uretim_ts
        if t > hedef_bas_ts: return None, "HEDEF_BASLADI"
        if len(x) != len(self.m.w) or not all(_sonlu(v) for v in x): return None, "OZELLIK_GECERSIZ"
        p = self.m.p(x)
        try:
            self.db.execute("INSERT INTO og_tahmin VALUES(?,?,?,?,?,?,?,?)", (olay_id, olay_anahtari, self.m.sha(), json.dumps(x), p, t,
                                                                              hedef_bas_ts, hedef_bit_ts))
            self.db.commit(); return p, None
        except sqlite3.IntegrityError:
            self.db.rollback(); return None, "TEKRAR_YA_DA_ZAMAN"

    def sonuc_kaydet(self, olay_id, y, gozlem_ts=None):
        """y: 1 / -1 / 0 (beraberlik) / None (geçersiz). Hedef bitmeden kabul edilmez."""
        r = self.db.execute("SELECT hedef_bit_ts FROM og_tahmin WHERE olay_id=?", (olay_id,)).fetchone()
        if r is None: return False, "TAHMIN_YOK"
        t = self.saat() if gozlem_ts is None else gozlem_ts
        if t < r[0]: return False, "HEDEF_BITMEDI"
        try:
            self.db.execute("INSERT INTO og_sonuc VALUES(?,?,?)", (olay_id, y, t)); self.db.commit(); return True, None
        except sqlite3.IntegrityError:
            self.db.rollback(); return False, "SONUC_TEKRAR"

    # -- öğrenme
    def ogren(self, en_cok=10_000):
        """Sonucu gelmiş, henüz öğrenilmemiş olayları (hedef_bit_ts, olay_id) sırasıyla işler. Dönüş: özet."""
        r = self.ram()
        if r is not None and r > self.ram_maks: return dict(durum="DURDURULDU", neden=f"RAM {r:.0f}MB>{self.ram_maks}MB")
        satir = self.db.execute("""SELECT t.olay_id, t.olay_anahtari, t.x, t.p, s.y, t.hedef_bit_ts FROM og_tahmin t
            JOIN og_sonuc s USING(olay_id) LEFT JOIN og_ogrenme o USING(olay_id) WHERE o.olay_id IS NULL
            ORDER BY t.hedef_bit_ts, t.olay_id LIMIT ?""", (en_cok,)).fetchall()
        say = dict(ogrenildi=0, beraberlik=0, gecersiz=0, ayni_olay=0, red=0)
        anahtarlar = {x[0] for x in self.db.execute("SELECT olay_anahtari FROM og_ogrenme WHERE durum='ogrenildi'")}
        for s in satir:
            durum, lb = None, (None, None, None, None)
            if s["y"] is None: durum = "gecersiz"
            elif s["y"] == 0: durum = "beraberlik"
            elif s["olay_anahtari"] in anahtarlar: durum = "ayni_olay"
            else:
                y01 = 1.0 if s["y"] == 1 else 0.0; p = s["p"]                       # prequential: kayıtlı (önceki) tahmin
                pk = min(max(p, LOG_KIRP), 1 - LOG_KIRP)
                tb = self.taban_say[1] / self.taban_say[0] if self.taban_say[0] else 0.5
                lb = ((p - y01) ** 2, -(y01 * math.log(pk) + (1 - y01) * math.log(1 - pk)), 0.25, (tb - y01) ** 2)
                if self.m.guncelle(json.loads(s["x"]), y01):
                    durum = "ogrenildi"; anahtarlar.add(s["olay_anahtari"]); self.n += 1
                    self.taban_say = [self.taban_say[0] + 1, self.taban_say[1] + int(y01)]
                    if self.drift.ekle(lb[0]): self.alarmlar.append(dict(olay_id=s["olay_id"], n=self.n, tur="PAGE_HINKLEY", terfi="YOK"))
                else: durum = "red"
            self.cursor += 1
            self.db.execute("INSERT INTO og_ogrenme VALUES(?,?,?,?,?,?,?,?,?)", (s["olay_id"], s["olay_anahtari"], self.cursor, *lb, durum, self.saat()))
            say[durum] += 1
        self.db.commit()
        self.checkpoint()
        return dict(durum="OK", **say, cursor=self.cursor, n=self.n, sha=self.m.sha(), alarm=len(self.alarmlar))

    def checkpoint(self):
        atomik_yaz(self.cp, dict(w=self.m.w, b=self.m.b, cursor=self.cursor, n=self.n, taban_say=self.taban_say, sha256=self.m.sha(),
                                 ts=self.saat()))

    def aday_kaydet(self, surum):
        """Yeni ağırlık yalnız ADAY sürümü olarak (değişmez). Terfi YOK."""
        self.db.execute("INSERT INTO og_aday VALUES(?,?,?,?,?, 'aday')", (surum, json.dumps(dict(w=self.m.w, b=self.m.b)), self.m.sha(), self.n, self.saat()))
        self.db.commit(); return self.m.sha()

    def geri_don(self, surum="baslangic"):
        """Kayıtlı sürümün ağırlıklarına döner (aday ya da başlangıç). SHA doğrulanır."""
        r = self.db.execute("SELECT w, sha256 FROM og_aday WHERE surum=?", (surum,)).fetchone()
        if r is None: raise KeyError(surum)
        d = json.loads(r["w"])
        if sha_agirlik(d["w"], d["b"]) != r["sha256"]: raise ValueError("AGIRLIK_SHA")
        self.m = OnlineLR(d["w"], d["b"], self.m.lr); self.checkpoint(); return r["sha256"]

    # -- ölçüm
    def prequential(self, pencere_sn=None, simdi=None):
        q = """SELECT o.loss_brier, o.loss_log, o.ref_brier, o.taban_brier FROM og_ogrenme o JOIN og_tahmin t USING(olay_id)
               WHERE o.durum='ogrenildi'"""
        a = []
        if pencere_sn: q += " AND t.hedef_bit_ts >= ?"; a.append((simdi or self.saat()) - pencere_sn)
        r = self.db.execute(q, a).fetchall(); n = len(r)
        if not n: return dict(n=0)
        o = lambda k: sum(x[k] for x in r) / n
        return dict(n=n, brier=round(o(0), 6), log_loss=round(o(1), 6), sabit_05_brier=round(o(2), 6), taban_brier=round(o(3), 6),
                    sinif_orani=round(self.taban_say[1] / self.taban_say[0], 4) if self.taban_say[0] else None)

    def blok_ortalama(self, blok=20):
        """Korelasyonlu ardışık örnekler için blok ortalamaları (Brier farkı = model − sabit 0,5): ortalama ve blok standart hatası."""
        d = [x[0] - x[1] for x in self.db.execute(
            "SELECT loss_brier, ref_brier FROM og_ogrenme WHERE durum='ogrenildi' ORDER BY sira")]
        bl = [sum(d[i:i + blok]) / blok for i in range(0, len(d) - blok + 1, blok)]
        if len(bl) < 2: return dict(blok=len(bl), durum="YETERSIZ")
        m = sum(bl) / len(bl); se = math.sqrt(sum((x - m) ** 2 for x in bl) / (len(bl) - 1) / len(bl))
        return dict(blok=len(bl), fark_ort=round(m, 6), se=round(se, 6), ust_95=round(m + 1.96 * se, 6))

    def disk(self):
        b = lambda p: os.path.getsize(p) if os.path.exists(p) else 0
        return dict(db=b(self.yol), wal=b(self.yol + "-wal"), checkpoint=b(self.cp))

    def android_ozet(self):
        """Salt okunur kısa özet; ağırlık içermez."""
        return dict(n=self.n, cursor=self.cursor, sha=self.m.sha()[:12], preq=self.prequential(), alarm=len(self.alarmlar),
                    kilit=dict(KILIT), terfi="YOK")

    def kapat(self):
        self.db.close()


def dondur(manifest_yolu, ogrenici, simdi=None):
    """Dondurma manifesti: dondurma anı + ağırlık SHA. Holdout bu andan SONRA başlar (değiştirilemez: dosya varsa yazılmaz)."""
    if os.path.exists(manifest_yolu): raise FileExistsError("DONDURMA_MANIFESTI_VAR: geçmiş aday değiştirilmez")
    t = simdi or time.time()
    d = dict(dondurma_ts=t, agirlik_sha256=ogrenici.m.sha(), n=ogrenici.n, holdout_bas=(int(t // 86400) + 1) * 86400,
             holdout_min_gun=HOLDOUT_GUN, holdout_min_ornek=HOLDOUT_MIN_ORNEK, kilit=dict(KILIT))
    atomik_yaz(manifest_yolu, d); return d


def holdout_durumu(manifest, ornek_sayisi, simdi):
    """En az 7 TAM UTC günü (dondurmadan sonraki ilk gece yarısından) ve örnek eşiği; yetmezse UZAT."""
    tam_gun = max(0, int((simdi - manifest["holdout_bas"]) // 86400))
    if tam_gun < manifest["holdout_min_gun"]: return dict(durum="BEKLE", tam_gun=tam_gun, ornek=ornek_sayisi)
    if ornek_sayisi < manifest["holdout_min_ornek"]: return dict(durum="UZAT", tam_gun=tam_gun, ornek=ornek_sayisi)
    return dict(durum="DEGERLENDIRILEBILIR", tam_gun=tam_gun, ornek=ornek_sayisi, terfi="ELLE_ONAY_GEREKIR")


def geri_cekme_karari(model_brier, ref_brier, n, en_az=100, tolerans=0.005):
    """Challenger kötüleşirse araştırmadan geri çekilir (üretimi etkilemez)."""
    if n < en_az: return dict(karar="YETERSIZ_ORNEK", n=n)
    return dict(karar="GERI_CEK" if model_brier > ref_brier + tolerans else "DEVAM", n=n)


def hafiza_denetim(yol):
    """Mevcut research_memory.sqlite3'ü SALT OKUNUR denetler: bütünlük, tablolar, satır sayıları. Yazmaz."""
    if not os.path.exists(yol): return dict(durum="DATA_BLOCKED", neden="DOSYA_YOK")
    c = sqlite3.connect(f"file:{os.path.abspath(yol)}?mode=ro", uri=True)
    try:
        c.execute("PRAGMA query_only=ON")
        ic = c.execute("PRAGMA integrity_check").fetchone()[0]
        t = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        say = {x: c.execute(f'SELECT COUNT(*) FROM "{x}"').fetchone()[0] for x in t}
        return dict(durum="OK" if ic == "ok" else "BOZUK", integrity=ic, tablolar=say)
    finally:
        c.close()


def river_durumu():
    """River yalnız izole araştırmada; üretimde kurulmaz/içe aktarılmaz."""
    import importlib.util
    return dict(kurulu=importlib.util.find_spec("river") is not None, uretimde_gerekli=False, kullanim="IZOLE_ARASTIRMA")


def terfi_et(*_a, **_k):
    raise PermissionError("Otomatik ağırlık terfisi kapalı (KILIT.otomatik_terfi=False)")
