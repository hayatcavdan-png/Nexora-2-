"""NEXORA CLAUDE — eklemeli v2 API yönlendiricisi (master doc 09/10).

Saf yönlendirici: isle(c, method, path, query, body, owner) -> (http_status, dict).
Kimlik doğrulama ÇAĞIRAN sunucunun mevcut kurucu auth'u ile yapılır; owner=None → 401.
Android yerel bayrakları yetki değildir. Hata gövdeleri yapılandırılmış ve sırsızdır.
Uçlar (mevcut /nexora-robot ve /nexora-robot/control korunur, burada yeniden tanımlanmaz):
  GET  /nexora-robot/events?cursor&limit&device_id
  POST /nexora-robot/events/ack                {device_id, event_ids[]}
  GET  /nexora-robot/notifications/preferences
  POST /nexora-robot/notifications/preferences {scalp_open, hl_open}
  POST /nexora-robot/devices/register          {device_id, platform, push_token?}
  POST /nexora-robot/devices/unregister        {device_id}
  POST /nexora-robot/v2/control                {group, command_id, action, config?, config_revision?}
  GET  /nexora-robot/trades/{trade_id}
"""
from __future__ import annotations

import sqlite3
import threading
import time
from typing import Optional

from . import depo, SCOPE

SCHEMA = "nexora.robot.v2"
RATE_PER_MIN = 120


class Hiz:
    """Sahip başına basit dakikalık pencere (429)."""
    def __init__(self, limit: int = RATE_PER_MIN):
        self.limit, self.k, self.d = limit, threading.Lock(), {}

    def izin(self, owner: str, now_s: float) -> bool:
        with self.k:
            w = int(now_s // 60)
            pw, n = self.d.get(owner, (w, 0))
            n = n + 1 if pw == w else 1
            self.d[owner] = (w, n)
            return n <= self.limit


_hiz = Hiz()


def zarf(veri, config_revision: Optional[int] = None, model_hash: Optional[str] = None,
         source_age_ms: Optional[int] = None) -> dict:
    return {"schema": SCHEMA, "generated_at_utc_ms": depo.simdi_ms(), "source_age_ms": source_age_ms,
            "model_hash": model_hash, "config_revision": config_revision, "scope": SCOPE,
            "orders_enabled": False, "financial_approval": False, "data": veri}


def hata(http: int, kod: str, mesaj: str) -> tuple:
    return http, {"schema": SCHEMA, "generated_at_utc_ms": depo.simdi_ms(), "scope": SCOPE,
                  "orders_enabled": False, "financial_approval": False,
                  "error": {"code": kod, "message": mesaj}}


def _ilk(q: dict, k: str):
    v = q.get(k)
    if isinstance(v, list):
        v = v[0] if v else None
    return v


def _int(q: dict, k: str, vars=None) -> Optional[int]:
    v = _ilk(q, k)
    if v is None or v == "":
        return vars
    try:
        return int(v)
    except (TypeError, ValueError):
        raise depo.DepoHatasi("BAD_PARAM", f"{k} tam sayı olmalı")


def isle(c: sqlite3.Connection, method: str, path: str, query: dict, body, owner: Optional[str],
         hiz: Hiz = _hiz, zincir=None, rol: Optional[str] = None) -> tuple:
    """zincir (kontrol.KontrolZinciri) verilirse eski APK yolu ve v2 kontrol aynı zincire bağlanır (V21 V20-01).
    rol: sunucunun kimlik katmanının belirlediği rol; çağıran beyan edemez."""
    if not owner:
        return hata(401, "UNAUTHORIZED", "kurucu oturumu gerekli")
    if not hiz.izin(owner, time.time()):
        return hata(429, "RATE_LIMITED", "çok fazla istek")
    body = body if isinstance(body, dict) else {}
    if zincir is not None:
        from . import yetki
        if method == "GET" and path == "/nexora-robot":
            try:
                return 200, zincir.durum(owner)
            except sqlite3.OperationalError:
                return hata(503, "DB_UNAVAILABLE", "veritabanı geçici olarak kullanılamıyor")
        if method == "POST" and path in ("/nexora-robot/control", "/nexora-robot/v2/control"):
            return zincir.kontrol(yetki.Baglam(rol=rol), owner, body)
    try:
        if method == "GET" and path == "/nexora-robot/events":
            lim = _int(query, "limit", 50)
            if not 1 <= lim <= 100:
                return hata(400, "BAD_LIMIT", "limit 1..100")
            dev = _ilk(query, "device_id")
            return 200, zarf(depo.olaylar(c, owner, _int(query, "cursor"), lim, dev if isinstance(dev, str) and dev else None))
        if method == "POST" and path == "/nexora-robot/events/ack":
            n = depo.ack(c, owner, str(body.get("device_id", "")), body.get("event_ids"))
            return 200, zarf({"acked": n})
        if path == "/nexora-robot/notifications/preferences" and method in ("GET", "POST"):
            if method == "GET":
                return 200, zarf(depo.tercihler(c, owner))
            s, h = body.get("scalp_open"), body.get("hl_open")
            if not isinstance(s, bool) or not isinstance(h, bool):
                return hata(400, "BAD_PREFS", "scalp_open/hl_open boolean")
            return 200, zarf(depo.tercih_yaz(c, owner, s, h))
        if method == "POST" and path == "/nexora-robot/devices/register":
            tok = body.get("push_token")
            return 200, zarf(depo.cihaz_kaydet(c, owner, body.get("device_id"), str(body.get("platform", "android")),
                                               tok if isinstance(tok, str) and tok else None))
        if method == "POST" and path == "/nexora-robot/devices/unregister":
            return 200, zarf({"revoked": depo.cihaz_sil(c, owner, str(body.get("device_id", "")))})
        if method == "POST" and path == "/nexora-robot/v2/control":
            rev = body.get("config_revision")
            if rev is not None and (not isinstance(rev, int) or isinstance(rev, bool)):
                return hata(400, "BAD_REVISION", "config_revision tam sayı")
            cfg = body.get("config") if isinstance(body.get("config"), dict) else None
            r = depo.komut(c, owner, body.get("group"), body.get("command_id"),
                           str(body.get("action", "")).upper(), cfg, rev)
            return (200 if r.get("ok") else 409), zarf(r, r.get("config_revision"))
        if method == "GET" and path.startswith("/nexora-robot/trades/"):
            tid = path.rsplit("/", 1)[-1]
            if not (1 <= len(tid) <= 64 and tid.isalnum()):
                return hata(400, "BAD_TRADE_ID", "geçersiz trade_id")
            t = depo.trade_detay(c, owner, tid)
            return (200, zarf(t)) if t else hata(404, "NOT_FOUND", "işlem yok")
        return hata(404, "NOT_FOUND", "bilinmeyen uç")
    except depo.DepoHatasi as e:
        return hata(e.http, e.kod, e.mesaj)
    except sqlite3.OperationalError:
        return hata(503, "DB_UNAVAILABLE", "veritabanı geçici olarak kullanılamıyor")
