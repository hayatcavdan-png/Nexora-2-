"""P0-1: gerçek UTC zaman damgası, bozuk / tekrar / sırasız / eksik / geç mum kapısı, ısınma ve yeniden başlatma paritesi.

Kurallar (lab, gölge ve canlı aynı sınıfı kullanır):
  - Mum t = başlangıç (sn, UTC epoch). t % tf == 0 olmalı; OHLC sonlu ve pozitif, l ≤ min(o, c) ≤ max(o, c) ≤ h, hacim ≥ 0.
  - Aynı t ikinci kez gelirse TEKRAR → reddedilir (üstüne yazılmaz). t geriye giderse SIRASIZ → reddedilir.
  - t > son_t + tf ise BOSLUK: gösterge durumu sıfırlanır (eksik mum uydurulmaz) ve ısınma sayacı baştan başlar.
  - Mum kapanışı (t + tf) şimdiki zamandan sonraysa KAPANMAMIS → reddedilir (yeniden çizim yok).
  - Mumun alındığı an kapanıştan `gec_tolerans_sn` sonra ise GEC: değer kaydedilir ama karar geçersiz (karar anı kaçtı).
  - Karar ancak son sıfırlamadan bu yana en az `isinma` tam mum görüldüyse geçerlidir.
Nedensel zaman damgaları: feature_available_at ≤ decision_at ≤ entry_at < label_end_at ≤ label_available_at.
"""
import math
from dataclasses import asdict, dataclass

ISINMA_MUM = 250            # lab ve canlı gölge aynı: son sıfırlamadan bu yana en az bu kadar kesintisiz tam mum (havuz_golge.EN_AZ_MUM)
KABUL, TEKRAR, SIRASIZ, BOSLUK, BOZUK, HIZASIZ, KAPANMAMIS, GEC = (
    "kabul", "tekrar", "sirasiz", "bosluk", "bozuk", "hizasiz", "kapanmamis", "gec")
RED = frozenset((TEKRAR, SIRASIZ, BOZUK, HIZASIZ, KAPANMAMIS))


def mum_bozuk_mu(m):
    """(t, o, h, l, c, v, ...) için yapısal bozukluk nedeni ya da None."""
    try:
        t, o, h, l, c, v = m[:6]
    except (TypeError, ValueError):
        return "alan eksik"
    for x in (o, h, l, c, v):
        if x is None or not math.isfinite(float(x)): return "sonlu değil"
    if min(o, h, l, c) <= 0: return "fiyat ≤ 0"
    if v < 0: return "hacim < 0"
    if l > min(o, c) + 1e-12 * abs(c) or h < max(o, c) - 1e-12 * abs(c) or l > h: return "OHLC tutarsız"
    return None


class MumKapisi:
    """Tek seri (sembol × tf) için mum kapısı. gir(mum, simdi, alinma) → (durum, gecerli_karar, sifirla)."""

    def __init__(self, tf, isinma, gec_tolerans_sn=None):
        self.tf, self.isinma = int(tf), int(isinma)
        self.gec_tol = float(gec_tolerans_sn if gec_tolerans_sn is not None else max(2.0, 0.05 * tf))
        self.son_t = None; self.ardisik = 0
        self.sayac = dict.fromkeys((KABUL, TEKRAR, SIRASIZ, BOSLUK, BOZUK, HIZASIZ, KAPANMAMIS, GEC), 0)

    def gir(self, mum, simdi=None, alinma=None):
        t = int(mum[0])
        if mum_bozuk_mu(mum):
            self.sayac[BOZUK] += 1; return BOZUK, False, False
        if t % self.tf:
            self.sayac[HIZASIZ] += 1; return HIZASIZ, False, False
        if simdi is not None and t + self.tf > simdi:
            self.sayac[KAPANMAMIS] += 1; return KAPANMAMIS, False, False
        if self.son_t is not None and t == self.son_t:
            self.sayac[TEKRAR] += 1; return TEKRAR, False, False
        if self.son_t is not None and t < self.son_t:
            self.sayac[SIRASIZ] += 1; return SIRASIZ, False, False
        sifirla = self.son_t is not None and t != self.son_t + self.tf
        if sifirla:
            self.sayac[BOSLUK] += 1; self.ardisik = 0
        self.son_t = t; self.ardisik += 1
        durum = BOSLUK if sifirla else KABUL
        gec = alinma is not None and alinma - (t + self.tf) > self.gec_tol
        if gec: self.sayac[GEC] += 1
        else: self.sayac[KABUL] += 1
        return (GEC if gec else durum), (self.ardisik > self.isinma and not gec), sifirla

    def durum(self):
        return dict(tf=self.tf, isinma=self.isinma, son_t=self.son_t, ardisik=self.ardisik, sayac=dict(self.sayac))


