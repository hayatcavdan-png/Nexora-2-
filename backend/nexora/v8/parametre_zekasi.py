"""Gösterge parametre zekâsı (master komut §6): 12 temel ailenin DIŞINDAKİ, matematiksel parametresi olan göstergeler için
sürümlü parametre tanımı + güvenli arama aralığı + göstergeye özgü ısınma + nedensel (yalnız geçmiş) vektörel hesap.

Kurallar:
  - Her hesap satır i'de yalnız [0..i] barlarını kullanır (kapanmış mum; tests/test_v8_parametre_zekasi.py önek testi).
  - Çıktı yön oyudur: +1 / 0 / −1; ısınma / veri yok = NaN (nötr 0 ile KARIŞMAZ).
  - Parametresi olmayan göstergeye yapay parametre EKLENMEZ (kapsam() 'PARAMETRESIZ' der).
  - Varsayılan ayar optimize edilmiş SAYILMAZ: rapor varsayılan ile seçileni ayrı tutar (egitim.egit → arama[kod]).
  - CVD gerçek taker alış hacmi ister; OHLCV arşivinde yok → 'VERI_YOK' (taklit edilmez).
  - Arama AŞAMALIDIR (egitim.egit kapsam="genis"): aşama 1 her geniş aile tek deneme (varsayılan), aşama 2 yalnız en iyi K
    aileye bütçe. Kombinasyon patlaması yok: deneme = aile sayısı + K × bütçe (artefakta yazılır).
Eski BTC motorunun nexora/btc_gosterge.py kütüphanesi (farklı mum şeması, korunur) bu modülden bağımsızdır.
"""
import math

import numpy as np

PZ_SURUM = "v8-parametre-zekasi-1"


# ------------------------------------------------------------------------------------------------ yardımcılar (nedensel)
def _ema(x, n):
    x = np.asarray(x, float); out = np.full(len(x), np.nan); k = 2.0 / (n + 1); v = np.nan; say = 0
    for i, xi in enumerate(x):
        if np.isnan(xi): continue
        if say < n:
            say += 1; v = xi if say == 1 else v + (xi - v) / say          # ilk n değerin ortalaması ile tohumlanır
            if say == n: out[i] = v
            continue
        v += k * (xi - v); out[i] = v
    return out


def _rma(x, n):
    """Wilder ortalaması (α = 1/n), ilk n geçerli değerin ortalamasıyla tohumlanır."""
    x = np.asarray(x, float); out = np.full(len(x), np.nan); v = np.nan; say = 0
    for i, xi in enumerate(x):
        if np.isnan(xi): continue
        if say < n:
            say += 1; v = xi if say == 1 else v + (xi - v) / say
            if say == n: out[i] = v
            continue
        v += (xi - v) / n; out[i] = v
    return out


def _sma(x, n):
    x = np.asarray(x, float); out = np.full(len(x), np.nan)
    if len(x) >= n:
        c = np.cumsum(np.r_[0.0, np.nan_to_num(x)]); bad = np.cumsum(np.r_[0, np.isnan(x).astype(int)])
        s = (c[n:] - c[:-n]) / n; s[(bad[n:] - bad[:-n]) > 0] = np.nan; out[n - 1:] = s
    return out


def _wma(x, n):
    x = np.asarray(x, float); out = np.full(len(x), np.nan); w = np.arange(1, n + 1, dtype=float); w /= w.sum()
    if len(x) >= n:
        out[n - 1:] = np.convolve(x, w[::-1], mode="valid")
    return out


