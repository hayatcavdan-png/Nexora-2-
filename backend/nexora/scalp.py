"""Scalping işlem grubu (7.1 · 04.12.2026, sahip isteği). TAMAMEN PAPER: gerçek para yok, hiçbir platforma emir gönderilmez.

Amaç: Pocket Option tarzı sabit süreli (ikili) işlemlerin, gerçek piyasa fiyatlarıyla, platforma para koymadan dürüstçe ölçülmesi.
Kural (Pocket Option'a benzer): her işlem sabit tutarla ve sabit süreyle açılır; süre sonunda fiyat açılıştan
  - yön doğruysa: tutar × ÖDEME kazanılır (varsayılan %85),
  - yön yanlışsa: tutarın TAMAMI kaybedilir,
  - fiyat aynıysa: tutar iade edilir (berabere).
Başa baş kazanma oranı = 1 / (1 + ödeme) (%85 ödemede %54,05). Bu oranın üstüne kalıcı çıkamayan strateji para kaybettirir.

Fiyat kaynağı: Hyperliquid herkese açık verisi (1 dk mumlar ve anlık orta fiyat; BTC, ETH, SOL). Pocket Option'ın hafta sonu "OTC"
fiyatları platformun kendi ürettiği fiyatlardır; burada yalnızca gerçek piyasa fiyatı kullanılır.

Stratejiler (üç bilinen kısa vadeli yaklaşım yarışır; sahibin paylaştığı Telegram "Pocket Robot" kuralı ayrı sanal hesaplarda
ölçülür: nexora/scalp_robot.py):
  trend    EMA 9 / EMA 21 kesişimi, RSI 14 ile teyit (yukarı kesişim + RSI > 50 → YUKARI; tersi → AŞAĞI)
  donus    Ortalamaya dönüş: kapanış Bollinger (20, 2) dışına taştı ve RSI 14 aşırı (< 30 → YUKARI, > 70 → AŞAĞI)
  kirilim  Kapanış son 15 mumun en yüksek değerini aşarsa YUKARI, en düşüğünün altına inerse AŞAĞI
Para yönetimi: işlem başı bakiyenin %2'si (en az 1 $), MARTİNGALE YOK (kayıptan sonra tutar büyütülmez), aynı anda en çok
MAKS_ACIK açık işlem, strateji×coin başına tek açık işlem, gün içi kayıp %10'a ulaşınca o gün yeni işlem açılmaz.

7.3 (Scalping Master Robot): bu motor ARŞİVDE. Yeni işlem açmaz (ARSIV); geçmiş kayıtları silinmez ve uygulamada "7.1 arşivi" olarak
görünür. Yerini nexora/scalp_master.py aldı (%0,5 tutar, en çok 3 açık işlem, %3 günlük sınır, kesin vade). PR #46 düzeltmesi:
eskiden vadesi geçen işlem 120 sn'ye kadar GEÇ okunan güncel fiyatla sonuçlanıyordu; artık vade fiyatı yalnızca vadeden sonraki
VADE_TOLERANS_SN içinde okunmuşsa geçerlidir, aksi hâlde işlem iade edilir."""
import math, os, sqlite3, time

COINLER = tuple(c.strip() for c in os.getenv("SCALP_COINLER", "BTC,ETH,SOL").split(",") if c.strip())
SURE_SN = int(float(os.getenv("SCALP_SURE_DK", "5")) * 60)
ODEME = float(os.getenv("SCALP_ODEME", "0.85"))
BASLANGIC = float(os.getenv("SCALP_BASLANGIC", "100"))
TUTAR_PCT = 0.02
EN_AZ_TUTAR = 1.0
MAKS_ACIK = 6
GUNLUK_ZARAR = 0.10
STRATEJILER = ("trend", "donus", "kirilim")
STRATEJI_AD = dict(trend="Trend (EMA 9/21 + RSI)", donus="Ortalamaya dönüş (Bollinger + RSI)", kirilim="Kırılım (15 mum)")
EN_AZ_KANIT = 100            # bu kadar işlemden önce strateji hakkında yargı verilmez
DB = os.getenv("SCALP_DB", "nexora_scalp.db")
TZ_SN = 3 * 3600             # gün sınırı Türkiye saati
ARSIV = True                 # 7.3: eski motor yeni işlem açmaz (yalnızca açık kalanlar kesin vadeyle sonuçlanır)
VADE_TOLERANS_SN = 3.0       # vade fiyatı vadeden en çok bu kadar sonra okunmuş olmalı

