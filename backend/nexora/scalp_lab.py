"""7.3 Backtest Laboratuvarı istatistik çekirdeği (saf Python; canlı motor ve rapor da kullanır).

  wilson(k, n)          kazanma oranının %95 Wilson güven aralığı
  binom_p(k, n, p0)     tek yönlü test: H0 "gerçek oran ≤ p0" (başa baş); küçük p → oran başa başın üstünde
  holm(p), bh(p)        çoklu test düzeltmesi (Holm: aile hata oranı; Benjamini–Hochberg: yanlış keşif oranı)
  karne(sonuclar, odeme) kazanma oranı, güven aralığı, net K/Z, profit factor, beklenen değer, en büyük düşüş, en uzun kayıp serisi
"""
import math


def wilson(k, n, z=1.959964):
    if n <= 0: return 0.0, 1.0
    p = k / n; d = 1 + z * z / n
    m = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, m - h), min(1.0, m + h)


def _log_binom_pmf(k, n, p):
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) + k * math.log(p) + (n - k) * math.log1p(-p)


def binom_p(k, n, p0):
    """P(X ≥ k | n, p0). n ≤ 20000 için kesin (log uzayında toplam), üstünde süreklilik düzeltmeli normal yaklaşım."""
    if n <= 0: return 1.0
    if k <= 0: return 1.0
    if n <= 20000:
        logs = [_log_binom_pmf(i, n, p0) for i in range(k, n + 1)]
        m = max(logs)
        return min(1.0, math.exp(m) * sum(math.exp(x - m) for x in logs))
    mu, sd = n * p0, math.sqrt(n * p0 * (1 - p0))
    z = (k - 0.5 - mu) / sd
    return 0.5 * math.erfc(z / math.sqrt(2))


def holm(pler):
    m = len(pler); sira = sorted(range(m), key=lambda i: pler[i]); out = [1.0] * m; en = 0.0
    for r, i in enumerate(sira):
        en = max(en, min(1.0, (m - r) * pler[i])); out[i] = en
    return out


def bh(pler):
    m = len(pler); sira = sorted(range(m), key=lambda i: pler[i], reverse=True); out = [1.0] * m; en = 1.0
    for r, i in enumerate(sira):
        en = min(en, pler[i] * m / (m - r)); out[i] = min(1.0, en)
    return out


def karne(sonuclar, odeme):
    """sonuclar: zaman sırasıyla +1 (kazandı) / −1 (kaybetti) / 0 (berabere, iade). Birim tutar (1) ile."""
    kaz = sum(1 for s in sonuclar if s > 0); kay = sum(1 for s in sonuclar if s < 0); n = kaz + kay
    eq = tepe = dus = 0.0; seri = en_uzun = 0
    for s in sonuclar:
        if s > 0: eq += odeme; seri = 0
        elif s < 0: eq -= 1; seri += 1; en_uzun = max(en_uzun, seri)
        tepe = max(tepe, eq); dus = max(dus, tepe - eq)
    a, u = wilson(kaz, n)
    return dict(n=n, kazanan=kaz, berabere=len(sonuclar) - n, oran_pct=round(100 * kaz / n, 2) if n else None,
                ci_alt=round(100 * a, 2), ci_ust=round(100 * u, 2), net=round(kaz * odeme - kay, 2),
                pf=round(kaz * odeme / kay, 3) if kay else None, ev=round((kaz * odeme - kay) / n, 4) if n else None,
                maks_dusus=round(dus, 2), en_uzun_seri=en_uzun)
