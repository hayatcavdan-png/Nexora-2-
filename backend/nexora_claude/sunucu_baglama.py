"""V22-11 / V23: KontrolZinciri'nin server.py'ye bağlanması.

V23-04 motor seçimi (fail-closed):
- Varsayılan GERÇEK motordur: NEXORA_GERCEK_MOTOR_MODUL (varsayılan nexora_robot_motor) gercek_motor sözleşmesiyle yüklenir;
  yoksa ENGINE_SOURCE_MISSING (503) — sentetik motora ASLA kendiliğinden düşülmez.
- Sentetik GelistirmeMotoru yalnız üç koşul BİRLİKTE sağlanırsa: NEXORA_ROBOT_MOTOR=gelistirme, NEXORA_ORTAM=gelistirme ve
  NEXORA_HOST loopback (127.0.0.1/localhost/::1). Tailscale/dış adreste sunucu açılışı durdurulur (baslangic_dogrula).


Varsayılan KAPALI: yalnız NEXORA_KONTROL_ZINCIRI=1 iken /nexora-robot* yolları bu zincire gider; kapalıyken server.py
davranışı birebir aynıdır. Üretimde açmak kullanıcı onayı ve gerçek motor bağlaması gerektirir (V20 güvenlik kapısı).

Motor: GelistirmeMotoru. Gerçek Scalping/HL motor kaynakları bu depoda yok (üretim erişimi gerekir); bu motor yalnız
yaşam döngüsünü (başlat/duraklat/devam/durdur/sağlık) sürer. Telemetrisi source=DEVELOPMENT_SYNTHETIC etiketlidir;
sinyal üretmez, emir/sanal işlem açmaz, model eğitmez/seçmez. Sahip tektir: kurucu (V20-05).
"""
import json
import os
import threading
import time
from typing import Callable, Optional
from urllib.parse import parse_qs

from . import api, depo, gercek_motor, kontrol
from .robot_yasam import RobotYasam

ETKIN_ENV = "NEXORA_KONTROL_ZINCIRI"
DB_ENV = "NEXORA_CLAUDE_DB"
MODEL_ENV = "NEXORA_GELISTIRME_MODEL_HASH"
SAHIP = "kurucu"
KAYNAK = "DEVELOPMENT_SYNTHETIC"
YOL_ONEKI = "/nexora-robot"
MOTOR_ENV = "NEXORA_ROBOT_MOTOR"
ORTAM_ENV = "NEXORA_ORTAM"
GERCEK_MODUL_ENV = "NEXORA_GERCEK_MOTOR_MODUL"
GERCEK_MODUL_VARSAYILAN = "nexora_robot_motor"
LOOPBACK = ("127.0.0.1", "localhost", "::1")


class MotorYapilandirmaHatasi(RuntimeError):
    def __init__(self, kod: str, mesaj: str):
        super().__init__(mesaj)
        self.kod, self.mesaj = kod, mesaj


def _sentetik_izinli() -> bool:
    return (os.getenv(MOTOR_ENV) == "gelistirme" and os.getenv(ORTAM_ENV) == "gelistirme"
            and (os.getenv("NEXORA_HOST") or "127.0.0.1") in LOOPBACK)


def motor_sec():
    """Gerçek motor (varsayılan) ya da yalnız açıkça izinli yerel geliştirmede sentetik motor. Aksi: MotorYapilandirmaHatasi."""
    istenen = os.getenv(MOTOR_ENV)
    if istenen is not None and istenen != "gercek":
        if _sentetik_izinli():
            return GelistirmeMotoru()
        raise MotorYapilandirmaHatasi("SYNTHETIC_ENGINE_FORBIDDEN",
                                      "sentetik motor yalnız NEXORA_ROBOT_MOTOR=gelistirme + NEXORA_ORTAM=gelistirme + loopback adreste")
    modul = os.getenv(GERCEK_MODUL_ENV) or GERCEK_MODUL_VARSAYILAN
    try:
        return gercek_motor.yukle(modul)
    except ModuleNotFoundError as e:
        if e.name and (modul == e.name or modul.startswith(e.name + ".")):
            raise MotorYapilandirmaHatasi("ENGINE_SOURCE_MISSING", f"gerçek motor modülü '{modul}' yok; gerekli kaynaklar: "
                                          + "; ".join(gercek_motor.GEREKLI_KAYNAKLAR))
        raise MotorYapilandirmaHatasi("ENGINE_CONTRACT_INVALID", f"'{modul}' yüklenemedi: eksik bağımlılık {e.name}")
    except gercek_motor.MotorSozlesmeHatasi as e:
        raise MotorYapilandirmaHatasi("ENGINE_CONTRACT_INVALID", str(e))
    except ImportError as e:                    # 'from paket import ad' başarısız: eksik bağımlılığın adı söylenir
        raise MotorYapilandirmaHatasi("ENGINE_CONTRACT_INVALID", f"'{modul}' yüklenemedi: eksik bağımlılık ({str(e).split(' (')[0][:120]})")
    except Exception as e:                      # modül/fabrika hatası: fail-closed, kodlu (iç ayrıntı yalnız tür adı)
        raise MotorYapilandirmaHatasi("ENGINE_CONTRACT_INVALID", f"'{modul}' motoru kurulamadı: {type(e).__name__}")


def baslangic_dogrula(host: str) -> None:
    """server.py açılışında (zincir bayrağı açıkken): motor seçilemiyorsa ya da sentetik motor loopback dışındaysa DUR."""
    if os.getenv(MOTOR_ENV) not in (None, "gercek") and host not in LOOPBACK:
        raise SystemExit(f"Sentetik robot motoru {host} adresinde açılamaz (yalnız yerel geliştirme).")
    b = baglama()                               # motor YALNIZ bir kez kurulur; istekler aynı örneği kullanır
    if b.motor_hatasi is not None:
        raise SystemExit(f"Robot kontrol zinciri açılamadı: {b.motor_hatasi.kod}: {b.motor_hatasi.mesaj}")


