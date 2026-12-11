"""Risk bütçesi, kilitler (latch), seri ve günlük devir (master doc 03/05).

B = max(0, E0*limit/100 + D - R)   E0: gün başı bakiye, D: gün içi gerçekleşen K/Z,
R: açık pozisyonların azami riski. Yeni stake ≤ B ve ≤ serbest nakit.
Kilitler (STOP/RISK_STOP/PROFIT_LOCK) yeniden başlatma ve gün değişiminde KORUNUR;
yalnız açık kullanıcı komutuyla (RESET_LATCH) kalkar. Martingale yok.
"""
from __future__ import annotations

from dataclasses import dataclass, replace, field
from decimal import Decimal
from typing import FrozenSet, Optional

from .muhasebe import dec, pozitif, MuhasebeHatasi

KILITLER = ("STOP", "RISK_STOP", "PROFIT_LOCK")
GUN_MS = 86_400_000


def zarar_butcesi(e0, limit_pct, gunluk_kar, acik_risk) -> Decimal:
    b = dec(e0) * dec(limit_pct) / 100 + dec(gunluk_kar) - dec(acik_risk)
    return b if b > 0 else Decimal(0)


def seri_sonrasi(seri: int, sonuc: str) -> int:
    """LOSS +1, WIN sıfırlar, TIE/INVALID/VOID değiştirmez."""
    if sonuc == "LOSS":
        return seri + 1
    if sonuc == "WIN":
        return 0
    if sonuc in ("TIE", "INVALID", "VOID"):
        return seri
    raise MuhasebeHatasi(f"bilinmeyen sonuç {sonuc}")


@dataclass(frozen=True)
class RiskDurumu:
    gun: int                       # UTC gün indeksi (ms // GUN_MS)
    e0: Decimal                    # gün başı bakiye
    bakiye: Decimal
    gunluk_kar: Decimal = Decimal(0)
    seri: int = 0
    kilitler: FrozenSet[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class RiskAyari:
    zarar_limit_pct: Decimal = Decimal("10")
    kar_kilit_pct: Optional[Decimal] = None   # None: kapalı
    seri_limit: Optional[int] = None          # None: kapalı


def gun_devri(d: RiskDurumu, simdi_ms: int) -> RiskDurumu:
    """Yeni UTC günü: e0 ve günlük K/Z sıfırlanır; KİLİTLER ve seri korunur."""
    g = simdi_ms // GUN_MS
    if g <= d.gun:
        return d
    return replace(d, gun=g, e0=d.bakiye, gunluk_kar=Decimal(0))


def sonuc_uygula(d: RiskDurumu, ayar: RiskAyari, sonuc: str, pnl) -> RiskDurumu:
    p = Decimal(0) if pnl is None else dec(pnl)      # INVALID/VOID: bakiye değişmez
    yeni = replace(d, bakiye=d.bakiye + p, gunluk_kar=d.gunluk_kar + p,
                   seri=seri_sonrasi(d.seri, sonuc))
    kil = set(yeni.kilitler)
    if zarar_butcesi(yeni.e0, ayar.zarar_limit_pct, yeni.gunluk_kar, 0) <= 0:
        kil.add("RISK_STOP")
    if ayar.kar_kilit_pct is not None and yeni.gunluk_kar >= yeni.e0 * dec(ayar.kar_kilit_pct) / 100:
        kil.add("PROFIT_LOCK")
    if ayar.seri_limit is not None and yeni.seri >= ayar.seri_limit:
        kil.add("RISK_STOP")
    return replace(yeni, kilitler=frozenset(kil))


def giris_izni(d: RiskDurumu, ayar: RiskAyari, stake, serbest_nakit, acik_risk=0) -> tuple:
    s = pozitif(stake, "stake")
    if d.kilitler:
        return False, "LATCH_" + "_".join(sorted(d.kilitler))
    b = zarar_butcesi(d.e0, ayar.zarar_limit_pct, d.gunluk_kar, acik_risk)
    if s > b:
        return False, "LOSS_BUDGET"
    if s > dec(serbest_nakit):
        return False, "FREE_CASH"
    return True, "OK"


def kilit_ekle(d: RiskDurumu, kilit: str) -> RiskDurumu:
    if kilit not in KILITLER:
        raise MuhasebeHatasi("bilinmeyen kilit")
    return replace(d, kilitler=d.kilitler | {kilit})


def kilit_kaldir(d: RiskDurumu, kilit: str) -> RiskDurumu:
    """Yalnız açık kullanıcı komutu ile çağrılır (durum makinesi RESET_LATCH)."""
    return replace(d, kilitler=d.kilitler - {kilit})
