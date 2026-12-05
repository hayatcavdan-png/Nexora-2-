"""7.4 Kripton Gösterge Zekâsı (Scalping Master Robot). TAMAMEN PAPER; yalnızca standart kütüphane, artımlı (her mumda O(pencere)).

Kaynak: Kripton Gezegeni YouTube kanalının herkese açık video sayfaları (başlık, açıklama, "İndikatör İsmi" satırı, bölüm başlıkları)
ve TradingView'daki herkese açık gösterge sayfalarının yayımlanmış açıklamaları. Ücretli üyelik, VIP / "Katıl" içerikleri ve kapalı
kaynak (korumalı, davetli) kodlar KULLANILMAZ; erişim kısıtları aşılmaz. Göstergeler yayımlanmış formüllerinden yeniden yazılmıştır.

Geleceği görmeme / yeniden çizmeme kuralları:
  - Her değer YALNIZCA kapanmış mumlardan ve geçmişten hesaplanır (Pine'daki `x[i]` geçmiş indeksleri gibi). Pivot/ZigZag,
    `request.security(..., lookahead_on)` ve merkezlenmiş pencere KULLANILMAZ. Bkz. tests/test_scalp_kripton.py (önek testi).
  - Heikin Ashi yalnızca SİNYAL üretir; giriş ve vade her zaman gerçek fiyattır (HA fiyatıyla dolum sahte sonuç verir).
  - Videoda söylenip açıklamada yazmayan parametreler bilinmez: göstergenin yayımlanmış varsayılanı kullanılır ve adında belirtilir.
Videolardaki başarı iddiaları doğru kabul edilmez; laboratuvarda bağımsız test edilir (scalp_lab_kripton.py).
"""
import math
from collections import deque

# kod, ad (ayarlarıyla), aile, gereken veri, kaynak / erişim notu
KRIPTON_GOSTERGELER = (
    ("heikin_ashi", "Heikin Ashi mumları (yalnız sinyal)", "trend", "OHLC", "standart formül"),
    ("wavetrend", "WaveTrend [LazyBear] (10, 21; ±53)", "momentum", "OHLC", "açık kaynak, yayımlanmış formül"),
    ("squeeze_mom", "Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5)", "volatilite", "OHLC", "açık kaynak, yayımlanmış formül"),
    ("qqe", "QQE (RSI 14, 5, 4,238)", "momentum", "kapanış", "yayımlanmış formül"),
    ("qqe_mod", "QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3)", "momentum", "kapanış", "açık kaynak, yayımlanmış formül"),
    ("swma_atr", "Sine-Weighted MA ATR (20; ATR 14 × 1,0)", "trend", "OHLC", "açık kaynak (InvestorUnknown); varsayılanlar açıklamada yok"),
    ("ssl", "SSL Channel (10)", "trend", "OHLC", "açık kaynak, yayımlanmış formül"),
    ("ssl_hibrit", "SSL Hybrid — SSL1 (HMA 60)", "trend", "OHLC", "açık kaynak; yalnızca SSL1 bileşeni"),
    ("range_filter", "Range Filter (100, 3)", "trend", "kapanış", "açık kaynak, yayımlanmış formül"),
    ("twin_range", "Twin Range Filter (27 × 1,6 · 55 × 2)", "trend", "kapanış", "açık kaynak, yayımlanmış formül"),
    ("trend_guc_endeksi", "Trend Strength Index (14)", "trend_guc", "kapanış", "TradingView yerleşik; kapanış–zaman korelasyonu"),
    ("chandelier", "Chandelier Exit (22, 3, kapanış)", "volatilite", "OHLC", "açık kaynak, yayımlanmış formül"),
    ("halftrend", "HalfTrend (2, 2)", "trend", "OHLC", "açık kaynak, yayımlanmış formül"),
    ("zl_macd", "Zero Lag MACD (12, 26, 9)", "momentum", "kapanış", "yayımlanmış formül"),
    ("connors_rsi", "Connors RSI (3, 2, 100)", "momentum", "kapanış", "yayımlanmış formül"),
    ("ema100", "EMA 100", "trend", "kapanış", "standart"),
    ("rsi7", "RSI (7)", "momentum", "kapanış", "çift RSI için hızlı RSI; periyot varsayım"),
)
KRIPTON_AD = {k: a for k, a, *_ in KRIPTON_GOSTERGELER}
KRIPTON_AILE = {k: f for k, _, f, *_ in KRIPTON_GOSTERGELER}
SWMA_N, SWMA_ATR_N, SWMA_CARPAN = 20, 14, 1.0
WT_N1, WT_N2, WT_ASIRI = 10, 21, 53.0
SQZ_N, SQZ_KC = 20, 1.5


class _Ema:
    """TradingView ta.ema / ta.rma ile aynı: ilk n değerin basit ortalamasıyla başlar."""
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


class _Wma:
    """ta.wma, O(1): pay = Σ i·x_i (en yeni n ağırlık). Kayan nokta birikmesin diye 1000 eklemede bir baştan hesaplanır."""
    __slots__ = ("n", "d", "s", "pay", "say")

    def __init__(self, n):
        self.n, self.d, self.s, self.pay, self.say = n, deque(maxlen=n), 0.0, 0.0, 0

    def ekle(self, x):
        if len(self.d) == self.n:
            self.pay += self.n * x - self.s; self.s += x - self.d[0]
        else:
            self.pay += (len(self.d) + 1) * x; self.s += x
        self.d.append(x); self.say += 1
        if self.say % 1000 == 0:
            self.s = math.fsum(self.d); self.pay = math.fsum(i * v for i, v in enumerate(self.d, 1))
        return self.pay / (self.n * (self.n + 1) / 2) if len(self.d) == self.n else None


