"""V25: üretim robot motorunu (nexora_robot, V24 kaynağı) kontrol zinciri sözleşmesine (gercek_motor) bağlayan ince adaptör.
- Emir yolu YOK (motor da yalnız VIRTUAL_PROXY_ONLY). Motorun kendi kararları/kilitleri DEĞİŞTİRİLMEZ.
- Motor risk/güvenlik nedeniyle durdurulmuşsa (LOSS_BUDGET, LOSS_LIMIT, CAPITAL_LIMIT, ...) başlatma REDDEDİLİR ve
  STOP o nedeni SİLMEZ: kilit kaldırma mevcut motor akışına aittir.
- Motor duraklat/devam desteklemez: uydurulmaz (duraklatma_destekli=False → zincir PAUSE/RESUME'u niyet değiştirmeden reddeder).
- Telemetri: bilinmeyen alan None (0 değil). Besleme zamanı = son doğrulanmış dakikanın KAPANIŞI (gerçek alım bundan
  sonra olduğundan yaş fazla tahmin edilir → fail-closed). Nabız = işçinin son başarılı çalışması (worker_ok değilse None).
Gerekli üretim bağımlılığı: nexora_claude/robot_bridge.py (V26'da alındı; yoksa içe aktarma ENGINE_CONTRACT_INVALID ile durur).
V26: robot_bridge.opened, motorun AÇIK işlemi içinde depo.migrate çağırır; migrate kendi 'BEGIN IMMEDIATE'ını açtığından
taze veritabanında ilk açılış OperationalError ile geri alınır (BULGU-V26-1). Başlatmadan önce göç İŞLEM DIŞINDA uygulanır.
Scalp risk kilidi s['scalp_risk']['latch'] içinde de tutulur: STOP 'reason'ı değiştirse bile kilit raporlanır.
Kilit kapsamı yalnız SINIFLANDIRILIR; hiçbir kilit otomatik kaldırılmaz (gün dönümünde de)."""
import os
import time
from contextlib import closing
from decimal import Decimal
from pathlib import Path

import nexora_robot as R
from nexora_claude import depo

KAYNAK = "NEXORA_ROBOT_PROXY_V1"
SERBEST_DURUS = frozenset({"USER_STOP"}) | R.DATA_PAUSES
GUNLUK_KILITLER = frozenset({"PROFIT_LOCK", "LOSS_BUDGET"})      # adı günlük; motor gün dönümünde KALDIRMAZ


def kilit_kapsami(neden):
    """DAILY_NO_AUTO_RESET: politika olarak günlük, ama üretim motoru gün dönümünde kilidi korur (otomatik gevşeme yok).
    PERSISTENT: diğer tüm (bilinmeyenler dahil) kilitler."""
    return "DAILY_NO_AUTO_RESET" if neden in GUNLUK_KILITLER else "PERSISTENT"


SAYISAL = ("stake", "loss_pct", "tp_pct", "daily_profit_pct", "leverage")
MOTOR_SABIT = {"payout": Decimal("0.85"), "sl_pct": Decimal("10")}    # motorda sabit: farklı istek uydurulmaz, reddedilir


def motor_yapilandirmasi(g, d):
    """Zincir yapılandırması (kesin ondalık metinler) → motor config girdisi. Bilinmeyen/uyumsuz alan: ValueError."""
    out = {}
    for k, v in (d or {}).items():
        if v is None:
            continue
        if k in MOTOR_SABIT:
            if Decimal(str(v)) != MOTOR_SABIT[k]:
                raise ValueError(f"ENGINE_FIXED_{k.upper()}")
            continue
        if k in SAYISAL:
            if isinstance(v, bool):
                raise ValueError(f"ENGINE_BAD_NUMBER_{k}")
            try:
                dv = Decimal(str(v))
            except Exception:
                raise ValueError(f"ENGINE_BAD_NUMBER_{k}") from None
            if not dv.is_finite():
                raise ValueError(f"ENGINE_BAD_NUMBER_{k}")
            out[k] = int(dv) if k == "leverage" and dv == dv.to_integral_value() else float(dv)
        elif k in ("mode", "horizons", "risk_enabled", "loss_streak_limit"):
            out[k] = v
        else:
            raise ValueError(f"ENGINE_UNKNOWN_FIELD_{k}")
    return out


class MotorKilitli(RuntimeError):
    kod = "ENGINE_LATCHED"


class MotorDesteklemiyor(RuntimeError):
    kod = "ENGINE_PAUSE_UNSUPPORTED"


