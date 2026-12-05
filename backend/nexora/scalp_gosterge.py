"""7.3 Gösterge Zekâ Motoru (Scalping Master Robot). TAMAMEN PAPER; yalnızca standart kütüphane, artımlı (her mumda O(1)–O(pencere)).

Canlı motor ve backtest laboratuvarı AYNI kodu kullanır: mumlar sırayla `Gostergeler.ekle(mum)`a verilir, dönen anlık görüntü
(sözlük) uzman stratejilere ve puan motoruna girer. Mum: (t, o, h, l, c, v, vb). t mumun başlangıç zamanı (sn, UTC);
v hacim (coin adedi); vb alıcı-taker hacmi (bilinmiyorsa None; CVD yalnızca gerçek vb verisiyle hesaplanır).

Kurallar:
  - Gerçek verisi olmayan gösterge None döner ve kullanılmaz (ör. vb yoksa CVD; emir defteri yoksa OBI; ısınmadıysa EMA200).
  - Göstergeler BİLGİ AİLELERİNE ayrılır (AILELER). Aynı ailedeki göstergeler (ör. RSI, Stokastik, Williams %R) aynı fiyat
    bilgisinden türediği için puan motorunda tek kanıt sayılır (aile ortalaması), bağımsız teyit gibi toplanmaz.
  - Order Book Imbalance yalnızca canlı veriyle (emir defteri anlık görüntüsü) bulunur; geçmişi olmadığı için backtest edilemez.
"""
import bisect, math
from collections import deque

from nexora.havuz_ek import EkGostergeler
from nexora.scalp_kripton import KRIPTON_GOSTERGELER, KRIPTON_OZET, KriptonGostergeleri

AILELER = dict(
    trend="Trend (hareketli ortalama ve trend sistemleri)", trend_guc="Trend gücü", momentum="Momentum osilatörleri",
    volatilite="Volatilite ve kanallar", hacim="Hacim", deger="Değer bölgesi (VWAP / hacim profili)", akis="Emir akışı")

# kod, ad, aile, gereken veri, canlı-yalnız
GOSTERGELER = (
    ("ema_5_8_13", "EMA 5/8/13 şeridi", "trend", "kapanış", False),
    ("ema_9_21", "EMA 9/21", "trend", "kapanış", False),
    ("ema50", "EMA 50", "trend", "kapanış", False),
    ("ema200", "EMA 200", "trend", "kapanış", False),
    ("hma", "Hull MA (21)", "trend", "kapanış", False),
    ("supertrend", "Supertrend (10, 3)", "trend", "OHLC", False),
    ("ichimoku", "Ichimoku (9, 26, 52)", "trend", "OHLC", False),
    ("psar", "Parabolic SAR (0,02 / 0,2)", "trend", "OHLC", False),
    ("adx", "ADX (14)", "trend_guc", "OHLC", False),
    ("dmi", "DMI +DI / −DI (14)", "trend_guc", "OHLC", False),
    ("rsi", "RSI (14)", "momentum", "kapanış", False),
    ("stochrsi", "Stochastic RSI (14, 14, 3, 3)", "momentum", "kapanış", False),
    ("stoch", "Stochastic (14, 3, 3)", "momentum", "OHLC", False),
    ("macd", "MACD (12, 26, 9)", "momentum", "kapanış", False),
    ("cci", "CCI (20)", "momentum", "OHLC", False),
    ("williams", "Williams %R (14)", "momentum", "OHLC", False),
    ("roc", "ROC (9)", "momentum", "kapanış", False),
    ("momentum", "Momentum (10, ATR ile ölçekli)", "momentum", "kapanış", False),
    ("bollinger", "Bollinger Bantları (20, 2)", "volatilite", "kapanış", False),
    ("keltner", "Keltner Kanalı (20, 1,5 ATR)", "volatilite", "OHLC", False),
    ("donchian", "Donchian Kanalı (20)", "volatilite", "OHLC", False),
    ("atr", "ATR (14)", "volatilite", "OHLC", False),
    ("vwap", "VWAP (UTC gün oturumu)", "deger", "OHLC + hacim", False),
    ("obv", "OBV", "hacim", "kapanış + hacim", False),
    ("mfi", "MFI (14)", "hacim", "OHLC + hacim", False),
    ("cmf", "CMF (20)", "hacim", "OHLC + hacim", False),
    ("hacim_profili", "Hacim Profili (120 mum, POC)", "deger", "OHLC + hacim", False),
    ("rvol", "Göreli Hacim (20)", "hacim", "hacim", False),
    ("cvd", "Kümülatif Hacim Deltası", "akis", "alıcı/satıcı taker hacmi", False),
    ("obi", "Emir Defteri Dengesizliği", "akis", "canlı emir defteri", True),
) + tuple((k, a, f, v, False) for k, a, f, v, _ in KRIPTON_GOSTERGELER)     # 7.4 Kripton kataloğu (scalp_kripton)
GOSTERGE_AD = {k: a for k, a, *_ in GOSTERGELER}
GOSTERGE_AILE = {k: f for k, _, f, *_ in GOSTERGELER}
VP_N, VP_KUTU = 120, 24
ATR_YUZDELIK_N = 500
VWAP_EN_AZ_SN = 15 * 60
DUZ_PENCERE = 50                    # v2: son 50 mumda hiç fiyat hareketi yoksa (düz seri) yön oyu verilmez