def etkin() -> bool:
    return os.getenv(ETKIN_ENV) == "1"


class GelistirmeMotoru:
    """Sentetik yaşam döngüsü motoru (emir yolu YOK). saglikli: işçi gerçekten 'ayakta' mı."""

    def __init__(self, saat: Callable[[], float] = time.time):
        self._k = threading.Lock()
        self.saat = saat
        self._calisan: set = set()
        self._durakli: set = set()

    def baslat(self, g: str) -> None:
        with self._k:
            self._calisan.add(g)
            self._durakli.discard(g)

    def durdur(self, g: str) -> None:
        with self._k:
            self._calisan.discard(g)
            self._durakli.discard(g)

    def duraklat(self, g: str) -> None:
        with self._k:
            self._durakli.add(g)

    def devam(self, g: str) -> None:
        with self._k:
            self._durakli.discard(g)

    def saglikli(self, g: str) -> bool:
        with self._k:
            return g in self._calisan

    def gozlem(self, g: str) -> dict:
        """Kaynağı açıkça etiketli sentetik telemetri. Model hash'i yalnız ortamdan gelir; boşsa model YOK (fail-closed)."""
        now = int(self.saat() * 1000)
        ayakta = self.saglikli(g)
        return {"source": KAYNAK, "model_hash": os.getenv(MODEL_ENV) or None, "feature_hash": None,
                "model_state": "HOLD", "feed_exchange_ms": now - 400, "feed_recv_ms": now - 200,
                "observer_pub_ms": now - 100, "worker_heartbeat_ms": now if ayakta else None,
                "decision_ms": None, "first_missing_seq": None, "warmup_left": 0}


class _MotorYok:
    """Motor yapılandırılamadığında yer tutucu: hiçbir şey başlatmaz, hiçbir şey sağlıklı değildir."""
    def baslat(self, g): raise RuntimeError("motor yapılandırılmadı")
    def durdur(self, g): pass
    def duraklat(self, g): raise RuntimeError("motor yapılandırılmadı")
    def devam(self, g): raise RuntimeError("motor yapılandırılmadı")
    def saglikli(self, g): return False
    def gozlem(self, g): return {}


class Baglama:
    """Tek bağlantı + tek zincir. Tüm depo erişimi zincirin RLock'u altında (ThreadingHTTPServer)."""

    def __init__(self, db_yol: str, motor=None, hiz: Optional[api.Hiz] = None):
        self.c = depo.ac(db_yol)
        depo.migrate(self.c)
        self.motor_hatasi: Optional[MotorYapilandirmaHatasi] = None
        if motor is None:
            try:
                motor = motor_sec()
            except MotorYapilandirmaHatasi as e:   # fail-closed: zincir kurulur, her istek 503 alır
                self.motor_hatasi, motor = e, _MotorYok()
        self.motor = motor
        self.yasam = RobotYasam(self.motor, kilit_sorgu=self._risk_kilitleri)     # işçi düzeyinde de kilit denetimi
        self.zincir = kontrol.KontrolZinciri(self.c, self.yasam, self.motor.gozlem, sahip=SAHIP)
        bag = getattr(self.motor, "yapilandirma_bagla", None)          # V25: uygulama ayarları gerçek motora ulaşır
        if callable(bag):
            bag(self._yapilandirma)
        self.hiz = hiz or api.Hiz()

    def _yapilandirma(self, g: str) -> dict:
        with self.zincir._db:
            return json.loads(depo.robot(self.c, SAHIP, g)["config_json"])

    def _risk_kilitleri(self, g: str) -> list:
        with self.zincir._db:
            latches = json.loads(depo.robot(self.c, SAHIP, g)["latches"])
        risk = [x for x in latches if x in kontrol.RISK_KILITLERI]
        motor_kilit = getattr(self.motor, "kilitler", None)            # V25: motorun kendi kilitleri de başlatmayı keser
        return risk + (motor_kilit(g) if callable(motor_kilit) else [])

    def isle(self, method: str, yol: str, sorgu: str, govde: bytes, yetki: Optional[str]) -> tuple:
        """server.py kimliği belirler (yetki: 'kurucu'/'uye'/None); rol beyanı istemciden alınmaz."""
        owner = SAHIP if yetki == "kurucu" else None
        if yetki == "uye":
            return api.hata(403, "FORBIDDEN_ROLE", "robotu yalnız kurucu yönetir")
        if self.motor_hatasi is not None and owner:
            return api.hata(503, self.motor_hatasi.kod, self.motor_hatasi.mesaj)
        try:
            body = json.loads(govde or b"{}") if method == "POST" else None
        except ValueError:
            return api.hata(400, "BAD_JSON", "gövde JSON değil")
        with self.zincir._db:
            return api.isle(self.c, method, yol, parse_qs(sorgu), body, owner, hiz=self.hiz, zincir=self.zincir, rol=yetki)


_tek: Optional[Baglama] = None
_tek_k = threading.Lock()


def baglama() -> Baglama:
    global _tek
    with _tek_k:
        if _tek is None:
            _tek = Baglama(os.getenv(DB_ENV) or "nexora_claude_gelistirme.sqlite3")
        return _tek


def sifirla() -> None:
    """Yalnız testler için: tekil bağlamayı bırakır (sonraki istek ortamdan yeniden kurar)."""
    global _tek
    with _tek_k:
        if _tek is not None:
            _tek.c.close()
        _tek = None
