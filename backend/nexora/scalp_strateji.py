"""7.3 Uzman strateji motorları (Scalping Master Robot). Saf fonksiyonlar; canlı motor ve backtest aynı kodu kullanır.

Her uzman, kapanmış mumun gösterge anlık görüntüsünü (g) ve bir önceki mumunkini (o) alır; sinyal yoksa None, varsa
Sinyal(yon, guc, neden, gostergeler) döner. yon: +1 YUKARI / −1 AŞAĞI; guc 0–1 (sinyalin kendi içindeki gücü, olasılık değil).
Her uzman 1, 3 ve 5 dakikalık mumlarda bağımsız değerlendirilir (vade = mum süresi: 60 / 180 / 300 sn).

Kaynak notu: Trader's Landing kanalının test ettiği sistemler (3 EMA trendi; "Do the Needful" EMA 50/150 + Stokastik 20/80;
200 EMA + MACD histogramı; "Scalp the Hidden V" RSI + VWAP + EMA + gizli uyumsuzluk) zarar-kes / kâr-al (1:1 – 1:2) ile
yaklaşık 100 işlemde test edilmiştir. Burada sabit vadeli (ikili) modele UYARLANDI ve bağımsız olarak test edilir; videolardaki
kazanma oranları doğru kabul edilmez.
"""
import math
from collections import namedtuple

from nexora import kripton_kapi
from nexora import scalp_kripton as KR

Sinyal = namedtuple("Sinyal", "yon guc neden gostergeler")

STRATEJILER = ("trend", "momentum", "vwap", "donus", "kirilim", "hacim", "akis", "sikisma", "uyumsuzluk", "yz")
STRATEJI_AD = dict(
    trend="Trend Master", momentum="Momentum Hunter", vwap="VWAP Sniper", donus="Reversal Master", kirilim="Breakout Hunter",
    hacim="Volume Intelligence", akis="Order Flow Sniper", sikisma="Squeeze Detector", uyumsuzluk="Divergence Hunter",
    yz="Adaptive AI Master")
STRATEJI_ACIKLAMA = dict(
    trend="EMA 50/200 trendinde Stokastik 20/80 dönüşü ya da EMA 5/8/13 şeridinin yeniden dizilmesi (Supertrend ve ADX ≥ 20 teyidi)",
    momentum="EMA 200 yönünde MACD histogramının sıfırı kesmesi; RSI 50–75 (aşağıda 25–50) ve ROC teyidi",
    vwap="EMA 9'un oturum VWAP'ını eğimle kesmesi ya da trend yönünde VWAP'a dokunup dönüş",
    donus="Bollinger dışı kapanış + RSI aşırı bölge + Stokastik dönüşü ya da VWAP'tan 2,5 sapma uzaklaşma (ters yön)",
    kirilim="Önceki 20 mumun tepesi/dibi kırılımı; göreli hacim ≥ 1,5, ADX yükseliyor, kapanış mumun güçlü ucunda",
    hacim="OBV eğimi, CMF ve MFI aynı yönde; göreli hacim ≥ 1,2 ve mum yönü teyitli",
    akis="Son 3 mumda net taker alış/satış (CVD) hacmin ≥ %12'si ve fiyat VWAP'tan aşırı uzak değil",
    sikisma="Bollinger, Keltner içinde ≥ 6 mum sıkıştıktan sonra çıkış; yön MACD histogramı ve orta banda göre",
    uyumsuzluk="RSI normal uyumsuzluk (dönüş) ya da trend içinde gizli uyumsuzluk (devam; 'Scalp the Hidden V' uyarlaması)",
    yz="Diğer uzmanların oyları ve bileşen puanlarıyla lojistik model; ağırlıklar eğitim döneminde öğrenilir, gölgede güncellenir")
TF_SN = (60, 180, 300)
# 7.4 Kripton Gezegeni kataloğundan önceden kayda alınmış stratejiler (bkz. scalp_kripton.KRIPTON_STRATEJILER)
TEMEL = STRATEJILER                                   # 7.3 uzmanları + AI Master (AI özellik vektörü yalnızca bunlara bağlıdır)
KRIPTON = tuple(KR.KRIPTON_STRATEJILER)
STRATEJILER = TEMEL + KRIPTON
for _k, _d in KR.KRIPTON_STRATEJILER.items():
    STRATEJI_AD[_k] = "Kripton · " + _d["ad"]
    STRATEJI_ACIKLAMA[_k] = " + ".join([KR.atom_ad(_d["olay"])] + [KR.atom_ad(x) for x in _d["suzgec"]]) + \
        f" · kaynak video: {', '.join(_d['videolar'])}" + (f" · not: {_d['not_']}" if _d.get("not_") else "")
