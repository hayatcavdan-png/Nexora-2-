"""8.0 Ortak İndikatör Havuzu (Scalping, BTC, Hyperliquid). TAMAMEN PAPER; yalnızca standart kütüphane.

Sahip isteği (05.12.2026): bütün göstergeler tek havuzda toplansın; her işlemde en az 10 göstergenin verisi okunsun; havuz
Scalping, BTC ve Hyperliquid gruplarında kullanılsın. Onaylanan plan:
  1. Havuz: her gösterge için kart (ayar, aile, rol, kaynak, yeniden çizme durumu, gereken veri) ve her gösterge için tek bir
     YÖN OYU (+1 yukarı / −1 aşağı / 0 yön yok; verisi yoksa None). Göstergeler `scalp_gosterge.Gostergeler` ile hesaplanır:
     yalnızca KAPANMIŞ mum, artımlı; geleceği görmez (tests/test_gosterge_havuzu.py önek testi).
  2. Havuz kararı: en az EN_AZ_GOSTERGE göstergenin verisi yoksa karar yok. Aynı bilgiyi veren göstergeler laboratuvarda
     (eğitim verisinde oy korelasyonuyla) KÜMELERE ayrılır ve her küme TEK oy kullanır (üyelerinin ortalaması). Kümelerin
     ağırlığını laboratuvar belirler (lojistik regresyon, yalnızca eğitim verisi); bilgi taşımayan gösterge elenir. Olasılık
     eşiği geçilirse yön verilir. Ağırlık eksi olabilir (kısa vadede trend sinyallerinin çoğu ters çalışır); bu da örneklem
     dışında sınanır.
  3. Gruplara bağlama YALNIZCA GÖLGEDE: Scalping'de "Havuz" bir strateji gibi gölgede ölçülür; BTC ve Hyperliquid'de ayrı servis
     (havuz_takip.py) kendi veritabanına yazar, o grupların motorlarının kararlarına dokunmaz.
  4. Aktif PAPER işlem yalnızca karnede onaylı hücre (+ Scalping'de canlı gölge teyidi) ile; gerçek para yok.
  5. (8.0.1, sahip isteği "Havuzda en iyi 100 indikatör olsun") Aday sayısı 121 yön oyu (47 mevcut + 77 standart gösterge,
     nexora/havuz_ek.py; ADX, ATR, emir defteri yön vermez). Havuza giren HAVUZ_BOYU = 100 gösterge laboratuvarda YALNIZ EĞİTİM
     verisiyle sıralanarak seçilir (karne["secim"]); doğrulama ve test dönemleri seçime girmez, seçimden sonra sınanır. Karar
     anında "en az 10 gösterge" sayımı havuzdaki 100 gösterge üzerinden yapılır.

Karne: nexora/veri/havuz_karne.json (havuz_lab.py üretir). Karnede model yoksa havuz yalnızca göstergeleri okur, karar vermez.
"""
import json, math, os

from nexora.havuz_ek import EK_AILELER, EK_GOSTERGELER
from nexora.scalp_gosterge import AILELER as _AILELER_73, GOSTERGELER

EN_AZ_GOSTERGE = 10
EN_AZ_KUME = 3                       # v2 kuralı: en az bu kadar küme (bağımsız bilgi grubu) dolu olmalı
EN_AZ_AILE = 10                      # v2 kuralı: okunan model girdileri en az bu kadar BAĞIMSIZ bilgi ailesinden gelmeli (dolu küme ≠ aile)
HAVUZ_BOYU = 100
AILELER = {**_AILELER_73, **EK_AILELER}
_KRIPTON = {k for k, *_ in GOSTERGELER[30:]}
# Bütün adaylar: kod, ad, aile, gereken veri, canlı-yalnız, kaynak (kartta gösterilir)
ADAYLAR = tuple((k, ad, aile, veri, canli, "Kripton Gezegeni (7.4)" if k in _KRIPTON else "NEXORA (7.3)")
                for k, ad, aile, veri, canli in GOSTERGELER) + \
          tuple((k, ad, aile, veri, False, f"Standart gösterge (8.0.1) · {kaynak}") for k, ad, aile, veri, kaynak, _ in EK_GOSTERGELER)
