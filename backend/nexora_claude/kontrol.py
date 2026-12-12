"""V21 P0 (ROB-01/02/04, V20-01): Scalping / Hyperliquid kontrol zinciri — tek sözleşme.

Eski APK yolu  POST /nexora-robot/control   {group, action:start|stop, mode, horizons, stake, ...}
Yeni yol       POST /nexora-robot/v2/control {group, command_id, action:START|STOP|CONFIG|RESET_LATCH, config, config_revision}
Durum          GET  /nexora-robot             (nexora.robot.proxy.v1)

İkisi de aynı zincire bağlanır:
  istek → yetki (yalnız kurucu) → önkontrol (model) → depo.komut (intent + revision, command_id idempotent,
  STOP önceliği, risk/manuel kilit) → RobotYasam (işçi; çift motor yok) → işçi telemetrisiyle doğrulanmış durum.

ACK ≠ RUNNING: `ack` yalnız niyetin kaydedildiğini söyler; `running` yalnız işçi RUNNING iken true,
`trading_ready` yalnız ayrıca veri taze iken true. Bilinmeyen telemetri None kalır (sıfır değildir).
Veri toparlanması manuel STOP'u ve risk kilidini kaldırmaz. Gerçek emir yoktur (orders_enabled=false).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Callable, Optional

from . import depo, yetki
from .robot_yasam import GRUPLAR, RobotYasam

SCHEMA = "nexora.robot.proxy.v1"
MODE = "VIRTUAL_PROXY_ONLY"
# Sözleşme parametreleri (yeni modül; mevcut motorların eşiklerini değiştirmez)
ESIK = {"scalp": {"feed_s": 90, "heartbeat_s": 60}, "hl": {"feed_s": 90, "heartbeat_s": 60}}
LEGACY_ALANLAR = ("mode", "horizons", "stake", "risk_enabled", "loss_pct", "leverage", "tp_pct",
                  "daily_profit_pct", "loss_streak_limit")
RISK_KILITLERI = ("RISK_STOP", "PROFIT_LOCK")
GELECEK_TOLERANS_MS = 2_000          # V22: telemetri zaman damgası şimdiden en fazla bu kadar ileride olabilir
ZAMAN_ALANLARI = ("feed_exchange_ms", "feed_recv_ms", "observer_pub_ms", "worker_heartbeat_ms", "decision_ms")
EYLEMLER = ("START", "STOP", "PAUSE", "RESUME", "CONFIG", "RESET_LATCH")


def utc(ms: Optional[int]) -> Optional[str]:
    if ms is None:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def maske(s: str) -> str:
    """Korelasyon kimliği: command_id'nin tek yönlü özeti (ham kimlik/oturum loglanmaz)."""
    return hashlib.sha256(s.encode()).hexdigest()[:12]