# Ters yön hipotezleri: backtestte momentum türü uzmanlar 1–5 dk vadede başa başın çok altında kaldı (kısa vadede ortalamaya dönüş).
# Ters yön test verisi görüldükten sonra tanımlandığı için backtestle onaylanamaz; canlıda YALNIZCA gölge hesapta yeni veriyle ölçülür.
TERS = ("trend", "momentum", "kirilim", "hacim")
# 8.0 İndikatör Havuzu: karnede modeli olan vadelerde bütün göstergeleri okuyup küme oylarıyla karar verir (gosterge_havuzu).
HAVUZ = "havuz"
STRATEJI_AD[HAVUZ] = "İndikatör Havuzu"
STRATEJI_ACIKLAMA[HAVUZ] = ("Havuzdaki 44 göstergenin yön oyu okunur (en az 10); aynı bilgiyi veren göstergeler tek küme oyu kullanır; "
                            "küme ağırlıkları ve eşik laboratuvarda eğitim verisiyle belirlenir (havuz_lab.py)")


def strateji_ad(s):
    """Strateji adı; laboratuvarda seçilmiş kombinasyonlar ("kk:...") için atom adlarından üretilir."""
    if s in STRATEJI_AD: return STRATEJI_AD[s]
    if s.startswith("kk:"):
        try: return KR.kombo_ad(s)
        except (KeyError, IndexError): return s
    return s
for _s in TERS:
    STRATEJI_AD[_s + "_ters"] = STRATEJI_AD[_s] + " · ters (gölge hipotezi)"
    STRATEJI_ACIKLAMA[_s + "_ters"] = "Aynı sinyalin TERS yönü; yalnızca gölgede ölçülür, aktif işlem açmaz"


def _var(g, *k):
    return all(g.get(x) is not None for x in k)


def _isaret(x):
    return (x > 0) - (x < 0)


def _kirp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def trend(g, o):
    if o is None or not _var(g, "ema50", "ema200", "st_yon", "adx", "pdi", "mdi", "stoch_k", "serit") or not _var(o, "stoch_k", "serit"):
        return None
    for yon in (1, -1):
        egilim = yon * (g["ema50"] - g["ema200"]) > 0 and yon * (g["c"] - g["ema200"]) > 0
        if not (egilim and g["st_yon"] == yon and g["adx"] >= 20 and yon * (g["pdi"] - g["mdi"]) > 0): continue
        geri = (o["stoch_k"] < 20 <= g["stoch_k"]) if yon > 0 else (o["stoch_k"] > 80 >= g["stoch_k"])
        serit = g["serit"] == yon and o["serit"] != yon and yon * (g["c"] - g["ema50"]) > 0
        if geri or serit:
            guc = _kirp((g["adx"] - 20) / 30)
            neden = ("EMA50/200 trendinde Stokastik " + ("20 üstüne döndü" if yon > 0 else "80 altına döndü")) if geri else \
                    "EMA 5/8/13 şeridi trend yönünde yeniden dizildi"
            return Sinyal(yon, round(0.5 + 0.5 * guc, 3), neden + f"; ADX {g['adx']:.0f}, Supertrend teyitli",
                          ("ema50", "ema200", "stoch" if geri else "ema_5_8_13", "supertrend", "adx", "dmi"))
    return None


def momentum(g, o):
    if o is None or not _var(g, "ema200", "macd_hist", "rsi", "roc") or o.get("macd_hist") is None: return None
    for yon in (1, -1):
        if yon * (g["c"] - g["ema200"]) <= 0: continue
        kesti = (o["macd_hist"] <= 0 < g["macd_hist"]) if yon > 0 else (o["macd_hist"] >= 0 > g["macd_hist"])
        rsi_ok = 50 <= g["rsi"] <= 75 if yon > 0 else 25 <= g["rsi"] <= 50
        if kesti and rsi_ok and yon * g["roc"] > 0:
            guc = _kirp(abs(g["rsi"] - 50) / 25)
            return Sinyal(yon, round(0.4 + 0.6 * guc, 3), f"EMA200 {'üstünde' if yon > 0 else 'altında'} MACD histogramı sıfırı kesti; "
                          f"RSI {g['rsi']:.0f}", ("ema200", "macd", "rsi", "roc"))
    return None