SEMA = """
CREATE TABLE IF NOT EXISTS sc_durum(k TEXT PRIMARY KEY, v REAL);
CREATE TABLE IF NOT EXISTS sc_islem(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, strateji TEXT, coin TEXT, yon INTEGER, tutar REAL,
  giris_px REAL, vade_ts REAL, durum TEXT DEFAULT 'acik', cikis_px REAL, cikis_ts REAL, kz REAL, neden TEXT);
CREATE INDEX IF NOT EXISTS sc_islem_durum ON sc_islem(durum, vade_ts);
"""


def acik_mi():
    return os.getenv("SCALP", "1") != "0"


def basabas(odeme=ODEME):
    return 1.0 / (1.0 + odeme)


def gun_bas(ts):
    return (ts + TZ_SN) // 86400 * 86400 - TZ_SN


# ---------------------------------------------------------------- göstergeler (saf)
def ema(x, n):
    if len(x) < n: return []
    k = 2.0 / (n + 1); e = sum(x[:n]) / n; out = [e]
    for v in x[n:]:
        e = v * k + e * (1 - k); out.append(e)
    return out


def rsi(x, n=14):
    if len(x) < n + 1: return None
    kaz = kay = 0.0
    for a, b in zip(x[:n], x[1:n + 1]):
        d = b - a; kaz += max(d, 0); kay += max(-d, 0)
    ok, ol = kaz / n, kay / n
    for a, b in zip(x[n:-1], x[n + 1:]):
        d = b - a
        ok = (ok * (n - 1) + max(d, 0)) / n; ol = (ol * (n - 1) + max(-d, 0)) / n
    if ol == 0: return 100.0 if ok > 0 else 50.0
    return 100.0 - 100.0 / (1 + ok / ol)


def bollinger(x, n=20, k=2.0):
    if len(x) < n: return None
    s = x[-n:]; o = sum(s) / n; sd = math.sqrt(sum((v - o) ** 2 for v in s) / n)
    return o - k * sd, o, o + k * sd


def sinyaller(k):
    """Kapanmış 1 dk kapanışlarından (eskiden yeniye) strateji sinyalleri: {strateji: +1 yukarı | -1 aşağı | 0 yok}.
    Yalnızca kapanmış mumlar verilmelidir (geleceği görmeme)."""
    out = dict.fromkeys(STRATEJILER, 0)
    if len(k) < 25: return out
    e9, e21 = ema(k, 9), ema(k, 21)
    r = rsi(k, 14)
    if len(e9) >= 2 and len(e21) >= 2 and r is not None:
        once, simdi = e9[-2] - e21[-2], e9[-1] - e21[-1]
        if once <= 0 < simdi and r > 50: out["trend"] = 1
        elif once >= 0 > simdi and r < 50: out["trend"] = -1
    b = bollinger(k, 20, 2.0)
    if b is not None and r is not None:
        if k[-1] < b[0] and r < 30: out["donus"] = 1
        elif k[-1] > b[2] and r > 70: out["donus"] = -1
    onceki = k[-16:-1]
    if len(onceki) == 15:
        if k[-1] > max(onceki): out["kirilim"] = 1
        elif k[-1] < min(onceki): out["kirilim"] = -1
    return out


def sonuc(yon, giris, cikis, tutar, odeme=ODEME):
    """İkili sonuç: (durum, kz, iade_edilen_toplam)."""
    if cikis == giris: return "berabere", 0.0, tutar
    if (cikis > giris) == (yon > 0): return "kazandi", round(tutar * odeme, 6), round(tutar * (1 + odeme), 6)
    return "kaybetti", -tutar, 0.0


