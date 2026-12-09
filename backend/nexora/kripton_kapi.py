"""NATIVE INTELLIGENCE V1 — Kripton kapısı (tek anahtar).

Kripton stratejileri aktif karardan çıkarılır; kod, karne, katalog ve geçmiş kayıtlar SİLİNMEZ (pasif arşiv).
  NEXORA_KRIPTON=pasif (varsayılan): 24 Kripton uzmanı ve karnedeki Kripton kombinasyonları sinyal üretmez; Kripton'a özgü
      göstergeleri kümelerinde kullanan İndikatör Havuzu modelleri HOLD (sinyal yok) verir — eğitilmiş model, üyeleri eksik
      bırakılarak sessizce değiştirilmez.
  NEXORA_KRIPTON=aktif: 7.4 / 8.0.1 davranışı aynen (yalnız geri alma).
NATIVE V2: pasifte Kripton'a özgü 15 gösterge HİÇ hesaplanmaz (alanları `g`'de yoktur; sıfır ya da sahte değer yazılmaz);
  EMA 100 / RSI 7 ortak_matematik.OrtakGostergeler ile hesaplanır. Laboratuvar betikleri Kripton'u kendiliğinden AÇMAZ: eski araştırma
  yalnız `--kripton-arastirma` bayrağıyla, o süreç içinde (arastirma_modu_ac) açılır; servis ortamından açılamaz.
Değer her çağrıda okunur; servis ortamı değişince yeniden başlatma gerekir (yeniden başlatma sahibin kararıdır).
Kripton'un kaldırılması bir finansal sonuç DEĞİLDİR; kârlılık etkisi ölçülmemiştir.
"""
import os

from nexora.ortak_matematik import OrtakGostergeler
from nexora.scalp_kripton import KRIPTON_GOSTERGELER, KRIPTON_OZET

# EMA 100 ve RSI 7 standart göstergelerdir (ortak matematik); yalnızca katalogda Kripton altında listelenir.
ORTAK = frozenset(("ema100", "rsi7"))
OZGU_GOSTERGELER = frozenset(k for k, *_ in KRIPTON_GOSTERGELER) - ORTAK
DURUM_ACIKLAMA = ("Kripton stratejileri pasif arşivde: yön oylamasına, strateji kombinasyonlarına ve havuz kararına katılmaz. "
                  "Geçmiş kayıtlar ve araştırma sonuçları korunur. Bu bir kârlılık iddiası değildir.")


# Kripton'a özgü göstergelerin `g` alanları (pasifte yazılmaz). Özet alanları + ara sinyal alanları.
OZGU_ALANLAR = frozenset(KRIPTON_OZET) - ORTAK | frozenset(("ce_sinyal", "ha_fitilsiz", "ht_sinyal", "qqe_cizgi", "rf_sinyal",
                                                             "trf_sinyal", "zlmacd_sinyal"))
ORTAK_ALANLAR = ORTAK
ARASTIRMA_BAYRAGI = "--kripton-arastirma"
_arastirma = False


def arastirma_modu_ac():
    """Yalnız çevrimdışı laboratuvar süreci içinde (bayrakla). Ortam değişkeni değildir; servislere sızmaz."""
    global _arastirma
    _arastirma = True


def arastirma_modu():
    return _arastirma


def lab_kapisi(argv):
    """Laboratuvar betikleri: bayrak varsa araştırma modunu açar ve argv'den çıkarır; yoksa ve Kripton pasifse çalışmayı reddeder
    (Kripton sütunları sıfırla dolup sahte araştırma verisi üretmesin)."""
    if ARASTIRMA_BAYRAGI in argv:
        argv.remove(ARASTIRMA_BAYRAGI); arastirma_modu_ac(); return argv
    if not aktif():
        raise SystemExit(f"Kripton pasif arşivde: bu laboratuvar Kripton sütunları üretir. Eski araştırmayı yeniden üretmek için "
                         f"açık araştırma modu: {ARASTIRMA_BAYRAGI}")
    return argv


def aktif():
    return _arastirma or os.environ.get("NEXORA_KRIPTON", "pasif").strip().lower() == "aktif"


def ortak_ekle(sahip, mum, g):
    """Pasif mod: yalnız ortak EMA 100 / RSI 7 (sahip başına tek durum)."""
    o = sahip.__dict__.get("_ortak_gos")
    if o is None: o = sahip.__dict__["_ortak_gos"] = OrtakGostergeler()
    return o.ekle(mum, g)


def sozlesme_ihlalleri(ozellikler):
    """Bağımlılık sözleşmesi: bir modelin canlı `g` özellik adlarından Kripton'a özgü olanlar (pasifte hiç gelmez). Boş liste = uyumlu."""
    return sorted(set(ozellikler) & OZGU_ALANLAR)


def durum():
    return "AKTIF" if aktif() else "PASIF_ARSIV"


def havuz_bagimli(model):
    """Havuz modelinin kümelerinde Kripton'a özgü gösterge var mı?"""
    return any(k in OZGU_GOSTERGELER for uy in model.kumeler for k in uy)
