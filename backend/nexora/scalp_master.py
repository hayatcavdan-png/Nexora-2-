"""7.3 Scalping AI Master Robot çekirdeği. TAMAMEN PAPER: gerçek emir yok, borsa anahtarı yok, gerçek para yok.

Sabit vadeli (Pocket Option kuralına benzer) sanal işlemler: vade 60 / 180 / 300 sn; kazanınca tutar × ödeme, kaybedince tutarın
tamamı gider, fiyat aynıysa iade. Fiyatlar Hyperliquid'in herkese açık verisidir; bu ölçüm Pocket Option'daki gerçek sonuç DEĞİLDİR.

İki hesap:
  aktif  Sermayeli PAPER hesap (1.000 $). Yalnızca backtest karnesinde onaylı (eğitim → doğrulama → dokunulmamış test,
         çoklu test düzeltmeli, Wilson alt sınırı başa başın üstünde) VE canlı gölgede teyit edilmiş strateji × vade
         hücrelerinden, Risk Koruyucu izin verirse açılır.
  golge  Sermayesiz ölçüm: her uzman sinyali birim tutarla kaydedilir; stratejilerin canlı kanıtı burada birikir.

Kesin vade: giriş fiyatı karar anından SONRAKİ ilk zaman damgalı fiyat (en iyi alış/satış ortası), vade = giriş zamanı + süre;
vade fiyatı vadede geçerli olan son fiyat. Vade fiyatı doğrulanamazsa (akış kesintisi, bayat fiyat) işlem GEÇERSİZ sayılır ve tutar
iade edilir. Vadeden sonraki rastgele güncel fiyatla sonuçlandırma yapılmaz.

Risk Koruyucu sabitleri modül sabitidir; öğrenme motoru bunları okuyamaz ve değiştiremez. Martingale yok: tutar her zaman
güncel varlığın %0,5'idir (kayıptan sonra varlık küçülür, tutar da küçülür); sermaye hiçbir zaman sıfırlanmaz."""
import json, math, os, sqlite3, time

from nexora import gosterge_havuzu as GH, scalp_lab
from nexora.scalp_gosterge import aile_teyidi, ozet_degerler, sinyal_skoru
from nexora.scalp_strateji import HAVUZ, OZELLIKLER, STRATEJILER, TERS, TF_SN, lojistik, strateji_ad
from nexora.v8 import sozlesme as SOZ

DB = os.getenv("SCALP_MASTER_DB", "nexora_scalp_master.db")
BASLANGIC = 1000.0
ODEME = {tf: float(os.getenv(f"SCALP_ODEME_{tf}", os.getenv("SCALP_ODEME", "0.85"))) for tf in TF_SN}
TZ_SN = 3 * 3600                      # gün sınırı Türkiye saati
# ---------------------------------------------------------------- Risk Koruyucu (sabit; model değiştiremez)
RISK = dict(islem_pct=0.005, maks_acik=3, coin_basina=1, gunluk_zarar_pct=0.03, kayip_serisi=3, bekleme_sn=900,
            korelasyon_esik=0.8, korelasyon_maks=1, en_az_tutar=1.0)
# ---------------------------------------------------------------- veri / vade kuralları
GIRIS_BEKLE_SN = 10                   # karar sonrası bu sürede fiyat gelmezse işlem geçersiz
BAYAT_SN = 30                         # vade fiyatı vadeden en çok bu kadar eski olabilir (akış kesintisizken)
VADE_SESSIZ_SN = 5                    # vadeden sonra yeni fiyat gelmezse bu kadar beklenir, sonra son geçerli fiyat kullanılır
SAAT_SAPMA_SN = 2.0
KESINTI_SAKLA_SN = 2 * 3600           # kesinti aralık geçmişi (en uzun vade 5 dk; bekleyen işlemler için bol pay)
# ---------------------------------------------------------------- öğrenme
CANLI_TEYIT_N = 100                   # karnede onaylı hücre aktife geçmeden önce gölgede en az bu kadar işlem
KARANTINA_N = 100
GOLGE_SAKLA_GUN = 14                  # gölge ayrıntısı (7.3: günde ~30 bin satır; 7.4 Kripton stratejileriyle ~70 bin); sayaçlar sm_ozet (tüm zaman) ve sm_saat'te (30 gün)
SAAT_SAKLA_GUN = 30
YZ_TERFI_N = 2000
YZ_OGRENME = 0.002
YZ_L2 = 1e-4

