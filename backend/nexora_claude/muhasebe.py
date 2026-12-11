"""NEXORA CLAUDE — Decimal muhasebe çekirdeği (master doc 03).

Saf fonksiyonlar; IO yok, float yok. Tüm para değerleri Decimal.
Scalping: WIN=+payout*S, LOSS=-S, TIE=0, INVALID/VOID ayrı (bakiye değişmez).
Hyperliquid: TP/SL NOMİNAL üzerinden; kaldıraç yalnız teminatı değiştirir.
Funding bilinmiyorsa net=None ve durum FUNDING_UNKNOWN (asla sıfır sayılmaz).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_EVEN, InvalidOperation, getcontext
from typing import Iterable, Optional

getcontext().prec = 34

PAYOUT = Decimal("0.85")
BREAKEVEN_P = Decimal(1) / (Decimal(1) + PAYOUT)          # 0.540540...
SCALP_HORIZONS = (1, 3, 5)
HL_HORIZONS = (15, 30, 60, 120, 180, 240)
HL_LEVERAGES = (1, 2, 3)
HL_TP_PCTS = (3, 5, 10, 20)
HL_SL_PCT_DEFAULT = Decimal("10")
CENT = Decimal("0.01")


class MuhasebeHatasi(ValueError):
    """Geçersiz girdi — sessizce düzeltilmez."""


def dec(x) -> Decimal:
    if isinstance(x, float):
        raise MuhasebeHatasi("float kabul edilmez; str veya Decimal ver")
    if isinstance(x, bool):
        raise MuhasebeHatasi("bool para değeri olamaz")
    try:
        d = x if isinstance(x, Decimal) else Decimal(x)
    except (InvalidOperation, TypeError) as e:
        raise MuhasebeHatasi(f"sayı değil: {x!r}") from e
    if not d.is_finite():
        raise MuhasebeHatasi("sonlu olmayan değer")
    return d


def pozitif(x, ad: str = "değer") -> Decimal:
    d = dec(x)
    if d <= 0:
        raise MuhasebeHatasi(f"{ad} pozitif olmalı")
    return d


def q2(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_EVEN)


def _yon(yon: str) -> Decimal:
    if yon == "LONG":
        return Decimal(1)
    if yon == "SHORT":
        return Decimal(-1)
    raise MuhasebeHatasi("yön LONG/SHORT olmalı")


# ----------------------------------------------------------------- Scalping
SCALP_SONUCLAR = ("WIN", "LOSS", "TIE", "INVALID", "VOID")


def scalp_pnl(sonuc: str, stake, payout=PAYOUT) -> Optional[Decimal]:
    """INVALID/VOID → None: K/Z değil, ayrı sayılır (bakiye değişmez)."""
    s = pozitif(stake, "stake")
    p = dec(payout)
    if sonuc == "WIN":
        return p * s
    if sonuc == "LOSS":
        return -s
    if sonuc == "TIE":
        return Decimal(0)
    if sonuc in ("INVALID", "VOID"):
        return None
    raise MuhasebeHatasi(f"bilinmeyen scalp sonucu: {sonuc}")


def scalp_sonuc(yon: str, giris, cikis) -> str:
    """Yön + giriş/çıkış referans fiyatı → WIN/LOSS/TIE. Fiyat yoksa INVALID."""
    d = _yon(yon)
    if giris is None or cikis is None:
        return "INVALID"
    g, c = pozitif(giris, "giris"), pozitif(cikis, "cikis")
    if c == g:
        return "TIE"
    return "WIN" if d * (c - g) > 0 else "LOSS"


def scalp_ev(w, l, payout=PAYOUT) -> Decimal:
    """Birim stake başına beklenen değer: payout*w - l (TIE ağırlığı 0)."""
    return dec(payout) * dec(w) - dec(l)


# --------------------------------------------------------------- Hyperliquid
@dataclass(frozen=True)
class Hedef:
    nominal: Decimal
    kaldirac: int
    teminat: Decimal
    tp_usd: Decimal          # +N*tp/100
    sl_usd: Decimal          # -N*sl/100 (negatif)


def hedefler(nominal, tp_pct, sl_pct=HL_SL_PCT_DEFAULT, kaldirac: int = 1) -> Hedef:
    n = pozitif(nominal, "nominal")
    if kaldirac not in HL_LEVERAGES:
        raise MuhasebeHatasi("kaldıraç 1/2/3 olmalı")
    tp, sl = pozitif(tp_pct, "tp"), pozitif(sl_pct, "sl")
    return Hedef(n, kaldirac, n / Decimal(kaldirac), n * tp / 100, -(n * sl / 100))


def icra_fiyati(yon: str, bid, ask, kayma_bps, giris: bool) -> Decimal:
    """Gerçekleşebilir fiyat. LONG: giriş ask+kayma, çıkış bid-kayma. SHORT tersi.
    Spread yalnız bid/ask seçimiyle bir kez sayılır (çift sayım yok)."""
    _yon(yon)
    b, a = pozitif(bid, "bid"), pozitif(ask, "ask")
    if a < b:
        raise MuhasebeHatasi("ask < bid: çapraz kitap, INVALID")
    k = dec(kayma_bps) / Decimal(10000)
    if k < 0:
        raise MuhasebeHatasi("kayma negatif olamaz")
    alis = (yon == "LONG") == giris
    return a * (1 + k) if alis else b * (1 - k)


def funding_nakit(yon: str, miktar, olaylar: Optional[Iterable]) -> Optional[Decimal]:
    """Σ(-d·q·oracle·rate). olaylar=None → bilinmiyor (None). Boş liste → 0 (kanıtlı)."""
    d = _yon(yon)
    if olaylar is None:
        return None
    q = pozitif(miktar, "miktar")
    toplam = Decimal(0)
    for oracle, rate in olaylar:
        toplam += -d * q * pozitif(oracle, "oracle") * dec(rate)
    return toplam


@dataclass(frozen=True)
class HlSonuc:
    miktar: Decimal
    giris: Decimal
    cikis: Decimal
    brut: Decimal
    ucret: Decimal
    funding: Optional[Decimal]
    net: Optional[Decimal]
    durum: str               # NET_KNOWN | FUNDING_UNKNOWN
    proxy_funding_haric: Decimal


def hl_pnl(yon: str, nominal, giris_fiyat, cikis_fiyat, ucret_bps_giris, ucret_bps_cikis,
           funding_olaylari=None) -> HlSonuc:
    d = _yon(yon)
    n = pozitif(nominal, "nominal")
    e, x = pozitif(giris_fiyat, "giris"), pozitif(cikis_fiyat, "cikis")
    fi, fo = dec(ucret_bps_giris), dec(ucret_bps_cikis)
    if fi < 0 or fo < 0:
        raise MuhasebeHatasi("ücret negatif olamaz")
    q = n / e
    brut = d * q * (x - e)
    ucret = n * fi / 10000 + q * x * fo / 10000
    fund = funding_nakit(yon, q, funding_olaylari)
    proxy = brut - ucret
    if fund is None:
        return HlSonuc(q, e, x, brut, ucret, None, None, "FUNDING_UNKNOWN", proxy)
    return HlSonuc(q, e, x, brut, ucret, fund, proxy + fund, "NET_KNOWN", proxy)


def cikis_nedeni(net, hedef: Hedef, gecerli: bool, vade_doldu: bool,
                 sira_belirsiz: bool = False) -> str:
    """Öncelik: kanıt yok → WAIT_EVIDENCE; belirsiz sıralama → INVALID_AMBIGUOUS;
    risk (SL) > vade > TP > HOLD."""
    if not gecerli or net is None:
        return "WAIT_EVIDENCE"
    if sira_belirsiz:
        return "INVALID_AMBIGUOUS"
    v = dec(net)
    if v <= hedef.sl_usd:
        return "STOP_LOSS"
    if vade_doldu:
        return "EXPIRY"
    if v >= hedef.tp_usd:
        return "TAKE_PROFIT"
    return "HOLD"


def max_dusus(egri: Iterable) -> Decimal:
    tepe, mdd = None, Decimal(0)
    for v in egri:
        v = dec(v)
        tepe = v if tepe is None or v > tepe else tepe
        mdd = max(mdd, tepe - v)
    return mdd


def max_dusus_oran(egri: Iterable) -> Optional[Decimal]:
    """Tepeye göre oransal en büyük düşüş (referans math_core.max_drawdown ile aynı tanım)."""
    tepe, mdd = None, Decimal(0)
    for v in egri:
        v = pozitif(v, "bakiye")
        tepe = v if tepe is None or v > tepe else tepe
        mdd = max(mdd, (tepe - v) / tepe)
    return None if tepe is None else mdd