def _isaret(x):
    return (x > 0) - (x < 0)


def _kirp(x, a=-1.0, b=1.0):
    return a if x < a else b if x > b else x


class _EMA:
    __slots__ = ("n", "k", "v", "say", "top")

    def __init__(self, n, wilder=False):
        self.n, self.k = n, (1.0 / n if wilder else 2.0 / (n + 1)); self.v = None; self.say = 0; self.top = 0.0

    def ekle(self, x):
        if self.v is None:
            self.say += 1; self.top += x
            if self.say == self.n: self.v = self.top / self.n
        else:
            self.v += self.k * (x - self.v)
        return self.v


class _Pencere:
    """Sabit uzunluklu pencere; toplam her 2000 eklemede baştan hesaplanır (kayan nokta birikmesin)."""
    __slots__ = ("n", "d", "top", "say")

    def __init__(self, n):
        self.n, self.d, self.top, self.say = n, deque(maxlen=n), 0.0, 0

    def ekle(self, x):
        if len(self.d) == self.n: self.top -= self.d[0]
        self.d.append(x); self.top += x; self.say += 1
        if self.say % 2000 == 0: self.top = math.fsum(self.d)

    @property
    def dolu(self):
        return len(self.d) == self.n

    @property
    def ort(self):
        return self.top / len(self.d) if self.d else None


def _wma(d):
    n = len(d)
    return sum(i * x for i, x in enumerate(d, 1)) / (n * (n + 1) / 2)