SEMA = """
CREATE TABLE IF NOT EXISTS sm_durum(k TEXT PRIMARY KEY, v);
CREATE TABLE IF NOT EXISTS sm_islem(id INTEGER PRIMARY KEY AUTOINCREMENT, hesap TEXT, karar_ts REAL, coin TEXT, tf INTEGER, yon INTEGER,
  strateji TEXT, skor REAL, aile INTEGER, olasilik REAL, ev REAL, tutar REAL, giris_ts REAL, giris_px REAL, vade_ts REAL,
  durum TEXT, cikis_ts REAL, cikis_px REAL, kz REAL, neden TEXT, sonuc_neden TEXT, rejim TEXT, gostergeler TEXT, kullanilan TEXT);
CREATE INDEX IF NOT EXISTS sm_islem_durum ON sm_islem(durum, hesap);
CREATE INDEX IF NOT EXISTS sm_islem_karar ON sm_islem(hesap, karar_ts);
CREATE TABLE IF NOT EXISTS sm_strateji(strateji TEXT, tf INTEGER, durum TEXT, neden TEXT, ts REAL, PRIMARY KEY(strateji, tf));
CREATE TABLE IF NOT EXISTS sm_olay(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, tur TEXT, metin TEXT);
CREATE TABLE IF NOT EXISTS sm_model(tf INTEGER, tur TEXT, w TEXT, n INTEGER, metrik TEXT, ts REAL, PRIMARY KEY(tf, tur));
CREATE TABLE IF NOT EXISTS sm_ozet(hesap TEXT, strateji TEXT, tf INTEGER, kazandi INTEGER DEFAULT 0, kaybetti INTEGER DEFAULT 0,
  berabere INTEGER DEFAULT 0, gecersiz INTEGER DEFAULT 0, kz REAL DEFAULT 0, PRIMARY KEY(hesap, strateji, tf));
CREATE TABLE IF NOT EXISTS sm_mum(coin TEXT, t INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, vb REAL, PRIMARY KEY(coin, t)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS sm_saat(hesap TEXT, strateji TEXT, tf INTEGER, saat INTEGER, kazandi INTEGER DEFAULT 0, kaybetti INTEGER DEFAULT 0,
  berabere INTEGER DEFAULT 0, gecersiz INTEGER DEFAULT 0, kz REAL DEFAULT 0, PRIMARY KEY(hesap, strateji, tf, saat)) WITHOUT ROWID;
"""
BITTI = ("kazandi", "kaybetti", "berabere", "gecersiz")
# 8.0.2 (P1-VERSION): kanıt model hash'i + gölge ürün sözleşmesi ile anahtarlanır; eski sayaçlar yeni modele aktarılmaz (geriye dolum yok)
SEMA_V8 = """
CREATE TABLE IF NOT EXISTS sm_kanit(model_hash TEXT, sozlesme TEXT, tf INTEGER, kazandi INTEGER DEFAULT 0, kaybetti INTEGER DEFAULT 0,
  berabere INTEGER DEFAULT 0, gecersiz INTEGER DEFAULT 0, ilk_ts REAL, son_ts REAL, PRIMARY KEY(model_hash, sozlesme, tf));
"""
# Kapanış: SCALP_V8_KAPI=0 artık v8 korumasını ATLATMAZ (eski geçiş yolu kapatıldı). Değişken yalnız uyarı için okunur.
V8_KAPI = True
V8_KAPI_ORTAM = os.getenv("SCALP_V8_KAPI", "1")      # "0" verilse de kapı açık kalır; durum ekranında uyarı olarak gösterilir


def basabas(tf):
    return 1.0 / (1.0 + ODEME[tf])


def gun_bas(ts):
    return (ts + TZ_SN) // 86400 * 86400 - TZ_SN


def ev(p, tf):
    """Birim tutar başına beklenen değer: p × ödeme − (1 − p)."""
    return p * ODEME[tf] - (1 - p)


# ---------------------------------------------------------------- karne (backtest laboratuvarının çıktısı)
KARNE_YOL = os.path.join(os.path.dirname(__file__), "veri", "scalp_karne.json")


def karne_yukle(yol=None):
    try:
        with open(yol or KARNE_YOL, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError):
        return None


def onayli_hucreler(karne):
    """{(strateji, tf, coin|None): hücre} — yalnızca karnede onaylı olanlar (7.4: Kripton kombinasyon hücreleri dahil)."""
    out = {}
    kr = (karne or {}).get("kripton") or {}
    for h in (karne or {}).get("hucreler", []) + (karne or {}).get("coin_hucreleri", []) + kr.get("kombo_hucreleri", []):
        if h.get("onay"): out[(h["strateji"], h["tf"], h.get("coin"))] = h
    return out


def karne_kombolari(karne):
    """{tf: ["kk:...", ...]} — laboratuvarda eğitim + doğrulamayla seçilmiş, canlıda GÖLGEDE ölçülecek kombinasyonlar. Elenenler
    (karnede `golge` False) canlıda hiç hesaplanmaz. Aktif işlem için yine karnede onay + canlı gölge teyidi gerekir."""
    out = {}
    for h in ((karne or {}).get("kripton") or {}).get("kombo_hucreleri", []):
        if h.get("golge") and str(h.get("strateji", "")).startswith("kk:"):
            out.setdefault(int(h["tf"]), []).append(h["strateji"])
    return out


# ---------------------------------------------------------------- Risk Koruyucu
class RiskKoruyucu:
    """Yeni AKTİF işlem için tek karar noktası. Dönüş: (izin, tutar, neden)."""

    def __init__(self, risk=None):
        self.r = dict(RISK if risk is None else risk)

    def kontrol(self, coin, yon, d, now):
        """d: nakit, deger, gun_kz, gun_bas_deger, acik [(coin, yon, tutar)], seri, son_kayip_ts, veri_ok, saat_ok,
        korelasyon(a, b) → float | None."""
        r = self.r
        if not d.get("veri_ok"): return False, 0.0, d.get("veri_neden") or "veri kalitesi yetersiz"
        if not d.get("saat_ok", True): return False, 0.0, "saat uyumsuzluğu"
        if d["seri"] >= r["kayip_serisi"] and d.get("son_kayip_ts") and now - d["son_kayip_ts"] < r["bekleme_sn"]:
            return False, 0.0, f"art arda {d['seri']} kayıp: {r['bekleme_sn'] // 60} dk bekleme"
        acik = d["acik"]
        if len(acik) >= r["maks_acik"]: return False, 0.0, f"en çok {r['maks_acik']} açık işlem"
        if sum(1 for a in acik if a[0] == coin) >= r["coin_basina"]: return False, 0.0, "aynı coinde açık işlem var"
        kor = d.get("korelasyon")
        if kor is not None:
            ayni = 0
            for a in acik:
                k = kor(coin, a[0])
                if k is not None and abs(k) >= r["korelasyon_esik"] and a[1] * (1 if k > 0 else -1) == yon: ayni += 1
            if ayni >= r["korelasyon_maks"]: return False, 0.0, f"yüksek korelasyonlu (≥ {r['korelasyon_esik']}) aynı yönlü açık işlem"
        tutar = round(r["islem_pct"] * d["deger"], 2)
        if tutar < r["en_az_tutar"]: return False, 0.0, "tutar en az işlem tutarının altında"
        acik_risk = sum(a[2] for a in acik)
        en_kotu = d["gun_kz"] - acik_risk - tutar
        if en_kotu < -r["gunluk_zarar_pct"] * d["gun_bas_deger"]:
            return False, 0.0, f"günlük zarar sınırı %{100 * r['gunluk_zarar_pct']:.0f} (açık riskler dahil)"
        if tutar > d["nakit"] + 1e-9: return False, 0.0, "nakit yetersiz"
        return True, tutar, None