class GercekRobotMotoru:
    orders_enabled = False
    duraklatma_destekli = False

    def __init__(self, db=None, saat=None):
        self.db = Path(db or os.getenv("NEXORA_ROBOT_DB") or R.DB)
        self.saat = saat or (lambda: int(time.time() * 1000))
        self._yapilandirma = None

    def yapilandirma_bagla(self, f):
        """Zincirin (uygulamanın) robot yapılandırması → motorun config() sözleşmesi (alan adları aynı; motor doğrular)."""
        self._yapilandirma = f

    def _var(self):
        if not self.db.is_file():                    # yanlış yol: yeni (sıfırdan) motor veritabanı YARATILMAZ
            raise FileNotFoundError("ENGINE_DB_MISSING")

    def _durum(self, g):
        self._var()
        with R.tx(self.db, read_only=True) as c:
            return R.get(c, g)

    @staticmethod
    def _kilit(s):
        risk = (s.get("scalp_risk") or {}).get("latch")
        if risk:                                     # STOP/gün dönümü kaldırmaz; motor bir sonraki adımda yine durdurur
            return risk
        return None if s["running"] or s.get("reason") in SERBEST_DURUS else s.get("reason") or "UNKNOWN_HALT"

    def _goc(self):
        with closing(depo.ac(str(self.db))) as c:   # işlem DIŞINDA; tekrar çalıştırmak güvenli (eklemeli)
            depo.migrate(c)

    # ---- sözleşme ----
    def kilitler(self, g):
        if not self.db.is_file():                    # açık neden: motor veritabanı yok (yaratılmaz)
            return ["ENGINE_DB_MISSING"]
        k = self._kilit(self._durum(g))
        return [k] if k else []

    def baslat(self, g):
        now = self.saat()
        self._var()
        self._goc()
        with R.tx(self.db) as c:
            s = R.get(c, g)
            k = self._kilit(s)
            if k:
                raise MotorKilitli(k)
            if s["running"]:                         # zaten çalışıyor: ikinci başlatma yok (idempotent)
                return
            d = motor_yapilandirmasi(g, self._yapilandirma(g)) if self._yapilandirma else {}
            R.command(c, g, "start", d, now)                # motor config() yeniden doğrular; geçersiz → ValueError

    def durdur(self, g):
        now = self.saat()
        if not self.db.is_file():                    # veritabanı yoksa durdurulacak motor da yok
            return
        with R.tx(self.db) as c:
            if R.get(c, g)["running"]:               # durmuş motorun nedeni (kilit) korunur
                R.command(c, g, "stop", {}, now)

    def duraklat(self, g):
        raise MotorDesteklemiyor("motor duraklatmayı desteklemiyor")

    def devam(self, g):
        raise MotorDesteklemiyor("motor devam ettirmeyi desteklemiyor")

    def saglikli(self, g):
        s = self._durum(g)
        return s["running"] is True and R.worker_fresh(s, self.saat())

    def gozlem(self, g):
        if not self.db.is_file():
            return {"source": KAYNAK, "model_hash": None, "worker_heartbeat_ms": None, "feed_recv_ms": None,
                    "feed_exchange_ms": None, "first_missing_seq": None, "engine_reason": "ENGINE_DB_MISSING"}
        s = self._durum(g)
        kilit = self._kilit(s)
        model = s.get("model") or {}
        dakikalar = [v["minute"] for v in model.values() if isinstance(v.get("minute"), int)]
        durumlar = {d.get("state") for v in model.values() for d in (v.get("horizons") or {}).values()}
        ms = next((x for x in ("SIGNAL", "HOLD", "WARMUP", "DATA_ERROR") if x in durumlar), None)
        kapanis = min(dakikalar) + R.M if dakikalar else None     # en ESKİ varlık: tazelik abartılmaz
        return {"source": KAYNAK, "model_hash": R.PIN if dakikalar else None, "feature_hash": None,
                "model_state": ms, "feed_exchange_ms": kapanis, "feed_recv_ms": kapanis, "observer_pub_ms": None,
                "worker_heartbeat_ms": s.get("updated") if s.get("worker_ok") is True and s.get("updated") else None,
                "decision_ms": None,
                "first_missing_seq": s.get("paused_at") if s.get("reason") == "PAUSED_DATA" else None,
                "warmup_left": 1 if ms == "WARMUP" else 0,
                "engine_running": s["running"], "engine_reason": s.get("reason"), "engine_pause_cause": s.get("pause_cause"),
                "engine_latch": kilit, "engine_latch_scope": kilit_kapsami(kilit) if kilit else None,
                # V26 60/180 sözleşmesi: motorun KENDİ işçi tazeliği (180 sn, değiştirilmedi) ayrıca raporlanır;
                # zincirin 60 sn nabız eşiği ondan bağımsız ve daha sıkıdır (sıkı olan kazanır → fail-closed).
                "engine_worker_fresh": R.worker_fresh(s, self.saat()), "engine_worker_fresh_s": 180}


def motor_olustur():
    return GercekRobotMotoru()