def isci_ozeti(g: str, gz: dict, now_ms: int) -> dict:
    """Gözlem telemetrisinden veri sağlığı. Öncelik: model yok > kaynak 503 > işçi kalp atışı > süreklilik (gap) >
    besleme yaşı > warm-up. Açık soket taze veri değildir: yaş, alım zamanından hesaplanır."""
    e = ESIK[g]

    def yas(k):
        v = gz.get(k)
        if v is None or int(v) - now_ms > GELECEK_TOLERANS_MS:   # bilinmiyor / gelecek tarihli → yaş yok
            return None
        return round((now_ms - int(v)) / 1000, 3)

    feed, hb, obs, dec = yas("feed_recv_ms"), yas("worker_heartbeat_ms"), yas("observer_pub_ms"), yas("decision_ms")
    gelecek = [k for k in ZAMAN_ALANLARI if gz.get(k) is not None and int(gz[k]) - now_ms > GELECEK_TOLERANS_MS]
    if not gz.get("model_hash"):
        neden = "MODEL_MISSING"
    elif gelecek:                         # saat kayması / bozuk veri: taze SAYILMAZ, yaş negatif raporlanmaz
        neden = "FUTURE_TIMESTAMP"
    elif gz.get("source_503"):
        neden = "SOURCE_UNAVAILABLE"
    elif hb is None or hb > e["heartbeat_s"]:
        neden = "WORKER_STALE"
    elif gz.get("first_missing_seq") is not None:
        neden = "CONTINUITY_LOST"
    elif feed is None or feed > e["feed_s"]:
        neden = "FEED_STALE"
    elif (gz.get("warmup_left") or 0) > 0:
        neden = "WARMUP"
    else:
        neden = None
    taze = neden in (None, "WARMUP")
    if neden in ("WARMUP", "MODEL_MISSING"):
        ms = neden
    elif taze:
        ms = gz.get("model_state") or "UNKNOWN"
    else:
        ms = "DATA_ERROR"
    return {"worker_fresh": taze, "data_reason": neden, "model_state": ms,
            "model_hash": gz.get("model_hash"), "feature_hash": gz.get("feature_hash"),
            "feed_exchange_utc": utc(gz.get("feed_exchange_ms")), "feed_recv_utc": utc(gz.get("feed_recv_ms")),
            "feed_age_s": feed, "first_missing_seq": gz.get("first_missing_seq"),
            "observer_pub_utc": utc(gz.get("observer_pub_ms")), "observer_age_s": obs,
            "worker_heartbeat_utc": utc(gz.get("worker_heartbeat_ms")), "heartbeat_age_s": hb,
            "decision_utc": utc(gz.get("decision_ms")), "decision_age_s": dec,
            "source_503": bool(gz.get("source_503")), "warmup_left": gz.get("warmup_left"),
            "future_timestamp_fields": gelecek, "telemetry_source": gz.get("source") or "UNKNOWN"}


