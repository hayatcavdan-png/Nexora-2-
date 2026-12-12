"""V23-03: gerçek Scalping/HL motoru için adaptör sözleşmesi (fail-closed).

Üretim robot kaynakları (GEREKLI_KAYNAKLAR) bu depoda YOK. Kaynaklar güvenle aktarıldığında, onları saran ince bir
modül yazılır: `motor_olustur()` → baslat/durdur/duraklat/devam/saglikli/gozlem yöntemli nesne ve `orders_enabled=False`.
Bu adaptör o nesneyi doğrular ve sarar; emir/işlem yöntemi DIŞARI AÇMAZ (yalnız yaşam döngüsü + gözlem).
Uyum testi: NEXORA_GERCEK_MOTOR_MODUL_UYUM=<modül> pytest tests_nexora_claude/test_v23_motor.py
"""
import importlib
from typing import Any

GEREKLI_KAYNAKLAR = (            # V26: robot_bridge, indicator_bbo, pool_research, models_bbo.json alındı (SHA doğrulandı)
    "nexora-robot-proxy.timer/.service, nexora-scalp.service, nexora-sunucu.service (işçi aralığı; 60/180 sn kanıtı)",
    "doğrulanmış canlı dakika toplayıcısı (coverage_ok/taker_complete=true üreten; ResearchFeed girdisi) — hiçbir dalda yok",
    "HL funding kaynağı (net PnL için; yoksa FUNDING_UNKNOWN)",
    "üretim scalp_takip.py bağımlılıkları: nexora/ws_scalp_safe.py + nexora/akis_baglanti.py (yalnız genesis-v12 dalında)",
    "nexora_claude/report_snapshot.py + nexora_observation_api.py (üretim server.py /nexora-gozlem ve rapor anlık görüntüleri)",
)
YONTEMLER = ("baslat", "durdur", "duraklat", "devam", "saglikli", "gozlem")
SENTETIK_KAYNAKLAR = {"DEVELOPMENT_SYNTHETIC"}


class MotorSozlesmeHatasi(RuntimeError):
    pass


class GercekMotorAdaptoru:
    """Gerçek motoru doğrulayıp sarar. Sözleşme dışı motor kurulamaz; gözlem hatası boş telemetri (taze sayılmaz) olur."""
    orders_enabled = False

    def __init__(self, motor: Any):
        eksik = [y for y in YONTEMLER if not callable(getattr(motor, y, None))]
        if eksik:
            raise MotorSozlesmeHatasi("motor sözleşmesi eksik: " + ",".join(eksik))
        if getattr(motor, "orders_enabled", None) is not False:     # bilinmeyen değer 'kapalı' değildir
            raise MotorSozlesmeHatasi("motor orders_enabled=False beyan etmiyor; sanal kapsam doğrulanamadı")
        self._m = motor
        # Duraklatma yeteneği: beyan yoksa VAR sayılır (eski sözleşme); False ise zincir PAUSE/RESUME'u reddeder.
        self.duraklatma_destekli = getattr(motor, "duraklatma_destekli", True) is not False

    def yapilandirma_bagla(self, f) -> None:
        bag = getattr(self._m, "yapilandirma_bagla", None)
        if callable(bag):
            bag(f)

    def kilitler(self, g: str) -> list:
        """Motorun kendi güvenlik kilitleri (V25). Yöntem yoksa []; okunamazsa fail-closed bilinmeyen kilit."""
        f = getattr(self._m, "kilitler", None)
        if not callable(f):
            return []
        try:
            v = f(g)
            return [str(x) for x in v] if isinstance(v, (list, tuple)) else ["ENGINE_LATCH_UNKNOWN"]
        except Exception:
            return ["ENGINE_LATCH_UNKNOWN"]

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
