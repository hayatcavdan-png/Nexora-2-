"""Gösterge bazlı ısınma (warm-up) hesabı — 9 zaman dilimi.

Her gösterge için gereken TAM bar sayısı formülden hesaplanır (sabit 250 bar varsayımı yerine). Üstel/Wilder ortalamalar
için yakınsama: başlangıç ağırlığı ≤ %2 → bar ≥ ln(50)·n ≈ 3.92·n (EMA α=2/(n+1) için ~2n·1.96; güvenli taraf 4n).
1 dk geçmiş ihtiyacı = bar × mum_dk; 180 dk UTC hizalı (00/03/06/... UTC) olduğu için ilk tam bar beklenir (+1 bar).

Örnek: EMA200 → 800 bar; 240 dk'da 800×240 = 192.000 dk (≈133 gün) 1 dk geçmiş; 1 dk'da 800 dk.
"""
import math

ISINMA_SURUM = "v8-isinma-1"
ISINMA_TABAN = 147                    # her boşluksuz parçada asgari ısınma (bar); göstergeye özgü ısınma bunun ÜSTÜNE eklenir
YAKINSAMA = math.log(50.0)            # başlangıç etkisi ≤ %2


def _ust(n): return int(math.ceil(YAKINSAMA * (int(n) + 1) / 2.0 * 2))   # EMA α=2/(n+1): bar ≥ ln(50)/α ≈ 1.96(n+1)


def _wilder(n): return int(math.ceil(YAKINSAMA * int(n)))                  # Wilder α=1/n: bar ≥ ln(50)·n


def gereken_bar(kod, p):
    """egitim.OZELLIKLER kodları + genel EMA/SMA. Dönüş: tam bar sayısı (ilk geçerli değer + yakınsama)."""
    if kod in ("ema",): return _ust(p["n"])
    if kod in ("sma",): return int(p["n"])
    if kod == "ema_x": return _ust(max(int(p["yavas"]), int(p["hizli"]) + 1))
    if kod == "sma_fiyat": return int(p["n"])
    if kod == "rsi_aralik": return _wilder(p["n"]) + 1
    if kod == "macd": return _ust(max(int(p["yavas"]), int(p["hizli"]) + 1)) + _ust(p["sinyal"])
    if kod == "roc": return int(p["n"]) + 1
    if kod == "donchian": return int(p["n"]) + 1
    if kod == "bollinger": return int(p["n"])
    if kod == "stoch": return int(p["n"]) + int(p["d"])
    if kod == "obv_egim": return int(p["n"]) + 1
    if kod == "atr_momentum": return _wilder(p["n"]) + 1
    if kod == "vwap_sapma": return int(p["n"])
    if kod == "ters_donus": return int(p["n"]) + 1
    from nexora.v8 import parametre_zekasi as PZ
    if kod in PZ.GENIS: return PZ.isinma(kod, p)
    raise KeyError(f"ısınma formülü yok: {kod}")


def gereken_dk(kod, p, mum_dk):
    """1 dk geçmiş ihtiyacı (UTC hizası için +1 bar)."""
    return (gereken_bar(kod, p) + 1) * int(mum_dk)


def profil_isinma(secim, mum_dk):
    """secim: [(kod, p)] → dict(bar, dk, gosterge{kod: bar}). Profilin ısınması en uzun göstergedir."""
    g = {kod: gereken_bar(kod, p) for kod, p in secim}
    b = max(g.values()) if g else 0
    return dict(surum=ISINMA_SURUM, bar=b, dk=(b + 1) * int(mum_dk), gosterge=g)


def sinyal_izni(secim, mum_dk, mevcut_tam_bar):
    """Yetersiz geçmişte sinyal YOK. Dönüş: (izin, neden)."""
    i = profil_isinma(secim, mum_dk)
    if mevcut_tam_bar < i["bar"]:
        eksik = max(i["gosterge"], key=i["gosterge"].get)
        return False, f"ısınma yetersiz: {mevcut_tam_bar} < {i['bar']} tam bar ({eksik}); {i['dk']} dk 1 dk geçmiş gerekir"
    return True, "ok"


def tablo(secim_by_profil):
    """{profil_id: (secim, mum_dk)} → {profil_id: profil_isinma}"""
    return {pid: profil_isinma(s, dk) for pid, (s, dk) in secim_by_profil.items()}
