"""NATIVE INTELLIGENCE V1 — Kripton kapısı (tek anahtar).

Kripton stratejileri aktif karardan çıkarılır; kod, karne, katalog ve geçmiş kayıtlar SİLİNMEZ (pasif arşiv).
  NEXORA_KRIPTON=pasif (varsayılan): 24 Kripton uzmanı ve karnedeki Kripton kombinasyonları sinyal üretmez; Kripton'a özgü
      göstergeleri kümelerinde kullanan İndikatör Havuzu modelleri HOLD (sinyal yok) verir — eğitilmiş model, üyeleri eksik
      bırakılarak sessizce değiştirilmez. Göstergeler hesaplanmaya devam eder (ekran, araştırma, geri dönüş).
  NEXORA_KRIPTON=aktif: 7.4 / 8.0.1 davranışı aynen (geri alma; laboratuvar betikleri bunu kullanır).
Değer her çağrıda okunur; servis ortamı değişince yeniden başlatma gerekir (yeniden başlatma sahibin kararıdır).
Kripton'un kaldırılması bir finansal sonuç DEĞİLDİR; kârlılık etkisi ölçülmemiştir.
"""
import os

from nexora.scalp_kripton import KRIPTON_GOSTERGELER

# EMA 100 ve RSI 7 standart göstergelerdir (ortak matematik); yalnızca katalogda Kripton altında listelenir.
ORTAK = frozenset(("ema100", "rsi7"))
OZGU_GOSTERGELER = frozenset(k for k, *_ in KRIPTON_GOSTERGELER) - ORTAK
DURUM_ACIKLAMA = ("Kripton stratejileri pasif arşivde: yön oylamasına, strateji kombinasyonlarına ve havuz kararına katılmaz. "
                  "Geçmiş kayıtlar ve araştırma sonuçları korunur. Bu bir kârlılık iddiası değildir.")


def aktif():
    return os.environ.get("NEXORA_KRIPTON", "pasif").strip().lower() == "aktif"


def durum():
    return "AKTIF" if aktif() else "PASIF_ARSIV"


def havuz_bagimli(model):
    """Havuz modelinin kümelerinde Kripton'a özgü gösterge var mı?"""
    return any(k in OZGU_GOSTERGELER for uy in model.kumeler for k in uy)