class KontrolZinciri:
    def __init__(self, c: sqlite3.Connection, yasam: RobotYasam, gozlem: Callable[[str], dict],
                 saat: Callable[[], int] = lambda: int(time.time() * 1000), olay_kapasite: int = 500,
                 sahip: Optional[str] = None):
        """sahip: işçi (RobotYasam) grup başına TEKTİR; başka sahibin komutu onu durduramaz/başlatamaz.
        Verilirse yalnız bu sahip kontrol eder (V20-05); None yalnız test/tek kullanıcı içindir."""
        self.c, self.yasam, self.gozlem, self.saat, self.sahip = c, yasam, gozlem, saat, sahip
        self._olaylar: deque = deque(maxlen=olay_kapasite)
        self._k = threading.Lock()
        # Tek sqlite bağlantısı iş parçacıkları arasında paylaşılır (ThreadingHTTPServer): eşzamanlı BEGIN
        # IMMEDIATE aynı bağlantıda çakışır. DB erişimi serileştirilir; işçi başlatma kilit DIŞINDA kalır.
        self._db = threading.RLock()
        # V23-07: işçinin en son UYGULADIĞI komut (niyet revizyonu + maskeli kimlik). Bilinmiyorsa None (0 değil).
        self._isci_komut = {g: (None, None) for g in GRUPLAR}

    # ---------- olay zinciri (maskeli, UTC) ----------
    def _olay(self, tur: str, g: str, cid: str, **k) -> None:
        with self._k:
            self._olaylar.append({"utc": utc(self.saat()), "event": tur, "group": g, "corr": maske(cid), **k})

    def olaylar(self) -> list:
        with self._k:
            return list(self._olaylar)

    def _gz(self, g: str) -> dict:
        try:
            v = self.gozlem(g)
            return v if isinstance(v, dict) else {}
        except Exception:                         # telemetri yoksa: bilinmiyor (fail-closed: taze sayılmaz)
            return {}

    # ---------- durum ----------
    def kayit(self, owner: str, g: str) -> dict:
        with self._db:
            r = depo.robot(self.c, owner, g)
        latches = json.loads(r["latches"])
        y = self.yasam.durum(g)
        gz = self._gz(g)
        oz = isci_ozeti(g, gz, self.saat())
        isci_running = y.get("state") == "RUNNING"
        running = isci_running and r["intent"] == "RUNNING"
        motor_calisiyor = gz.get("engine_running")    # V26: gerçek motorun kalıcı durumu (sentetik motorda None)
        if motor_calisiyor is False and running:      # motor zincir dışında durdu/kilitlendi: çalışıyor DENMEZ
            running = False
        risk = [x for x in RISK_KILITLERI if x in latches]
        if motor_calisiyor is True and not running and not risk and (r["intent"] != "RUNNING" or y.get("state") == "STOPPED"):
            # V26 inceleme: risk kilidi varsa uyumsuzluk onu GİZLEMEZ (aşağıdaki sıra geçerli)
            # yeniden başlatma (bellekteki işçi STOPPED) / zincir dışı komut: motor çalışıyor, zincir değil
            reason, pause = "ENGINE_STATE_MISMATCH", None
        elif motor_calisiyor is False and r["intent"] == "RUNNING" and (
                gz.get("engine_latch") or isci_running or y.get("code") == "ENGINE_UNHEALTHY"):
            reason, pause = (gz.get("engine_latch") or "ENGINE_STOPPED_EXTERNALLY"), None   # kesin neden öncelikli
        elif r["intent"] != "RUNNING" and "USER_STOP" in latches:
            reason, pause = "USER_STOP", None
        elif risk:                                # risk kilidi USER_PAUSE arkasına saklanmaz (V22 inceleme)
            reason, pause = risk[0], None
        elif r["intent"] == "PAUSED":
            reason, pause = ("USER_PAUSE" if y.get("state") == "PAUSED" else "WORKER_" + str(y.get("state"))), None
        elif r["intent"] == "RUNNING" and not isci_running:
            reason, pause = (y.get("code") or "WORKER_" + str(y.get("state"))), None
        elif running and not oz["worker_fresh"]:
            reason, pause = "PAUSED_DATA", oz["data_reason"]
        elif running:
            reason, pause = (oz["data_reason"] or ""), None
        else:
            reason, pause = "STOPPED", None
        return {"group": g, "running": running, "trading_ready": running and oz["worker_fresh"],
                "reason": reason, "pause_cause": pause,
                "intent": r["intent"], "intent_revision": r["intent_rev"], "config_revision": r["config_rev"],
                "config": json.loads(r["config_json"]), "latches": latches,
                "worker_state": y.get("state"), "worker_code": y.get("code"),
                "worker_revision": self._isci_komut[g][0], "worker_correlation": self._isci_komut[g][1],
                "engine_running": motor_calisiyor, "engine_latch": gz.get("engine_latch"),
                "engine_latch_scope": gz.get("engine_latch_scope"), **oz}

    def _isci_kaydet(self, g: str, rev, m: str) -> None:
        """Motorun uyguladığı son komut. Eşzamanlı komutlar sırasız biterse eski revizyon yenisini EZMEZ."""
        with self._k:
            onceki = self._isci_komut[g][0]
            if rev is not None and (onceki is None or rev >= onceki):
                self._isci_komut[g] = (rev, m)

    def durum(self, owner: str) -> dict:
        if self.sahip is not None and owner != self.sahip:      # başka sahibin işçi telemetrisi sızmaz
            return {"schema": SCHEMA, "mode": MODE, "scope": MODE, "orders_enabled": False, "generated_utc": utc(self.saat()),
                    "robots": {}, "error": {"code": "FOREIGN_OWNER", "message": "robot başka sahibe bağlı"}}
        return {"schema": SCHEMA, "mode": MODE, "scope": MODE, "orders_enabled": False, "generated_utc": utc(self.saat()),
                "robots": {g: self.kayit(owner, g) for g in GRUPLAR}}

    # ---------- kontrol ----------
    def _zarf(self, ok: bool, g, cid, eylem, **k) -> dict:
        return {"schema": SCHEMA, "mode": MODE, "scope": MODE, "orders_enabled": False, "ok": ok, "group": g,
                "action": eylem, "correlation": maske(cid) if cid else None, **k}

    def _red(self, http: int, g, cid, eylem, kod: str, mesaj: str, **k) -> tuple:
        if g in GRUPLAR and cid:
            self._olay("REJECT", g, cid, action=eylem, code=kod)
        return http, self._zarf(False, g, cid, eylem, error={"code": kod, "message": mesaj}, **k)

    @staticmethod
    def normalize(body) -> tuple:
        """(grup, EYLEM, command_id, config|None, revision|None, legacy, idempotent)."""
        body = body if isinstance(body, dict) else {}
        g = body.get("group")
        eylem = str(body.get("action", "")).upper()
        legacy = "config" not in body and "command_id" not in body
        cid = body.get("command_id")
        idem = isinstance(cid, str) and 0 < len(cid) <= 128
        if not idem:
            cid = "legacy-" + uuid.uuid4().hex        # eski APK: tekrar tıklama durum makinesiyle korunur
        if isinstance(body.get("config"), dict):
            cfg = body["config"]
        elif eylem == "START":
            cfg = {k: body[k] for k in LEGACY_ALANLAR if k in body} or None
        else:
            cfg = None
        rev = body.get("config_revision")
        return g, eylem, cid, cfg, rev, legacy, idem

    def kontrol(self, b: yetki.Baglam, owner: Optional[str], body) -> tuple:
        g, eylem, cid, cfg, rev, legacy, idem = self.normalize(body)
        if not owner:
            return self._red(401, g, None, eylem, "UNAUTHORIZED", "kurucu oturumu gerekli")
        if g not in GRUPLAR:
            return self._red(400, None, None, eylem, "BAD_GROUP", "grup scalp/hl olmalı")
        if eylem not in EYLEMLER:
            return self._red(400, g, cid, eylem, "BAD_ACTION", "start/stop/pause/resume")
        if rev is not None and (not isinstance(rev, int) or isinstance(rev, bool)):
            return self._red(400, g, cid, eylem, "BAD_REVISION", "config_revision tam sayı")
        if b.rol != "kurucu":
            return self._red(403, g, cid, eylem, "FORBIDDEN_ROLE", "robotu yalnız kurucu yönetir")
        if self.sahip is not None and owner != self.sahip:
            return self._red(403, g, cid, eylem, "FOREIGN_OWNER", "robot başka sahibe bağlı")
        self._olay("REQUEST", g, cid, action=eylem, legacy=legacy, idempotent=idem)
        if eylem in ("PAUSE", "RESUME") and getattr(self.yasam.motor, "duraklatma_destekli", True) is False:
            # V25: motor duraklatmayı desteklemiyorsa niyet DEĞİŞTİRİLMEZ (motor çalışırken 'duraklatıldı' gösterilmez)
            return self._red(409, g, cid, eylem, "PAUSE_UNSUPPORTED", "motor duraklat/devam desteklemiyor; STOP kullanın",
                             robot=self.kayit(owner, g))
        if eylem in ("START", "RESUME"):
            try:
                kil = list(self.yasam.kilit_sorgu(g))
            except Exception:
                kil = ["ENGINE_LATCH_UNKNOWN"]
            if kil:                               # V25: motor/risk kilidi niyet yazılmadan reddedilir
                return self._red(409, g, cid, eylem, "LATCHED", "Güvenlik kilidi: " + ",".join(sorted(kil)),
                                 robot=self.kayit(owner, g))
        if eylem in ("START", "RESUME") and not self._gz(g).get("model_hash"):
            return self._red(409, g, cid, eylem, "MODEL_MISSING", "yüklü ve doğrulanmış model yok; başlatılmadı",
                             robot=self.kayit(owner, g))
        try:
            with self._db:
                ack = depo.komut(self.c, owner, g, cid, eylem, cfg, rev)
        except depo.DepoHatasi as e:
            return self._red(e.http, g, cid, eylem, e.kod, e.mesaj)
        except sqlite3.OperationalError:
            return self._red(503, g, cid, eylem, "DB_UNAVAILABLE", "veritabanı geçici olarak kullanılamıyor")
        ack_ozet = {"accepted": bool(ack.get("ok")), "duplicate": bool(ack.get("duplicate")),
                    "intent_revision": ack.get("intent_revision"), "config_revision": ack.get("config_revision")}
        self._olay("ACK", g, cid, accepted=ack_ozet["accepted"], intent_revision=ack.get("intent_revision"),
                   code=ack.get("code"))
        if not ack.get("ok"):
            kod = ack.get("code", "REJECTED")
            mesaj = "Güvenlik kilidi: " + ",".join(ack.get("latches", [])) if kod == "LATCHED" else kod
            return self._red(409, g, cid, eylem, kod, mesaj, ack=ack_ozet, robot=self.kayit(owner, g))
        isci = None
        if ack.get("duplicate"):
            # Tekrarlanan command_id işçi eylemini YENİDEN çalıştırmaz (depo kilit/STOP denetimi atlanmış olurdu).
            # Komuttan sonra niyet değiştiyse (yeni STOP/PAUSE/kilit) eski kimlik geçersizdir.
            simdi = self.kayit(owner, g)
            if ack.get("intent_revision") is not None and simdi["intent_revision"] != ack.get("intent_revision"):
                return self._red(409, g, cid, eylem, "COMMAND_SUPERSEDED",
                                 "bu command_id sonrasında yeni komut uygulandı; yeni command_id ile tekrar deneyin",
                                 ack=ack_ozet, robot=simdi)
        elif eylem == "START":
            isci = self.yasam.baslat(g, yetki.Baglam(rol="kurucu", robot_niyeti="RUNNING"))
        elif eylem == "STOP":                     # STOP önceliği: veri/kilit/model durumundan bağımsız uygulanır
            isci = self.yasam.durdur(g)
        elif eylem == "PAUSE":
            isci = self.yasam.duraklat(g)
        elif eylem == "RESUME":
            isci = self.yasam.devam(g, yetki.Baglam(rol="kurucu", robot_niyeti="RUNNING"))
        if isci is not None and isci.get("ok", True):
            self._isci_kaydet(g, ack.get("intent_revision"), maske(cid))
        sonra = self.kayit(owner, g)
        if ack.get("duplicate") and sonra["worker_revision"] is None and sonra["intent_revision"] == ack.get("intent_revision") \
                and sonra["worker_state"] == {"START": "RUNNING", "RESUME": "RUNNING", "STOP": "STOPPED", "PAUSE": "PAUSED"}.get(eylem):
            # Süreç yeniden başladıktan sonra aynı komutun tekrarı: niyet bu komutun revizyonunda ve motor istenen durumda
            # → motorun bu komutu uyguladığının kanıtı (bellekteki iz kaybolmuştu). Motor istenen durumda değilse kanıt YOK.
            self._isci_kaydet(g, ack.get("intent_revision"), maske(cid))
            sonra = self.kayit(owner, g)
        self._olay("WORKER", g, cid, worker_state=sonra["worker_state"], worker_code=sonra["worker_code"],
                   running=sonra["running"], reason=sonra["reason"], pause_cause=sonra["pause_cause"])
        if isci is not None and not isci.get("ok", True):
            err = isci.get("error") or {"code": "WORKER_FAILED", "message": ""}
            return self._red(503, g, cid, eylem, err.get("code", "WORKER_FAILED"), err.get("message", ""),
                             ack=ack_ozet, robot=sonra)
        dogru = {"START": sonra["running"], "RESUME": sonra["running"], "STOP": not sonra["running"],
                 "PAUSE": not sonra["running"] and sonra["worker_state"] == "PAUSED"}.get(eylem, True)
        return 200, self._zarf(True, g, cid, eylem, ack=ack_ozet, verified=dogru, robot=sonra,
                               command_id=cid if idem else None)