GOSTERGE_AD = {k: ad for k, ad, *_ in ADAYLAR}
AILE = {k: aile for k, _, aile, *_ in ADAYLAR}
KARNE_YOLU = os.path.join(os.path.dirname(os.path.abspath(__file__)), "veri", "havuz_karne.json")


def _isaret(x):
    return (x > 0) - (x < 0)


def _fark(g, a, b):
    x, y = g.get(a), g.get(b)
    return None if x is None or y is None else _isaret(x - y)


def _esik(g, k, orta):
    x = g.get(k)
    return None if x is None else _isaret(x - orta)


def _alan(g, k):
    x = g.get(k)
    return None if x is None else int(x)


def _kanal_orta(g, ust, alt):
    u, a = g.get(ust), g.get(alt)
    if u is None or a is None or u == a: return None
    return _isaret(g["c"] - (u + a) / 2)


def _rvol(g):
    r = g.get("rvol")
    if r is None: return None
    return _isaret(g["c"] - g["o"]) if r >= 1.5 else 0


# kod: (rol, oy kuralı, fonksiyon). rol: "yon" (oy verir), "kalite" (yön vermez; kayıtta görünür), "canli" (yalnız canlı veri;
# geçmişi olmadığından laboratuvarda sınanamaz ve modele girmez).
OY = dict(
    ema_5_8_13=("yon", "EMA 5 > 8 > 13 şeridi yukarı / aşağı sıralı", lambda g: _alan(g, "serit")),
    ema_9_21=("yon", "EMA 9, EMA 21'in üstünde / altında", lambda g: _esik(g, "ema9_21", 0.0)),
    ema50=("yon", "Fiyat EMA 50'nin üstünde / altında", lambda g: _fark(g, "c", "ema50")),
    ema200=("yon", "Fiyat EMA 200'ün üstünde / altında", lambda g: _fark(g, "c", "ema200")),
    hma=("yon", "Hull MA eğimi", lambda g: _alan(g, "hma_egim")),
    supertrend=("yon", "Supertrend yönü", lambda g: _alan(g, "st_yon")),
    ichimoku=("yon", "Fiyat bulutun üstünde / altında", lambda g: _alan(g, "ichi_konum")),
    psar=("yon", "Parabolic SAR yönü", lambda g: _alan(g, "psar_yon")),
    adx=("kalite", "Trend gücü (yön vermez)", lambda g: None),
    dmi=("yon", "+DI, −DI'nin üstünde / altında", lambda g: _fark(g, "pdi", "mdi")),
    rsi=("yon", "RSI 50'nin üstünde / altında", lambda g: _esik(g, "rsi", 50.0)),
    stochrsi=("yon", "Stokastik RSI K, D'nin üstünde / altında", lambda g: _fark(g, "srsi_k", "srsi_d")),
    stoch=("yon", "Stokastik K, D'nin üstünde / altında", lambda g: _fark(g, "stoch_k", "stoch_d")),
    macd=("yon", "MACD histogramı artı / eksi", lambda g: _esik(g, "macd_hist", 0.0)),
    cci=("yon", "CCI sıfırın üstünde / altında", lambda g: _esik(g, "cci", 0.0)),
    williams=("yon", "Williams %R −50'nin üstünde / altında", lambda g: _esik(g, "wr", -50.0)),
    roc=("yon", "ROC artı / eksi", lambda g: _esik(g, "roc", 0.0)),
    momentum=("yon", "Momentum artı / eksi", lambda g: _esik(g, "mom", 0.0)),
    bollinger=("yon", "Fiyat Bollinger orta bandının üstünde / altında", lambda g: _esik(g, "bb_pctb", 0.5)),
    keltner=("yon", "Fiyat Keltner kanalının ortasının üstünde / altında", lambda g: _kanal_orta(g, "kc_ust", "kc_alt")),
    donchian=("yon", "Fiyat Donchian kanalının ortasının üstünde / altında", lambda g: _kanal_orta(g, "dc_ust", "dc_alt")),
    atr=("kalite", "Oynaklık (yön vermez)", lambda g: None),
    vwap=("yon", "Fiyat VWAP'ın üstünde / altında", lambda g: _esik(g, "vwap_z", 0.0)),
    obv=("yon", "OBV ortalamasının üstünde / altında", lambda g: _esik(g, "obv_egim", 0.0)),
    mfi=("yon", "MFI 50'nin üstünde / altında", lambda g: _esik(g, "mfi", 50.0)),
    cmf=("yon", "CMF artı / eksi", lambda g: _esik(g, "cmf", 0.0)),
    hacim_profili=("yon", "Fiyat değer alanının üstünde / altında (içindeyse 0)", lambda g: _alan(g, "vp_alan")),
    rvol=("yon", "Yüksek hacimli (≥ 1,5 kat) mumun yönü", _rvol),
    cvd=("yon", "Son 3 mumda alıcı / satıcı taker hacmi baskın", lambda g: _esik(g, "cvd_oran", 0.0)),
    obi=("canli", "Emir defterinde alış / satış baskın (yalnız canlı)", lambda g: _esik(g, "obi", 0.0)),
    heikin_ashi=("yon", "Heikin Ashi mum rengi (yalnız sinyal; işlem gerçek fiyatla)", lambda g: _alan(g, "ha_renk")),
    wavetrend=("yon", "WaveTrend WT1, WT2'nin üstünde / altında", lambda g: _fark(g, "wt1", "wt2")),
    squeeze_mom=("yon", "Squeeze Momentum değeri artı / eksi", lambda g: _esik(g, "sqz_val", 0.0)),
    qqe=("yon", "QQE yönü", lambda g: _alan(g, "qqe_yon")),
    qqe_mod=("yon", "QQE MOD mavi / kırmızı çubuk", lambda g: _alan(g, "qqemod")),
    swma_atr=("yon", "Sine-Weighted MA ATR bandı durumu", lambda g: _alan(g, "swma_sinyal")),
    ssl=("yon", "SSL Channel yönü", lambda g: _alan(g, "ssl_yon")),
    ssl_hibrit=("yon", "SSL Hybrid SSL1 yönü", lambda g: _alan(g, "sslh_yon")),
    range_filter=("yon", "Range Filter durumu", lambda g: _alan(g, "rf_durum")),
    twin_range=("yon", "Twin Range Filter durumu", lambda g: _alan(g, "trf_durum")),
    trend_guc_endeksi=("yon", "Trend Strength Index artı / eksi", lambda g: _esik(g, "tsi", 0.0)),
    chandelier=("yon", "Chandelier Exit yönü", lambda g: _alan(g, "ce_yon")),
    halftrend=("yon", "HalfTrend yönü", lambda g: _alan(g, "ht_yon")),
    zl_macd=("yon", "Zero Lag MACD sinyalin üstünde / altında", lambda g: _fark(g, "zlmacd", "zlmacd_sinyal")),
    connors_rsi=("yon", "Connors RSI 50'nin üstünde / altında", lambda g: _esik(g, "crsi", 50.0)),
    ema100=("yon", "Fiyat EMA 100'ün üstünde / altında", lambda g: _fark(g, "c", "ema100")),
    rsi7=("yon", "RSI (7) 50'nin üstünde / altında", lambda g: _esik(g, "rsi7", 50.0)),
)
for _k, *_, _kural in EK_GOSTERGELER:                  # 8.0.1 ek göstergeler: değer g["x_" + kod] (havuz_ek.py), oy doğrudan değer
    assert _k not in OY, _k
    OY[_k] = ("yon", _kural, (lambda a: lambda g: g.get(a))("x_" + _k))