def vwap(g, o):
    if o is None or not _var(g, "vwap", "vwap_z", "ema9", "ema21", "rsi", "atr") or not _var(o, "vwap", "ema9"): return None
    for yon in (1, -1):
        kesti = yon * (o["ema9"] - o["vwap"]) <= 0 < yon * (g["ema9"] - g["vwap"]) and yon * (g["ema9"] - o["ema9"]) > 0
        rng = g["h"] - g["l"]
        if yon > 0:
            dokundu = g["c"] > g["vwap"] and g["l"] <= g["vwap"] + 0.1 * g["atr"] and rng > 0 and (g["c"] - g["l"]) / rng >= 0.5
        else:
            dokundu = g["c"] < g["vwap"] and g["h"] >= g["vwap"] - 0.1 * g["atr"] and rng > 0 and (g["h"] - g["c"]) / rng >= 0.5
        trend_ok = yon * (g["ema9"] - g["ema21"]) > 0
        if kesti and yon * (g["rsi"] - 50) > 0:
            return Sinyal(yon, round(_kirp(0.5 + abs(g["rsi"] - 50) / 50), 3),
                          f"EMA 9 oturum VWAP'ını {'yukarı' if yon > 0 else 'aşağı'} kesti (eğimli); RSI {g['rsi']:.0f}", ("ema_9_21", "vwap", "rsi"))
        if dokundu and trend_ok:
            return Sinyal(yon, 0.5, f"trend yönünde VWAP'a dokunup {'yukarı' if yon > 0 else 'aşağı'} döndü", ("vwap", "ema_9_21", "atr"))
    return None


def donus(g, o):
    if o is None or not _var(g, "bb_alt", "bb_ust", "rsi", "stoch_k") or o.get("stoch_k") is None: return None
    for yon in (1, -1):
        disari = g["c"] < g["bb_alt"] if yon > 0 else g["c"] > g["bb_ust"]
        asiri = g["rsi"] < 30 if yon > 0 else g["rsi"] > 70
        donuyor = yon * (g["stoch_k"] - o["stoch_k"]) > 0
        if disari and asiri and donuyor:
            return Sinyal(yon, round(_kirp(abs(g["rsi"] - 50) / 40), 3),
                          f"Bollinger {'altında' if yon > 0 else 'üstünde'} kapanış, RSI {g['rsi']:.0f}, Stokastik dönüyor",
                          ("bollinger", "rsi", "stoch"))
        if g.get("vwap_z") is not None and -yon * g["vwap_z"] >= 2.5 and donuyor:
            return Sinyal(yon, round(_kirp(abs(g["vwap_z"]) / 4), 3), f"fiyat VWAP'tan {abs(g['vwap_z']):.1f} sapma uzaklaştı; dönüş",
                          ("vwap", "stoch"))
    return None


def kirilim(g, o):
    if not _var(g, "dc_ust", "dc_alt", "rvol", "adx") or o is None or o.get("adx") is None: return None
    rng = g["h"] - g["l"]
    if rng <= 0 or g["rvol"] < 1.5 or g["adx"] <= o["adx"]: return None
    if g["c"] > g["dc_ust"] and (g["c"] - g["l"]) / rng >= 0.6:
        return Sinyal(1, round(_kirp(g["rvol"] / 4), 3), f"20 mumluk tepe kırıldı; göreli hacim {g['rvol']:.1f}, ADX yükseliyor",
                      ("donchian", "rvol", "adx"))
    if g["c"] < g["dc_alt"] and (g["h"] - g["c"]) / rng >= 0.6:
        return Sinyal(-1, round(_kirp(g["rvol"] / 4), 3), f"20 mumluk dip kırıldı; göreli hacim {g['rvol']:.1f}, ADX yükseliyor",
                      ("donchian", "rvol", "adx"))
    return None


def hacim(g, o):
    if not _var(g, "obv_egim", "cmf", "mfi", "rvol") or g["rvol"] < 1.2: return None
    yon = _isaret(g["c"] - g["o"])
    if yon == 0: return None
    if yon * g["obv_egim"] > 0 and yon * g["cmf"] >= 0.05 and (50 <= g["mfi"] <= 80 if yon > 0 else 20 <= g["mfi"] <= 50):
        return Sinyal(yon, round(_kirp(abs(g["cmf"]) * 3), 3), f"OBV, CMF ({g['cmf']:+.2f}) ve MFI ({g['mfi']:.0f}) aynı yönde; "
                      f"göreli hacim {g['rvol']:.1f}", ("obv", "cmf", "mfi", "rvol"))
    return None


def akis(g, o):
    if not _var(g, "cvd_oran") or g.get("vwap_z") is None: return None
    yon = _isaret(g["cvd_oran"])
    if yon == 0 or abs(g["cvd_oran"]) < 0.12 or abs(g["vwap_z"]) >= 2 or yon * (g["c"] - g["o"]) <= 0: return None
    return Sinyal(yon, round(_kirp(abs(g["cvd_oran"]) * 3), 3),
                  f"son 3 mumda net taker {'alışı' if yon > 0 else 'satışı'} hacmin %{abs(g['cvd_oran']) * 100:.0f}'i; fiyat aşırı uzak değil",
                  ("cvd", "vwap"))


