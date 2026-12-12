"""V20 Aşama 02 — robot yaşam döngüsü (sunucu tarafı), izole motor ile test edilebilir.

Durumlar: STOPPED → STARTING → RUNNING ⇄ (PAUSING → PAUSED) → STOPPING → STOPPED; ERROR; BLOCKED.
Garantiler
  * Tek süreç: start idempotent; RUNNING/STARTING iken ikinci start yeni motor YARATMAZ.
  * STOP her durumdan kabul edilir ve önceliklidir; durmuş robot başlatma isteğini ezmez.
  * Motor başlatılamazsa ERROR + makine kodu; sessiz başarı yok. Zaman aşımı → ERROR(ENGINE_TIMEOUT).
  * Politika/kilit reddi → BLOCKED + yetki.Karar kodu (APK'ya iletilir).
  * Durum sorgusu motor sağlığını yansıtır (canlı değilse ERROR, "çalışıyor" yalanı yok).
Motor arayüzü (enjekte edilir): baslat(grup) -> None (hata fırlatabilir), durdur(grup) -> None,
  saglikli(grup) -> bool, duraklat(grup) -> None, devam(grup) -> None.
"""
from __future__ import annotations

import threading
import time
from typing import Callable, Optional

from . import yetki

DURUMLAR = ("STOPPED", "STARTING", "RUNNING", "PAUSING", "PAUSED", "STOPPING", "ERROR", "BLOCKED")
GRUPLAR = ("scalp", "hl")
GECIS_DURUMLARI = ("STARTING", "STOPPING", "PAUSING")


