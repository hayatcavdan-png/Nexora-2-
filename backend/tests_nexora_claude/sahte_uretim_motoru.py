"""TEST İKİZİ — üretim motoru DEĞİLDİR. Gerçek motor adaptörünün (gercek_motor.py) sözleşmesini sınamak için
üretim modülünün beklenen biçimini (motor_olustur → baslat/durdur/duraklat/devam/saglikli/gozlem) taklit eder.
Emir yolu yok. Gerçek kaynaklar gelince aynı uyum testi NEXORA_GERCEK_MOTOR_MODUL ile gerçek modüle karşı koşulur."""
import time


class _Motor:
    orders_enabled = False

    def __init__(self):
        self.calisan, self.durakli = set(), set()

    def baslat(self, g):
        self.calisan.add(g)
        self.durakli.discard(g)

    def durdur(self, g):
        self.calisan.discard(g)
        self.durakli.discard(g)

    def duraklat(self, g):
        self.durakli.add(g)

    def devam(self, g):
        self.durakli.discard(g)

    def saglikli(self, g):
        return g in self.calisan

    def gozlem(self, g):
        now = int(time.time() * 1000)
        return {"source": "TEST_DOUBLE_PRODUCTION_SHAPE", "model_hash": "test-model", "feature_hash": "test-feat",
                "model_state": "HOLD", "feed_exchange_ms": now - 400, "feed_recv_ms": now - 200, "observer_pub_ms": now - 100,
                "worker_heartbeat_ms": now if g in self.calisan else None, "decision_ms": None,
                "first_missing_seq": None, "warmup_left": 0}


def motor_olustur():
    return _Motor()
