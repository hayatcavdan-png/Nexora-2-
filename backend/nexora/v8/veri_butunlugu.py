"""1 dk OHLCV bütünlük denetimi (Dot / Hydromancer dosyaları eğitime girmeden önce).

Hata (dosya kullanılmaz): boş veri, alan uzunluğu farkı, dakika başına hizasız zaman, tekrar eden / geriye giden zaman, sonlu
olmayan ya da ≤ 0 fiyat, h < max(o, c) / l > min(o, c) / h < l, negatif ya da sonlu olmayan hacim.
Boşluk (eksik dakika) hata DEĞİLDİR: sayılır ve raporlanır (onarım: nexora.v8.bosluk_onarim; kanıt yoksa doldurulmaz).
"""
import numpy as np

ALANLAR = ("t", "o", "h", "l", "c", "v")


def dogrula_ohlcv(d):
    """(rapor, hatalar). hatalar boşsa veri sözleşmeye uygundur."""
    hata = []; n = len(d["t"])
    if n == 0: return dict(satir=0), ["boş veri"]
    if any(len(d[k]) != n for k in ALANLAR): return dict(satir=n), ["alan uzunlukları farklı"]
    t = d["t"]; o, h, l, c, v = (d[k] for k in ALANLAR[1:])
    dt = np.diff(t)
    if np.any(t % 60 != 0): hata.append(f"dakika başına hizasız satır: {int(np.sum(t % 60 != 0))}")
    if np.any(dt == 0): hata.append(f"tekrar eden zaman: {int(np.sum(dt == 0))}")
    if np.any(dt < 0): hata.append(f"geriye giden zaman: {int(np.sum(dt < 0))}")
    fiyat = np.vstack([o, h, l, c])
    if not np.all(np.isfinite(fiyat)) or np.any(fiyat <= 0):
        hata.append("sonlu olmayan ya da ≤ 0 fiyat")
    else:
        bozuk = (h < np.maximum(o, c) - 1e-12) | (l > np.minimum(o, c) + 1e-12) | (h < l)
        if np.any(bozuk): hata.append(f"OHLC tutarsız satır: {int(np.sum(bozuk))}")
    if not np.all(np.isfinite(v)) or np.any(v < 0): hata.append("negatif / sonlu olmayan hacim")
    bosluk = int(np.sum(dt[dt > 60] // 60 - 1)) if n > 1 else 0
    return dict(satir=n, t_ilk=int(t[0]), t_son=int(t[-1]), eksik_dakika=bosluk,
                kapsama=round(n / max(1, (int(t[-1]) - int(t[0])) // 60 + 1), 6), sifir_hacim=int(np.sum(v == 0))), hata