def bitisik_kuyruk(mumlar, tf, en_cok=None):
    """Kapanmış mum listesinin SON kesintisiz parçası (ör. canlı gölge: boşluğun ötesine gösterge taşınmaz).
    Sırasız ya da tekrarlı liste ValueError (sessiz düzeltme yok)."""
    if not mumlar: return []
    for a, b in zip(mumlar, mumlar[1:]):
        if b[0] <= a[0]: raise ValueError("mum listesi sırasız ya da tekrarlı")
    i = len(mumlar) - 1
    while i > 0 and mumlar[i][0] - mumlar[i - 1][0] == tf: i -= 1
    out = mumlar[i:]
    return out[-en_cok:] if en_cok else out


@dataclass(frozen=True)
class NedenselZaman:
    feature_available_at: float
    decision_at: float
    entry_at: float
    label_end_at: float
    label_available_at: float

    def dogrula(self):
        z = (self.feature_available_at, self.decision_at, self.entry_at, self.label_end_at, self.label_available_at)
        if not (z[0] <= z[1] <= z[2] < z[3] <= z[4]):
            raise ValueError(f"nedensel sıra bozuk: {asdict(self)}")
        return self

    def sozluk(self):
        return asdict(self)


def etiket_zamani(mum_t, tf, vade_sn, giris_gecikme_sn=0.0, etiket_gecikme_sn=60.0):
    """Kapanmış mumdan karar: özellik kapanışta (t + tf), karar aynı an, giriş + gecikme, etiket vade sonunda; etiket ancak
    son 1 dk kaydı kapanınca bilinir (varsayılan +60 sn)."""
    f = mum_t + tf
    return NedenselZaman(f, f, f + giris_gecikme_sn, f + giris_gecikme_sn + vade_sn,
                         f + giris_gecikme_sn + vade_sn + etiket_gecikme_sn).dogrula()


def egitime_girer_mi(z, egitim_bitis):
    """Eğitim satırı yalnız etiketi eğitim sınırından ÖNCE bilinirse kullanılabilir (sızıntı yok)."""
    return z.label_available_at <= egitim_bitis


def yeniden_baslatma_paritesi(mumlar, uret, isinma, baslangiclar):
    """Sürekli çalışma ile `bas` noktasında yeniden başlayıp yalnız `isinma` mumluk geçmişle ısınan çalışma arasında,
    ısınmadan SONRAKİ ilk karar noktalarında çıktı eşitliği. uret(mumlar) → [çıktı] (her mum için).
    Dönüş: dict(karsilastirilan, farkli, oran, ornek) — sıfır fark iddia edilmez, ölçülür."""
    tam = uret(mumlar)
    kars = fark = 0; ornek = []
    for bas in baslangiclar:
        if bas < isinma or bas >= len(mumlar): continue
        parca = uret(mumlar[bas - isinma:])
        for j in range(isinma, len(parca)):
            i = bas - isinma + j
            kars += 1
            if parca[j] != tam[i]:
                fark += 1
                if len(ornek) < 5: ornek.append(dict(i=i, surekli=tam[i], yeniden=parca[j]))
    return dict(karsilastirilan=kars, farkli=fark, oran=None if not kars else fark / kars, ornek=ornek)
