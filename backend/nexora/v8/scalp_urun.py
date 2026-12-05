"""NEXORA 8 — Scalping ÜRÜN SÖZLEŞMESİ: normal kripto PERP PAPER işlem modeli (sabit ödeme / sabit vade YOK).

Kullanıcı onayıyla Pocket Option benzeri sabit ödemeli ürün (%85 / %92 ödeme, iade/void) Scalping v8 motorundan KALDIRILDI.
Eski sabit vadeli sistem ve kayıtları ARŞİVDİR (scalp_master, arsiv=True: yeni işlem yazmaz; geçmiş muhasebe değişmez).
HL kopya grubu (hl_paper) ayrı motor ve ayrı muhasebedir; bu modülü kullanmaz.

Yeni sözleşme (LAB, GÖLGE ve PAPER için AYNI fiyat / maliyet / muhasebe kuralı; yalnız aşama ve kaynak alanı farklıdır):
  ürün      Hyperliquid USDC perpetual: BTC, ETH, SOL (başlangıç seti). Kaldıraçsız: toplam nominal ≤ varlık.
  yön       LONG / SHORT.
  giriş     karar (UTC bar kapanışı) sonrası ilk taze kotasyon: LONG satış (ask), SHORT alış (bid) fiyatından + kayma.
  çıkış     ilk tetiklenen: Stop Loss · Take Profit · İz Süren Stop (trailing) · azami pozisyon süresi.
            LONG alış (bid), SHORT satış (ask) fiyatından − kayma. Boşlukta stop geçildiyse daha KÖTÜ fiyat alınır.
  K/Z       brüt = yön × (çıkış − giriş) × miktar; net = brüt − giriş ücreti − çıkış ücreti − fonlama.
            Spread ve kayma dolum fiyatlarının içindedir (ayrıca düşülmez; ayrıca RAPORLANIR).
  fonlama   HL saatlik fonlama: her tam UTC saat sınırında pozisyon nominali × oran; LONG pozitif oranda öder, SHORT alır.
            Oran bilinmiyorsa SIFIR KABUL EDİLMEZ: ters yönde varsayım (FONLAMA_VARSAYIM_SAAT) düşülür ve sonuç araştırma olur.
  maliyet   doğrulanamayan her kalem (ücret kademesi, ölçülmemiş spread / kayma, bilinmeyen fonlama) sonucu ARASTIRMA yapar;
            araştırma sonucu ekonomik kanıt sayılmaz, aktif PAPER açılışına izin vermez.

Mum periyodu ≠ tahmin ufku ≠ azami pozisyon süresi ≠ karar sıklığı: dokuz profilde dördü ayrı alanlardır (PROFILLER).
Bu modül saf hesaptır: ağ yok, emir yok, dosya yazmaz.
"""
import math
from dataclasses import asdict, dataclass

from nexora.v8 import sozlesme as S

URUN_SURUM = "v8-scalp-perp-1"
VENUE = "hyperliquid"
COINLER = ("BTC", "ETH", "SOL")
LONG, SHORT = 1, -1
YON_AD = {LONG: "LONG", SHORT: "SHORT"}

# ---------------------------------------------------------------------------------------------- maliyet varsayımları
# HL temel kademe (kademe 0) ücreti: taker %0,045, maker %0,015 (HL belgeleri). Hesap kademesi / indirim DOĞRULANMADI.
TAKER_PCT = 0.045
MAKER_PCT = 0.015
UCRET_DOGRULANDI = False                 # hesap kademesi kanıtı (kullanıcının HL hesap ücret ekranı) yok
KAYMA_VARSAYIM_PCT = 0.01               # defter ölçümü yoksa taraf başına 1 bp varsayım (araştırma işareti)
SPREAD_VARSAYIM_PCT = {"BTC": 0.002, "ETH": 0.003, "SOL": 0.005}   # lab mumunda tam spread vekili (BBO yok) — araştırma
FONLAMA_VARSAYIM_SAAT = 0.00125         # % / saat (HL taban faiz ≈ %0,01 / 8 sa); bilinmeyen saatte ters yönde düşülür
BAYAT_SN = 5.0                          # giriş ve çıkış tetiği için kotasyon en çok bu kadar eski olabilir
GIRIS_BEKLE_SN = 10.0                   # karar sonrası bu sürede taze kotasyon yoksa giriş iptal (işlem yok, muhasebe yok)
SAAT = 3600