def sikisma(g, o):
    if o is None or not _var(g, "sikisma", "macd_hist", "bb_orta") or o.get("sikisma") is None: return None
    if not (o["sikisma"] >= 6 and g["sikisma"] == 0): return None
    yon = _isaret(g["macd_hist"])
    if yon == 0 or yon * (g["c"] - g["bb_orta"]) <= 0: return None
    return Sinyal(yon, round(_kirp(o["sikisma"] / 20), 3), f"{o['sikisma']} mumluk Bollinger–Keltner sıkışması {'yukarı' if yon > 0 else 'aşağı'} çözüldü",
                  ("bollinger", "keltner", "macd"))


def uyumsuzluk(g, o):
    if not _var(g, "rsi", "ema50") or not (g["yeni_dip"] or g["yeni_tepe"]): return None
    for yon, pv in ((1, g["piv_dip"] if g["yeni_dip"] else ()), (-1, g["piv_tepe"] if g["yeni_tepe"] else ())):
        if len(pv) < 2: continue
        (l1, h1, r1, n1), (l2, h2, r2, n2) = pv[-2], pv[-1]
        if r1 is None or r2 is None or not (4 <= n2 - n1 <= 40): continue
        p1, p2 = (l1, l2) if yon > 0 else (h1, h2)
        normal = (p2 < p1 and r2 > r1 and r1 < 40) if yon > 0 else (p2 > p1 and r2 < r1 and r1 > 60)
        trend_ok = yon * (g["c"] - g["ema50"]) > 0 and (g.get("vwap") is None or yon * (g["c"] - g["vwap"]) > 0)
        gizli = (p2 > p1 and r2 < r1) if yon > 0 else (p2 < p1 and r2 > r1)
        if normal:
            return Sinyal(yon, round(_kirp(abs(r2 - r1) / 15), 3), f"RSI normal {'pozitif' if yon > 0 else 'negatif'} uyumsuzluk "
                          f"(fiyat {'daha düşük dip' if yon > 0 else 'daha yüksek tepe'}, RSI {r1:.0f}→{r2:.0f})", ("rsi",))
        if gizli and trend_ok:
            return Sinyal(yon, round(_kirp(abs(r2 - r1) / 15), 3), f"trend içinde RSI gizli uyumsuzluk (devam; RSI {r1:.0f}→{r2:.0f}), "
                          f"fiyat EMA50 ve VWAP {'üstünde' if yon > 0 else 'altında'}", ("rsi", "ema50", "vwap"))
    return None


TEMEL_UZMANLAR = dict(trend=trend, momentum=momentum, vwap=vwap, donus=donus, kirilim=kirilim, hacim=hacim, akis=akis, sikisma=sikisma,
                      uyumsuzluk=uyumsuzluk)


def _kombo_sinyal(av, olay, suzgec, ad):
    """Atom kombinasyonu → Sinyal. Güç sabit 0,5 (kural tabanlı; olasılık değil). Kullanılan göstergeler atomlardan."""
    y = KR.kombo_yon(av, olay, suzgec)
    if not y: return None
    kul = tuple(dict.fromkeys(k for a in [olay] + list(suzgec) for k in KR.atom_gostergeler(a)))
    return Sinyal(y, 0.5, f"{ad}: " + " + ".join([KR.atom_ad(olay)] + [KR.atom_ad(x) for x in suzgec]) +
                  (" → YUKARI" if y > 0 else " → AŞAĞI"), kul)


def _kripton_uzmani(kod):
    d = KR.KRIPTON_STRATEJILER[kod]
    return lambda g, o, av=None: _kombo_sinyal(av if av is not None else KR.atomlar(g, o), d["olay"], d["suzgec"], d["ad"])


KRIPTON_UZMANLAR = {k: _kripton_uzmani(k) for k in KRIPTON}
UZMANLAR = dict(TEMEL_UZMANLAR, **KRIPTON_UZMANLAR)


# ---------------------------------------------------------------------- Adaptive AI Master (lojistik model)
OZELLIKLER = ("trend", "momentum", "hacim", "akis", "yapi", "rsi_m", "macd_m", "vwap_m", "bb_m", "rvol_m", "adx_m") + \
             tuple("oy_" + k for k in TEMEL_UZMANLAR)


