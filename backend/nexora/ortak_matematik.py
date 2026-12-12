"""NATIVE V2: ortak matematik ve ortak göstergeler (Kripton'dan bağımsız).

_Ema, _Wma, _Rsi, _linreg_son 7.4'te scalp_kripton.py içinde yazılmıştı; havuz_ek (8.0.1) de kullanıyor. Kod DEĞİŞTİRİLMEDEN buraya taşındı;
scalp_kripton aynı adlarla buradan içe aktarır (arşiv ve eski içe aktarmalar çalışır).
OrtakGostergeler: EMA 100 ve RSI 7 standart göstergelerdir; Kripton pasifken de her kapanmış mumda hesaplanır (55 canlı alan, havuz adayları).
Yalnız kapanmış mum, artımlı; geleceği görmez.
"""
import math
from collections import deque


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


def _linreg_son(ys):
    """ta.linreg(y, n, 0): en küçük kareler doğrusunun SON mumdaki değeri (ys eskiden yeniye)."""
    n = len(ys); sx = n * (n - 1) / 2; sxx = (n - 1) * n * (2 * n - 1) / 6
    sy = sum(ys); sxy = sum(i * y for i, y in enumerate(ys))
    payda = n * sxx - sx * sx
    egim = (n * sxy - sx * sy) / payda if payda else 0.0
    return (sy - egim * sx) / n + egim * (n - 1)


class OrtakGostergeler:
    """EMA 100 ve RSI 7 — KriptonGostergeleri içindeki hesapla aynı (aynı sınıflar, aynı sıra; test: test_kripton_pasif)."""
    __slots__ = ("e100", "rsi7")

    def __init__(self):
        self.e100 = _Ema(100); self.rsi7 = _Rsi(7)

    def ekle(self, mum, g):
        c = mum[4]
        g["ema100"] = self.e100.ekle(c)
        g["rsi7"] = self.rsi7.ekle(c)
        return g