# ---------------------------------------------------------------- korelasyon (1 dk getiriler)
def korelasyon(a, b):
    n = min(len(a), len(b))
    if n < 60: return None
    a, b = a[-n:], b[-n:]
    ma, mb = sum(a) / n, sum(b) / n
    sa = math.sqrt(sum((x - ma) ** 2 for x in a)); sb = math.sqrt(sum((x - mb) ** 2 for x in b))
    if sa == 0 or sb == 0: return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)


# ---------------------------------------------------------------- çevrimiçi lojistik (gölge ağırlıklar)
class CevrimiciModel:
    """AI Master'ın gölge ağırlıkları: her sonuçlanan gözlemde SGD ile güncellenir. Aktif ağırlıklar ancak terfi kuralıyla değişir.
    Önce-tahmin (prequential) değerlendirme: her gözlemde güncellemeden ÖNCE iki modelin de log-kaybı birikir."""

    def __init__(self, w, n=0, metrik=None):
        self.w = list(w); self.n = n
        self.m = metrik or dict(ll_aktif=0.0, ll_golge=0.0, n=0, sinyal_n=0, sinyal_kaz=0)

    def gozlem(self, x, y, aktif_w, esik):
        """y: 1 yukarı, 0 aşağı."""
        pa, pg = lojistik(aktif_w, x), lojistik(self.w, x)
        e = 1e-9
        self.m["ll_aktif"] += -(y * math.log(pa + e) + (1 - y) * math.log(1 - pa + e))
        self.m["ll_golge"] += -(y * math.log(pg + e) + (1 - y) * math.log(1 - pg + e))
        self.m["n"] += 1
        if pg >= esik or pg <= 1 - esik:
            self.m["sinyal_n"] += 1; self.m["sinyal_kaz"] += int((pg >= esik) == (y == 1))
        g = pg - y
        self.w[0] -= YZ_OGRENME * g
        for i, xi in enumerate(x, 1):
            self.w[i] -= YZ_OGRENME * (g * xi + YZ_L2 * self.w[i])
        self.n += 1

    def terfi_edilebilir(self, tf):
        """Gölge ağırlıklar aktife ancak: ≥ YZ_TERFI_N gözlem, log-kaybı aktiften ≥ %0,5 iyi VE sinyal kazanma oranının
        Wilson alt sınırı başa başın üstünde. Aksi hâlde aktif ağırlık değişmez."""
        m = self.m
        if m["n"] < YZ_TERFI_N or m["ll_golge"] > 0.995 * m["ll_aktif"]: return False
        if m["sinyal_n"] < 200: return False
        return scalp_lab.wilson(m["sinyal_kaz"], m["sinyal_n"])[0] > basabas(tf)


