"""Bölüm risk kuralları: grup + toplam korelasyonlu risk, limit ARTIRILAMAZ, martingale yok, açık işlem varken parametre değişmez.

Bu modül yalnız denetleyicidir (karar vermez, emir açmaz). Mevcut motorların risk sabitleri (scalp_master.RISK, hl_paper) DEĞİŞMEDİ;
yeni profil motorları bu denetleyiciden geçmek zorundadır."""
from dataclasses import asdict, dataclass, replace


@dataclass(frozen=True)
class Sinir:
    islem_pct: float = 0.005        # işlem başına varlığın en çok bu kadarı
    grup_pct: float = 0.015         # aynı grup (HL / BTC / Scalping) açık riski
    toplam_pct: float = 0.03        # bütün gruplar
    korelasyon_esik: float = 0.8    # |ρ| ≥ eşik → aynı küme (aynı yönlü ise riskler toplanır)
    kume_pct: float = 0.01          # korelasyonlu küme riski
    surum: str = "v8-risk-1"


def limit_degisikligi(eski, yeni):
    """Yalnız SIKILAŞTIRMA serbest. Herhangi bir limit büyürse / eşik gevşerse ValueError (risk artırılamaz)."""
    gevsek = [k for k in ("islem_pct", "grup_pct", "toplam_pct", "kume_pct") if getattr(yeni, k) > getattr(eski, k)]
    if yeni.korelasyon_esik > eski.korelasyon_esik: gevsek.append("korelasyon_esik")
    if gevsek: raise ValueError(f"risk limiti artırılamaz: {gevsek}")
    return yeni


def parametre_kilidi(acik, eski, yeni):
    """Açık işlem varken model/risk parametresi değişmez (işlem ortasında parametre değişimi yok)."""
    if acik and eski != yeni: raise ValueError(f"{len(acik)} açık işlem varken parametre değiştirilemez")
    return yeni


def _kumeler(acik, yeni, rho, esik):
    """yeni pozisyonla |ρ| ≥ eşik olan ve ETKİN yönü aynı olan açık pozisyonlar (ρ < 0 ise ters yön aynı risktir)."""
    out = []
    for p in acik:
        r = 1.0 if p["coin"] == yeni["coin"] else (rho(p["coin"], yeni["coin"]) if rho else None)
        if r is None: continue
        if abs(r) >= esik and p["yon"] * (1 if r > 0 else -1) == yeni["yon"]: out.append(p)
    return out


def kontrol(acik, yeni, deger, sinir=Sinir(), rho=None, temel_tutar=None):
    """acik: [dict(grup, coin, yon, tutar)], yeni: dict(grup, coin, yon, tutar). deger: toplam varlık. rho(a, b) → korelasyon ya da None.
    temel_tutar: kayıp serisinden BAĞIMSIZ temel boyut (martingale denetimi). Dönüş: (izin, neden)."""
    if deger <= 0: return False, "varlık yok"
    t = yeni["tutar"]
    if t <= 0: return False, "tutar ≤ 0"
    if t > sinir.islem_pct * deger + 1e-12: return False, f"işlem riski sınırı (%{100 * sinir.islem_pct:g})"
    if temel_tutar is not None and t > temel_tutar + 1e-12: return False, "martingale yasak: tutar temel boyutu aşamaz"
    g = sum(p["tutar"] for p in acik if p["grup"] == yeni["grup"])
    if g + t > sinir.grup_pct * deger + 1e-12: return False, f"grup riski sınırı ({yeni['grup']} %{100 * sinir.grup_pct:g})"
    if sum(p["tutar"] for p in acik) + t > sinir.toplam_pct * deger + 1e-12: return False, f"toplam risk sınırı (%{100 * sinir.toplam_pct:g})"
    k = _kumeler(acik, yeni, rho, sinir.korelasyon_esik)
    if sum(p["tutar"] for p in k) + t > sinir.kume_pct * deger + 1e-12:
        return False, f"korelasyonlu küme riski sınırı (%{100 * sinir.kume_pct:g}; {len(k)} eş yönlü pozisyon)"
    return True, None


def sozluk(s=Sinir()):
    return asdict(s)


__all__ = ["Sinir", "kontrol", "limit_degisikligi", "parametre_kilidi", "replace", "sozluk"]