class Gostergeler:
    """Tek bir seri (coin × zaman dilimi) için artımlı gösterge durumu."""

    def __init__(self, surum="8.0.1"):
        self.surum = surum; self.v2 = surum >= "8.0.2"         # 8.0.2 varyantları yalnız v2 karnesinde; 8.0.1 birebir korunur
        self.duz = deque(maxlen=DUZ_PENCERE); self.vw_son_t = None; self.vw_bosluk = False; self.vw_tf = None
        self.say = 0
        self.e = {n: _EMA(n) for n in (5, 8, 9, 13, 21, 50, 200)}
        self.kapanis = deque(maxlen=60)
        # HMA 21
        self.hma_ham = deque(maxlen=4); self.hma = None
        # ATR / Supertrend / ADX
        self.onceki_c = None
        self.atr14 = _EMA(14, wilder=True); self.atr10 = _EMA(10, wilder=True)
        self.st_ust = self.st_alt = None; self.st_yon = None
        self.pdm = _EMA(14, wilder=True); self.mdm = _EMA(14, wilder=True); self.tr14 = _EMA(14, wilder=True)
        self.adx_e = _EMA(14, wilder=True)
        self.onceki_h = self.onceki_l = None
        # Ichimoku
        self.yuk52 = deque(maxlen=52); self.dus52 = deque(maxlen=52); self.senkou = deque(maxlen=27)
        # PSAR
        self.psar = None; self.psar_yon = None; self.psar_ep = None; self.psar_af = 0.02
        # RSI / StochRSI
        self.rsi_k = _EMA(14, wilder=True); self.rsi_l = _EMA(14, wilder=True)
        self.rsi_pen = deque(maxlen=14); self.srsi_k = deque(maxlen=3); self.srsi_d = deque(maxlen=3)
        # Stokastik / Williams
        self.yuk14 = deque(maxlen=14); self.dus14 = deque(maxlen=14); self.sk = deque(maxlen=3); self.sd = deque(maxlen=3)
        # MACD
        self.m12, self.m26, self.msig = _EMA(12), _EMA(26), _EMA(9)
        # CCI
        self.tp20 = deque(maxlen=20)
        # Bollinger / Keltner / Donchian
        self.c20 = deque(maxlen=20); self.kc_orta = _EMA(20)
        self.yuk20 = deque(maxlen=20); self.dus20 = deque(maxlen=20)
        self.sikisma = 0
        # ATR yüzdelik
        self.atrp_pen = deque(); self.atrp_sirali = []
        # VWAP
        self.vw_gun = None; self.vw_pv = self.vw_v = self.vw_p2v = 0.0; self.vw_bas = None
        # OBV / MFI / CMF / RVOL
        self.obv = 0.0; self.obv_e = _EMA(20); self.v20 = _Pencere(20)
        self.mfi_poz = deque(maxlen=14); self.mfi_neg = deque(maxlen=14); self.onceki_tp = None
        self.cmf_mfv = _Pencere(20); self.cmf_v = _Pencere(20)
        # hacim profili
        self.vp = deque(maxlen=VP_N)
        # CVD
        self.cvd = 0.0; self.cvd_ok = 0; self.delta3 = deque(maxlen=3); self.hacim3 = deque(maxlen=3)
        # pivotlar (uyumsuzluk): son 5 mum (dusuk, yuksek, rsi)
        self.piv = deque(maxlen=5); self.piv_dip = deque(maxlen=2); self.piv_tepe = deque(maxlen=2)
        self.once = None
        self.g = None
        self.kr = KriptonGostergeleri(surum)
        self.ek = EkGostergeler(surum)

    # ------------------------------------------------------------------ ana güncelleme
    def ekle(self, mum, obi=None):
        t, o, h, l, c, v, vb = mum
        self.say += 1
        g = dict(t=t, o=o, h=h, l=l, c=c, v=v, n=self.say)
        if self.v2:                                             # madde 1: son sıfırlamadan bu yana süre (oturum hazırlığı)
            if self.say == 1: self.t0 = t
            g["sn"] = t - self.t0
        once = self.g
        e = {n: x.ekle(c) for n, x in self.e.items()}
        g.update(ema5=e[5], ema8=e[8], ema9=e[9], ema13=e[13], ema21=e[21], ema50=e[50], ema200=e[200])
        g["serit"] = (None if e[13] is None else 1 if e[5] > e[8] > e[13] else -1 if e[5] < e[8] < e[13] else 0)
        g["ema9_21"] = None if e[21] is None else (e[9] - e[21])
        self.kapanis.append(c)
        # HMA (21): WMA(2·WMA(10) − WMA(21), 4)
        if len(self.kapanis) >= 21:
            k = list(self.kapanis)
            self.hma_ham.append(2 * _wma(k[-10:]) - _wma(k[-21:]))
            g["hma"] = _wma(self.hma_ham) if len(self.hma_ham) == 4 else None
        else:
            g["hma"] = None
        # gerçek aralık
        tr = h - l if self.onceki_c is None else max(h - l, abs(h - self.onceki_c), abs(l - self.onceki_c))
        atr = self.atr14.ekle(tr); atr10 = self.atr10.ekle(tr)
        g["atr"] = atr; g["atr_pct"] = None if atr is None else 100 * atr / c
        # Supertrend (10, 3)
        g["st_yon"] = None
        if atr10 is not None:
            orta = (h + l) / 2; ust, alt = orta + 3 * atr10, orta - 3 * atr10
            if self.st_ust is None:
                self.st_ust, self.st_alt, self.st_yon = ust, alt, 1 if c >= orta else -1
            else:
                pc = self.onceki_c
                ust = ust if (ust < self.st_ust or pc > self.st_ust) else self.st_ust
                alt = alt if (alt > self.st_alt or pc < self.st_alt) else self.st_alt
                if self.st_yon == 1 and c < alt: self.st_yon = -1
                elif self.st_yon == -1 and c > ust: self.st_yon = 1
                self.st_ust, self.st_alt = ust, alt
            g["st_yon"] = self.st_yon; g["st_seviye"] = self.st_alt if self.st_yon == 1 else self.st_ust
        # DMI / ADX (14)
        g["adx"] = g["pdi"] = g["mdi"] = None
        if self.onceki_h is not None:
            yukari, asagi = h - self.onceki_h, self.onceki_l - l
            pdm = yukari if (yukari > asagi and yukari > 0) else 0.0
            mdm = asagi if (asagi > yukari and asagi > 0) else 0.0
            p, m, trs = self.pdm.ekle(pdm), self.mdm.ekle(mdm), self.tr14.ekle(tr)
            if trs:
                pdi, mdi = 100 * p / trs, 100 * m / trs
                dx = 100 * abs(pdi - mdi) / (pdi + mdi) if pdi + mdi > 0 else 0.0
                g["pdi"], g["mdi"], g["adx"] = pdi, mdi, self.adx_e.ekle(dx)
        # Ichimoku (9, 26, 52)
        self.yuk52.append(h); self.dus52.append(l)
        g["ichi_konum"] = g["ichi_tk"] = None
        if len(self.yuk52) >= 26:
            y = list(self.yuk52); d = list(self.dus52)
            tenkan = (max(y[-9:]) + min(d[-9:])) / 2; kijun = (max(y[-26:]) + min(d[-26:])) / 2
            sb = (max(y) + min(d)) / 2 if len(y) == 52 else None
            self.senkou.append(((tenkan + kijun) / 2, sb))
            g["ichi_tk"] = _isaret(tenkan - kijun)
            if len(self.senkou) == 27 and self.senkou[0][1] is not None:       # bulut: 26 mum önce hesaplanan senkou
                a, b = self.senkou[0]; ust, alt = max(a, b), min(a, b)
                g["ichi_konum"] = 1 if c > ust else -1 if c < alt else 0
        # Parabolic SAR
        self._psar(h, l)
        g["psar_yon"] = self.psar_yon
        # RSI (14) ve Stochastic RSI (14, 14, 3, 3)
        g["rsi"] = None
        if self.onceki_c is not None:
            d = c - self.onceki_c
            ak, al = self.rsi_k.ekle(max(d, 0.0)), self.rsi_l.ekle(max(-d, 0.0))
            if ak is not None:
                g["rsi"] = (100.0 if ak > 0 else 50.0) if al == 0 else 100 - 100 / (1 + ak / al)
        g["srsi_k"] = g["srsi_d"] = None
        if g["rsi"] is not None:
            self.rsi_pen.append(g["rsi"])
            if len(self.rsi_pen) == 14:
                lo, hi = min(self.rsi_pen), max(self.rsi_pen)
                self.srsi_k.append(50.0 if hi == lo else 100 * (g["rsi"] - lo) / (hi - lo))
                if len(self.srsi_k) == 3:
                    k = sum(self.srsi_k) / 3; self.srsi_d.append(k); g["srsi_k"] = k
                    if len(self.srsi_d) == 3: g["srsi_d"] = sum(self.srsi_d) / 3
        # Stokastik (14, 3, 3) ve Williams %R (14)
        self.yuk14.append(h); self.dus14.append(l)
        g["stoch_k"] = g["stoch_d"] = g["wr"] = None
        if len(self.yuk14) == 14:
            hi, lo = max(self.yuk14), min(self.dus14)
            ham = 50.0 if hi == lo else 100 * (c - lo) / (hi - lo)
            g["wr"] = ham - 100.0
            self.sk.append(ham)
            if len(self.sk) == 3:
                k = sum(self.sk) / 3; self.sd.append(k); g["stoch_k"] = k
                if len(self.sd) == 3: g["stoch_d"] = sum(self.sd) / 3
        # MACD (12, 26, 9)
        a, b = self.m12.ekle(c), self.m26.ekle(c)
        g["macd"] = g["macd_sinyal"] = g["macd_hist"] = None
        if b is not None:
            m = a - b; s = self.msig.ekle(m); g["macd"] = m
            if s is not None: g["macd_sinyal"], g["macd_hist"] = s, m - s
        # CCI (20)
        tp = (h + l + c) / 3
        self.tp20.append(tp)
        g["cci"] = None
        if len(self.tp20) == 20:
            ort = sum(self.tp20) / 20; sap = sum(abs(x - ort) for x in self.tp20) / 20
            g["cci"] = 0.0 if sap == 0 else (tp - ort) / (0.015 * sap)
        # ROC (9) ve Momentum (10)
        kp = self.kapanis
        g["roc"] = 100 * (c - kp[-10]) / kp[-10] if len(kp) >= 10 else None
        g["mom"] = (c - kp[-11]) / atr if len(kp) >= 11 and atr else None
        # Donchian (20; önceki 20 mum, kırılım için şimdiki mum dışarıda)
        g["dc_ust"] = max(self.yuk20) if len(self.yuk20) == 20 else None
        g["dc_alt"] = min(self.dus20) if len(self.dus20) == 20 else None
        self.yuk20.append(h); self.dus20.append(l)
        # Bollinger (20, 2) ve Keltner (EMA 20 ± 1,5 ATR 10)
        self.c20.append(c)
        kc = self.kc_orta.ekle(c)
        g["bb_orta"] = g["bb_ust"] = g["bb_alt"] = g["bb_pctb"] = g["bb_gen"] = None
        g["kc_ust"] = g["kc_alt"] = None; g["sikisma"] = None
        if len(self.c20) == 20:
            ort = sum(self.c20) / 20; sd = math.sqrt(max(0.0, sum((x - ort) ** 2 for x in self.c20) / 20))
            g["bb_orta"], g["bb_ust"], g["bb_alt"] = ort, ort + 2 * sd, ort - 2 * sd
            g["bb_pctb"] = 0.5 if sd == 0 else (c - g["bb_alt"]) / (4 * sd)
            g["bb_gen"] = 4 * sd / ort if ort else None
        if kc is not None and atr10 is not None:
            g["kc_ust"], g["kc_alt"] = kc + 1.5 * atr10, kc - 1.5 * atr10
            if g["bb_ust"] is not None:
                ic = g["bb_ust"] < g["kc_ust"] and g["bb_alt"] > g["kc_alt"]
                self.sikisma = self.sikisma + 1 if ic else 0
                g["sikisma"] = self.sikisma
        # ATR% yüzdeliği (son 500 mum)
        g["atr_yuzdelik"] = None
        if g["atr_pct"] is not None:
            x = g["atr_pct"]
            self.atrp_pen.append(x); bisect.insort(self.atrp_sirali, x)
            if len(self.atrp_pen) > ATR_YUZDELIK_N:
                eski = self.atrp_pen.popleft(); del self.atrp_sirali[bisect.bisect_left(self.atrp_sirali, eski)]
            if len(self.atrp_pen) >= 100:
                g["atr_yuzdelik"] = bisect.bisect_left(self.atrp_sirali, x) / (len(self.atrp_sirali) - 1 or 1)
        # VWAP (UTC gün oturumu) ve bant uzaklığı
        gun = t // 86400
        if self.v2 and self.vw_son_t is not None and t > self.vw_son_t:
            d_ = t - self.vw_son_t; self.vw_tf = d_ if self.vw_tf is None else min(self.vw_tf, d_)
            if gun == self.vw_gun and d_ != self.vw_tf: self.vw_bosluk = True
        self.vw_son_t = t
        if gun != self.vw_gun:
            self.vw_gun, self.vw_pv, self.vw_v, self.vw_p2v, self.vw_bas = gun, 0.0, 0.0, 0.0, t
            self.vw_bosluk = False
        self.vw_pv += tp * v; self.vw_v += v; self.vw_p2v += tp * tp * v
        g["vwap"] = g["vwap_z"] = None
        if self.vw_v > 0:
            vw = self.vw_pv / self.vw_v; g["vwap"] = vw
            var = max(0.0, self.vw_p2v / self.vw_v - vw * vw); sd = math.sqrt(var)
            if t - self.vw_bas >= VWAP_EN_AZ_SN and sd > 0: g["vwap_z"] = (c - vw) / sd
            if self.v2 and (self.vw_bas % 86400 != 0 or self.vw_bosluk): g["vwap"] = g["vwap_z"] = None   # v2: oturum tam değil
        # OBV, MFI (14), CMF (20), RVOL (20)
        if self.onceki_c is not None: self.obv += v if c > self.onceki_c else -v if c < self.onceki_c else 0.0
        oe = self.obv_e.ekle(self.obv)
        v_ort = self.v20.ort if self.v20.dolu else None
        g["rvol"] = None if not v_ort else v / v_ort
        g["obv_egim"] = None if oe is None or not v_ort else (self.obv - oe) / (20 * v_ort)
        self.v20.ekle(v)
        if self.onceki_tp is not None:
            self.mfi_poz.append(tp * v if tp > self.onceki_tp else 0.0); self.mfi_neg.append(tp * v if tp < self.onceki_tp else 0.0)
        self.onceki_tp = tp
        g["mfi"] = None
        if len(self.mfi_poz) == 14:
            p, n = sum(self.mfi_poz), sum(self.mfi_neg)
            g["mfi"] = 50.0 if p + n == 0 else 100 * p / (p + n)
        mfv = 0.0 if h == l else ((c - l) - (h - c)) / (h - l) * v
        self.cmf_mfv.ekle(mfv); self.cmf_v.ekle(v)
        g["cmf"] = (self.cmf_mfv.top / self.cmf_v.top if self.cmf_v.top > 0 else 0.0) if self.cmf_v.dolu else None
        # Hacim profili (son 120 mum): POC ve değer alanı (%70)
        self.vp.append((tp, v, h, l))
        g["vp_konum"] = g["vp_alan"] = None
        if len(self.vp) == VP_N and atr:
            lo = min(x[3] for x in self.vp); hi = max(x[2] for x in self.vp)
            if hi > lo:
                kutu = [0.0] * VP_KUTU; gen = (hi - lo) / VP_KUTU
                for p, vv, _, _ in self.vp: kutu[min(VP_KUTU - 1, int((p - lo) / gen))] += vv
                top = sum(kutu)
                if top > 0:
                    i = max(range(VP_KUTU), key=kutu.__getitem__); a = b = i; s = kutu[i]
                    while s < 0.7 * top and (a > 0 or b < VP_KUTU - 1):
                        sol = kutu[a - 1] if a > 0 else -1.0; sag = kutu[b + 1] if b < VP_KUTU - 1 else -1.0
                        if sag >= sol: b += 1; s += sag
                        else: a -= 1; s += sol
                    poc = lo + (i + 0.5) * gen; va_alt, va_ust = lo + a * gen, lo + (b + 1) * gen
                    g["vp_konum"] = (c - poc) / atr
                    g["vp_alan"] = 1 if c > va_ust else -1 if c < va_alt else 0
        # CVD (gerçek taker alış/satış hacmi gerekir)
        if vb is None:
            self.cvd_ok = 0; self.delta3.clear(); self.hacim3.clear()
        else:
            dlt = 2 * vb - v; self.cvd += dlt; self.cvd_ok += 1; self.delta3.append(dlt); self.hacim3.append(v)
        g["cvd_oran"] = (sum(self.delta3) / sum(self.hacim3) if sum(self.hacim3) > 0 else 0.0) if len(self.delta3) == 3 else None
        g["cvd_bar"] = (self.delta3[-1] / v if v > 0 else 0.0) if vb is not None else None
        g["obi"] = obi                     # yalnızca canlı (emir defteri); backtestte None
        # Pivotlar (2 mum teyitli; geleceği görmez: pivot, 2 mum SONRA bilinir)
        self.piv.append((l, h, g["rsi"], self.say))
        g["yeni_dip"] = g["yeni_tepe"] = False
        if len(self.piv) == 5 and self.piv[2][2] is not None:
            orta = self.piv[2]
            if orta[0] < min(x[0] for i, x in enumerate(self.piv) if i != 2):
                self.piv_dip.append(orta); g["yeni_dip"] = True
            if orta[1] > max(x[1] for i, x in enumerate(self.piv) if i != 2):
                self.piv_tepe.append(orta); g["yeni_tepe"] = True
        g["piv_dip"] = tuple(self.piv_dip); g["piv_tepe"] = tuple(self.piv_tepe)
        self.kr.ekle(mum, g)                                   # 7.4 Kripton göstergeleri (aynı kapanmış mum, geleceği görmez)
        self.ek.ekle(mum, g)                                   # 8.0.1 havuz ek göstergeleri (77; x_ önekli; aynı kural)
        if self.v2:                                            # P1-FLAT: düz pencerede yön durumları (Supertrend, PSAR, …) bilgi taşımaz
            self.duz.append(h == l and (self.onceki_c is None or c == self.onceki_c))
            g["_v2_duz"] = len(self.duz) == DUZ_PENCERE and all(self.duz)
        self.onceki_c, self.onceki_h, self.onceki_l = c, h, l
        self.once, self.g = once, g
        return g

    def _psar(self, h, l):
        if self.onceki_h is None:
            return
        if self.psar is None:
            self.psar_yon = 1 if h >= self.onceki_h else -1
            self.psar = self.onceki_l if self.psar_yon == 1 else self.onceki_h
            self.psar_ep = h if self.psar_yon == 1 else l; self.psar_af = 0.02
            return
        p = self.psar + self.psar_af * (self.psar_ep - self.psar)
        if self.psar_yon == 1:
            p = min(p, self.onceki_l)
            if l < p:
                self.psar_yon, p, self.psar_ep, self.psar_af = -1, self.psar_ep, l, 0.02
            elif h > self.psar_ep:
                self.psar_ep = h; self.psar_af = min(0.2, self.psar_af + 0.02)
        else:
            p = max(p, self.onceki_h)
            if h > p:
                self.psar_yon, p, self.psar_ep, self.psar_af = 1, self.psar_ep, h, 0.02
            elif l < self.psar_ep:
                self.psar_ep = l; self.psar_af = min(0.2, self.psar_af + 0.02)
        self.psar = p


