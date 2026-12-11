"""V20 Aşama 03 — merkezi, varsayılan-kapalı yetki politikası.

Ayrı kavramlar ayrı eylemlerdir; araştırma/mühür kilidi robot servisini veya piyasa verisini ENGELLEMEZ.
  ROBOT_SERVIS      robot sürecinin çalışması                  → serbest
  PIYASA_VERISI     salt okunur piyasa verisi alımı            → serbest
  ARASTIRMA         geliştirme verisiyle araştırma             → serbest (mühürlü veri hariç, bkz. veri_izni)
  SINYAL            sinyal üretimi (gölge/sanal)               → serbest
  SANAL_EMIR        sanal (VIRTUAL_PROXY) pozisyon açma        → yalnız kurucu + robot niyeti RUNNING
  GERCEK_EMIR       gerçek borsa emri                          → HER ZAMAN RED
  MUHURLU_TEST_AC   V5 mühürlü bağımsız test verisini açma     → tarih + kurucu onayı + ayrı onay bayrağı
  MODEL_EGITIM      model eğitimi                               → yalnız geliştirme ortamı + eğitim onayı
  URETIM_MODEL      üretim modelini değiştirme                  → kurucu + ayrı onay + model APPROVED
Her ret makine kodu ve kullanıcı açıklaması döndürür (APK'ya iletilir).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import FrozenSet, Optional

SERBEST = frozenset({"ROBOT_SERVIS", "PIYASA_VERISI", "ARASTIRMA", "SINYAL"})
EYLEMLER = SERBEST | {"SANAL_EMIR", "GERCEK_EMIR", "MUHURLU_TEST_AC", "MODEL_EGITIM", "URETIM_MODEL"}
MUHUR_ACILIS_MS = int(datetime(2026, 12, 18, 0, 10, tzinfo=timezone.utc).timestamp() * 1000)
MUHUR_PENCERE = ("2026-12-07", "2026-12-18")          # V5 mühürlü arşiv + 11–17 Aralık ayrılmış test
MUHUR_ARSIV_SHA256 = "cdd362686fa8ea19318e497ed17cfe267d62de85858fe3bfa076eef5c9abb6b7"


@dataclass(frozen=True)
class Baglam:
    rol: Optional[str] = None                 # "kurucu" | "uye" | None (sunucu auth'u belirler)
    ortam: str = "production"                 # "production" | "development"
    onaylar: FrozenSet[str] = field(default_factory=frozenset)   # açık kullanıcı onayları
    robot_niyeti: Optional[str] = None        # "RUNNING" | "STOPPED"
    model_durumu: Optional[str] = None        # "APPROVED" | ...
    now_ms: int = 0


@dataclass(frozen=True)
class Karar:
    izin: bool
    kod: str
    aciklama: str

    def json(self) -> dict:
        return {"allowed": self.izin, "code": self.kod, "message": self.aciklama}


def _red(kod: str, aciklama: str) -> Karar:
    return Karar(False, kod, aciklama)


def karar(eylem: str, b: Baglam) -> Karar:
    if eylem not in EYLEMLER:
        return _red("UNKNOWN_ACTION", "Tanımsız işlem; varsayılan olarak reddedildi")
    if eylem in SERBEST:
        return Karar(True, "ALLOWED", "Salt okunur/araştırma işlemi; işlem yetkisi gerektirmez")
    if eylem == "GERCEK_EMIR":
        return _red("REAL_ORDERS_DISABLED", "Gerçek emir bu sistemde kalıcı olarak kapalı")
    if eylem == "SANAL_EMIR":
        if b.rol != "kurucu":
            return _red("FORBIDDEN_ROLE", "Sanal robot yalnız kurucu hesabıyla yönetilir")
        if b.robot_niyeti != "RUNNING":
            return _red("ROBOT_NOT_RUNNING", "Robot başlatılmadan sanal pozisyon açılmaz")
        return Karar(True, "ALLOWED_VIRTUAL", "Sanal (VIRTUAL_PROXY_ONLY) pozisyon; gerçek emir yok")
    if eylem == "MUHURLU_TEST_AC":
        if b.now_ms < MUHUR_ACILIS_MS:
            return _red("SEALED_LOCKED", "Mühürlü V5 testi 18.12.2026 00:10 UTC öncesi açılamaz")
        if b.rol != "kurucu" or "sealed_open" not in b.onaylar:
            return _red("SEALED_APPROVAL_REQUIRED", "Tarih tek başına yetki değildir; kurucu onayı gerekir")
        return Karar(True, "ALLOWED_SEALED_EVAL", "Mühürlü test yalnız değerlendirme için açılabilir")
    if eylem == "MODEL_EGITIM":
        if b.ortam != "development":
            return _red("TRAINING_NOT_IN_PRODUCTION", "Üretim ortamında eğitim yapılmaz")
        if "training" not in b.onaylar:
            return _red("TRAINING_APPROVAL_REQUIRED", "Eğitim için açık onay gerekir")
        return Karar(True, "ALLOWED_TRAINING", "Geliştirme ortamında eğitim (mühürlü veri hariç)")
    # URETIM_MODEL
    if b.rol != "kurucu" or "model_change" not in b.onaylar:
        return _red("MODEL_CHANGE_APPROVAL_REQUIRED", "Üretim modeli yalnız kurucu onayıyla değişir")
    if b.model_durumu != "APPROVED":
        return _red("MODEL_NOT_APPROVED", "Bağımsız testten geçmemiş model üretime alınamaz")
    return Karar(True, "ALLOWED_MODEL_CHANGE", "Onaylı model değişimi")


def veri_izni(amac: str, gun_utc: str, b: Baglam) -> Karar:
    """Eğitim/optimizasyon/eşik/model seçimi için mühürlü pencere HER ZAMAN yasak.
    Değerlendirme (evaluation) yalnız MUHURLU_TEST_AC izniyle."""
    muhurlu = MUHUR_PENCERE[0] <= gun_utc < MUHUR_PENCERE[1]
    if not muhurlu:
        return Karar(True, "ALLOWED", "Geliştirme verisi")
    if amac in ("training", "optimization", "threshold", "model_selection"):
        return _red("SEALED_DATA_NO_TRAINING", "Mühürlü veri eğitim/ayar/seçimde kullanılamaz")
    if amac == "evaluation":
        return karar("MUHURLU_TEST_AC", b)
    return _red("SEALED_DATA_LOCKED", "Mühürlü veri kilitli")