def _hma(x, n):
    n = int(n); return _wma(2 * _wma(x, max(1, n // 2)) - _wma(x, n), max(1, int(round(math.sqrt(n)))))


def _en(x, n, f):
    x = np.asarray(x, float); out = np.full(len(x), np.nan)
    if len(x) >= n:
        from numpy.lib.stride_tricks import sliding_window_view as sw
        out[n - 1:] = f(sw(x, n), axis=1)
    return out


def _tr(a):
    pc = np.r_[np.nan, a["c"][:-1]]
    with np.errstate(invalid="ignore"):
        return np.fmax(np.fmax(a["h"] - a["l"], np.abs(a["h"] - pc)), np.abs(a["l"] - pc))


def _atr(a, n): return _rma(_tr(a), int(n))


def _rsi(c, n):
    d = np.diff(c, prepend=np.nan); u = np.where(d > 0, d, 0.0); dn = np.where(d < 0, -d, 0.0)
    u[0] = dn[0] = np.nan
    au, ad = _rma(u, n), _rma(dn, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = 100 - 100 / (1 + au / ad)
    r = np.where(ad == 0, np.where(au > 0, 100.0, 50.0), r); r[np.isnan(au) | np.isnan(ad)] = np.nan
    return r


def _yon(x):
    return np.where(np.isnan(x), np.nan, np.sign(x))


def _esik(x, alt, ust):
    """x < alt → +1, x > ust → −1 (ortalamaya dönüş yönü; ters bilgi de modelde öğrenilir)."""
    return np.where(np.isnan(x), np.nan, np.where(x < alt, 1.0, np.where(x > ust, -1.0, 0.0)))


def _durum(yukari, asagi, hazir):
    """Durum makinesi: yukarı/aşağı tetik ile yön değişir, arada önceki yön korunur; hazır değilken NaN."""
    out = np.full(len(hazir), np.nan); y = 0.0
    for i in range(len(hazir)):
        if not hazir[i]: y = 0.0; continue
        if yukari[i]: y = 1.0
        elif asagi[i]: y = -1.0
        out[i] = y
    return out


# ------------------------------------------------------------------------------------------------ göstergeler
def supertrend(a, p):
    n, k = int(p["n"]), float(p["k"]); atr = _atr(a, n); orta = (a["h"] + a["l"]) / 2; c = a["c"]
    out = np.full(len(c), np.nan); ust = alt = np.nan; yon = 0
    for i in range(len(c)):
        if np.isnan(atr[i]): continue
        u, d = orta[i] + k * atr[i], orta[i] - k * atr[i]
        if np.isnan(ust): ust, alt, yon = u, d, (1 if c[i] >= orta[i] else -1)
        else:
            pc = c[i - 1]
            ust = u if (u < ust or pc > ust) else ust; alt = d if (d > alt or pc < alt) else alt
            if yon == 1 and c[i] < alt: yon = -1
            elif yon == -1 and c[i] > ust: yon = 1
        out[i] = yon
    return out


def ichimoku(a, p):
    t, k, s = int(p["tenkan"]), int(p["kijun"]), int(p["senkou"])
    mid = lambda n: (_en(a["h"], n, np.max) + _en(a["l"], n, np.min)) / 2
    sa, sb = (mid(t) + mid(k)) / 2, mid(s)
    sa, sb = np.r_[np.full(k, np.nan), sa[:-k]], np.r_[np.full(k, np.nan), sb[:-k]]   # bulut k bar ileri çizilir
    c = a["c"]; bos = np.isnan(sa) | np.isnan(sb); ust, alt = np.fmax(sa, sb), np.fmin(sa, sb)
    return np.where(bos, np.nan, np.where(c > ust, 1.0, np.where(c < alt, -1.0, 0.0)))


def hma_egim(a, p):
    h = _hma(a["c"], int(p["n"])); return _yon(h - np.r_[np.nan, h[:-1]])


def psar(a, p):
    adim, azami = float(p["adim"]), float(p["azami"]); h, l = a["h"], a["l"]; out = np.full(len(h), np.nan)
    if len(h) < 3: return out
    yon = 1 if h[1] >= h[0] else -1; sar = l[0] if yon == 1 else h[0]; ep = h[1] if yon == 1 else l[1]; af = adim
    for i in range(2, len(h)):
        s = sar + af * (ep - sar)
        if yon == 1:
            s = min(s, l[i - 1], l[i - 2])
            if l[i] < s: yon, s, ep, af = -1, ep, l[i], adim
            elif h[i] > ep: ep, af = h[i], min(azami, af + adim)
        else:
            s = max(s, h[i - 1], h[i - 2])
            if h[i] > s: yon, s, ep, af = 1, ep, h[i], adim
            elif l[i] < ep: ep, af = l[i], min(azami, af + adim)
        sar = s; out[i] = yon
    return out


def dmi(a, p):
    n, esik = int(p["n"]), float(p["adx_esik"]); h, l = a["h"], a["l"]
    up = h - np.r_[np.nan, h[:-1]]; dn = np.r_[np.nan, l[:-1]] - l
    pdm = np.where((up > dn) & (up > 0), up, 0.0); mdm = np.where((dn > up) & (dn > 0), dn, 0.0); pdm[0] = mdm[0] = np.nan
    tr = _tr(a); tr[0] = np.nan; trs = _rma(tr, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        pdi, mdi = 100 * _rma(pdm, n) / trs, 100 * _rma(mdm, n) / trs
        dx = np.where(pdi + mdi > 0, 100 * np.abs(pdi - mdi) / (pdi + mdi), 0.0)
    dx[np.isnan(pdi) | np.isnan(mdi)] = np.nan
    adx = _rma(dx, n); s = _yon(pdi - mdi)
    return np.where(np.isnan(adx) | np.isnan(s), np.nan, np.where(adx >= esik, s, 0.0))


def wavetrend(a, p):
    """WaveTrend yön oyu: sign(wt1 − wt2); aşırı bölgede (|wt1| > seviye) aynı yöne oy verilmez (0)."""
    n1, n2, sev = int(p["n1"]), int(p["n2"]), float(p["seviye"]); ap = (a["h"] + a["l"] + a["c"]) / 3
    esa = _ema(ap, n1); d = _ema(np.abs(ap - esa), n1)
    with np.errstate(invalid="ignore", divide="ignore"):
        ci = np.where(d > 0, (ap - esa) / (0.015 * d), 0.0)
    ci[np.isnan(d)] = np.nan
    wt1 = _ema(ci, n2); wt2 = _sma(wt1, 4); s = _yon(wt1 - wt2)
    return np.where(np.isnan(s), np.nan, np.where((s > 0) & (wt1 > sev), 0.0, np.where((s < 0) & (wt1 < -sev), 0.0, s)))


def _qqe_cizgi(c, n, yumusat, k):
    rm = _ema(_rsi(c, n), yumusat); d = np.abs(rm - np.r_[np.nan, rm[:-1]])
    dar = _ema(_ema(d, 2 * n - 1), 2 * n - 1) * k
    out = np.full(len(c), np.nan); iz = np.nan
    for i in range(len(c)):
        if np.isnan(rm[i]) or np.isnan(dar[i]): continue
        alt, ust = rm[i] - dar[i], rm[i] + dar[i]
        if np.isnan(iz): iz = alt if rm[i] >= 50 else ust
        elif rm[i - 1] > iz and rm[i] > iz: iz = max(iz, alt)
        elif rm[i - 1] < iz and rm[i] < iz: iz = min(iz, ust)
        else: iz = alt if rm[i] > iz else ust
        out[i] = iz
    return rm, out


def qqe(a, p):
    rm, iz = _qqe_cizgi(a["c"], int(p["rsi_n"]), int(p["yumusat"]), float(p["k"])); return _yon(rm - iz)


def qqe_mod(a, p):
    """Varyant (parametrik): QQE yönü + |RSIma − 50| > eşik teyidi. Orijinal QQE MOD'un BB filtresi bu sürümde YOK."""
    rm, iz = _qqe_cizgi(a["c"], int(p["rsi_n"]), int(p["yumusat"]), float(p["k"])); s = _yon(rm - iz)
    return np.where(np.isnan(s), np.nan, np.where(np.abs(rm - 50) > float(p["esik"]), s, 0.0))


def ssl(a, p):
    n = int(p["n"]); su, sa = _sma(a["h"], n), _sma(a["l"], n); c = a["c"]
    return _durum(c > su, c < sa, ~(np.isnan(su) | np.isnan(sa)))


def ssl_hibrit(a, p):
    return _yon(a["c"] - _hma(a["c"], int(p["n"])))


def _menzil_filtre(c, menzil):
    out = np.full(len(c), np.nan); f = np.nan
    for i in range(len(c)):
        if np.isnan(menzil[i]): continue
        if np.isnan(f): f = c[i]
        elif c[i] > f: f = max(f, c[i] - menzil[i])
        else: f = min(f, c[i] + menzil[i])
        out[i] = f
    return out


def _filtre_yonu(f):
    d = f - np.r_[np.nan, f[:-1]]; out = np.full(len(f), np.nan); y = 0.0
    for i in range(len(f)):
        if np.isnan(f[i]): y = 0.0; continue
        if d[i] > 0: y = 1.0
        elif d[i] < 0: y = -1.0
        out[i] = y
    return out


def _duz_menzil(c, n, k):
    d = np.abs(c - np.r_[np.nan, c[:-1]]); return _ema(_ema(d, n), 2 * n - 1) * k


def range_filter(a, p):
    c = a["c"]; return _filtre_yonu(_menzil_filtre(c, _duz_menzil(c, int(p["n"]), float(p["k"]))))


def twin_range(a, p):
    c = a["c"]; m = (_duz_menzil(c, int(p["n1"]), float(p["k1"])) + _duz_menzil(c, int(p["n2"]), float(p["k2"]))) / 2
    return _filtre_yonu(_menzil_filtre(c, m))


def swma_atr(a, p):
    n = int(p["n"]); w = np.sin(np.pi * np.arange(1, n + 1) / (n + 1)); w /= w.sum(); c = a["c"]; m = np.full(len(c), np.nan)
    if len(c) >= n: m[n - 1:] = np.convolve(c, w[::-1], mode="valid")
    atr = _atr(a, int(p["atr_n"])); k = float(p["k"])
    return np.where(np.isnan(m) | np.isnan(atr), np.nan, np.where(c > m + k * atr, 1.0, np.where(c < m - k * atr, -1.0, 0.0)))


def squeeze_mom(a, p):
    n = int(p["n"]); c = a["c"]
    orta = ((_en(a["h"], n, np.max) + _en(a["l"], n, np.min)) / 2 + _sma(c, n)) / 2; x = c - orta
    out = np.full(len(c), np.nan); t = np.arange(n, dtype=float); tm = t.mean(); sxx = ((t - tm) ** 2).sum()
    for i in range(n - 1, len(c)):
        w = x[i - n + 1:i + 1]
        if np.isnan(w).any(): continue
        b = ((t - tm) * (w - w.mean())).sum() / sxx; out[i] = w.mean() + b * (n - 1 - tm)   # doğrusal regresyonun son değeri
    return _yon(out)


def halftrend(a, p):
    """HalfTrend yönü (amplitude): yükselişte son amp barın en yüksek dibi izlenir; SMA(yüksek, amp) bunun altına iner ve kapanış
    önceki düşüğün altına kapanırsa düşüşe döner (simetrik). Kanal sapması (ATR bandı) oy kuralına girmez."""
    amp = int(p["amp"]); h, l, c = a["h"], a["l"], a["c"]
    hh, ll = _en(h, amp, np.max), _en(l, amp, np.min); hs, ls = _sma(h, amp), _sma(l, amp)
    out = np.full(len(c), np.nan); yon = 0; maxl = -np.inf; minh = np.inf
    for i in range(1, len(c)):
        if np.isnan(hh[i]) or np.isnan(hs[i]): continue
        if yon == 0: yon = 1 if c[i] >= hs[i] else -1; maxl, minh = l[i], h[i]
        if yon == 1:
            maxl = max(maxl, ll[i])
            if hs[i] < maxl and c[i] < l[i - 1]: yon = -1; minh = hh[i]
        else:
            minh = min(minh, hh[i])
            if ls[i] > minh and c[i] > h[i - 1]: yon = 1; maxl = ll[i]
        out[i] = yon
    return out


def chandelier(a, p):
    n, k = int(p["n"]), float(p["k"]); atr = _atr(a, n); c = a["c"]
    uzun = _en(c, n, np.max) - k * atr; kisa = _en(c, n, np.min) + k * atr                       # 'kapanış' varyantı (kart)
    pu, pk = np.r_[np.nan, uzun[:-1]], np.r_[np.nan, kisa[:-1]]
    return _durum(c > pk, c < pu, ~(np.isnan(pu) | np.isnan(pk)))


def zl_macd(a, p):
    zl = lambda x, n: 2 * _ema(x, n) - _ema(_ema(x, n), n)
    m = zl(a["c"], int(p["hizli"])) - zl(a["c"], int(p["yavas"])); s = zl(m, int(p["sinyal"])); return _yon(m - s)


def connors_rsi(a, p):
    c = a["c"]; seri = np.zeros(len(c))
    for i in range(1, len(c)):
        seri[i] = (seri[i - 1] + 1 if seri[i - 1] > 0 else 1) if c[i] > c[i - 1] else \
                  (seri[i - 1] - 1 if seri[i - 1] < 0 else -1) if c[i] < c[i - 1] else 0
    roc = np.r_[np.nan, c[1:] / c[:-1] - 1]; m = int(p["rank_n"]); rank = np.full(len(c), np.nan)
    for i in range(m, len(c)):
        w = roc[i - m:i]
        if not np.isnan(w).any(): rank[i] = 100 * np.mean(w < roc[i])
    crsi = (_rsi(c, int(p["rsi_n"])) + _rsi(seri, int(p["seri_n"])) + rank) / 3
    return _esik(crsi, float(p["alt"]), float(p["ust"]))


def trix(a, p):
    n = int(p["n"]); e = _ema(_ema(_ema(np.log(a["c"]), n), n), n); t = 1e4 * (e - np.r_[np.nan, e[:-1]])
    return _yon(t - _ema(t, int(p["sinyal"])))


def mfi(a, p):
    n = int(p["n"]); tp = (a["h"] + a["l"] + a["c"]) / 3; mf = tp * a["v"]; d = np.r_[np.nan, np.diff(tp)]
    pz = np.where(d > 0, mf, 0.0); ng = np.where(d < 0, mf, 0.0); pz[0] = ng[0] = np.nan
    pos, neg = _sma(pz, n), _sma(ng, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        m = np.where(pos + neg > 0, 100 * pos / (pos + neg), 50.0)
    m[np.isnan(pos) | np.isnan(neg)] = np.nan
    return _esik(m, float(p["alt"]), float(p["ust"]))


def cmf(a, p):
    n = int(p["n"]); rng = a["h"] - a["l"]
    with np.errstate(invalid="ignore", divide="ignore"):
        mfv = np.where(rng > 0, ((a["c"] - a["l"]) - (a["h"] - a["c"])) / np.where(rng > 0, rng, 1), 0.0) * a["v"]
    vs = _sma(a["v"], n); ms = _sma(mfv, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        x = np.where(vs > 0, ms / np.where(vs > 0, vs, 1), 0.0)
    x[np.isnan(vs) | np.isnan(ms)] = np.nan
    e = float(p["esik"]); return np.where(np.isnan(x), np.nan, np.where(x > e, 1.0, np.where(x < -e, -1.0, 0.0)))


def rvol(a, p):
    """RVOL tek başına yön vermez: oy = mum yönü × (hacim / ÖNCEKİ n bar ortalaması > eşik)."""
    n = int(p["n"]); vo = np.r_[np.nan, _sma(a["v"], n)[:-1]]
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.where(vo > 0, a["v"] / np.where(vo > 0, vo, 1), 0.0)
    r[np.isnan(vo)] = np.nan; s = np.sign(a["c"] - a["o"])
    return np.where(np.isnan(r), np.nan, np.where(r > float(p["esik"]), s, 0.0))


def keltner(a, p):
    m = _ema(a["c"], int(p["n"])); atr = _atr(a, int(p["atr_n"])); k = float(p["k"]); c = a["c"]
    return np.where(np.isnan(m) | np.isnan(atr), np.nan, np.where(c > m + k * atr, 1.0, np.where(c < m - k * atr, -1.0, 0.0)))


def cci(a, p):
    n = int(p["n"]); tp = (a["h"] + a["l"] + a["c"]) / 3; m = _sma(tp, n)
    sap = _en(tp, n, lambda w, axis: np.mean(np.abs(w - w.mean(axis=1, keepdims=True)), axis=axis))
    with np.errstate(invalid="ignore", divide="ignore"):
        x = np.where(sap > 0, (tp - m) / (0.015 * np.where(sap > 0, sap, 1)), 0.0)
    x[np.isnan(m) | np.isnan(sap)] = np.nan; e = float(p["esik"]); return _esik(x, -e, e)


def williams(a, p):
    n = int(p["n"]); hh, ll = _en(a["h"], n, np.max), _en(a["l"], n, np.min)
    with np.errstate(invalid="ignore", divide="ignore"):
        wr = np.where(hh > ll, -100 * (hh - a["c"]) / np.where(hh > ll, hh - ll, 1), -50.0)
    wr[np.isnan(hh)] = np.nan; return _esik(wr, -100 + float(p["bant"]), -float(p["bant"]))


def aroon(a, p):
    n = int(p["n"]); h, l = a["h"], a["l"]; up = np.full(len(h), np.nan); dn = np.full(len(h), np.nan)
    if len(h) > n:
        from numpy.lib.stride_tricks import sliding_window_view as sw
        gu = np.argmax(sw(h, n + 1)[:, ::-1], axis=1); gd = np.argmin(sw(l, n + 1)[:, ::-1], axis=1)   # en yüksekten bu yana bar
        up[n:] = 100 * (n - gu) / n; dn[n:] = 100 * (n - gd) / n
    return _yon(up - dn)


def vortex(a, p):
    n = int(p["n"]); h, l = a["h"], a["l"]
    vp = np.abs(h - np.r_[np.nan, l[:-1]]); vm = np.abs(l - np.r_[np.nan, h[:-1]]); tr = _tr(a); tr[0] = np.nan
    st = _sma(tr, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        return _yon((_sma(vp, n) - _sma(vm, n)) / st)


def cmo(a, p):
    n = int(p["n"]); d = np.r_[np.nan, np.diff(a["c"])]
    u = np.where(d > 0, d, 0.0); w = np.where(d < 0, -d, 0.0); u[0] = w[0] = np.nan
    su, sd = _sma(u, n), _sma(w, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        x = np.where(su + sd > 0, 100 * (su - sd) / np.where(su + sd > 0, su + sd, 1), 0.0)
    x[np.isnan(su) | np.isnan(sd)] = np.nan; e = float(p["esik"]); return _esik(x, -e, e)


def ema_fiyat(a, p):
    return _yon(a["c"] - _ema(a["c"], int(p["n"])))


# ---- ek: ortalama türleri (fiyat − ortalama yönü) ve osilatörler
def _lsma(x, n):
    x = np.asarray(x, float); out = np.full(len(x), np.nan); t = np.arange(n, dtype=float); tm = t.mean(); sxx = ((t - tm) ** 2).sum()
    if len(x) >= n:
        from numpy.lib.stride_tricks import sliding_window_view as sw
        w = sw(x, n); b = ((w - w.mean(1, keepdims=True)) * (t - tm)).sum(1) / sxx; out[n - 1:] = w.mean(1) + b * (n - 1 - tm)
    return out


def _dema(x, n): e = _ema(x, n); return 2 * e - _ema(e, n)
def _tema(x, n): e1 = _ema(x, n); e2 = _ema(e1, n); return 3 * e1 - 3 * e2 + _ema(e2, n)
def _zlema(x, n):
    g = (int(n) - 1) // 2; x = np.asarray(x, float); return _ema(x + (x - np.r_[np.full(g, np.nan), x[:-g]]) if g else x, n)
def _vwma(a, n):
    with np.errstate(invalid="ignore", divide="ignore"):
        return _sma(a["c"] * a["v"], n) / _sma(a["v"], n)


def _mcginley(x, n):
    x = np.asarray(x, float); out = np.full(len(x), np.nan); m = np.nan
    for i in range(len(x)):
        if i < n - 1: continue
        if np.isnan(m): m = x[i - n + 1:i + 1].mean()
        else: m = m + (x[i] - m) / (n * (x[i] / m) ** 4)
        out[i] = m
    return out


def _kama(x, n, hizli=2, yavas=30):
    x = np.asarray(x, float); out = np.full(len(x), np.nan); fs, ss = 2 / (hizli + 1), 2 / (yavas + 1); k = np.nan
    for i in range(n, len(x)):
        deg = abs(x[i] - x[i - n]); oyn = np.abs(np.diff(x[i - n:i + 1])).sum(); er = deg / oyn if oyn > 0 else 0.0
        sc = (er * (fs - ss) + ss) ** 2; k = x[i - 1] if np.isnan(k) else k; k = k + sc * (x[i] - k); out[i] = k
    return out


_ORT = dict(wma=lambda a, n: _wma(a["c"], n), dema=lambda a, n: _dema(a["c"], n), tema=lambda a, n: _tema(a["c"], n),
            zlema=lambda a, n: _zlema(a["c"], n), vwma=_vwma, lsma=lambda a, n: _lsma(a["c"], n),
            mcginley=lambda a, n: _mcginley(a["c"], n), kama=lambda a, n: _kama(a["c"], n))


def ort_fiyat(tur):
    def f(a, p): return _yon(a["c"] - _ORT[tur](a, int(p["n"])))
    f.__name__ = f"{tur}_fiyat"; return f


def lr_egim(a, p):
    l = _lsma(a["c"], int(p["n"])); return _yon(l - np.r_[np.nan, l[:-1]])


def ppo(a, p):
    with np.errstate(invalid="ignore", divide="ignore"):
        x = 100 * (_ema(a["c"], int(p["hizli"])) / _ema(a["c"], int(p["yavas"])) - 1)
    return _yon(x - _ema(x, int(p["sinyal"])))


def dpo(a, p):
    n = int(p["n"]); kay = n // 2 + 1; s = _sma(a["c"], n)
    return _yon(a["c"] - np.r_[np.full(kay, np.nan), s[:-kay]])          # nedensel varyant: geçmiş ortalamaya göre


def ao(a, p):
    m = (a["h"] + a["l"]) / 2; x = _sma(m, int(p["hizli"])) - _sma(m, int(p["yavas"])); return _yon(x - np.r_[np.nan, x[:-1]])


def stochrsi(a, p):
    r = _rsi(a["c"], int(p["rsi_n"])); n = int(p["n"]); hi, lo = _en(r, n, np.max), _en(r, n, np.min)
    with np.errstate(invalid="ignore", divide="ignore"):
        k = np.where(hi > lo, 100 * (r - lo) / np.where(hi > lo, hi - lo, 1), 50.0)
    k[np.isnan(hi)] = np.nan; k = _sma(k, int(p["k"])); d = _sma(k, int(p["d"])); return _yon(k - d)


def tsi(a, p):
    d = np.r_[np.nan, np.diff(a["c"])]; r, s = int(p["uzun"]), int(p["kisa"])
    with np.errstate(invalid="ignore", divide="ignore"):
        x = 100 * _ema(_ema(d, r), s) / _ema(_ema(np.abs(d), r), s)
    return _yon(x - _ema(x, int(p["sinyal"])))


def uo(a, p):
    pc = np.r_[np.nan, a["c"][:-1]]; bp = a["c"] - np.fmin(a["l"], pc); tr = _tr(a); bp[0] = tr[0] = np.nan
    n1, n2, n3 = int(p["n1"]), int(p["n2"]), int(p["n3"])
    with np.errstate(invalid="ignore", divide="ignore"):
        av = lambda n: _sma(bp, n) / _sma(tr, n)
        x = 100 * (4 * av(n1) + 2 * av(n2) + av(n3)) / 7
    return _esik(x, float(p["alt"]), 100 - float(p["alt"]))


def psy(a, p):
    n = int(p["n"]); up = (np.diff(a["c"], prepend=np.nan) > 0).astype(float); up[0] = np.nan
    x = 100 * _sma(up, n); return _esik(x, float(p["alt"]), 100 - float(p["alt"]))


def qstick(a, p): return _yon(_sma(a["c"] - a["o"], int(p["n"])))


def elder_ray(a, p):
    e = _ema(a["c"], int(p["n"])); bull, bear = a["h"] - e, a["l"] - e
    return np.where(np.isnan(e), np.nan, np.where(bear > 0, 1.0, np.where(bull < 0, -1.0, 0.0)))


def efi(a, p): return _yon(_ema(np.r_[np.nan, np.diff(a["c"])] * a["v"], int(p["n"])))


def chaikin_osc(a, p):
    rng = a["h"] - a["l"]
    with np.errstate(invalid="ignore", divide="ignore"):
        mfm = np.where(rng > 0, ((a["c"] - a["l"]) - (a["h"] - a["c"])) / np.where(rng > 0, rng, 1), 0.0)
    adl = np.cumsum(mfm * a["v"]); return _yon(_ema(adl, int(p["hizli"])) - _ema(adl, int(p["yavas"])))


def coppock(a, p):
    c = a["c"]; roc = lambda n: np.r_[np.full(n, np.nan), 100 * (c[n:] / c[:-n] - 1)]
    x = _wma(roc(int(p["r1"])) + roc(int(p["r2"])), int(p["n"])); return _yon(x - np.r_[np.nan, x[:-1]])


def rmi(a, p):
    m = int(p["m"]); c = a["c"]; d = np.r_[np.full(m, np.nan), c[m:] - c[:-m]]
    u = np.where(d > 0, d, 0.0); w = np.where(d < 0, -d, 0.0); u[:m] = w[:m] = np.nan
    au, ad = _rma(u, int(p["n"])), _rma(w, int(p["n"]))
    with np.errstate(invalid="ignore", divide="ignore"):
        x = np.where(au + ad > 0, 100 * au / np.where(au + ad > 0, au + ad, 1), 50.0)
    x[np.isnan(au)] = np.nan; return _esik(x, float(p["alt"]), 100 - float(p["alt"]))


def bop(a, p):
    rng = a["h"] - a["l"]
    with np.errstate(invalid="ignore", divide="ignore"):
        x = np.where(rng > 0, (a["c"] - a["o"]) / np.where(rng > 0, rng, 1), 0.0)
    return _yon(_sma(x, int(p["n"])))


# ------------------------------------------------------------------------------------------------ kayıt
_E = lambda n: int(math.ceil(math.log(50.0) * (int(n) + 1) / 2.0 * 2))        # EMA yakınsama (isinma._ust ile aynı)
_W = lambda n: int(math.ceil(math.log(50.0) * int(n)))                         # Wilder yakınsama

# kod: (aile, uzay {ad: (alt, üst, tam_sayı)}, hesap, varsayılan, ısınma(p) bar, kart kodları, kaynak/lisans)
GENIS = {
    "supertrend": ("trend_bant", dict(n=(5, 40, True), k=(1.0, 5.0, False)), supertrend, dict(n=10, k=3.0),
                   lambda p: _W(p["n"]) + 1, ("supertrend",), "Olivier Seban; kamu formülü"),
    "ichimoku": ("trend_bulut", dict(tenkan=(5, 20, True), kijun=(15, 60, True), senkou=(30, 120, True)), ichimoku,
                 dict(tenkan=9, kijun=26, senkou=52), lambda p: int(p["senkou"]) + int(p["kijun"]), ("ichimoku",),
                 "Goichi Hosoda; kamu formülü"),
    "hma_egim": ("trend_ort", dict(n=(9, 100, True)), hma_egim, dict(n=21),
                 lambda p: int(p["n"]) + int(round(math.sqrt(int(p["n"])))) + 1, ("hma",), "Alan Hull; kamu formülü"),
    "psar": ("trend_durak", dict(adim=(0.005, 0.05, False), azami=(0.1, 0.4, False)), psar, dict(adim=0.02, azami=0.2),
             lambda p: 50, ("psar",), "J. Welles Wilder (1978)"),
    "dmi": ("yonlu_hareket", dict(n=(7, 40, True), adx_esik=(0.0, 30.0, False)), dmi, dict(n=14, adx_esik=0.0),
            lambda p: 2 * _W(p["n"]) + 1, ("dmi",), "J. Welles Wilder (1978)"),
    "wavetrend": ("osilator_dalga", dict(n1=(5, 20, True), n2=(10, 40, True), seviye=(40.0, 80.0, False)), wavetrend,
                  dict(n1=10, n2=21, seviye=53.0), lambda p: 2 * _E(p["n1"]) + _E(p["n2"]) + 4, ("wavetrend",),
                  "LazyBear WaveTrend (TV, açık kaynak)"),
    "qqe": ("osilator_qqe", dict(rsi_n=(6, 30, True), yumusat=(2, 10, True), k=(2.0, 6.0, False)), qqe,
            dict(rsi_n=14, yumusat=5, k=4.238), lambda p: _W(p["rsi_n"]) + _E(p["yumusat"]) + 2 * _E(2 * int(p["rsi_n"]) - 1) + 2,
            ("qqe",), "Roman Ignatov; kamu formülü"),
    "qqe_mod": ("osilator_qqe", dict(rsi_n=(4, 20, True), yumusat=(2, 10, True), k=(1.5, 5.0, False), esik=(0.0, 10.0, False)),
                qqe_mod, dict(rsi_n=6, yumusat=5, k=3.0, esik=3.0),
                lambda p: _W(p["rsi_n"]) + _E(p["yumusat"]) + 2 * _E(2 * int(p["rsi_n"]) - 1) + 2, ("qqe_mod",),
                "Mihkel00 QQE MOD (TV) — parametrik VARYANT (BB filtresi yok)"),
    "ssl": ("trend_kanal", dict(n=(5, 60, True)), ssl, dict(n=10), lambda p: int(p["n"]), ("ssl",), "ErwinBeckers SSL (TV)"),
    "ssl_hibrit": ("trend_ort", dict(n=(20, 120, True)), ssl_hibrit, dict(n=60),
                   lambda p: int(p["n"]) + int(round(math.sqrt(int(p["n"])))), ("ssl_hibrit",), "Mihkel00 SSL Hybrid taban çizgisi"),
    "range_filter": ("trend_filtre", dict(n=(20, 200, True), k=(1.0, 5.0, False)), range_filter, dict(n=100, k=3.0),
                     lambda p: _E(p["n"]) + _E(2 * int(p["n"]) - 1) + 1, ("range_filter",), "DonovanWall Range Filter (TV)"),
    "twin_range": ("trend_filtre", dict(n1=(10, 60, True), k1=(1.0, 3.0, False), n2=(30, 120, True), k2=(1.5, 4.0, False)),
                   twin_range, dict(n1=27, k1=1.6, n2=55, k2=2.0),
                   lambda p: _E(max(int(p["n1"]), int(p["n2"]))) + _E(2 * max(int(p["n1"]), int(p["n2"])) - 1) + 1,
                   ("twin_range",), "colinmck Twin Range Filter (TV)"),
    "swma_atr": ("trend_bant", dict(n=(10, 60, True), atr_n=(7, 30, True), k=(0.5, 3.0, False)), swma_atr,
                 dict(n=20, atr_n=14, k=1.0), lambda p: max(int(p["n"]), _W(p["atr_n"]) + 1), ("swma_atr",), "Sinüs ağırlıklı MA + ATR"),
    "squeeze_mom": ("volatilite_sikisma", dict(n=(10, 40, True)), squeeze_mom, dict(n=20), lambda p: 2 * int(p["n"]),
                    ("squeeze_mom",), "LazyBear Squeeze Momentum (TV)"),
    "halftrend": ("trend_durak", dict(amp=(2, 10, True)), halftrend, dict(amp=2), lambda p: int(p["amp"]) + 1, ("halftrend",),
                  "everget HalfTrend (TV) — kanal sapması oy kuralına girmez"),
    "chandelier": ("trend_durak", dict(n=(10, 44, True), k=(1.5, 5.0, False)), chandelier, dict(n=22, k=3.0),
                   lambda p: _W(p["n"]) + 2, ("chandelier",), "Charles Le Beau; kamu formülü"),
    "zl_macd": ("momentum", dict(hizli=(5, 20, True), yavas=(15, 60, True), sinyal=(3, 15, True)), zl_macd,
                dict(hizli=12, yavas=26, sinyal=9),
                lambda p: 2 * _E(max(int(p["yavas"]), int(p["hizli"]) + 1)) + 2 * _E(p["sinyal"]),
                ("zl_macd",), "Zero Lag MACD (ZLEMA farkı)"),
    "connors_rsi": ("ortalamaya_donus", dict(rsi_n=(2, 6, True), seri_n=(2, 4, True), rank_n=(20, 150, True),
                                             alt=(5.0, 30.0, False), ust=(70.0, 95.0, False)), connors_rsi,
                    dict(rsi_n=3, seri_n=2, rank_n=100, alt=10.0, ust=90.0),
                    lambda p: max(_W(p["rsi_n"]), _W(p["seri_n"]), int(p["rank_n"])) + 2, ("connors_rsi",),
                    "Connors Research; kamu formülü"),
    "trix": ("momentum", dict(n=(5, 40, True), sinyal=(3, 15, True)), trix, dict(n=15, sinyal=9),
             lambda p: 3 * _E(p["n"]) + _E(p["sinyal"]) + 1, ("trix",), "Jack Hutson; kamu formülü"),
    "mfi": ("hacim_osilator", dict(n=(5, 40, True), alt=(10.0, 35.0, False), ust=(65.0, 90.0, False)), mfi,
            dict(n=14, alt=20.0, ust=80.0), lambda p: int(p["n"]) + 1, ("mfi",), "Gene Quong & Avrum Soudack"),
    "cmf": ("hacim_akis", dict(n=(10, 50, True), esik=(0.0, 0.25, False)), cmf, dict(n=20, esik=0.0), lambda p: int(p["n"]),
            ("cmf",), "Marc Chaikin; kamu formülü"),
    "rvol": ("hacim_goreli", dict(n=(10, 60, True), esik=(1.0, 3.0, False)), rvol, dict(n=20, esik=1.5), lambda p: int(p["n"]) + 1,
             ("rvol",), "Göreli hacim; kamu formülü"),
    "keltner": ("volatilite_bant", dict(n=(10, 50, True), atr_n=(7, 30, True), k=(1.0, 3.0, False)), keltner,
                dict(n=20, atr_n=10, k=1.5), lambda p: max(_E(p["n"]), _W(p["atr_n"]) + 1), ("keltner",), "Chester Keltner / L. Raschke"),
    "cci": ("osilator_sapma", dict(n=(10, 50, True), esik=(50.0, 200.0, False)), cci, dict(n=20, esik=100.0),
            lambda p: int(p["n"]), ("cci",), "Donald Lambert; kamu formülü"),
    "williams": ("osilator_aralik", dict(n=(7, 40, True), bant=(5.0, 30.0, False)), williams, dict(n=14, bant=20.0),
                 lambda p: int(p["n"]), ("williams",), "Larry Williams; kamu formülü"),
    "aroon": ("trend_zaman", dict(n=(10, 50, True)), aroon, dict(n=25), lambda p: int(p["n"]) + 1, ("aroon",),
              "Tushar Chande; kamu formülü"),
    "vortex": ("trend_hareket", dict(n=(7, 40, True)), vortex, dict(n=14), lambda p: int(p["n"]) + 1, ("vortex",),
               "Botes & Siepman; kamu formülü"),
    "cmo": ("osilator_momentum", dict(n=(5, 30, True), esik=(20.0, 60.0, False)), cmo, dict(n=9, esik=50.0),
            lambda p: int(p["n"]) + 1, ("cmo",), "Tushar Chande; kamu formülü"),
    "ema_fiyat": ("trend_ort", dict(n=(10, 200, True)), ema_fiyat, dict(n=50), lambda p: _E(p["n"]),
                  ("ema20", "ema50", "ema100", "ema200"), "Üstel ortalama; kamu formülü"),
}

_ORT_KART = dict(wma=("wma20", "Ağırlıklı MA"), dema=("dema20", "Patrick Mulloy DEMA"), tema=("tema20", "Patrick Mulloy TEMA"),
                 zlema=("zlema20", "Ehlers & Way ZLEMA"), vwma=("vwma20", "Hacim ağırlıklı MA"), lsma=("lsma25", "Doğrusal regresyon MA"),
                 mcginley=("mcginley", "John McGinley Dynamic"), kama=("kama", "Perry Kaufman KAMA (hızlı 2 / yavaş 30 sabit)"))
for _t, (_kart, _kay) in _ORT_KART.items():
    _w = (lambda t: (lambda p: _E(p["n"]) * (3 if t in ("dema", "tema") else 1) + int(p["n"])))(_t)
    GENIS[f"{_t}_fiyat"] = ("trend_ort", dict(n=(5, 100, True)), ort_fiyat(_t), dict(n=25 if _t == "lsma" else 14 if _t == "mcginley" else
                            10 if _t == "kama" else 20), _w, (_kart,), f"{_kay}; kamu formülü")
GENIS.update({
    "lr_egim": ("trend_egim", dict(n=(10, 60, True)), lr_egim, dict(n=20), lambda p: int(p["n"]) + 1, ("lr_egim",), "Doğrusal regresyon eğimi"),
    "ppo": ("momentum", dict(hizli=(5, 20, True), yavas=(15, 60, True), sinyal=(3, 15, True)), ppo, dict(hizli=12, yavas=26, sinyal=9),
            lambda p: _E(max(int(p["yavas"]), int(p["hizli"]) + 1)) + _E(p["sinyal"]), ("ppo",), "Yüzde fiyat osilatörü; kamu formülü"),
    "dpo": ("dongu", dict(n=(10, 60, True)), dpo, dict(n=20), lambda p: int(p["n"]) + int(p["n"]) // 2 + 1, ("dpo",),
            "Trendden arındırılmış osilatör — NEDENSEL varyant (geçmiş ortalama)"),
    "ao": ("momentum", dict(hizli=(3, 10, True), yavas=(20, 60, True)), ao, dict(hizli=5, yavas=34), lambda p: int(p["yavas"]) + 1,
           ("ao",), "Bill Williams Awesome Oscillator"),
    "stochrsi": ("osilator_aralik", dict(rsi_n=(5, 30, True), n=(5, 30, True), k=(2, 5, True), d=(2, 5, True)), stochrsi,
                 dict(rsi_n=14, n=14, k=3, d=3), lambda p: _W(p["rsi_n"]) + int(p["n"]) + int(p["k"]) + int(p["d"]), ("stochrsi",),
                 "Chande & Kroll StochRSI"),
    "tsi": ("momentum", dict(uzun=(15, 40, True), kisa=(5, 20, True), sinyal=(5, 15, True)), tsi, dict(uzun=25, kisa=13, sinyal=7),
            lambda p: _E(p["uzun"]) + _E(p["kisa"]) + _E(p["sinyal"]) + 1, ("tsi_blau",), "William Blau TSI"),
    "uo": ("osilator_aralik", dict(n1=(4, 10, True), n2=(10, 20, True), n3=(20, 40, True), alt=(20.0, 40.0, False)), uo,
           dict(n1=7, n2=14, n3=28, alt=30.0), lambda p: int(p["n3"]) + 1, ("uo",), "Larry Williams Ultimate Oscillator"),
    "psy": ("duyarlilik", dict(n=(8, 30, True), alt=(20.0, 40.0, False)), psy, dict(n=12, alt=25.0), lambda p: int(p["n"]) + 1,
            ("psy",), "Psikolojik çizgi"),
    "qstick": ("mum_govde", dict(n=(4, 30, True)), qstick, dict(n=8), lambda p: int(p["n"]), ("qstick",), "Tushar Chande Qstick"),
    "elder_ray": ("trend_guc", dict(n=(8, 40, True)), elder_ray, dict(n=13), lambda p: _E(p["n"]), ("elder_ray",),
                  "Alexander Elder Bull/Bear Power"),
    "efi": ("hacim_kuvvet", dict(n=(2, 30, True)), efi, dict(n=13), lambda p: _E(p["n"]) + 1, ("efi",), "Alexander Elder Force Index"),
    "chaikin_osc": ("hacim_akis", dict(hizli=(2, 6, True), yavas=(8, 20, True)), chaikin_osc, dict(hizli=3, yavas=10),
                    lambda p: _E(p["yavas"]), ("chaikin_osc",), "Marc Chaikin osilatörü"),
    "coppock": ("momentum_uzun", dict(r1=(8, 20, True), r2=(6, 16, True), n=(6, 14, True)), coppock, dict(r1=14, r2=11, n=10),
                lambda p: max(int(p["r1"]), int(p["r2"])) + int(p["n"]) + 1, ("coppock",), "Edwin Coppock eğrisi"),
    "rmi": ("osilator_momentum", dict(n=(8, 30, True), m=(2, 10, True), alt=(20.0, 40.0, False)), rmi, dict(n=20, m=5, alt=30.0),
            lambda p: _W(p["n"]) + int(p["m"]) + 1, ("rmi",), "Roger Altman RMI"),
    "bop": ("mum_govde", dict(n=(5, 30, True)), bop, dict(n=14), lambda p: int(p["n"]), ("bop",), "Güç dengesi (Balance of Power)"),
})
VARSAYILAN = {k: v[3] for k, v in GENIS.items()}


def isinma(kod, p):
    return int(GENIS[kod][4](p))


# Temel 12 ailenin kartları (egitim.OZELLIKLER)
TEMEL_KART = dict(ema_x=("ema_9_21", "ema50_200", "sma20_50", "sma50_200"), sma_fiyat=("sma20", "sma50", "sma100", "sma200"),
                  rsi_aralik=("rsi", "rsi7", "rsi2"), macd=("macd",), roc=("roc",), donchian=("donchian", "donchian55", "donchian10"),
                  bollinger=("bollinger", "bb_disi"), stoch=("stoch", "stoch_hizli"), obv_egim=("obv",), atr_momentum=("momentum",),
                  vwap_sapma=("vwap",), ters_donus=())
# Parametresi OLMAYAN (tanımı gereği sabit) kartlar — yapay parametre eklenmez
PARAMETRESIZ = {"heikin_ashi", "mum_yonu", "yutan", "cekic", "onceki_gun", "gun_acilis", "hafta_acilis", "pivot", "vwap_hafta",
                "adl", "pvt", "clv", "ehlers_it", "ichimoku_tk"}
# Gerekli veri OHLCV arşivinde yok
VERI_YOK = {"cvd": "gerçek taker alış hacmi (işlem kaydı) gerekir; 1 dk OHLCV'de yok — Reservoir fills ile türetilebilir (ayrı iş)",
            "obi": "canlı emir defteri; geçmiş L2 arşivi bağlanmadı"}


def kapsam():
    """124 kartın parametre optimizasyon kapsamı. Dönüş: dict(surum, kart{kod: dict(durum, kod_parametrik, ...)}, sayim)."""
    from nexora.v8 import kartlar as KR
    ters = {}
    for k, kartlar in TEMEL_KART.items():
        for x in kartlar: ters[x] = ("TEMEL_PARAMETRIK", k)
    for k, v in GENIS.items():
        for x in v[5]: ters.setdefault(x, ("GENIS_PARAMETRIK", k))
    out = {}
    for kart in KR.kartlar({}):
        kod = kart["kod"]; rol = kart.get("rol")
        if rol not in ("yon", "canli"): d = ("KAPSAM_DISI", None, f"rol={rol} (yön oyu değil)")
        elif kod in VERI_YOK: d = ("VERI_YOK", None, VERI_YOK[kod])
        elif kod in ters: d = (*ters[kod], None)
        elif kod in PARAMETRESIZ: d = ("PARAMETRESIZ", None, "tanımı gereği sabit; yapay parametre eklenmez")
        else: d = ("BEKLIYOR", None, f"parametreli ({kart.get('parametre')}) ama parametrik vektörel hesap henüz yok — sabit ayarla havuzda")
        out[kod] = dict(durum=d[0], kod_parametrik=d[1], not_=d[2], kart_parametre=kart.get("parametre"))
    say = {}
    for v in out.values(): say[v["durum"]] = say.get(v["durum"], 0) + 1
    return dict(surum=PZ_SURUM, kart=out, sayim=say)