assert set(OY) == set(GOSTERGE_AD) and len(ADAYLAR) == len(GOSTERGE_AD), "havuzda her göstergenin bir oy kuralı olmalı"
# Laboratuvarda sınanabilen yön oyları = havuz ADAYLARI (sıra sabittir: laboratuvar dizileri bu sırayla yazılır)
YON_SIRA = tuple(k for k, *_ in ADAYLAR if OY[k][0] == "yon")
YON_I = {k: i for i, k in enumerate(YON_SIRA)}
_TEYITLI = dict(fraktal="Fraktal 2 mum sonra teyit edilir; teyit anında bilinir, geriye yazılmaz",
                yapi="Fraktal tepe / dipler 2 mum sonra teyit edilir; geriye yazılmaz",
                heikin_ashi="Heikin Ashi fiyatı işlem fiyatı değildir; yalnız sinyal")


def secim(karne):
    """Karnedeki havuz seçimi: (seçilen kodlar, {kod: sıralama satırı}). Karne / seçim yoksa (None, {})."""
    s = (karne or {}).get("secim") or {}
    if not s.get("secilen"): return None, {}
    return tuple(s["secilen"]), {r["kod"]: r for r in s.get("siralama") or []}


def kartlar(karne=None):
    """Her adayın kartı (ekran ve rapor için). Değerler kod tanımından ve karneden gelir; örnek veri yoktur.
    havuzda: True / False (karnede seçim yoksa None); sira: eğitim verisindeki bilgi sırası (1 = en iyi); kopya: oyu eğitimde
    aynı çıktığı için yerine havuza giren göstergenin kodu (kopya_pct: aynı oy yüzdesi)."""
    secilen, sira = secim(karne)
    ayni = {}
    for x in ((karne or {}).get("secim") or {}).get("kopyalar") or []:
        ayni[(x["a"], x["b"])] = ayni[(x["b"], x["a"])] = x.get("ayni_pct")
    out = []
    for k, ad, aile, veri, canli, kaynak in ADAYLAR:
        rol, kural, _ = OY[k]
        r = sira.get(k) or {}
        out.append(dict(kod=k, ad=ad, aile=aile, aile_ad=AILELER[aile], veri=veri, rol=rol, oy_kurali=kural, kaynak=kaynak,
                        yeniden_cizim=_TEYITLI.get(k, "yok (yalnız kapanmış mum)"), canli_yalniz=bool(canli),
                        havuzda=None if secilen is None or rol != "yon" else k in secilen, sira=r.get("sira"), puan=r.get("puan"),
                        kopya=r.get("kopya"), kopya_ad=GOSTERGE_AD.get(r.get("kopya")), kopya_pct=ayni.get((k, r.get("kopya")))))
    return out


