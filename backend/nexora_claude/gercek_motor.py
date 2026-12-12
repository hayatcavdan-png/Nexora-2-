"""V23-03: gerçek Scalping/HL motoru için adaptör sözleşmesi (fail-closed).

Üretim robot kaynakları (GEREKLI_KAYNAKLAR) bu depoda YOK. Kaynaklar güvenle aktarıldığında, onları saran ince bir
modül yazılır: `motor_olustur()` → baslat/durdur/duraklat/devam/saglikli/gozlem yöntemli nesne ve `orders_enabled=False`.
Bu adaptör o nesneyi doğrular ve sarar; emir/işlem yöntemi DIŞARI AÇMAZ (yalnız yaşam döngüsü + gözlem).
Uyum testi: NEXORA_GERCEK_MOTOR_MODUL_UYUM=<modül> pytest tests_nexora_claude/test_v23_motor.py
"""
import importlib
from typing import Any

GEREKLI_KAYNAKLAR = ("nexora_robot*.py (Scalping ve Hyperliquid robot motorları)", "indicator_observer.py (gözlemci/telemetri)",
                     "üretimde /nexora-robot yolunu sunan süreç/servis tanımı (systemd birimi veya giriş betiği)")
YONTEMLER = ("baslat", "durdur", "duraklat", "devam", "saglikli", "gozlem")
SENTETIK_KAYNAKLAR = {"DEVELOPMENT_SYNTHETIC"}


class MotorSozlesmeHatasi(RuntimeError):
    pass


class GercekMotorAdaptoru:
    """Gerçek motoru doğrulayıp sarar. Sözleşme dışı motor kurulamaz; gözlem hatası boş telemetri (taze sayılmaz) olur."""

    def __init__(self, motor: Any):
        eksik = [y for y in YONTEMLER if not callable(getattr(motor, y, None))]
        if eksik:
            raise MotorSozlesmeHatasi("motor sözleşmesi eksik: " + ",".join(eksik))
        if getattr(motor, "orders_enabled", None) is not False:     # bilinmeyen değer 'kapalı' değildir
            raise MotorSozlesmeHatasi("motor orders_enabled=False beyan etmiyor; sanal kapsam doğrulanamadı")
        self._m = motor

    def baslat(self, g: str) -> None:
        self._m.baslat(g)

    def durdur(self, g: str) -> None:
        self._m.durdur(g)

    def duraklat(self, g: str) -> None:
        self._m.duraklat(g)

    def devam(self, g: str) -> None:
        self._m.devam(g)

    def saglikli(self, g: str) -> bool:
        try:
            return self._m.saglikli(g) is True
        except Exception:
            return False

    def gozlem(self, g: str) -> dict:
        try:
            v = self._m.gozlem(g)
        except Exception:
            return {}
        if not isinstance(v, dict) or v.get("source") in SENTETIK_KAYNAKLAR:
            return {}                     # 'gerçek' diye bağlanan motor sentetik telemetri sunamaz
        return dict(v)


def yukle(modul_adi: str) -> GercekMotorAdaptoru:
    """modul_adi: motor_olustur() sağlayan ince sarmalayıcı modül. Yoksa ImportError → çağıran fail-closed."""
    m = importlib.import_module(modul_adi)
    fabrika = getattr(m, "motor_olustur", None)
    if not callable(fabrika):
        raise MotorSozlesmeHatasi(f"{modul_adi}.motor_olustur() yok")
    return GercekMotorAdaptoru(fabrika())