# ---------------------------------------------------------------- hesap ve işlemler
class Master:
    def __init__(self, db, saat=time.time, karne=None, havuz_karne=None, portfoy=None, arsiv=False):
        self.db, self.saat = db, saat
        # NEXORA 8 perp geçişi: arsiv=True → sabit ödemeli sistem ARŞİV kipinde. Yeni işlem (aktif / gölge) YAZILMAZ; açık kalan
        # işlemler mevcut kesin vade kuralıyla sonuçlanır; geçmiş kayıt ve muhasebe değiştirilmez / silinmez.
        self.arsiv = bool(arsiv)
        # AUDIT-09: v8 ortak atomik portföy kapısı (HL / BTC / Scalping tek kapı). Verilmezse V8_PORTFOY_DB ortamından açılır;
        # ikisi de yoksa None (eski 7.x davranışı; v8 aktif izni zaten manuel onay + kanıt ister).
        if portfoy is None and os.getenv("V8_PORTFOY_DB"):
            from nexora.v8.portfoy import PortfoyKapisi
            portfoy = PortfoyKapisi(os.getenv("V8_PORTFOY_DB"), deger=float(os.getenv("V8_PORTFOY_DEGER", BASLANGIC)), saat=saat)
        self.portfoy = portfoy
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SEMA); self.db.executescript(SEMA_V8)
        if "model_hash" not in {r[1] for r in self.db.execute("PRAGMA table_info(sm_islem)")}:
            self.db.execute("ALTER TABLE sm_islem ADD COLUMN model_hash TEXT")
            self.db.execute("ALTER TABLE sm_islem ADD COLUMN sozlesme TEXT")
        if self.arsiv: self._yaz("arsiv", json.dumps(dict(ts=saat(), neden="sabit ödemeli model arşivde; v8 Scalping = HL perp PAPER")))
        if self._al("nakit") is None:
            self._yaz("nakit", BASLANGIC); self._yaz("baslangic_ts", saat())
        self.karne = karne if karne is not None else karne_yukle()
        self.onayli = onayli_hucreler(self.karne)
        self.kombolar = karne_kombolari(self.karne)
        # 8.0 İndikatör Havuzu: karnedeki gölge/onay hücrelerinin modeli; onaylı hücre aktif izin için aynı kuralla (onay + canlı teyit)
        # (karne elle verildiyse — testler — havuz karnesi de yalnızca elle verilirse kullanılır)
        self.havuz_karne = havuz_karne if havuz_karne is not None else GH.karne_yukle() if karne is None else {}
        self.havuz = GH.modeller(self.havuz_karne, "scalping")
        for tf, h in GH.onayli(self.havuz_karne, "scalping").items(): self.onayli[(HAVUZ, tf, None)] = h
        self.risk = RiskKoruyucu()
        self.son = {}                               # coin → (ts, px) son geçerli fiyat
        self.kesinti = {}                           # coin → [(baş, bitiş)] kesinti aralıkları (yalnız SONUNCU değil: NEW-SC-GAPS)
        self.gozlemler = {}                         # AI gözlemleri: coin → [[tf, karar_ts, x, giris_ts, giris_px, vade_ts]]
        self.bellek = {}                            # coin → bekleyen/açık işlemler (her fiyatta veritabanı sorgusu olmasın)
        for r in self.db.execute("SELECT * FROM sm_islem WHERE durum IN ('bekliyor','acik')"):
            self.bellek.setdefault(r["coin"], []).append(dict(r))
        self.modeller = self._modeller_yukle()
        self.db.commit()

    # -- durum
    def _al(self, k, vars=None):
        r = self.db.execute("SELECT v FROM sm_durum WHERE k=?", (k,)).fetchone()
        return vars if r is None else r[0]

    def _yaz(self, k, v):
        self.db.execute("INSERT OR REPLACE INTO sm_durum VALUES(?,?)", (k, v))

    def olay(self, tur, metin, now=None):
        self.db.execute("INSERT INTO sm_olay(ts, tur, metin) VALUES(?,?,?)", (now or self.saat(), tur, metin[:300]))

    def acik(self, hesap="aktif"):
        return self.db.execute("SELECT * FROM sm_islem WHERE hesap=? AND durum IN ('bekliyor','acik') ORDER BY id", (hesap,)).fetchall()

    def deger(self):
        return self._al("nakit") + sum(r["tutar"] for r in self.acik())

    def gun_kz(self, now):
        r = self.db.execute("SELECT COALESCE(SUM(kz), 0) FROM sm_islem WHERE hesap='aktif' AND durum IN ('kazandi','kaybetti','berabere') "
                            "AND cikis_ts >= ?", (gun_bas(now),)).fetchone()
        return r[0] or 0.0

    def seri(self):
        """(art arda kayıp sayısı, son kaybın zamanı) — aktif hesap; berabere/geçersiz seriyi bozmaz."""
        n, son = 0, None
        for r in self.db.execute("SELECT durum, cikis_ts FROM sm_islem WHERE hesap='aktif' AND durum IN ('kazandi','kaybetti') "
                                 "ORDER BY cikis_ts DESC, id DESC LIMIT 20"):
            if r["durum"] != "kaybetti": break
            n += 1; son = son or r["cikis_ts"]
        return n, son

    def durduruldu(self):
        return bool(self._al("durduruldu"))

    # -- karne / strateji durumu
    def strateji_durumu(self, strateji, tf):
        r = self.db.execute("SELECT durum, neden FROM sm_strateji WHERE strateji=? AND tf=?", (strateji, tf)).fetchone()
        return (r["durum"], r["neden"]) if r else ("izlemede", None)

    def hucre(self, strateji, tf, coin):
        return self.onayli.get((strateji, tf, coin)) or self.onayli.get((strateji, tf, None))

    def golge_istat(self, strateji, tf, gun=None, now=None):
        """(kazanan, kesin sonuçlu işlem) — gölge hesap. gun verilirse son gun gün (saatlik sayaçlardan, karar saatine göre), yoksa
        tüm zaman (özet). Ayrıntı tablosu taranmaz (yavaş sunucuda günde ~30 bin gölge satırı)."""
        if gun is None:
            r = self.db.execute("SELECT kazandi, kaybetti FROM sm_ozet WHERE hesap='golge' AND strateji=? AND tf=?", (strateji, tf)).fetchone()
            return (r[0], r[0] + r[1]) if r else (0, 0)
        return self._saat_istat(strateji, tf, (now or self.saat()) - gun * 86400)

    def _saat_istat(self, strateji, tf, bas):
        """bas'tan SONRA başlayan saatlerin gölge sayaçları (bas'ı içeren saat sayılmaz: ölçüm temkinli)."""
        k, l = self.db.execute("SELECT SUM(kazandi), SUM(kaybetti) FROM sm_saat WHERE hesap='golge' AND strateji=? AND tf=? AND saat >= ?",
                               (strateji, tf, bas)).fetchone()
        return (k or 0), (k or 0) + (l or 0)

    def aktif_izin(self, strateji, tf, coin):
        """Aktif işlem izni: karnede onaylı + karantinada değil + canlı gölgede ≥ CANLI_TEYIT_N işlem ve oran ≥ başa baş."""
        h = self.hucre(strateji, tf, coin)
        if h is None: return False, "backtest karnesinde onay yok"
        d, _ = self.strateji_durumu(strateji, tf)
        if d == "karantina": return False, "karantinada"
        k, n = self.golge_istat(strateji, tf)
        if n < max(1, CANLI_TEYIT_N): return False, f"canlı gölge teyidi bekleniyor ({n}/{CANLI_TEYIT_N})"
        if k / n < basabas(tf): return False, "canlı gölgede başa başın altında"
        return self._v8_izin(strateji, tf, h)                       # bypass yok (SCALP_V8_KAPI=0 dahil)

    def _kimlik(self, strateji, tf):
        """Gölge işlem satırının model kimliği: (model_hash, gölge sözleşme hash'i) — yalnız İndikatör Havuzu modeli için."""
        if strateji != HAVUZ or tf not in self.havuz: return None, None
        return self.havuz[tf].hash, SOZ.sc_golge(ODEME[tf]).hash()   # P1-VERSION: gerçek ödeme oranı gölge kimliğine bağlı

    def v8_kanit(self, model_hash, sozlesme, tf):
        r = self.db.execute("SELECT kazandi, kaybetti FROM sm_kanit WHERE model_hash=? AND sozlesme=? AND tf=?",
                            (model_hash, sozlesme, tf)).fetchone()
        return (r[0], r[0] + r[1]) if r else (0, 0)

    def _v8_izin(self, strateji, tf, h):
        """P1-VERSION: karne hücresi v8 model hash'i taşımalı, yüklü modelle aynı olmalı, lab ve gölge ürün sözleşmesi eşit olmalı,
        kanıt YALNIZ bu model + sözleşme ile biriken mature gölge sonuçlarından gelmeli ve manuel onay kaydı olmalı."""
        mh = (h.get("v8") or {}).get("model_hash")
        if not mh: return False, "8.0.1 karne hücresi: model hash / ürün sözleşmesi yok → v8 kanıtı değil (manuel v8 onayı gerekir)"
        if strateji != HAVUZ or tf not in self.havuz: return False, "v8 kanıt kaydı yalnız İndikatör Havuzu modeli için tutulur"
        if self.havuz[tf].hash != mh: return False, "karnedeki model hash'i ile yüklü model farklı"
        golge = SOZ.sc_golge(ODEME[tf])                              # etkin ödeme oranıyla hash (oran değişirse kanıt sıfırdan)
        if (h.get("model") or {}).get("sozlesme") != golge.hash():
            return False, f"lab ve gölge ürün sözleşmesi farklı ({SOZ.LAB_SOZLESMESI['scalping'].kod} ≠ {golge.kod}): gölge teyit sayılmaz"
        k, n = self.v8_kanit(mh, golge.hash(), tf)
        if n < max(1, CANLI_TEYIT_N): return False, f"v8 gölge kanıtı bekleniyor ({n}/{CANLI_TEYIT_N}, model {mh})"
        if k / n < basabas(tf): return False, "v8 gölge kanıtı başa başın altında"
        if not self._al(f"v8_onay:{mh}"): return False, f"manuel onay yok (model {mh})"
        return True, None

    # -- karar anı
    def karar(self, kararlar, veri, now=None):
        """kararlar: aynı anda kapanan Karar'lar (scalp_motor). veri: dict(coin → dict(ok, neden, likit)), saat_ok, korelasyon.
        Gölgeye her sinyal yazılır; aktif hesapta en yüksek beklentili onaylı fırsat(lar) Risk Koruyucu'dan geçerse açılır.
        Dönüş: (fırsat listesi, açılan aktif işlem id'leri)."""
        now = now or self.saat()
        if self.arsiv:                                   # sabit ödemeli model arşivde: karar yok, işlem yok
            return [], []
        firsat = []
        for k in kararlar:
            v = veri.get(k.coin) or {}
            if not k.tam: v = dict(v, ok=False, neden="eksik mum")
            for s in list(STRATEJILER) + [x for x in k.oylar if x.startswith("kk:") or x == HAVUZ]:
                sg = k.oylar.get(s)
                if not sg: continue
                skor = sinyal_skoru(k.b, sg.yon)
                h = self.hucre(s, k.tf, k.coin)
                p = h["test"]["ci_alt"] / 100 if h else None
                izin, izin_neden = self.aktif_izin(s, k.tf, k.coin) if v.get("ok") else (False, v.get("neden") or "veri yok")
                firsat.append(dict(coin=k.coin, tf=k.tf, strateji=s, yon=sg.yon, guc=sg.guc, skor=skor, aile=aile_teyidi(k.b, sg.yon),
                                   neden=sg.neden, kullanilan=list(sg.gostergeler), rejim=k.rejim, olasilik=p,
                                   ev=None if p is None else round(ev(p, k.tf), 4), izin=izin, izin_neden=izin_neden,
                                   veri_ok=bool(v.get("ok")), _g=ozet_degerler(k.g), _b=k.b))
            if v.get("ok"):
                self.gozlemler.setdefault(k.coin, []).append([k.tf, now, list(k.x), None, None, None])
        # gölge: her sinyal (veri sağlamsa) birim tutarla
        for f in firsat:
            if not f["veri_ok"]: continue
            self._islem_yaz("golge", f, 1.0, now)
            if f["strateji"] in TERS:                 # ters yön hipotezi: yalnızca gölge (bkz. scalp_strateji.TERS)
                y = -f["yon"]
                self._islem_yaz("golge", dict(f, strateji=f["strateji"] + "_ters", yon=y, skor=sinyal_skoru(f["_b"], y),
                                              aile=aile_teyidi(f["_b"], y), neden="ters yön hipotezi: " + f["neden"]), 1.0, now)
        # aktif: en yüksek beklenen değer
        acilan = []
        if not self.durduruldu():
            adaylar = sorted((f for f in firsat if f["izin"] and f["ev"] is not None and f["ev"] > 0), key=lambda f: (-f["ev"], -(f["skor"] or 0)))
            for f in adaylar:
                d = self._risk_durumu(now, veri)
                ok, tutar, neden = self.risk.kontrol(f["coin"], f["yon"], d, now)
                if not ok:
                    f["risk_neden"] = neden; continue
                pf_anahtar = None
                if self.portfoy is not None:                          # ortak kapı: atomik rezervasyon (yarış / mükerrer / günlük limit)
                    pf_anahtar = f"sc:{f['coin']}:{f['tf']}:{f['strateji']}:{now}"
                    izin, pneden = self.portfoy.rezerve(pf_anahtar, "scalping", f["coin"], f["yon"], tutar,
                                                        param_hash=self._kimlik(f["strateji"], f["tf"])[0])
                    if not izin:
                        f["risk_neden"] = f"portföy kapısı: {pneden}"; continue
                try:
                    iid = self._islem_yaz("aktif", f, tutar, now)
                except Exception:
                    if pf_anahtar: self.portfoy.geri_al(pf_anahtar, "işlem yazılamadı")
                    raise
                if pf_anahtar:
                    self.portfoy.onayla(pf_anahtar); self._yaz(f"pf:{iid}", pf_anahtar)
                acilan.append(iid)
                self._yaz("nakit", self._al("nakit") - tutar)
        self._radar_yaz(firsat, now)
        self.db.commit()
        return firsat, acilan

    def _risk_durumu(self, now, veri):
        nakit = self._al("nakit"); acik = self.acik()
        deger = nakit + sum(r["tutar"] for r in acik)
        gkz = self.gun_kz(now); seri, son = self.seri()
        return dict(nakit=nakit, deger=deger, gun_kz=gkz, gun_bas_deger=deger - gkz,
                    acik=[(r["coin"], r["yon"], r["tutar"]) for r in acik], seri=seri, son_kayip_ts=son,
                    veri_ok=True, saat_ok=veri.get("_saat_ok", True), korelasyon=veri.get("_korelasyon"))

    def _islem_yaz(self, hesap, f, tutar, now):
        mh, sz = self._kimlik(f["strateji"], f["tf"])
        c = self.db.execute(
            """INSERT INTO sm_islem(hesap, karar_ts, coin, tf, yon, strateji, skor, aile, olasilik, ev, tutar, durum, neden, rejim,
               gostergeler, kullanilan, model_hash, sozlesme) VALUES(?,?,?,?,?,?,?,?,?,?,?,'bekliyor',?,?,?,?,?,?)""",
            (hesap, now, f["coin"], f["tf"], f["yon"], f["strateji"], f["skor"], f["aile"], f["olasilik"], f["ev"], tutar, f["neden"],
             f["rejim"], json.dumps(f["_g"], separators=(",", ":")) if hesap == "aktif" else None, ",".join(f["kullanilan"]), mh, sz))
        self.bellek.setdefault(f["coin"], []).append(dict(id=c.lastrowid, hesap=hesap, karar_ts=now, coin=f["coin"], tf=f["tf"], yon=f["yon"],
                                                          strateji=f["strateji"], model_hash=mh, sozlesme=sz,
                                                          tutar=tutar, durum="bekliyor", giris_ts=None, giris_px=None, vade_ts=None))
        return c.lastrowid

    def _radar_yaz(self, firsat, now):
        en = sorted(firsat, key=lambda f: -(f["skor"] or 0))[:40]
        self._yaz("radar", json.dumps(dict(ts=now, firsat=[{k: v for k, v in f.items() if not k.startswith("_")} for f in en]),
                                      separators=(",", ":")))

    # -- fiyat akışı: giriş ve kesin vade
    def fiyat(self, coin, ts, px):
        """Zaman damgalı fiyat (en iyi alış/satış ortası). Coin başına zaman sırasıyla verilmelidir. Dönüş: sonuçlanan işlem sayısı."""
        if not px or px <= 0: return 0
        son = self.son.get(coin)
        if son is not None and ts < son[0]: return 0
        n = 0; yaz = False; L = self.bellek.get(coin)
        if L:
            for r in L:
                if r["durum"] == "acik" and r["vade_ts"] < ts: n += self._vade(r, son, ts)
            for r in L:
                if r["durum"] == "bekliyor" and r["karar_ts"] <= ts:
                    if ts - r["karar_ts"] > GIRIS_BEKLE_SN:
                        n += self._gecersiz(r, "giriş fiyatı alınamadı: iade", ts)
                        continue
                    r.update(durum="acik", giris_ts=ts, giris_px=px, vade_ts=ts + r["tf"])
                    self.db.execute("UPDATE sm_islem SET durum='acik', giris_ts=?, giris_px=?, vade_ts=? WHERE id=?", (ts, px, ts + r["tf"], r["id"]))
                    yaz = True
            L[:] = [r for r in L if r["durum"] in ("bekliyor", "acik")]
            if n or yaz: self.db.commit()
        G = self.gozlemler.get(coin)
        if G:
            kalan = []
            for g in G:
                if g[3] is None and g[1] <= ts:
                    if ts - g[1] > GIRIS_BEKLE_SN: continue
                    g[3], g[4], g[5] = ts, px, ts + g[0]
                if g[5] is not None and g[5] < ts:
                    vpx, _ = self._gecerli_vade_fiyati(coin, son, g[5], g[3])
                    if vpx is not None and vpx != g[4]: self._yz_ogren(g[0], g[2], 1 if vpx > g[4] else 0)
                    continue
                kalan.append(g)
            self.gozlemler[coin] = kalan
        self.son[coin] = (ts, px)
        return n

    def _gecerli_vade_fiyati(self, coin, son, vade_ts, giris_ts):
        if son is None or son[0] > vade_ts: return None, "vade fiyatı yok"
        if vade_ts - son[0] > BAYAT_SN: return None, f"vade fiyatı bayat ({vade_ts - son[0]:.0f} sn)"
        for a, b in self.kesinti.get(coin, ()):
            if a <= vade_ts and giris_ts <= b: return None, "işlem süresince fiyat akışı kesildi"
        return son[1], None

    def _vade(self, r, son, now):
        px, neden = self._gecerli_vade_fiyati(r["coin"], son, r["vade_ts"], r["giris_ts"])
        if px is None: return self._gecersiz(r, f"vade fiyatı doğrulanamadı ({neden}): iade", now)
        tf = r["tf"]; tutar = r["tutar"]
        if px == r["giris_px"]: d, kz, iade = "berabere", 0.0, tutar
        elif (px > r["giris_px"]) == (r["yon"] > 0): d, kz, iade = "kazandi", round(tutar * ODEME[tf], 6), round(tutar * (1 + ODEME[tf]), 6)
        else: d, kz, iade = "kaybetti", -tutar, 0.0
        self.db.execute("UPDATE sm_islem SET durum=?, cikis_ts=?, cikis_px=?, kz=? WHERE id=?", (d, son[0], px, kz, r["id"]))
        r["durum"] = d; self._ozet(r, d, kz)
        if r["hesap"] == "aktif": self._yaz("nakit", self._al("nakit") + iade); self._pf_kapat(r["id"], kz)
        return 1

    def _pf_kapat(self, iid, kz):
        """Ortak portföy kapısında pozisyonu kapat (günlük zarar sayacı ve açık risk güncellenir)."""
        if self.portfoy is None: return
        a = self._al(f"pf:{iid}")
        if a: self.portfoy.kapat(a, kz)

    def _gecersiz(self, r, neden, now):
        self.db.execute("UPDATE sm_islem SET durum='gecersiz', cikis_ts=?, kz=0, sonuc_neden=? WHERE id=?", (now, neden, r["id"]))
        r["durum"] = "gecersiz"; self._ozet(r, "gecersiz", 0.0)
        if r["hesap"] == "aktif": self._yaz("nakit", self._al("nakit") + r["tutar"]); self._pf_kapat(r["id"], 0.0)
        return 1

    def _ozet(self, r, durum, kz):
        """Kalıcı özet sayaçları (gölge ayrıntıları 30 gün sonra silinse de toplam kanıt kaybolmaz; sunucu okuması hafif kalır)."""
        self.db.execute("INSERT OR IGNORE INTO sm_ozet(hesap, strateji, tf) VALUES(?,?,?)", (r["hesap"], r["strateji"], r["tf"]))
        self.db.execute(f"UPDATE sm_ozet SET {durum}={durum}+1, kz=kz+? WHERE hesap=? AND strateji=? AND tf=?",
                        (kz, r["hesap"], r["strateji"], r["tf"]))
        saat = int(r["karar_ts"] // 3600 * 3600)                 # karar saatine göre sayaç (son 7 gün, karantina)
        self.db.execute("INSERT OR IGNORE INTO sm_saat(hesap, strateji, tf, saat) VALUES(?,?,?,?)", (r["hesap"], r["strateji"], r["tf"], saat))
        self.db.execute(f"UPDATE sm_saat SET {durum}={durum}+1, kz=kz+? WHERE hesap=? AND strateji=? AND tf=? AND saat=?",
                        (kz, r["hesap"], r["strateji"], r["tf"], saat))
        if r.get("model_hash") and r["hesap"] == "golge":       # v8 kanıtı: yalnız bu model + sözleşme ile mature sonuç
            self.db.execute("INSERT OR IGNORE INTO sm_kanit(model_hash, sozlesme, tf, ilk_ts) VALUES(?,?,?,?)",
                            (r["model_hash"], r["sozlesme"], r["tf"], r["karar_ts"]))
            self.db.execute(f"UPDATE sm_kanit SET {durum}={durum}+1, son_ts=? WHERE model_hash=? AND sozlesme=? AND tf=?",
                            (r["karar_ts"], r["model_hash"], r["sozlesme"], r["tf"]))

    def _kesinti_ekle(self, coin, bas, bit):
        L = self.kesinti.setdefault(coin, [])
        L.append((bas, bit))
        en_eski = max(bas, bit) - KESINTI_SAKLA_SN
        L[:] = [x for x in L if x[1] >= en_eski]

    def akis_kesildi(self, coin, now=None, bas=None):
        """Akış kesintisi: [bas, now] aralığı (bas = bağlantının son mesajı; verilmezse yalnız an). BBO yalnız değişince gelir:
        sessiz piyasadaki fiyat aralığı kesinti DEĞİLDİR; kesinti = bağlantı kopması/sessizliği. Önceki kesintiler SİLİNMEZ
        (NEW-SC-GAPS): işlem süresine düşen her kesinti vade fiyatını geçersiz kılar."""
        now = now or self.saat()
        self._kesinti_ekle(coin, min(bas, now) if bas else now, now)

    def kontrol(self, now=None, saglikli=None):
        """Zamanlayıcı: girişi gelmeyen işlemler geçersiz; vadesi geçip yeni fiyat gelmeyenler son geçerli fiyatla (akış sağlıklıysa)
        sonuçlanır, değilse geçersiz. saglikli: coin → bool."""
        now = now or self.saat(); n = 0
        for coin, L in self.bellek.items():
            for r in L:
                if r["durum"] == "bekliyor":
                    if now - r["karar_ts"] > GIRIS_BEKLE_SN: n += self._gecersiz(r, "giriş fiyatı alınamadı: iade", now)
                elif now - r["vade_ts"] > VADE_SESSIZ_SN:
                    if saglikli is not None and not saglikli.get(coin, False):
                        n += self._gecersiz(r, "vade fiyatı doğrulanamadı (akış sağlıksız): iade", now)
                    else:
                        n += self._vade(r, self.son.get(coin), now)
            L[:] = [r for r in L if r["durum"] in ("bekliyor", "acik")]
        for coin, G in self.gozlemler.items():
            self.gozlemler[coin] = [g for g in G if not (g[3] is None and now - g[1] > GIRIS_BEKLE_SN) and not (g[5] is not None and now - g[5] > 60)]
        if n: self.db.commit()
        return n

    # -- AI Master modelleri
    def _modeller_yukle(self):
        out = {}
        km = (self.karne or {}).get("modeller", {})
        for tf in TF_SN:
            base = km.get(str(tf))
            if not base: continue
            aktif = self.db.execute("SELECT w FROM sm_model WHERE tf=? AND tur='aktif'", (tf,)).fetchone()
            golge = self.db.execute("SELECT w, n, metrik FROM sm_model WHERE tf=? AND tur='golge'", (tf,)).fetchone()
            w_aktif = json.loads(aktif["w"]) if aktif else base["w"]
            out[tf] = dict(aktif=dict(w=w_aktif, esik=base.get("esik", 0.55)),
                           golge=CevrimiciModel(json.loads(golge["w"]) if golge else w_aktif, golge["n"] if golge else 0,
                                                json.loads(golge["metrik"]) if golge else None))
        return out

    def model(self, tf):
        m = self.modeller.get(tf)
        return m["aktif"] if m else None

    def _yz_ogren(self, tf, x, y):
        m = self.modeller.get(tf)
        if not m or len(x) != len(OZELLIKLER): return
        m["golge"].gozlem(x, y, m["aktif"]["w"], m["aktif"]["esik"])

    def modelleri_kaydet(self, now=None):
        now = now or self.saat()
        for tf, m in self.modeller.items():
            g = m["golge"]
            self.db.execute("INSERT OR REPLACE INTO sm_model VALUES(?,?,?,?,?,?)", (tf, "golge", json.dumps(g.w), g.n, json.dumps(g.m), now))
            self.db.execute("INSERT OR IGNORE INTO sm_model VALUES(?,?,?,?,?,?)", (tf, "aktif", json.dumps(m["aktif"]["w"]), 0, "{}", now))
        self.db.commit()

    # -- saatlik öğrenme ve karantina
    def saatlik(self, now=None):
        """Saatlik değerlendirme: canlı gölgede başa başın açıkça altında kalan strateji × vade karantinaya alınır; karantinadaki
        hücre sonraki ≥ KARANTINA_N işlemde Wilson alt sınırı başa başı geçerse izlemeye döner. AI gölge ağırlıkları terfi kuralını
        geçerse aktife taşınır. Risk sınırları burada okunmaz ve değiştirilmez."""
        now = now or self.saat(); degisen = []
        for s in self.tum_stratejiler():
            for tf in TF_SN:
                d, _ = self.strateji_durumu(s, tf)
                if d == "karantina":
                    ts = self.db.execute("SELECT ts FROM sm_strateji WHERE strateji=? AND tf=?", (s, tf)).fetchone()["ts"]
                    k, n = self._saat_istat(s, tf, ts)
                    if n >= KARANTINA_N and scalp_lab.wilson(k, n)[0] > basabas(tf):
                        self._strateji_yaz(s, tf, "izlemede", f"karantina sonrası {n} gölge işlemde başa başın üstünde", now)
                        degisen.append((s, tf, "izlemede"))
                    continue
                k, n = self.golge_istat(s, tf, gun=7, now=now)
                if n >= KARANTINA_N and scalp_lab.wilson(k, n)[1] < basabas(tf):
                    self._strateji_yaz(s, tf, "karantina", f"son 7 gün gölge: {n} işlem, kazanma %{100 * k / n:.1f} (başa baş "
                                                           f"%{100 * basabas(tf):.2f}); güven aralığının üstü bile başa başın altında", now)
                    degisen.append((s, tf, "karantina"))
        for tf, m in self.modeller.items():
            if m["golge"].terfi_edilebilir(tf):
                m["aktif"]["w"] = list(m["golge"].w)
                self.db.execute("INSERT OR REPLACE INTO sm_model VALUES(?,?,?,?,?,?)", (tf, "aktif", json.dumps(m["aktif"]["w"]), m["golge"].n,
                                                                                         json.dumps(m["golge"].m), now))
                self.olay("model", f"AI Master {tf // 60} dk: gölge ağırlıklar kanıtla aktife taşındı", now)
                m["golge"].m = dict(ll_aktif=0.0, ll_golge=0.0, n=0, sinyal_n=0, sinyal_kaz=0)
        self.modelleri_kaydet(now)
        # gölge kayıt temizliği (özet istatistik karantina tablosunda; ayrıntı 30 gün)
        self.db.execute("DELETE FROM sm_islem WHERE hesap='golge' AND durum IN ('kazandi','kaybetti','berabere','gecersiz') AND karar_ts < ?",
                        (now - GOLGE_SAKLA_GUN * 86400,))
        self.db.execute("DELETE FROM sm_saat WHERE saat < ?", (now - SAAT_SAKLA_GUN * 86400,))
        self.db.execute("DELETE FROM sm_olay WHERE ts < ?", (now - 30 * 86400,))
        self._yaz("son_saatlik", now)
        self.db.commit()
        return degisen

    def _strateji_yaz(self, s, tf, durum, neden, now):
        self.db.execute("INSERT OR REPLACE INTO sm_strateji VALUES(?,?,?,?,?)", (s, tf, durum, neden, now))
        self.olay("karantina" if durum == "karantina" else "strateji", f"{strateji_ad(s)} {tf // 60} dk: {neden}", now)

    def tum_stratejiler(self):
        """Temel + Kripton stratejileri + karnedeki gölge kombinasyonları (karantina / izleme bunların hepsine uygulanır)."""
        return list(STRATEJILER) + sorted({k for L in self.kombolar.values() for k in L}) + ([HAVUZ] if self.havuz else [])

    def nabiz(self, now=None, ek=None):
        self._yaz("nabiz", now or self.saat())
        if ek is not None: self._yaz("saglik", json.dumps(ek, separators=(",", ":")))
        self.db.commit()


def arsivle(kaynak_db, hedef_klasor, now=None):
    """Sabit ödemeli sistemin veritabanının SALT OKUNUR anlık kopyası (SQLite yedekleme API'si) + SHA-256 manifest. Kaynak
    veritabanına yazılmaz; hedef dosya varsa üstüne yazılmaz. Dönüş: manifest dict."""
    import hashlib
    now = now or time.time()
    os.makedirs(hedef_klasor, exist_ok=True)
    ad = f"scalp_sabit_odeme_arsiv_{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime(now))}.db"
    yol = os.path.join(hedef_klasor, ad)
    if os.path.exists(yol): raise FileExistsError(yol)
    src = sqlite3.connect(f"file:{kaynak_db}?mode=ro", uri=True)
    dst = sqlite3.connect(yol)
    try:
        src.backup(dst)
        say = {t: dst.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for (t,) in
               dst.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")}
        kz = dst.execute("SELECT hesap, COUNT(*), COALESCE(SUM(kz),0) FROM sm_islem WHERE durum IN ('kazandi','kaybetti','berabere') "
                         "GROUP BY hesap").fetchall() if "sm_islem" in say else []
    finally:
        dst.close(); src.close()
    os.chmod(yol, 0o444)
    with open(yol, "rb") as f: sha = hashlib.sha256(f.read()).hexdigest()
    man = dict(tur="scalping sabit ödemeli (Pocket Option benzeri) sistem arşivi", kaynak=os.path.abspath(kaynak_db), dosya=ad,
               sha256=sha, ts=now, tablo_satir=say, muhasebe={h: dict(islem=n, kz=round(t, 6)) for h, n, t in kz},
               not_="salt okunur; geçmiş muhasebe değiştirilmedi; yeni v8 Scalping motoru HL perp PAPER (nexora.v8.scalp_paper)")
    with open(yol + ".manifest.json", "w", encoding="utf-8") as f: json.dump(man, f, ensure_ascii=False, indent=1)
    return man


def durdur_yaz(durdur, yol=None, now=None):
    db = sqlite3.connect(yol or DB, timeout=30)
    try:
        db.executescript(SEMA)
        db.execute("INSERT OR REPLACE INTO sm_durum VALUES(?,?)", ("durduruldu", 1 if durdur else 0))
        db.execute("INSERT OR REPLACE INTO sm_durum VALUES(?,?)", ("durdur_ts", now or time.time()))
        db.commit()
    finally:
        db.close()
    return bool(durdur)