class RobotYasam:
    def __init__(self, motor, kilit_sorgu: Callable[[str], list] = lambda g: [],
                 baslatma_zaman_asimi_s: float = 10.0, saat: Callable[[], float] = time.monotonic):
        self.motor, self.kilit_sorgu, self.za, self.saat = motor, kilit_sorgu, baslatma_zaman_asimi_s, saat
        self.gecis_sinir_s = 2 * baslatma_zaman_asimi_s
        self._k = threading.Lock()
        self._d = {g: {"state": "STOPPED", "code": None, "since": saat(), "starts": 0} for g in GRUPLAR}

    def _set(self, g: str, st: str, code: Optional[str] = None) -> dict:
        self._d[g].update(state=st, code=code, since=self.saat())
        return self.durum(g, _kilitli=True)

    def _kilitler(self, g: str) -> list:
        """Kilit sorgusu okunamazsa (DB kilitli/yok) fail-closed: bilinmeyen kilit (istisna dışarı sızmaz)."""
        try:
            return list(self.kilit_sorgu(g))
        except Exception:
            return ["ENGINE_LATCH_UNKNOWN"]

    def durum(self, g: str, _kilitli: bool = False) -> dict:
        if g not in GRUPLAR:
            return {"ok": False, "error": {"code": "BAD_GROUP", "message": "grup scalp/hl olmalı"}}
        d = self._d[g]
        # V22: geçiş durumları süre sınırlıdır; asılı STARTING/STOPPING/PAUSING sessizce kalmaz
        if d["state"] in GECIS_DURUMLARI and not _kilitli and self.saat() - d["since"] > self.gecis_sinir_s:
            with self._k:
                if d["state"] in GECIS_DURUMLARI and self.saat() - d["since"] > self.gecis_sinir_s:
                    self._set(g, "ERROR", "TRANSITION_TIMEOUT:" + d["state"])
        if d["state"] in ("RUNNING", "PAUSED") and not _kilitli:
            try:
                canli = bool(self.motor.saglikli(g))
            except Exception:
                canli = False
            if not canli:
                with self._k:
                    self._set(g, "ERROR", "ENGINE_UNHEALTHY")
        return {"ok": True, "group": g, "state": d["state"], "code": d["code"], "running": d["state"] == "RUNNING",
                "engine_starts": d["starts"], "orders_enabled": False, "scope": "VIRTUAL_PROXY_ONLY"}

    def baslat(self, g: str, b: yetki.Baglam) -> dict:
        if g not in GRUPLAR:
            return {"ok": False, "error": {"code": "BAD_GROUP", "message": "grup scalp/hl olmalı"}}
        with self._k:
            st = self._d[g]["state"]
            if st in ("RUNNING", "STARTING"):
                return self.durum(g, _kilitli=True) | {"duplicate": True}          # ikinci süreç YOK
            if st in ("STOPPING", "PAUSING"):
                return {"ok": False, "group": g, "state": st,
                        "error": {"code": "TRANSITION_IN_PROGRESS", "message": "önceki geçiş bitmeden başlatılamaz"}}
            if b.rol != "kurucu":
                k = yetki.karar("SANAL_EMIR", b)
                self._set(g, "BLOCKED", k.kod)
                return {"ok": False, "group": g, "state": "BLOCKED", "error": k.json() | {"code": k.kod}}
            kil = self._kilitler(g)
            if kil:
                self._set(g, "BLOCKED", "LATCHED")
                return {"ok": False, "group": g, "state": "BLOCKED",
                        "error": {"code": "LATCHED", "message": "Güvenlik kilidi: " + ",".join(sorted(kil))}}
            self._set(g, "STARTING")
        t0 = self.saat()
        try:
            self.motor.baslat(g)
            hata = None if self.saat() - t0 <= self.za else "ENGINE_TIMEOUT"
        except Exception as e:                                                       # ayrıntı loglanmaz
            hata = "ENGINE_START_FAILED:" + type(e).__name__
        with self._k:
            if self._d[g]["state"] != "STARTING":            # başlatma sırasında STOP geldi: STOP kazanır
                try:
                    self.motor.durdur(g)
                except Exception:
                    pass
                return self.durum(g, _kilitli=True) | {"ok": False, "error": {"code": "STOPPED_DURING_START",
                                                                               "message": "başlatma sırasında durduruldu"}}
            if hata:
                try:
                    self.motor.durdur(g)
                except Exception:
                    pass
                self._set(g, "ERROR", hata)
                return {"ok": False, "group": g, "state": "ERROR", "error": {"code": hata.split(":")[0], "message": hata}}
            self._d[g]["starts"] += 1
            return self._set(g, "RUNNING")

    def durdur(self, g: str) -> dict:
        if g not in GRUPLAR:
            return {"ok": False, "error": {"code": "BAD_GROUP", "message": "grup scalp/hl olmalı"}}
        with self._k:
            onceki = self._d[g]["state"]
            if onceki == "STOPPED":
                # V25: kalıcı motor süreç yeniden başlatmasından sonra hâlâ çalışıyor olabilir (bellek durumu STOPPED).
                # Motor durdurması idempotenttir: STOP her zaman motora iletilir (STOP önceliği).
                try:
                    self.motor.durdur(g)
                except Exception as e:
                    self._set(g, "ERROR", "ENGINE_STOP_FAILED:" + type(e).__name__)
                    return {"ok": False, "group": g, "state": "ERROR",
                            "error": {"code": "ENGINE_STOP_FAILED", "message": "ENGINE_STOP_FAILED:" + type(e).__name__}}
                return self.durum(g, _kilitli=True) | {"duplicate": True}
            self._set(g, "STOPPING")
        try:
            if onceki in ("RUNNING", "PAUSED", "PAUSING", "ERROR"):
                self.motor.durdur(g)
            hata = None
        except Exception as e:
            hata = "ENGINE_STOP_FAILED:" + type(e).__name__
        with self._k:
            if hata:
                self._set(g, "ERROR", hata)
                return {"ok": False, "group": g, "state": "ERROR", "error": {"code": "ENGINE_STOP_FAILED", "message": hata}}
            return self._set(g, "STOPPED")

    def duraklat(self, g: str) -> dict:
        if g not in GRUPLAR:
            return {"ok": False, "error": {"code": "BAD_GROUP", "message": "grup scalp/hl olmalı"}}
        with self._k:
            if self._d[g]["state"] != "RUNNING":
                return {"ok": False, "group": g, "state": self._d[g]["state"],
                        "error": {"code": "NOT_RUNNING", "message": "yalnız çalışan robot duraklatılır"}}
            self._set(g, "PAUSING")
        try:
            self.motor.duraklat(g)
        except Exception as e:
            with self._k:
                self._set(g, "ERROR", "ENGINE_PAUSE_FAILED")
            return {"ok": False, "group": g, "state": "ERROR", "error": {"code": "ENGINE_PAUSE_FAILED", "message": type(e).__name__}}
        with self._k:
            return self._set(g, "PAUSED")

    def devam(self, g: str, b: yetki.Baglam) -> dict:
        if g not in GRUPLAR:
            return {"ok": False, "error": {"code": "BAD_GROUP", "message": "grup scalp/hl olmalı"}}
        with self._k:
            if self._d[g]["state"] != "PAUSED":
                return {"ok": False, "group": g, "state": self._d[g]["state"],
                        "error": {"code": "NOT_PAUSED", "message": "yalnız duraklatılmış robot devam eder"}}
            kil = self._kilitler(g)
            if kil or b.rol != "kurucu":
                self._set(g, "BLOCKED", "LATCHED" if kil else "FORBIDDEN_ROLE")
                return {"ok": False, "group": g, "state": "BLOCKED", "error": {"code": self._d[g]["code"], "message": "devam engellendi"}}
        try:
            self.motor.devam(g)
        except Exception as e:
            with self._k:
                self._set(g, "ERROR", "ENGINE_RESUME_FAILED")
            return {"ok": False, "group": g, "state": "ERROR", "error": {"code": "ENGINE_RESUME_FAILED", "message": type(e).__name__}}
        with self._k:
            return self._set(g, "RUNNING")