class _Hma:
    """ta.hma(x, n) = WMA(2·WMA(x, n/2) − WMA(x, n), ⌊√n⌋)."""

    def __init__(self, n):
        self.a, self.b, self.c = _Wma(n // 2), _Wma(n), _Wma(int(math.sqrt(n)))

    def ekle(self, x):
        a, b = self.a.ekle(x), self.b.ekle(x)
        return None if b is None else self.c.ekle(2 * a - b)


class _Rsi:
    """ta.rsi (Wilder)."""

    def __init__(self, n):
        self.k, self.l, self.once = _Ema(n, True), _Ema(n, True), None

    def ekle(self, x):
        out = None
        if self.once is not None:
            d = x - self.once
            ak, al = self.k.ekle(max(d, 0.0)), self.l.ekle(max(-d, 0.0))
            if ak is not None: out = (100.0 if ak > 0 else 50.0) if al == 0 else 100 - 100 / (1 + ak / al)
        self.once = x
        return out


def _kesti(a, a_once):
    """ta.cross(x, y): x − y farkının işareti bu mumda değişti (a = x − y, a_once = bir önceki mumdaki fark)."""
    return (a > 0 and a_once <= 0) or (a < 0 and a_once >= 0)


def _linreg_son(ys):
    """ta.linreg(y, n, 0): en küçük kareler doğrusunun SON mumdaki değeri (ys eskiden yeniye)."""
    n = len(ys); sx = n * (n - 1) / 2; sxx = (n - 1) * n * (2 * n - 1) / 6
    sy = sum(ys); sxy = sum(i * y for i, y in enumerate(ys))
    payda = n * sxx - sx * sx
    egim = (n * sxy - sx * sy) / payda if payda else 0.0
    return (sy - egim * sx) / n + egim * (n - 1)


def sinus_agirliklari(n):
    """Sine-Weighted MA ağırlıkları: w_i = sin(π(i+1)/n), i = 0 (en yeni) … n−1; toplam 1."""
    w = [math.sin(math.pi * (i + 1) / n) for i in range(n)]
    s = sum(w)
    return [x / s for x in w]


class _Qqe:
    """QQE: RsiMa = EMA(RSI(n), sf); bant = RsiMa ∓ EMA(EMA(|ΔRsiMa|, 2n−1), 2n−1) × k; yön, RsiMa önceki bandı kesince değişir."""

    def __init__(self, n, sf, k):
        self.rsi = _Rsi(n); self.ma = _Ema(sf); self.a1 = _Ema(2 * n - 1); self.a2 = _Ema(2 * n - 1); self.k = k
        self.rm = deque(maxlen=2); self.lb = deque(maxlen=2); self.sb = deque(maxlen=2); self.yon = 1

    def ekle(self, c):
        """Dönüş: (RsiMa, takip çizgisi, yön) ya da None."""
        r = self.rsi.ekle(c)
        if r is None: return None
        rm = self.ma.ekle(r)
        if rm is None: return None
        once = self.rm[-1] if self.rm else None
        self.rm.append(rm)
        if once is None: return None
        a1 = self.a1.ekle(abs(once - rm))
        dar = None if a1 is None else self.a2.ekle(a1)
        if dar is None: return None
        dar *= self.k
        lb1 = self.lb[-1] if self.lb else None; sb1 = self.sb[-1] if self.sb else None
        lb = max(lb1, rm - dar) if (lb1 is not None and once > lb1 and rm > lb1) else rm - dar
        sb = min(sb1, rm + dar) if (sb1 is not None and once < sb1 and rm < sb1) else rm + dar
        if len(self.sb) == 2:
            if _kesti(rm - self.sb[-1], once - self.sb[-2]): self.yon = 1
            elif _kesti(self.lb[-1] - rm, self.lb[-2] - once): self.yon = -1
        self.lb.append(lb); self.sb.append(sb)
        return rm, (lb if self.yon == 1 else sb), self.yon


class _MenzilSuzgeci:
    """Range Filter / Twin Range Filter ortak çekirdeği. aralik = ort(EMA(EMA(|Δx|, t), 2t−1) × m); süzgeç, x'i aralık kadar geriden izler.
    Al sinyali: koşul ilk kez yukarı döndüğünde (CondIni −1 → 1), sat tersi."""

    def __init__(self, ayarlar):
        self.e = [(_Ema(t), _Ema(2 * t - 1), m) for t, m in ayarlar]
        self.once_x = None; self.filt = None; self.yukari = self.asagi = 0; self.kosul = 0

    def ekle(self, x):
        """Dönüş: (süzgeç, durum −1/0/1, sinyal −1/0/1) ya da None."""
        rs = []
        if self.once_x is not None:
            for a, b, m in self.e:
                v = a.ekle(abs(x - self.once_x)); w = None if v is None else b.ekle(v)
                rs.append(None if w is None else w * m)
        once_x, self.once_x = self.once_x, x
        if not rs or any(r is None for r in rs): return None
        r = sum(rs) / len(rs)
        f1 = self.filt if self.filt is not None else 0.0
        f = (f1 if x - r < f1 else x - r) if x > f1 else (f1 if x + r > f1 else x + r)
        if self.filt is not None:
            if f > self.filt: self.yukari += 1; self.asagi = 0
            elif f < self.filt: self.asagi += 1; self.yukari = 0
        self.filt = f
        uzun = x > f and self.yukari > 0 and x != once_x
        kisa = x < f and self.asagi > 0 and x != once_x
        once_k = self.kosul
        if uzun: self.kosul = 1
        elif kisa: self.kosul = -1
        sinyal = 1 if (uzun and once_k == -1) else -1 if (kisa and once_k == 1) else 0
        return f, self.kosul, sinyal


class KriptonGostergeleri:
    """Kripton kataloğundaki ek göstergeler. Ana Gostergeler sınıfı her kapanmış mumda ekle(mum, g) çağırır; değerler g'ye yazılır."""

    def __init__(self, surum="8.0.1"):
        self.v2 = surum >= "8.0.2"                             # v2: Connors yüzde sırasında eşitler yarım sayılır
        self.onceki = None                                     # (o, h, l, c)
        self.ha_o = self.ha_c = None; self.ha_seri = 0; self.ha_renk = 0
        self.wt_esa, self.wt_d, self.wt_tci = _Ema(WT_N1), _Ema(WT_N1), _Ema(WT_N2); self.wt1_pen = deque(maxlen=4)
        self.sq_c = deque(maxlen=SQZ_N); self.sq_tr = deque(maxlen=SQZ_N); self.sq_h = deque(maxlen=SQZ_N); self.sq_l = deque(maxlen=SQZ_N)
        self.sq_y = deque(maxlen=SQZ_N); self.sq_on = 0
        self.qqe = _Qqe(14, 5, 4.238)
        self.qm1, self.qm2 = _Qqe(6, 5, 3.0), _Qqe(6, 5, 1.61); self.qm_pen = deque(maxlen=50)
        self.sw_w = sinus_agirliklari(SWMA_N); self.sw_c = deque(maxlen=SWMA_N); self.sw_atr = _Ema(SWMA_ATR_N, True)
        self.sw_sinyal = 0; self.sw_once = None
        self.ssl_h, self.ssl_l = deque(maxlen=10), deque(maxlen=10); self.ssl_yon = 0
        self.sh_h, self.sh_l = _Hma(60), _Hma(60); self.sh_yon = 0
        self.rf = _MenzilSuzgeci([(100, 3.0)]); self.trf = _MenzilSuzgeci([(27, 1.6), (55, 2.0)])
        self.tsi_c = deque(maxlen=14); self.tsi_i = 0
        self.ce_atr = _Ema(22, True); self.ce_c = deque(maxlen=22); self.ce_l = self.ce_s = None; self.ce_yon = 1
        self.ht_atr = _Ema(100, True); self.ht_h, self.ht_l = deque(maxlen=2), deque(maxlen=2)
        self.ht_trend = 0; self.ht_sonraki = 0; self.ht_maxlow = self.ht_minhigh = None
        self.zl = [_Ema(12), _Ema(12), _Ema(26), _Ema(26), _Ema(9), _Ema(9)]
        self.cr_rsi = _Rsi(3); self.cr_seri = 0; self.cr_srsi = _Rsi(2); self.cr_roc = deque(maxlen=101)
        self.e100 = _Ema(100); self.rsi7 = _Rsi(7); self.hma_once = None

    def ekle(self, mum, g):
        t, o, h, l, c, v, vb = mum
        pc = self.onceki[3] if self.onceki else None
        tr = h - l if pc is None else max(h - l, abs(h - pc), abs(l - pc))
        # --- Heikin Ashi (yalnız sinyal; işlem fiyatı değildir)
        ha_c = (o + h + l + c) / 4
        ha_o = (o + c) / 2 if self.ha_o is None else (self.ha_o + self.ha_c) / 2
        ha_h, ha_l = max(h, ha_o, ha_c), min(l, ha_o, ha_c)
        renk = 1 if ha_c > ha_o else -1 if ha_c < ha_o else 0
        self.ha_seri = self.ha_seri + 1 if (renk != 0 and renk == self.ha_renk) else (1 if renk else 0)
        self.ha_renk = renk; self.ha_o, self.ha_c = ha_o, ha_c
        g.update(ha_renk=renk, ha_seri=self.ha_seri,
                 ha_fitilsiz=(renk > 0 and ha_l >= min(ha_o, ha_c)) or (renk < 0 and ha_h <= max(ha_o, ha_c)))
        # --- WaveTrend [LazyBear]: ap = hlc3; esa = EMA(ap, 10); d = EMA(|ap − esa|, 10); ci = (ap − esa) / (0,015·d)
        ap = (h + l + c) / 3
        esa = self.wt_esa.ekle(ap)
        g["wt1"] = g["wt2"] = None
        d = None if esa is None else self.wt_d.ekle(abs(ap - esa))
        if d is not None:
            wt1 = self.wt_tci.ekle(0.0 if d == 0 else (ap - esa) / (0.015 * d))
            if wt1 is not None:
                self.wt1_pen.append(wt1); g["wt1"] = wt1
                if len(self.wt1_pen) == 4: g["wt2"] = sum(self.wt1_pen) / 4
        # --- Squeeze Momentum [LazyBear]: BB sapması yayımlanmış koddaki gibi KC çarpanıyla (1,5); KC aralığı gerçek aralık ortalaması
        self.sq_c.append(c); self.sq_tr.append(tr); self.sq_h.append(h); self.sq_l.append(l)
        g["sqz_val"] = g["sqz_sayi"] = None
        if len(self.sq_c) == SQZ_N:
            ort = sum(self.sq_c) / SQZ_N
            sd = math.sqrt(max(0.0, sum((x - ort) ** 2 for x in self.sq_c) / SQZ_N))
            ic = SQZ_KC * sd < (sum(self.sq_tr) / SQZ_N) * SQZ_KC
            self.sq_on = self.sq_on + 1 if ic else 0
            self.sq_y.append(c - ((max(self.sq_h) + min(self.sq_l)) / 2 + ort) / 2)
            g["sqz_sayi"] = self.sq_on
            if len(self.sq_y) == SQZ_N: g["sqz_val"] = _linreg_son(list(self.sq_y))
        # --- QQE (14, 5, 4,238)
        q = self.qqe.ekle(c)
        g["qqe_rsima"], g["qqe_cizgi"], g["qqe_yon"] = q if q else (None, None, None)
        # --- QQE MOD [Mihkel00]: iki QQE + birincinin takip çizgisi üzerinde BB (50, 0,35); mavi/kırmızı çubuk
        q1, q2 = self.qm1.ekle(c), self.qm2.ekle(c)
        g["qqemod"] = None
        if q1:
            self.qm_pen.append(q1[1] - 50)
            if q2 and len(self.qm_pen) == 50:
                b = sum(self.qm_pen) / 50; s = 0.35 * math.sqrt(max(0.0, sum((x - b) ** 2 for x in self.qm_pen) / 50))
                yesil = q2[0] - 50 > 3 and q1[0] - 50 > b + s
                kirmizi = q2[0] - 50 < -3 and q1[0] - 50 < b - s
                g["qqemod"] = 1 if yesil else -1 if kirmizi else 0
        # --- Sine-Weighted MA ATR [InvestorUnknown]: ağırlık sin(π(i+1)/n) (normalleştirilmiş) × kapanış[i] — yazarın sayfadaki
        #     Pine örneğiyle aynı. ATR: normal (Wilder) ATR; yazarın sinüs ağırlıklı ATR seçeneği ve varsayılanları sayfada yok.
        self.sw_c.append(c)
        atr = self.sw_atr.ekle(tr)
        g["swma_sinyal"] = None
        if len(self.sw_c) == SWMA_N and atr is not None:
            sw = sum(w * x for w, x in zip(self.sw_w, reversed(self.sw_c)))
            ust, alt = sw + atr * SWMA_CARPAN, sw - atr * SWMA_CARPAN
            if self.sw_once is not None:
                pc_, pu, pa = self.sw_once
                if pc_ <= pu and c > ust: self.sw_sinyal = 1
                if pc_ >= pa and c < alt: self.sw_sinyal = -1
            self.sw_once = (c, ust, alt)
            g["swma_sinyal"] = self.sw_sinyal
        # --- SSL Channel (10): Hlv = kapanış SMA(yüksek) üstünde 1, SMA(düşük) altında −1, aksi önceki
        self.ssl_h.append(h); self.ssl_l.append(l)
        if len(self.ssl_h) == 10:
            if c > sum(self.ssl_h) / 10: self.ssl_yon = 1
            elif c < sum(self.ssl_l) / 10: self.ssl_yon = -1
        g["ssl_yon"] = self.ssl_yon or None
        # --- SSL Hybrid SSL1 (HMA 60)
        hh, hl = self.sh_h.ekle(h), self.sh_l.ekle(l)
        if hh is not None and hl is not None:
            if c > hh: self.sh_yon = 1
            elif c < hl: self.sh_yon = -1
        g["sslh_yon"] = self.sh_yon or None
        # --- Range Filter (100, 3) ve Twin Range Filter (27 × 1,6; 55 × 2)
        r = self.rf.ekle(c); g["rf_durum"], g["rf_sinyal"] = (r[1] or None, r[2]) if r else (None, None)
        r = self.trf.ekle(c); g["trf_durum"], g["trf_sinyal"] = (r[1] or None, r[2]) if r else (None, None)
        # --- Trend Strength Index (14) = korelasyon(kapanış, mum sırası)
        self.tsi_c.append(c); self.tsi_i += 1
        g["tsi"] = None
        if len(self.tsi_c) == 14:
            ys = list(self.tsi_c); my = sum(ys) / 14; mx = 6.5
            sxy = sum((i - mx) * (y - my) for i, y in enumerate(ys)); syy = sum((y - my) ** 2 for y in ys)
            g["tsi"] = 0.0 if syy == 0 else sxy / math.sqrt(227.5 * syy)          # Σ(i − 6,5)² = 227,5
        # --- Chandelier Exit (22, 3, kapanış): uzun stop = en yüksek kapanış − 3·ATR; kısa stop = en düşük kapanış + 3·ATR
        self.ce_c.append(c)
        a22 = self.ce_atr.ekle(tr)
        g["ce_yon"] = g["ce_sinyal"] = None
        if a22 is not None and len(self.ce_c) == 22:
            ls, ss = max(self.ce_c) - 3 * a22, min(self.ce_c) + 3 * a22
            lp = self.ce_l if self.ce_l is not None else ls; sp = self.ce_s if self.ce_s is not None else ss
            if pc is not None and pc > lp: ls = max(ls, lp)
            if pc is not None and pc < sp: ss = min(ss, sp)
            once_yon = self.ce_yon
            if c > sp: self.ce_yon = 1
            elif c < lp: self.ce_yon = -1
            self.ce_l, self.ce_s = ls, ss
            g["ce_yon"] = self.ce_yon; g["ce_sinyal"] = self.ce_yon if self.ce_yon != once_yon else 0
        # --- HalfTrend (2, 2): yön değişimi (0 = yukarı, 1 = aşağı) yalnızca kapanmış mumlarla
        self.ht_atr.ekle(tr)
        g["ht_yon"] = g["ht_sinyal"] = None
        self.ht_h.append(h); self.ht_l.append(l)
        if len(self.ht_h) == 2 and self.onceki is not None:
            yuksek, dusuk = max(self.ht_h), min(self.ht_l)
            hma, lma = sum(self.ht_h) / 2, sum(self.ht_l) / 2
            if self.ht_maxlow is None: self.ht_maxlow, self.ht_minhigh = self.onceki[2], self.onceki[1]
            once_t = self.ht_trend
            if self.ht_sonraki == 1:
                self.ht_maxlow = max(dusuk, self.ht_maxlow)
                if hma < self.ht_maxlow and c < self.onceki[2]:
                    self.ht_trend, self.ht_sonraki, self.ht_minhigh = 1, 0, yuksek
            else:
                self.ht_minhigh = min(yuksek, self.ht_minhigh)
                if lma > self.ht_minhigh and c > self.onceki[1]:
                    self.ht_trend, self.ht_sonraki, self.ht_maxlow = 0, 1, dusuk
            if self.ht_atr.v is not None:
                y = 1 if self.ht_trend == 0 else -1
                g["ht_yon"] = y; g["ht_sinyal"] = y if self.ht_trend != once_t else 0
        # --- Zero Lag MACD (12, 26, 9): ZLEMA = 2·EMA − EMA(EMA); sinyal de sıfır gecikmeli
        a1 = self.zl[0].ekle(c); a2 = None if a1 is None else self.zl[1].ekle(a1)
        b1 = self.zl[2].ekle(c); b2 = None if b1 is None else self.zl[3].ekle(b1)
        g["zlmacd"] = g["zlmacd_sinyal"] = None
        if a2 is not None and b2 is not None:
            m = (2 * a1 - a2) - (2 * b1 - b2)
            s1 = self.zl[4].ekle(m); s2 = None if s1 is None else self.zl[5].ekle(s1)
            g["zlmacd"] = m
            if s2 is not None: g["zlmacd_sinyal"] = 2 * s1 - s2
        # --- Connors RSI (3, 2, 100) = (RSI(3) + RSI(seri, 2) + yüzde sıra(ROC 1, 100)) / 3
        r3 = self.cr_rsi.ekle(c)
        if pc is not None:
            self.cr_seri = (self.cr_seri + 1 if self.cr_seri > 0 else 1) if c > pc else (self.cr_seri - 1 if self.cr_seri < 0 else -1) if c < pc else 0
            self.cr_roc.append(100 * (c / pc - 1) if pc else 0.0)
        rs = self.cr_srsi.ekle(self.cr_seri)
        g["crsi"] = None
        if r3 is not None and rs is not None and len(self.cr_roc) == 101:
            x = self.cr_roc[-1]
            pr = 100 * sum(1 for y in list(self.cr_roc)[:-1] if y <= x) / 100
            if self.v2: pr = sum(1.0 if y < x else 0.5 if y == x else 0.0 for y in list(self.cr_roc)[:-1])
            g["crsi"] = (r3 + rs + pr) / 3
        g["ema100"] = self.e100.ekle(c)
        g["rsi7"] = self.rsi7.ekle(c)
        hm = g.get("hma")                                     # Hull MA (21) ana kütüphanede hesaplanır; burada yalnızca eğimi
        g["hma_egim"] = None if hm is None or self.hma_once is None else _isaret(hm - self.hma_once)
        self.hma_once = hm
        self.onceki = (o, h, l, c)
        return g


KRIPTON_OZET = ("hma_egim", "ha_renk", "ha_seri", "wt1", "wt2", "sqz_val", "sqz_sayi", "qqe_rsima", "qqe_yon", "qqemod", "swma_sinyal", "ssl_yon",
                "sslh_yon", "rf_durum", "trf_durum", "tsi", "ce_yon", "ht_yon", "zlmacd", "crsi", "rsi7")


# ====================================================================== atomlar: göstergelerin tek başına sinyalleri
# OLAY: zamanlamayı verir (kesişim / yön değişimi), −1/0/+1. DURUM: yön süzgeci, −1/0/+1. KALİTE: yönsüz süzgeç, True/False.
# Her atom yalnızca bu mumun (g) ve bir önceki mumun (o) anlık görüntüsünü kullanır: geleceği görmez.
def _v(g, *k):
    return all(g.get(x) is not None for x in k)


def _isaret(x):
    return (x > 0) - (x < 0)


def _kesisim(g, o, a, b):
    """a, b'yi yukarı kesti +1, aşağı kesti −1 (b sayı ya da anahtar)."""
    if o is None or not _v(g, a) or not _v(o, a): return 0
    gb = g[b] if isinstance(b, str) else b; ob = o[b] if isinstance(b, str) else b
    if gb is None or ob is None: return 0
    if o[a] <= ob and g[a] > gb: return 1
    if o[a] >= ob and g[a] < gb: return -1
    return 0


def _donus(g, o, k):
    """Yön alanı k değişti: yeni yön (±1), değişmediyse 0."""
    if o is None or not _v(g, k) or not _v(o, k) or g[k] == o[k] or g[k] == 0: return 0
    return 1 if g[k] > 0 else -1


def _bolge_kesisim(g, o, a, alt, ust):
    """a, alt seviyeyi yukarı keserse +1 (aşırı satımdan çıkış), üst seviyeyi aşağı keserse −1."""
    if o is None or not _v(g, a) or not _v(o, a): return 0
    if o[a] < alt <= g[a]: return 1
    if o[a] > ust >= g[a]: return -1
    return 0


def _srsi(g, o):
    if o is None or not _v(g, "srsi_k", "srsi_d") or not _v(o, "srsi_k", "srsi_d"): return 0
    if o["srsi_k"] <= o["srsi_d"] and g["srsi_k"] > g["srsi_d"] and o["srsi_k"] < 20: return 1
    if o["srsi_k"] >= o["srsi_d"] and g["srsi_k"] < g["srsi_d"] and o["srsi_k"] > 80: return -1
    return 0


def _wt(g, o):
    x = _kesisim(g, o, "wt1", "wt2")
    if x > 0 and g["wt1"] < -WT_ASIRI: return 1
    if x < 0 and g["wt1"] > WT_ASIRI: return -1
    return 0


def _bb_donus(g, o):
    if o is None or not _v(g, "bb_alt", "bb_ust") or not _v(o, "bb_alt", "bb_ust"): return 0
    if o["c"] < o["bb_alt"] and g["c"] > g["bb_alt"]: return 1
    if o["c"] > o["bb_ust"] and g["c"] < g["bb_ust"]: return -1
    return 0


def _yeni(g, o, k):
    """Durum alanı (±1/0) bu mumda bu değere YENİ geçti."""
    if not _v(g, k) or g[k] == 0: return 0
    return g[k] if (o is None or o.get(k) != g[k]) else 0


OLAYLAR = dict(   # kod: (ad, gösterge kodları, fonksiyon)
    srsi=("Stokastik RSI K/D kesişimi (20 / 80 bölgesinden)", ("stochrsi",), _srsi),
    macd=("MACD sinyal kesişimi", ("macd",), lambda g, o: _kesisim(g, o, "macd_hist", 0.0)),
    zlmacd=("Zero Lag MACD sinyal kesişimi", ("zl_macd",), lambda g, o: _kesisim(g, o, "zlmacd", "zlmacd_sinyal")),
    st=("Supertrend yön değişimi", ("supertrend",), lambda g, o: _donus(g, o, "st_yon")),
    ha=("Heikin Ashi renk değişimi", ("heikin_ashi",), lambda g, o: _donus(g, o, "ha_renk")),
    wt=("WaveTrend kesişimi (±53 bölgesinde)", ("wavetrend",), _wt),
    qqe=("QQE yön değişimi", ("qqe",), lambda g, o: _donus(g, o, "qqe_yon")),
    qqemod=("QQE MOD mavi / kırmızı çubuk başladı", ("qqe_mod",), lambda g, o: _yeni(g, o, "qqemod")),
    sqz=("Squeeze Momentum sıfır kesişimi", ("squeeze_mom",), lambda g, o: _kesisim(g, o, "sqz_val", 0.0)),
    swma=("Sine-Weighted MA ATR bant kırılımı", ("swma_atr",), lambda g, o: _donus(g, o, "swma_sinyal")),
    ssl=("SSL Channel yön değişimi", ("ssl",), lambda g, o: _donus(g, o, "ssl_yon")),
    sslh=("SSL Hybrid SSL1 yön değişimi", ("ssl_hibrit",), lambda g, o: _donus(g, o, "sslh_yon")),
    rf=("Range Filter al / sat sinyali", ("range_filter",), lambda g, o: g.get("rf_sinyal") or 0),
    trf=("Twin Range Filter al / sat sinyali", ("twin_range",), lambda g, o: g.get("trf_sinyal") or 0),
    ce=("Chandelier Exit al / sat sinyali", ("chandelier",), lambda g, o: g.get("ce_sinyal") or 0),
    ht=("HalfTrend al / sat sinyali", ("halftrend",), lambda g, o: g.get("ht_sinyal") or 0),
    rsi=("RSI 30 / 70 bölgesinden çıkış", ("rsi",), lambda g, o: _bolge_kesisim(g, o, "rsi", 30, 70)),
    rsi2=("Çift RSI kesişimi (RSI 7 / RSI 14)", ("rsi7", "rsi"), lambda g, o: _kesisim(g, o, "rsi7", "rsi")),
    cci=("CCI ±100 bölgesinden çıkış", ("cci",), lambda g, o: _bolge_kesisim(g, o, "cci", -100, 100)),
    wr=("Williams %R −80 / −20 bölgesinden çıkış", ("williams",), lambda g, o: _bolge_kesisim(g, o, "wr", -80, -20)),
    bb=("Bollinger bandına geri dönüş", ("bollinger",), _bb_donus),
    ichi=("Ichimoku Tenkan / Kijun kesişimi", ("ichimoku",), lambda g, o: _donus(g, o, "ichi_tk")),
    hma=("Hull MA eğim dönüşü", ("hma",), lambda g, o: _donus(g, o, "hma_egim")),
    crsi=("Connors RSI 10 / 90 bölgesinden çıkış", ("connors_rsi",), lambda g, o: _bolge_kesisim(g, o, "crsi", 10, 90)),
)


def _fark(g, a, b):
    return _isaret(g[a] - g[b]) if _v(g, a, b) else 0


def _dip_tepe(g, a, alt, ust):
    """Ters bölge süzgeci: a alt'ın altında +1 (yukarı dönüş için uygun), üst'ün üstünde −1."""
    if not _v(g, a): return 0
    return 1 if g[a] < alt else -1 if g[a] > ust else 0


DURUMLAR = dict(
    ema50=("Fiyat EMA 50'nin üstünde / altında", ("ema50",), lambda g: _fark(g, "c", "ema50")),
    ema100=("Fiyat EMA 100'ün üstünde / altında", ("ema100",), lambda g: _fark(g, "c", "ema100")),
    ema200=("Fiyat EMA 200'ün üstünde / altında", ("ema200",), lambda g: _fark(g, "c", "ema200")),
    macd=("MACD sinyalin üstünde / altında", ("macd",), lambda g: _isaret(g["macd_hist"]) if _v(g, "macd_hist") else 0),
    macd_bolge=("MACD sıfırın altında (al) / üstünde (sat)", ("macd",), lambda g: -_isaret(g["macd"]) if _v(g, "macd") else 0),
    zlmacd=("Zero Lag MACD sinyalin üstünde / altında", ("zl_macd",), lambda g: _fark(g, "zlmacd", "zlmacd_sinyal")),
    st=("Supertrend yönü", ("supertrend",), lambda g: g.get("st_yon") or 0),
    ha=("Heikin Ashi rengi", ("heikin_ashi",), lambda g: g.get("ha_renk") or 0),
    wt=("WaveTrend WT1 / WT2 sırası", ("wavetrend",), lambda g: _fark(g, "wt1", "wt2")),
    qqe=("QQE yönü", ("qqe",), lambda g: g.get("qqe_yon") or 0),
    qqemod=("QQE MOD rengi", ("qqe_mod",), lambda g: g.get("qqemod") or 0),
    sqz=("Squeeze Momentum işareti", ("squeeze_mom",), lambda g: _isaret(g["sqz_val"]) if _v(g, "sqz_val") else 0),
    swma=("Sine-Weighted MA ATR durumu", ("swma_atr",), lambda g: g.get("swma_sinyal") or 0),
    ssl=("SSL Channel yönü", ("ssl",), lambda g: g.get("ssl_yon") or 0),
    sslh=("SSL Hybrid SSL1 yönü", ("ssl_hibrit",), lambda g: g.get("sslh_yon") or 0),
    rf=("Range Filter durumu", ("range_filter",), lambda g: g.get("rf_durum") or 0),
    trf=("Twin Range Filter durumu", ("twin_range",), lambda g: g.get("trf_durum") or 0),
    ce=("Chandelier Exit yönü", ("chandelier",), lambda g: g.get("ce_yon") or 0),
    ht=("HalfTrend yönü", ("halftrend",), lambda g: g.get("ht_yon") or 0),
    tsi=("Trend Strength Index işareti", ("trend_guc_endeksi",), lambda g: _isaret(g["tsi"]) if _v(g, "tsi") else 0),
    ichi=("Fiyat Ichimoku bulutunun üstünde / altında", ("ichimoku",), lambda g: g.get("ichi_konum") or 0),
    hma=("Hull MA eğimi", ("hma",), lambda g: g.get("hma_egim") or 0),
    rsi50=("RSI 50'nin üstünde / altında", ("rsi",), lambda g: _isaret(g["rsi"] - 50) if _v(g, "rsi") else 0),
    rsi_dip=("RSI dip (< 40) / tepe (> 60) bölgesinde", ("rsi",), lambda g: _dip_tepe(g, "rsi", 40, 60)),
    bb_bolge=("Fiyat Bollinger alt / üst bölgesinde", ("bollinger",), lambda g: _dip_tepe(g, "bb_pctb", 0.2, 0.8)),
    cci0=("CCI sıfırın üstünde / altında", ("cci",), lambda g: _isaret(g["cci"]) if _v(g, "cci") else 0),
    wr50=("Williams %R −50'nin üstünde / altında", ("williams",), lambda g: _isaret(g["wr"] + 50) if _v(g, "wr") else 0),
    crsi50=("Connors RSI 50'nin üstünde / altında", ("connors_rsi",), lambda g: _isaret(g["crsi"] - 50) if _v(g, "crsi") else 0),
)
KALITELER = dict(
    atr=("Oynaklık uygun (ATR% yüzdeliği 0,2–0,9)", ("atr",), lambda g: _v(g, "atr_yuzdelik") and 0.2 <= g["atr_yuzdelik"] <= 0.9),
    adx=("Trend gücü var (ADX ≥ 20)", ("adx",), lambda g: _v(g, "adx") and g["adx"] >= 20),
    ha_guclu=("Güçlü Heikin Ashi mumu (fitilsiz)", ("heikin_ashi",), lambda g: bool(g.get("ha_fitilsiz"))),
)
ATOM_SIRA = tuple("o:" + k for k in OLAYLAR) + tuple("d:" + k for k in DURUMLAR) + tuple("k:" + k for k in KALITELER)


def atom_ad(a):
    """"t:" önekli atom TERS olaydır: olayın tersi yönde işlem (ör. Supertrend yukarı dönünce SAT). Laboratuvarda tek başına
    oranı %50'nin altında kalan olayların tersi de aday olarak sınanır; kabul ölçütleri aynıdır."""
    t, k = a.split(":", 1)
    if t == "t": return "Ters: " + OLAYLAR[k][0]
    return {"o": OLAYLAR, "d": DURUMLAR, "k": KALITELER}[t][k][0]


def atom_gostergeler(a):
    t, k = a.split(":", 1)
    return {"o": OLAYLAR, "t": OLAYLAR, "d": DURUMLAR, "k": KALITELER}[t][k][1]


def atomlar(g, o):
    """Bütün atomların değeri (ATOM_SIRA sırasıyla): olay/durum −1/0/1, kalite 0/1."""
    return [f(g, o) for _, _, f in OLAYLAR.values()] + [f(g) for _, _, f in DURUMLAR.values()] + \
           [1 if f(g) else 0 for _, _, f in KALITELER.values()]


ATOM_I = {a: i for i, a in enumerate(ATOM_SIRA)}


def kombo_yon(av, olay, suzgecler):
    """Kombinasyon kuralı: olay ±1 verdiğinde bütün yön süzgeçleri AYNI yönde ve bütün kalite süzgeçleri geçerliyse yön, yoksa 0.
    av: atomlar() çıktısı; olay: "o:..." (ters olay "t:...": yön çevrilir) ; suzgecler: "d:..." / "k:..." listesi."""
    y = -av[ATOM_I["o:" + olay[2:]]] if olay.startswith("t:") else av[ATOM_I[olay]]
    if y == 0: return 0
    for s in suzgecler:
        x = av[ATOM_I[s]]
        if s.startswith("k:"):
            if not x: return 0
        elif x != y: return 0
    return y


def kombo_kod(olay, suzgecler):
    """('o:srsi', ['d:ema50', 'k:atr']) → 'kk:srsi+d:ema50+k:atr'; ters olay ('t:st', ...) → 'kk:~st+...'."""
    return "kk:" + "+".join([("~" if olay.startswith("t:") else "") + olay[2:]] + [s for s in suzgecler])


def kombo_coz(kod):
    """'kk:srsi+d:ema50+k:atr' → ('o:srsi', ['d:ema50', 'k:atr']); 'kk:~st+d:ha' → ('t:st', ['d:ha'])."""
    p = kod[3:].split("+")
    return ("t:" + p[0][1:] if p[0].startswith("~") else "o:" + p[0]), p[1:]


def kombo_ad(kod):
    olay, s = kombo_coz(kod)
    return "Kombinasyon: " + " + ".join([atom_ad(olay)] + [atom_ad(x) for x in s])


# ====================================================================== Kripton stratejileri (videolardan, ÖNCEDEN kayda alınmış)
# Kurallar videoların başlık / açıklama / bölüm başlıklarından çıkarılmıştır. Videoda sözlü anlatılan ek koşullar (ör. özel ayar,
# kâr al / zarar kes) erişilebilir metinde yoksa bilinmez: göstergenin yayımlanmış standart sinyal mantığı kullanılır.
# Sabit vadeli (1 / 3 / 5 dk) uyarlama: giriş = sinyal mumunun kapanışından sonraki ilk fiyat; sonuç vadede yön (TP/SL yok).
KRIPTON_STRATEJILER = dict(
    k_ema50_srsi=dict(ad="EMA 50 + Stokastik RSI + ATR", olay="o:srsi", suzgec=["d:ema50", "k:atr"], videolar=["b4p2xeZ93ZI"],
                      video_tf="1 dk (BTC)", iddia="100 işlemde 83 başarılı / 17 başarısız (kâr al / zarar kes ile)"),
    k_sqz_ema_macd=dict(ad="EMA + Squeeze Momentum + MACD", olay="o:sqz", suzgec=["d:ema200", "d:macd"], videolar=["6Ub7cwciXDM"],
                        video_tf="1, 5, 15 dk", iddia=None, not_="EMA periyodu açıklamada yok: 200 varsayıldı"),
    k_swma_srsi_macd=dict(ad="Sine-Weighted MA ATR + Stokastik RSI + MACD", olay="o:srsi", suzgec=["d:swma", "d:macd"],
                          videolar=["OQ2aAQSdl0Q"], video_tf="1, 5, 15 dk", iddia=None),
    k_ssl_ema100_tsi_macd=dict(ad="SSL Channel + EMA 100 + Trend Strength Index + MACD", olay="o:ssl",
                               suzgec=["d:ema100", "d:tsi", "d:macd"], videolar=["Oj5BG9CyM_s", "0yrgTErDV8I"],
                               video_tf="1 dk – 4 saat", iddia="geçmiş sinyalleri sonradan silmiyor (yeniden çizmiyor)"),
    k_twin_st=dict(ad="Twin Range Filter + Supertrend", olay="o:trf", suzgec=["d:st"], videolar=["lJcrS1wDGT8"], video_tf=None,
                   iddia="6 yılda tek bir hatalı sinyal"),
    k_rf_wt=dict(ad="Range Filter + WaveTrend (WT_LB)", olay="o:rf", suzgec=["d:wt"], videolar=["-qHyNBv07sM"], video_tf="5 dk",
                 iddia="%90 başarı oranı"),
    k_sslh_qqemod=dict(ad="SSL Hybrid + QQE MOD", olay="o:qqemod", suzgec=["d:sslh"], videolar=["hif-t128QV4"], video_tf=None,
                       iddia="1 yıldır hatasız al-sat sinyali"),
    k_ce_macd_rsi=dict(ad="Chandelier Exit + MACD + RSI", olay="o:ce", suzgec=["d:macd", "d:rsi50"], videolar=["JMErXAfadHg"],
                       video_tf=None, iddia=None, not_="videodaki 'Normalized MACD' ve 'RSI Band' yerine MACD ve RSI 50 kullanıldı"),
    k_ht_ha=dict(ad="HalfTrend + Heikin Ashi", olay="o:ht", suzgec=["d:ha"], videolar=["D0qbAmsuNhc"], video_tf="5 dk", iddia=None),
    k_zlmacd_wr=dict(ad="Zero Lag MACD + Williams %R", olay="o:zlmacd", suzgec=["d:wr50"], videolar=["VOYUZy1CEZI"], video_tf=None,
                     iddia="%99 al sinyali"),
    k_srsi_cci=dict(ad="Stokastik RSI + CCI", olay="o:srsi", suzgec=["d:cci0"], videolar=["8COAXtO6ENQ"], video_tf=None, iddia=None),
    k_hma_cci=dict(ad="Hull MA + CCI", olay="o:hma", suzgec=["d:cci0"], videolar=["6rR8o1iWqvk"], video_tf=None, iddia=None),
    k_rsi_srsi=dict(ad="RSI + Stokastik RSI (dipte al)", olay="o:srsi", suzgec=["d:rsi_dip"], videolar=["j7UJD8NL400"], video_tf=None,
                    iddia=None),
    k_bb_rsi_srsi=dict(ad="Bollinger + RSI + Stokastik RSI", olay="o:srsi", suzgec=["d:bb_bolge", "d:rsi_dip"],
                       videolar=["K9L8lCLJdns", "iuV9FGaQTEY"], video_tf="1 dk", iddia=None,
                       not_="'RSI Band' ve 'Bollinger RSI' yerine RSI bölgesi ve Bollinger bölgesi kullanıldı"),
    k_macd_ema200=dict(ad="MACD + EMA 200", olay="o:macd", suzgec=["d:ema200", "d:macd_bolge"], videolar=["AZPBNhDNdy4"],
                       video_tf=None, iddia=None),
    k_qqe_st_crsi=dict(ad="QQE + Supertrend + Connors RSI", olay="o:qqe", suzgec=["d:st", "d:crsi50"], videolar=["wBQypOucmPQ"],
                       video_tf="1 saat", iddia=None, not_="'QQE WR' göstergesi belirsiz: standart QQE kullanıldı"),
    k_st_ha=dict(ad="Supertrend + Heikin Ashi", olay="o:st", suzgec=["d:ha"], videolar=["u3Oyf5dI4VI"], video_tf=None, iddia="%99"),
    k_wavetrend=dict(ad="WaveTrend kesişimi", olay="o:wt", suzgec=[], videolar=["-kdgFP11SC0", "VYdRmioCAV0"], video_tf=None,
                     iddia=None),
    k_heikin=dict(ad="Heikin Ashi renk değişimi (güçlü mum)", olay="o:ha", suzgec=["k:ha_guclu"],
                  videolar=["ijJ5nGhEvqk", "SqTgCKr2Sv0", "9VvvW2AW-oc", "dkX7PkoBzok", "fqj_9BsusWk", "DfYbHi85yIM"], video_tf=None,
                  iddia="%95 başarı (DfYbHi85yIM)"),
    k_ichimoku=dict(ad="Ichimoku Tenkan/Kijun + bulut", olay="o:ichi", suzgec=["d:ichi"],
                    videolar=["lYc6Y4Yyh3w", "Y0AGpBbDmwc", "0hVwgX2HWc0"], video_tf=None, iddia="%99 (Y0AGpBbDmwc)"),
    k_srsi=dict(ad="Stokastik RSI kesişimi", olay="o:srsi", suzgec=[], videolar=["1k-OHkdYcsc", "bN98OQPiSO0"], video_tf=None,
                iddia=None),
    k_supertrend=dict(ad="Supertrend yön değişimi", olay="o:st", suzgec=[], videolar=["zISd7QbujxM", "5JzLr877vjQ"], video_tf=None,
                      iddia=None, not_="videodaki 'özel ayarlar' açıklamada yok: (10, 3) kullanıldı"),
    k_rsi=dict(ad="RSI 30 / 70", olay="o:rsi", suzgec=[], videolar=["Z8JvvWidJBo", "spo7y8YdEUk"], video_tf="5 dk", iddia=None),
    k_rsi2=dict(ad="Çift RSI kesişimi", olay="o:rsi2", suzgec=[], videolar=["Dc3pc0xDM_0"], video_tf=None, iddia="%100 al-sat sinyali",
                not_="iki RSI'nın periyotları açıklamada yok: 7 / 14 varsayıldı"),
)