@dataclass(frozen=True)
class Profil:
    """Bağımsız uzman profili. Dört süre AYRI alandır."""
    id: str
    mum_dk: int                 # mum periyodu (özellik / karar barı)
    tahmin_ufku_dk: int         # modelin tahmin ettiği ileri getiri ufku (etiket)
    azami_pozisyon_dk: int      # pozisyonun en uzun açık kalma süresi (zaman çıkışı)
    karar_sikligi_dk: int       # karar verilen aralık (bar kapanışı)
    sl_atr: tuple = (0.75, 3.0)        # Stop Loss mesafesi ATR katı aralığı (AI bu aralıkta seçer)
    tp_atr: tuple = (1.0, 6.0)         # Take Profit
    iz_tetik_atr: tuple = (0.75, 3.0)  # trailing aktifleşme kârı (ATR)
    iz_mesafe_atr: tuple = (0.5, 2.5)  # trailing mesafesi (ATR)
    atr_n: int = 14

    @property
    def ufuk_bar(self): return max(1, self.tahmin_ufku_dk // self.mum_dk)

    @property
    def azami_bar(self): return max(1, self.azami_pozisyon_dk // self.mum_dk)

    def sozluk(self): d = asdict(self); d["ufuk_bar"] = self.ufuk_bar; d["azami_bar"] = self.azami_bar; return d


def _p(dk, ufuk, azami):
    return Profil(f"SC_{dk:03d}", dk, ufuk, azami, dk)


PROFILLER = {p.id: p for p in (_p(1, 5, 15), _p(3, 15, 45), _p(5, 25, 75), _p(15, 60, 180), _p(30, 120, 360),
                               _p(60, 240, 720), _p(120, 480, 1440), _p(180, 720, 2160), _p(240, 960, 2880))}
BARLAR = tuple(p.mum_dk for p in PROFILLER.values())
assert BARLAR == (1, 3, 5, 15, 30, 60, 120, 180, 240)


# ---------------------------------------------------------------------------------------------- risk sınırları (sabit)
@dataclass(frozen=True)
class RiskSiniri:
    """Scalping PAPER risk sınırları. Yalnız SIKILAŞTIRILABİLİR (sikilastir). AI bu nesneyi değiştiremez."""
    islem_risk_pct: float = 0.005       # işlem başına stop'ta kaybedilecek azami sermaye
    gunluk_zarar_pct: float = 0.03
    maks_acik: int = 3
    kaldirac: float = 1.0               # kaldıraçsız: toplam nominal ≤ varlık
    kayip_serisi: int = 3
    bekleme_sn: int = 900
    en_az_kanit_n: int = 100            # pozitif beklenti kanıtı için en az etkin bağımsız işlem
    surum: str = "v8-scalp-risk-1"


def sikilastir(eski, yeni):
    """Gevşetme yasak: herhangi bir sınır büyürse / kanıt eşiği düşerse ValueError."""
    gevsek = [k for k in ("islem_risk_pct", "gunluk_zarar_pct", "maks_acik", "kaldirac", "kayip_serisi") if getattr(yeni, k) > getattr(eski, k)]
    if yeni.bekleme_sn < eski.bekleme_sn: gevsek.append("bekleme_sn")
    if yeni.en_az_kanit_n < eski.en_az_kanit_n: gevsek.append("en_az_kanit_n")
    if gevsek: raise ValueError(f"Scalping risk sınırı yükseltilemez: {gevsek}")
    return yeni


RISK = RiskSiniri()


# ---------------------------------------------------------------------------------------------- sözleşmeler (LAB = GÖLGE = PAPER)
_ORTAK = dict(grup="scalping", venue=VENUE, urun="perp", sembol="BTC/ETH/SOL USDC perp",
              fiyat="karar: HL 1 dk UTC mum kapanışı; dolum: karşı taraf BBO (lab: 1 dk OHLC + yarım-spread vekili)",
              karar="profil mum kapanışı (UTC hizalı)", giris="sonraki taze kotasyon: LONG ask / SHORT bid + kayma",
              cikis="SL / TP / trailing / azami süre; LONG bid / SHORT ask − kayma; boşlukta kötü fiyat",
              vade="vade yok — azami pozisyon süresi profil alanı", odeme="",
              maliyet=S._m(taker_pct=TAKER_PCT, kayma="defter VWAP | 1 bp varsayım", spread="dolum fiyatında", fonlama="HL saatlik | varsayım"),
              maliyet_dogrulandi=UCRET_DOGRULANDI, urun_dogrulandi=True,
              ek=(("muhasebe", "net = yön×(çıkış−giriş)×miktar − ücretler − fonlama"), ("surum", URUN_SURUM)))
SC_LAB_PERP = S.Sozlesme("SC_LAB_HL_PERP", asama=S.LAB, veri_dogrulandi=False, kaynak="lab",
                         not_="HL candleSnapshot geçmişi; kullanım hakkı doğrulanmadan eğitim kanıtı değil", **_ORTAK)
SC_GOLGE_PERP = S.Sozlesme("SC_SHADOW_HL_PERP", asama=S.SHADOW, veri_dogrulandi=False, kaynak="canli",
                           not_="HL WebSocket trades + bbo; sermayesiz ölçüm", **_ORTAK)
SC_PAPER_PERP = S.Sozlesme("SC_PAPER_HL_PERP", asama=S.PAPER, veri_dogrulandi=False, kaynak="canli",
                           not_="1.000 $ sanal hesap; gerçek emir yok", **_ORTAK)
SOZLESMELER = dict(lab=SC_LAB_PERP, golge=SC_GOLGE_PERP, paper=SC_PAPER_PERP)
S.kaydet(SC_LAB_PERP, SC_GOLGE_PERP, SC_PAPER_PERP)
ARSIV_SOZLESMELER = (S.SC_LAB_BINANCE.kod, S.SC_SHADOW_HL_BBO.kod)    # sabit ödemeli ürün — yalnız geçmiş


def ekonomik_farklar(a, b):
    """Fiyat / maliyet / muhasebe sözleşmesi farkları (aşama ve veri kaynağı adı hariç)."""
    out = [k for k in S.farklar(a, b) if k != "kaynak"]
    if a.ek != b.ek: out.append("ek(muhasebe)")
    return out


# ---------------------------------------------------------------------------------------------- maliyet / dolum
@dataclass(frozen=True)
class Maliyet:
    taker_pct: float = TAKER_PCT
    ucret_dogrulandi: bool = UCRET_DOGRULANDI
    kayma_varsayim_pct: float = KAYMA_VARSAYIM_PCT
    fonlama_varsayim_saat: float = FONLAMA_VARSAYIM_SAAT

    def ucret(self, nominal): return abs(nominal) * self.taker_pct / 100.0


MALIYET = Maliyet()


def defter_vwap(seviyeler, miktar):
    """[(px, sz)] en iyiden kötüye; miktar (coin) için ortalama dolum. Defter yetmezse None (ölçülemedi)."""
    kalan, tutar = miktar, 0.0
    for px, sz in seviyeler:
        al = min(kalan, sz); tutar += al * px; kalan -= al
        if kalan <= 1e-15: return tutar / miktar
    return None


def dolum(yon, acilis, bid, ask, miktar=None, defter=None, m=MALIYET):
    """Piyasa emri dolum fiyatı. acilis=True giriş (LONG ask'tan alır), False çıkış (LONG bid'e satar).
    defter: (alışlar, satışlar) [(px, sz)] — verilirse VWAP ile kayma ÖLÇÜLÜR. Dönüş: (fiyat, dict(spread_pct, kayma_pct, kayma_olculdu))."""
    if not (bid and ask and math.isfinite(bid) and math.isfinite(ask) and 0 < bid < ask): raise ValueError("geçersiz kotasyon")
    al = (yon > 0) == acilis
    taraf = ask if al else bid
    mid = (bid + ask) / 2
    px, olculdu = None, False
    if defter is not None and miktar:
        px = defter_vwap(defter[1] if al else defter[0], miktar); olculdu = px is not None
    if px is None: px = taraf * (1 + (1 if al else -1) * m.kayma_varsayim_pct / 100)
    return px, dict(spread_pct=round((ask - bid) / mid * 100, 6), kayma_pct=round(abs(px - taraf) / mid * 100, 6), kayma_olculdu=olculdu)


def fonlama(yon, nominal, giris_ts, cikis_ts, oranlar, m=MALIYET):
    """Açık kalınan her tam UTC saat sınırı için fonlama. oranlar: {saat_ts: oran (ondalık, örn. 0.0000125)}.
    Pozitif dönüş = pozisyonun ÖDEDİĞİ. Bilinmeyen saat: ters yönde varsayım. Dönüş: (ödenen, bilinmeyen_saat, saat_sayısı)."""
    ilk = int(giris_ts // SAAT + 1) * SAAT
    odenen, bilinmeyen, n = 0.0, 0, 0
    for h in range(ilk, int(cikis_ts) + 1, SAAT):
        n += 1
        r = (oranlar or {}).get(h)
        if r is None: bilinmeyen += 1; odenen += abs(nominal) * m.fonlama_varsayim_saat / 100
        else: odenen += yon * abs(nominal) * r
    return odenen, bilinmeyen, n


def muhasebe(yon, miktar, giris_px, cikis_px, giris_ucret, cikis_ucret, fonlama_odenen):
    """Tek muhasebe kuralı (LAB, GÖLGE ve PAPER aynı fonksiyonu çağırır)."""
    brut = yon * (cikis_px - giris_px) * miktar
    return dict(brut=brut, ucret=giris_ucret + cikis_ucret, fonlama=fonlama_odenen, net=brut - giris_ucret - cikis_ucret - fonlama_odenen)


# ---------------------------------------------------------------------------------------------- boyut / seviyeler
def boyut(varlik, giris_px, stop_px, risk=RISK, acik_nominal=0.0, m=MALIYET):
    """Stop'ta kaybedilecek tutar (gidiş-dönüş ücret + kayma varsayımı dahil) ≤ varlık × islem_risk_pct. Kaldıraçsız: açık + yeni
    nominal ≤ varlık × kaldıraç; pozisyon başına ≤ varlık × kaldıraç / maks_acik. Martingale yok: boyut yalnız güncel varlık ve stop
    mesafesine bağlıdır (kayıp serisi boyutu büyütmez). Dönüş: (miktar, nominal, risk_usd) ya da (0, 0, 0)."""
    d = abs(giris_px - stop_px)
    if varlik <= 0 or giris_px <= 0 or d <= 0: return 0.0, 0.0, 0.0
    birim_risk = d + 2 * giris_px * (m.taker_pct + m.kayma_varsayim_pct) / 100
    q = varlik * risk.islem_risk_pct / birim_risk
    tavan = min(varlik * risk.kaldirac / risk.maks_acik, varlik * risk.kaldirac - acik_nominal)
    if tavan <= 0: return 0.0, 0.0, 0.0
    q = min(q, tavan / giris_px)
    return q, q * giris_px, q * birim_risk


def _sinirla(x, ab): return min(max(float(x), ab[0]), ab[1])


@dataclass(frozen=True)
class Seviyeler:
    sl_atr: float
    tp_atr: float
    iz_tetik_atr: float
    iz_mesafe_atr: float

    @classmethod
    def sec(cls, profil, sl, tp, iz_tetik, iz_mesafe):
        """AI / optimizasyon önerisi profil aralığına KIRPILIR (aralık dışı seviye kabul edilmez)."""
        return cls(_sinirla(sl, profil.sl_atr), _sinirla(tp, profil.tp_atr), _sinirla(iz_tetik, profil.iz_tetik_atr),
                   _sinirla(iz_mesafe, profil.iz_mesafe_atr))


class Pozisyon:
    """Açık pozisyon durumu ve çıkış kuralları. Trailing DOĞRULANABİLİR: iz yalnız BAR KAPANIŞINDA kapanış fiyatıyla güncellenir,
    yalnız lehte yönde hareket eder ve her güncelleme iz_log'a (zaman, kapanış, en iyi kapanış, iz) yazılır; tetik sonraki fiyatlarda.
    Aynı log + aynı fiyat dizisiyle çıkış yeniden üretilebilir (iz_dogrula)."""

    def __init__(self, coin, yon, miktar, giris_px, giris_ts, atr, sev, azami_sn, giris_ucret=0.0):
        if yon not in (LONG, SHORT): raise ValueError("yön LONG/SHORT olmalı")
        if not (atr and atr > 0): raise ValueError("ATR yok: seviye hesaplanamaz")
        self.coin, self.yon, self.miktar, self.giris_px, self.giris_ts = coin, yon, miktar, giris_px, giris_ts
        self.atr, self.sev, self.azami_ts, self.giris_ucret = atr, sev, giris_ts + azami_sn, giris_ucret
        self.sl = giris_px - yon * sev.sl_atr * atr
        self.tp = giris_px + yon * sev.tp_atr * atr
        self.iz = None; self.en_iyi = giris_px; self.iz_log = []

    def bar_kapanisi(self, ts, kapanis):
        """İz güncelleme (yalnız kapanışta). Dönüş: yeni iz seviyesi ya da None."""
        if self.yon * (kapanis - self.en_iyi) > 0: self.en_iyi = kapanis
        if self.yon * (self.en_iyi - self.giris_px) < self.sev.iz_tetik_atr * self.atr: return None
        aday = self.en_iyi - self.yon * self.sev.iz_mesafe_atr * self.atr
        if self.iz is None or self.yon * (aday - self.iz) > 0:
            self.iz = aday; self.iz_log.append(dict(ts=ts, kapanis=kapanis, en_iyi=self.en_iyi, iz=aday)); return aday
        return None

    def etkin_stop(self):
        if self.iz is not None and self.yon * (self.iz - self.sl) > 0: return self.iz, "trailing"
        return self.sl, "stop_loss"

    def tetik(self, ts, fiyat):
        """Taze fiyat (orta) ile çıkış tetiği. Dönüş: neden ya da None."""
        st, ad = self.etkin_stop()
        if self.yon * (fiyat - st) <= 0: return ad
        if self.yon * (fiyat - self.tp) >= 0: return "take_profit"
        if ts >= self.azami_ts: return "azami_sure"
        return None

    def bar_tetik(self, t, o, h, l, c):
        """LAB (1 dk OHLC, t = bar başlangıcı): (neden, seviye fiyatı). Muhafazakâr: aynı barda stop ve TP ikisi de değerse STOP;
        açılış stop'un ötesindeyse (boşluk) açılış fiyatı."""
        st, ad = self.etkin_stop()
        y = self.yon
        if y * (o - st) <= 0: return ad, o
        if y * ((l if y > 0 else h) - st) <= 0: return ad, st
        if y * (o - self.tp) >= 0: return "take_profit", o
        if y * ((h if y > 0 else l) - self.tp) >= 0: return "take_profit", self.tp
        if t + 60 >= self.azami_ts: return "azami_sure", c
        return None


def iz_dogrula(giris_px, yon, atr, sev, kapanislar):
    """Trailing denetimi: [(ts, kapanış)] dizisinden iz_log'u bağımsız olarak yeniden üretir (Pozisyon ile aynı olmalı)."""
    p = Pozisyon("_", yon, 1.0, giris_px, 0, atr, sev, 10 ** 12)
    for ts, c in kapanislar: p.bar_kapanisi(ts, c)
    return p.iz_log


def kanit_durumu(kayma_olculdu, fonlama_bilinmeyen, ucret_dogrulandi=UCRET_DOGRULANDI):
    """Bir işlem sonucunun kanıt sınıfı: ('DOGRULANMIS', []) ya da ('ARASTIRMA', nedenler)."""
    n = []
    if not ucret_dogrulandi: n.append("ücret kademesi doğrulanmadı")
    if not kayma_olculdu: n.append("spread/kayma ölçülmedi (varsayım)")
    if fonlama_bilinmeyen: n.append(f"{fonlama_bilinmeyen} saat fonlama bilinmiyor (varsayım)")
    return ("ARASTIRMA", n) if n else ("DOGRULANMIS", [])


def atr(yuksek, dusuk, kapanis, n=14):
    """Wilder ATR; yeterli veri yoksa None."""
    if len(kapanis) < n + 1: return None
    tr = [max(yuksek[i] - dusuk[i], abs(yuksek[i] - kapanis[i - 1]), abs(dusuk[i] - kapanis[i - 1])) for i in range(1, len(kapanis))]
    a = sum(tr[:n]) / n
    for x in tr[n:]: a = (a * (n - 1) + x) / n
    return a


def ozet():
    return dict(surum=URUN_SURUM, coinler=list(COINLER), yonler=["LONG", "SHORT"], sabit_odeme=False,
                profiller=[p.sozluk() for p in PROFILLER.values()], risk=asdict(RISK),
                sozlesmeler={k: v.sozluk() for k, v in SOZLESMELER.items()},
                lab_golge_paper_esit=not ekonomik_farklar(SC_LAB_PERP, SC_GOLGE_PERP) and not ekonomik_farklar(SC_GOLGE_PERP, SC_PAPER_PERP),
                maliyet=dict(taker_pct=TAKER_PCT, maker_pct=MAKER_PCT, ucret_dogrulandi=UCRET_DOGRULANDI,
                             kayma_varsayim_pct=KAYMA_VARSAYIM_PCT, fonlama_varsayim_saat_pct=FONLAMA_VARSAYIM_SAAT),
                arsiv=dict(sozlesmeler=list(ARSIV_SOZLESMELER), not_="sabit ödemeli (Pocket Option benzeri) model arşivde; silinmedi"))