# ---------------------------------------------------------------- hesap (paper)
class Scalp:
    def __init__(self, db, saat=time.time):
        self.db, self.saat = db, saat
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SEMA)
        if self._al("nakit") is None:
            self._yaz("nakit", BASLANGIC); self._yaz("baslangic_ts", saat())
        self.db.commit()

    def _al(self, k):
        r = self.db.execute("SELECT v FROM sc_durum WHERE k=?", (k,)).fetchone()
        return None if r is None else r[0]

    def _yaz(self, k, v):
        self.db.execute("INSERT OR REPLACE INTO sc_durum VALUES(?,?)", (k, v))

    def acik(self):
        return self.db.execute("SELECT * FROM sc_islem WHERE durum='acik' ORDER BY id").fetchall()

    def varlik(self):
        return self._al("nakit") + sum(r["tutar"] for r in self.acik())        # açık işlem tutarıyla (sonuç belli değil)

    def gun_kz(self, now):
        r = self.db.execute("SELECT COALESCE(SUM(kz), 0) FROM sc_islem WHERE durum!='acik' AND cikis_ts >= ?", (gun_bas(now),)).fetchone()
        return r[0] or 0.0

    def ac(self, strateji, coin, yon, fiyat, now=None):
        """Yeni sanal işlem. Dönüş: işlem id ya da None (neden: sc_durum'a yazılmaz, çağırana döner)."""
        now = now or self.saat()
        if ARSIV or not acik_mi() or self._al("durduruldu"): return None
        if not fiyat or fiyat <= 0 or yon not in (1, -1): return None
        acik = self.acik()
        if len(acik) >= MAKS_ACIK: return None
        if any(r["strateji"] == strateji and r["coin"] == coin for r in acik): return None
        varlik = self.varlik()
        gun_bas_deger = varlik - self.gun_kz(now)
        if gun_bas_deger > 0 and -self.gun_kz(now) >= GUNLUK_ZARAR * gun_bas_deger: return None
        tutar = round(max(EN_AZ_TUTAR, varlik * TUTAR_PCT), 2)
        if tutar > self._al("nakit"): return None
        c = self.db.execute("INSERT INTO sc_islem(ts, strateji, coin, yon, tutar, giris_px, vade_ts) VALUES(?,?,?,?,?,?,?)",
                            (now, strateji, coin, yon, tutar, fiyat, now + SURE_SN))
        self._yaz("nakit", self._al("nakit") - tutar)
        self.db.commit()
        return c.lastrowid

    def sonuclandir(self, fiyatlar, now=None):
        """Süresi dolan işlemleri kapatır. fiyatlar: {coin: orta fiyat}, `now` anında okunmuş olmalı. Vade fiyatı yalnızca
        vade_ts ≤ now ≤ vade_ts + VADE_TOLERANS_SN ise geçerlidir; daha geç okunan fiyatla sonuçlandırma YAPILMAZ, işlem iade edilir.
        Dönüş: kapanan sayısı."""
        now = now or self.saat(); n = 0
        for r in self.db.execute("SELECT * FROM sc_islem WHERE durum='acik' AND vade_ts <= ?", (now,)).fetchall():
            px = fiyatlar.get(r["coin"])
            if now - r["vade_ts"] > VADE_TOLERANS_SN:          # vade anının fiyatı doğrulanamıyor → iade (dürüst ölçüm)
                d, kz, iade = "berabere", 0.0, r["tutar"]; neden = "vade fiyatı doğrulanamadı: iade"
            elif not px:
                continue
            else:
                d, kz, iade = sonuc(r["yon"], r["giris_px"], px, r["tutar"]); neden = None
            self.db.execute("UPDATE sc_islem SET durum=?, cikis_px=?, cikis_ts=?, kz=?, neden=? WHERE id=?", (d, px, now, kz, neden, r["id"]))
            self._yaz("nakit", self._al("nakit") + iade); n += 1
        if n: self.db.commit()
        return n

    def nabiz(self, now=None):
        self._yaz("nabiz", now or self.saat()); self.db.commit()


def durdur_yaz(durdur, yol=None, now=None):
    """Yönetici kontrolü: durdurulunca yeni işlem açılmaz; açık işlemler vadesinde sonuçlanır."""
    db = sqlite3.connect(yol or DB, timeout=30)
    try:
        db.executescript(SEMA)
        db.execute("INSERT OR REPLACE INTO sc_durum VALUES(?,?)", ("durduruldu", 1 if durdur else 0))
        db.execute("INSERT OR REPLACE INTO sc_durum VALUES(?,?)", ("durdur_ts", now or time.time()))
        db.commit()
    finally:
        db.close()
    return bool(durdur)


# ---------------------------------------------------------------- istatistik
def strateji_istat(satirlar, odeme=ODEME):
    """Kapanan işlemlerden strateji başına: n, kazanan, oran, başa baş farkı, toplam kz, kanıt (z skoru)."""
    p0 = basabas(odeme); out = []
    for s in STRATEJILER:
        k = [r for r in satirlar if r["strateji"] == s and r["durum"] in ("kazandi", "kaybetti")]
        n = len(k); kaz = sum(1 for r in k if r["durum"] == "kazandi")
        oran = kaz / n if n else None
        z = (oran - p0) / math.sqrt(p0 * (1 - p0) / n) if n else None
        if n < EN_AZ_KANIT: yargi = "veri az"
        elif z >= 2: yargi = "başa başın üstünde (anlamlı)"
        elif z <= -2: yargi = "başa başın altında (zarar ettirir)"
        else: yargi = "başa baştan ayırt edilemiyor"
        out.append(dict(kod=s, ad=STRATEJI_AD[s], n=n, kazanan=kaz, oran_pct=None if oran is None else round(100 * oran, 1),
                        basabas_pct=round(100 * p0, 2), z=None if z is None else round(z, 2),
                        kz=round(sum(r["kz"] or 0 for r in k), 4), yargi=yargi))
    return out