# ---------------------------------------------------------------------- puan motoru bileşenleri
def _ort(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def bilesenler(g):
    """Sekiz bileşen. Yönlü olanlar [-1, 1] (artı = yukarı lehine), kalite olanlar [0, 1]. Her yönlü bileşen BİR bilgi ailesinin
    ortalamasıdır (aynı ailedeki göstergeler tek kanıt). Verisi olmayan bileşen None (puana girmez)."""
    c, atr = g["c"], g["atr"]
    trend = _ort([
        g["serit"], None if g["ema9_21"] is None else _isaret(g["ema9_21"]),
        None if g["ema50"] is None else _isaret(c - g["ema50"]),
        None if g["ema200"] is None or g["ema50"] is None else _isaret(g["ema50"] - g["ema200"]),
        g["st_yon"], g["ichi_konum"], g["psar_yon"]])
    if trend is not None and g["adx"] is not None and g["pdi"] is not None:
        trend = trend * (0.5 + 0.5 * _kirp((g["adx"] - 15) / 25, 0, 1))      # zayıf trendde (ADX düşük) trend kanıtı yarıya iner
    mom = _ort([
        None if g["rsi"] is None else _kirp((g["rsi"] - 50) / 25),
        None if g["srsi_k"] is None else _kirp((g["srsi_k"] - 50) / 50),
        None if g["stoch_k"] is None else _kirp((g["stoch_k"] - 50) / 50),
        None if g["cci"] is None else _kirp(g["cci"] / 200),
        None if g["wr"] is None else _kirp((g["wr"] + 50) / 50),
        None if g["macd_hist"] is None or not atr else _kirp(g["macd_hist"] / (0.25 * atr)),
        None if g["mom"] is None else _kirp(g["mom"] / 3),
        None if g["roc"] is None or not g["atr_pct"] else _kirp(g["roc"] / (3 * g["atr_pct"]))])
    yon_bar = _isaret(c - g["o"])
    hacim = _ort([
        None if g["obv_egim"] is None else _kirp(g["obv_egim"] * 5),
        None if g["cmf"] is None else _kirp(g["cmf"] * 4),
        None if g["mfi"] is None else _kirp((g["mfi"] - 50) / 30),
        None if g["rvol"] is None else yon_bar * _kirp((g["rvol"] - 1) / 2, 0, 1)])
    akis = _ort([None if g["cvd_oran"] is None else _kirp(g["cvd_oran"] * 4)])
    yapi = _ort([
        None if g["dc_ust"] is None or g["dc_ust"] == g["dc_alt"] else _kirp(2 * (c - g["dc_alt"]) / (g["dc_ust"] - g["dc_alt"]) - 1),
        None if g["vwap_z"] is None else _kirp(g["vwap_z"] / 2),
        None if g["vp_konum"] is None else _kirp(g["vp_konum"] / 3)])
    # volatilite uygunluğu: çok düşük oynaklıkta (beraberlik / gürültü) ve aşırı oynaklıkta (haber) düşük
    q = g["atr_yuzdelik"]
    vol = None if q is None else (min(1.0, q / 0.2) if q < 0.2 else 1.0 if q <= 0.9 else max(0.3, 1 - (q - 0.9) * 7))
    hazir = sum(1 for x in (trend, mom, hacim, yapi) if x is not None) / 4
    return dict(trend=trend, momentum=mom, hacim=hacim, akis=akis, yapi=yapi, volatilite=vol, veri=hazir)


AGIRLIK = dict(trend=0.25, momentum=0.20, hacim=0.15, akis=0.15, yapi=0.25)


def sinyal_skoru(b, yon):
    """0–100 sinyal skoru (yön için). KAZANMA OLASILIĞI DEĞİLDİR: yalnızca göstergelerin o yönü ne kadar desteklediğini ölçer.
    Gerçek kazanma olasılığı yalnızca örneklem dışı kalibrasyonla (karne) gösterilir."""
    pay = payda = 0.0
    for k, w in AGIRLIK.items():
        x = b.get(k)
        if x is None: continue
        pay += w * (1 + yon * x) / 2; payda += w
    if payda == 0: return None
    kalite = (b["volatilite"] if b.get("volatilite") is not None else 0.5) ** 0.5 * (b.get("veri") or 0) ** 0.5
    return round(100 * pay / payda * kalite, 1)


def aile_teyidi(b, yon, esik=0.2):
    """Yönü destekleyen BAĞIMSIZ bilgi ailesi sayısı (aynı aileden birden çok gösterge tek sayılır)."""
    return sum(1 for k in AGIRLIK if b.get(k) is not None and yon * b[k] >= esik)


def rejim(g):
    """Piyasa rejimi: yuksek_oynaklik (ATR% son 500 mumun %90 üstü) > yukselen/dusen_trend (ADX ≥ 25 ve EMA50 eğimi) > yatay."""
    if g["atr_yuzdelik"] is not None and g["atr_yuzdelik"] >= 0.9: return "yuksek_oynaklik"
    if g["adx"] is not None and g["adx"] >= 25 and g["pdi"] is not None:
        return "yukselen_trend" if g["pdi"] > g["mdi"] else "dusen_trend"
    return "yatay" if g["adx"] is not None else None


REJIMLER = ("yukselen_trend", "dusen_trend", "yatay", "yuksek_oynaklik")
REJIM_AD = dict(yukselen_trend="Yükselen trend", dusen_trend="Düşen trend", yatay="Yatay", yuksek_oynaklik="Yüksek oynaklık")


def ozet_degerler(g):
    """İşlem kaydına yazılacak gösterge değerleri (yuvarlanmış; None olanlar yazılmaz)."""
    anahtar = ("rsi", "srsi_k", "stoch_k", "macd_hist", "cci", "wr", "roc", "mom", "adx", "pdi", "mdi", "st_yon", "ichi_konum",
               "psar_yon", "serit", "bb_pctb", "bb_gen", "atr_pct", "vwap_z", "obv_egim", "mfi", "cmf", "rvol", "vp_konum",
               "cvd_oran", "obi", "sikisma") + KRIPTON_OZET
    out = {}
    for k in anahtar:
        x = g.get(k)
        if x is None: continue
        out[k] = round(x, 4) if isinstance(x, float) else x
    for k in ("ema9", "ema21", "ema50", "ema100", "ema200", "vwap", "hma"):
        if g.get(k) is not None: out[k] = round(g[k], 6)
    return out