def ozellikler(g, b, oylar):
    """AI Master giriş vektörü (sabit sıra: OZELLIKLER). Eksik veri 0 (nötr) olarak girer."""
    def z(x): return 0.0 if x is None else x
    atr = g.get("atr")
    v = [z(b["trend"]), z(b["momentum"]), z(b["hacim"]), z(b["akis"]), z(b["yapi"]),
         0.0 if g.get("rsi") is None else (g["rsi"] - 50) / 50,
         0.0 if g.get("macd_hist") is None or not atr else max(-3.0, min(3.0, g["macd_hist"] / atr)),
         0.0 if g.get("vwap_z") is None else max(-4.0, min(4.0, g["vwap_z"])) / 4,
         0.0 if g.get("bb_pctb") is None else max(-1.0, min(2.0, g["bb_pctb"])) - 0.5,
         0.0 if not g.get("rvol") else max(-2.0, min(2.0, math.log(g["rvol"]))),
         0.0 if g.get("adx") is None else g["adx"] / 50]
    v += [(s.yon * s.guc if s else 0.0) for s in (oylar.get(k) for k in TEMEL_UZMANLAR)]
    return v


def lojistik(w, x):
    """P(yukarı). w: [sabit] + ağırlıklar."""
    s = w[0] + sum(a * b for a, b in zip(w[1:], x))
    s = max(-30.0, min(30.0, s))
    return 1.0 / (1.0 + math.exp(-s))


def yz(model, x):
    """model: {'w': [...], 'esik': 0.5x}. Olasılık eşiği geçerse yön; yoksa None. Model yoksa (eğitilmemiş) sinyal yok."""
    if not model or not model.get("w"): return None
    p = lojistik(model["w"], x)
    esik = model.get("esik", 0.55)
    if p >= esik: return Sinyal(1, round(min(1.0, (p - 0.5) * 4), 3), f"AI Master modeli yukarı (iç skor {p:.3f})", ("yz",))
    if p <= 1 - esik: return Sinyal(-1, round(min(1.0, (0.5 - p) * 4), 3), f"AI Master modeli aşağı (iç skor {p:.3f})", ("yz",))
    return None


def havuz_sinyali(model, g):
    """İndikatör Havuzu kararı → Sinyal (yön verilmediyse ya da 10'dan az gösterge okunduysa None). Güç: modelin olasılık
    payı (|p − 0,5| × 2); kazanma olasılığı DEĞİLDİR (o, karnenin örneklem dışı oranıdır)."""
    if model is None: return None
    if not kripton_kapi.aktif() and kripton_kapi.havuz_bagimli(model): return None   # HOLD: model Kripton üyesiz doğrulanmadı
    k = model.karar(g)
    if not k or not k["yon"]: return None
    yon = k["yon"]
    katki = ", ".join(f"{x['kume']} {x['katki']:+.2f}" for x in k["katki"][:3])
    return Sinyal(yon, round(min(1.0, abs(k["p"] - 0.5) * 2), 3),
                  f"İndikatör Havuzu: {k['okunan']} gösterge okundu, {len(model.kumeler)} küme oyu; model olasılığı %{100 * k['p']:.1f} "
                  f"→ {'YUKARI' if yon > 0 else 'AŞAĞI'} (en büyük katkı: {katki})", k["kullanilan"])


def degerlendir(g, o, model=None, kombolar=(), av=None, havuz=None):
    """Bütün uzmanlar: {strateji: Sinyal | None}, bileşenler, AI özellik vektörü ve atomlar.
    kombolar: bu vade için laboratuvarda seçilmiş atom kombinasyonları ("kk:..." kodları); yalnızca gölgede ölçülür, karnede onay
    almadan aktif işlem açmaz (Master.aktif_izin)."""
    from nexora.scalp_gosterge import bilesenler
    b = bilesenler(g)
    oylar = {k: f(g, o) for k, f in TEMEL_UZMANLAR.items()}
    if kripton_kapi.aktif():                       # NATIVE V1: pasifte Kripton uzmanı / kombinasyonu yok (av None)
        av = KR.atomlar(g, o) if av is None else av
        for k, f in KRIPTON_UZMANLAR.items(): oylar[k] = f(g, o, av)
    else:
        kombolar = ()
    x = ozellikler(g, b, oylar)
    oylar["yz"] = yz(model, x)
    for kod in kombolar:
        olay, suz = KR.kombo_coz(kod)
        oylar[kod] = _kombo_sinyal(av, olay, suz, "Kombinasyon")
    if havuz is not None: oylar[HAVUZ] = havuz_sinyali(havuz, g)        # 8.0: yalnızca karnede modeli olan vadelerde
    return oylar, b, x, av