def oylar(g):
    """{kod: −1 / 0 / +1 ya da None (veri yok)} — yalnızca yön oyu veren göstergeler (canlı-yalnız OBI dahil).
    8.0.2 (g["_v2_duz"]): son 50 mum tamamen düzse yön durumları bilgi taşımaz → okunan oylar 0 (eksik None kalır)."""
    out = {}
    for k, (rol, _, f) in OY.items():
        if rol == "kalite": continue
        try: out[k] = f(g)
        except (KeyError, TypeError): out[k] = None
    if g.get("_v2_duz"):
        out = {k: (None if x is None else 0) for k, x in out.items()}
    return out


def oy_dizisi(g):
    """Laboratuvar için YON_SIRA sırasıyla oylar; verisi olmayan 0 (dizide 'veri yok' ayrıca sayılmaz)."""
    v = oylar(g)
    return [v[k] or 0 for k in YON_SIRA]


def okunan_sayisi(g, havuz=None):
    """Verisi okunan yön oyu sayısı; havuz verilirse yalnız havuzdaki göstergeler sayılır."""
    return sum(1 for k, x in oylar(g).items() if x is not None and (havuz is None or k in havuz))


def _sigmoid(s):
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, s))))


class HavuzModeli:
    """Karnedeki bir hücrenin modeli: kümeler, küme ağırlıkları, sabit ve olasılık eşiği. Canlı motor ile laboratuvar aynı kuralı
    kullanır (havuz_lab.py bu sınıfın `skor_dizisi` karşılığını numpy ile hesaplar; tests/test_gosterge_havuzu.py eşitliği sınar)."""

    def __init__(self, d):
        self.kural = d.get("kural", "v1")                          # v1 = 8.0.1 (eksik oy 0 sayılır; lab ile aynı); v2 = eksik ≠ nötr
        self.formul_surum = d.get("formul_surum", "8.0.1")
        self.sozlesme = d.get("sozlesme")                          # lab ürün sözleşmesi hash'i (8.0.2); 8.0.1 modelde yok
        from nexora.v8.kalibrasyon import model_hash
        self.hash = model_hash(dict(d, kural=self.kural, formul_surum=self.formul_surum))
        self.kumeler = [list(k["uyeler"]) for k in d["kumeler"]]
        self.kume_ad = [k.get("ad") or " + ".join(k["uyeler"][:2]) for k in d["kumeler"]]
        self.w = [float(x) for x in d["agirlik"]]
        self.b = float(d.get("sabit", 0.0))
        self.esik = float(d["esik"])
        self.havuz = frozenset(d.get("havuz") or ()) or None      # 8.0.1: okunan sayımı yalnız havuzdaki 100 gösterge üzerinden
        assert len(self.w) == len(self.kumeler)

    def kume_oylari(self, v):
        out = []
        for uy in self.kumeler:
            if self.kural == "v2":                                  # yalnız verisi olan üyeler; hiçbiri yoksa küme eksik (None)
                xs = [v[k] for k in uy if v.get(k) is not None]
                out.append(sum(xs) / len(xs) if xs else None)
            else:
                xs = [v.get(k) or 0 for k in uy]
                out.append(sum(xs) / len(xs) if xs else 0.0)
        return out

    def v2_kapi(self, girdi, dolu, kume_n, n_mum, aile_kapisi=True, sn=None):
        """v2 ABSTAIN kuralı (canlı ve laboratuvar aynı): (1) model girdisi ≥ EN_AZ_GOSTERGE, (2) dolu küme ≥ min(küme, 3),
        (3) okunan girdiler ≥ EN_AZ_AILE bağımsız aileden (dolu küme sayısı aile sayısı DEĞİLDİR), (4) restart/boşluk sonrası
        bütün model üyeleri ölçülmüş yakınsama mum sayısına ulaşmış. Dönüş: red nedeni ya da None."""
        from nexora.v8 import durum as DUR
        if len(girdi) < EN_AZ_GOSTERGE: return f"model girdisi {len(girdi)} < {EN_AZ_GOSTERGE}"
        if dolu < min(kume_n, EN_AZ_KUME): return f"dolu küme {dolu} < {min(kume_n, EN_AZ_KUME)}"
        aile = len({AILE.get(k) for k in girdi})
        if aile_kapisi and aile < EN_AZ_AILE: return f"bağımsız aile {aile} < {EN_AZ_AILE}"
        yk = DUR.yakinsamamis(self.uyeler, n_mum, sn)
        if yk: return f"yakınsamamış üye: {', '.join(yk[:3])} (n={n_mum})"
        return None

    def gosterge_katki(self, v, en_cok=12):
        """AUDIT-08: işlem başına gösterge katkısı (logit birimi). v2 küme oyu = verisi olan üyelerin ortalaması olduğundan
        üye k'nın katkısı w_küme · oy_k / okunan_üye_sayısı; toplamları + sabit = logit (tam ayrışım, yaklaşık değil)."""
        out = []
        for w, uy in zip(self.w, self.kumeler):
            xs = [k for k in uy if v.get(k) is not None]
            out.extend((k, w * v[k] / len(xs)) for k in xs)
        out.sort(key=lambda z: -abs(z[1]))
        return [dict(gosterge=k, katki=round(c, 5)) for k, c in out[:en_cok] if c]

    @property
    def uyeler(self):
        return {k for uy in self.kumeler for k in uy}

    def olasilik(self, v):
        x = self.kume_oylari(v)
        return _sigmoid(self.b + sum(w * xi for w, xi in zip(self.w, x) if xi is not None))

    def karar(self, g):
        """Dönüş: None (havuzdaki göstergelerden 10'dan azı okunduysa) ya da dict(yon, p, okunan, kumeler, kullanilan).
        yon 0 = eşik geçilmedi."""
        return self.karar_oylar(oylar(g), g.get("n"), g.get("sn"))

    def karar_oylar(self, v, n_mum=None, sn=None, aile_kapisi=True):
        """karar'ın oy sözlüğünden çalışan çekirdeği (laboratuvar paritesi bunu kullanır: aynı serileştirilmiş artefakt).
        aile_kapisi=False YALNIZ laboratuvarın araştırma paritesi içindir; canlı `karar` her zaman aile kapısını uygular."""
        self.son_red = None
        okunan = [k for k, x in v.items() if x is not None and (self.havuz is None or k in self.havuz)]
        if len(okunan) < EN_AZ_GOSTERGE: self.son_red = "okunan < 10"; return None
        uye = {k for uy in self.kumeler for k in uy}
        girdi = [k for k in okunan if k in uye]                    # P1-COVERAGE: modele GERÇEKTEN giren, verisi olan göstergeler
        x = self.kume_oylari(v)
        dolu = sum(1 for xi in x if xi is not None)
        if self.kural == "v2":
            red = self.v2_kapi(girdi, dolu, len(x), n_mum, aile_kapisi, sn)
            if red: self.son_red = red; return None                # ABSTAIN: lab (havuz_lab.canli_kapi) ile aynı kural
        p = _sigmoid(self.b + sum(w * xi for w, xi in zip(self.w, x) if xi is not None))
        d = p - 0.5                                    # yön için sıfırdan kesin ayrılma + eşik (oylar boşsa p = 0,5 → yön yok)
        yon = 1 if d > 0 and d >= self.esik else -1 if d < 0 and -d >= self.esik else 0
        katki = sorted(((self.w[i] * x[i], self.kume_ad[i]) for i in range(len(x)) if x[i]), key=lambda z: -abs(z[0]))
        return dict(yon=yon, p=round(p, 4), okunan=len(okunan), model_girdi=len(girdi), kume_dolu=dolu, model_hash=self.hash,
                    skor_olasilik_degil=True, oylar={k: v[k] for k in okunan},
                    katki=[dict(kume=a, katki=round(c, 4)) for c, a in katki[:6]],
                    gosterge_katki=self.gosterge_katki(v) if self.kural == "v2" else None,
                    kullanilan=tuple(k for k in okunan if any(k in uy for uy in self.kumeler)))


def karne_yukle(yol=None):
    try:
        with open(yol or KARNE_YOLU, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError):
        return None


def modeller(karne, grup, hepsi=False):
    """{tf: HavuzModeli} — karnede o grubun gölgede ölçülecek (durum 'golge' ya da 'onay') hücreleri. Elenen hücre hesaplanmaz.
    hepsi=True: modeli olan bütün hücreler (Hyperliquid kopya süzgeci: süzgeç sorusu ayrı sınanır, bkz. havuz_golge)."""
    out = {}
    for h in ((karne or {}).get("gruplar", {}).get(grup) or {}).get("hucreler", []):
        if (hepsi or h.get("durum") in ("golge", "onay")) and h.get("model"):
            out[int(h["tf"])] = HavuzModeli(h["model"])
    return out


def onayli(karne, grup):
    """{tf: hücre} — karnede onaylı havuz hücreleri (aktif PAPER için gerekli ama tek başına yeterli değil)."""
    return {int(h["tf"]): h for h in ((karne or {}).get("gruplar", {}).get(grup) or {}).get("hucreler", []) if h.get("durum") == "onay"}
