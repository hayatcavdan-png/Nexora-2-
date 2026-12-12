"""V22-11: KontrolZinciri'nin server.py'ye GELİŞTİRME bağlaması.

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

from . import api, depo, kontrol
from .robot_yasam import RobotYasam

ETKIN_ENV = "NEXORA_KONTROL_ZINCIRI"
DB_ENV = "NEXORA_CLAUDE_DB"
MODEL_ENV = "NEXORA_GELISTIRME_MODEL_HASH"
SAHIP = "kurucu"
KAYNAK = "DEVELOPMENT_SYNTHETIC"
YOL_ONEKI = "/nexora-robot"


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


class Baglama:
    """Tek bağlantı + tek zincir. Tüm depo erişimi zincirin RLock'u altında (ThreadingHTTPServer)."""

    def __init__(self, db_yol: str, motor: Optional[GelistirmeMotoru] = None, hiz: Optional[api.Hiz] = None):
        self.c = depo.ac(db_yol)
        depo.migrate(self.c)
        self.motor = motor or GelistirmeMotoru()
        self.yasam = RobotYasam(self.motor, kilit_sorgu=self._risk_kilitleri)     # işçi düzeyinde de kilit denetimi
        self.zincir = kontrol.KontrolZinciri(self.c, self.yasam, self.motor.gozlem, sahip=SAHIP)
        self.hiz = hiz or api.Hiz()

    def _risk_kilitleri(self, g: str) -> list:
        with self.zincir._db:
            latches = json.loads(depo.robot(self.c, SAHIP, g)["latches"])
        return [x for x in latches if x in kontrol.RISK_KILITLERI]

    def isle(self, method: str, yol: str, sorgu: str, govde: bytes, yetki: Optional[str]) -> tuple:
        """server.py kimliği belirler (yetki: 'kurucu'/'uye'/None); rol beyanı istemciden alınmaz."""
        owner = SAHIP if yetki == "kurucu" else None
        if yetki == "uye":
            return api.hata(403, "FORBIDDEN_ROLE", "robotu yalnız kurucu yönetir")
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
