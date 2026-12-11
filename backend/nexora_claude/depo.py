"""NEXORA CLAUDE — SQLite deposu: durum makinesi + işlem defteri + outbox/olay akışı.

Master doc 09/10. Yalnız eklemeli (additive) nc_* tabloları; mevcut tablolara dokunmaz.
Garantiler:
  * OPEN bildirimi yalnız PENDING→OPEN geçişi commit edildiğinde; trade güncellemesi ve
    outbox kaydı AYNI transaction (BEGIN IMMEDIATE).
  * event_id = sha256(owner|group|trade_id|event_type) — deterministik, UNIQUE, payload değişmez.
  * command_id idempotent: aynı komut önceki sonucu döndürür.
  * config_rev CAS; STOP her zaman START'tan önceliklidir (monoton intent_rev).
  * Kilitler (USER_STOP/RISK_STOP/PROFIT_LOCK) yeniden başlatmada korunur, otomatik kalkmaz.
  * Ağ çağrısı write transaction içinde yapılmaz. Kilit/timeout → fail closed (istisna).
  * Eski işlemler için OPEN backfill push yok.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from decimal import Decimal
from typing import Optional

from . import muhasebe as M
from . import risk as R

EVENT_SCHEMA = "nexora.robot.event.v1"
GROUPS = ("scalp", "hl")
MAX_ATTEMPTS = 8
EVENT_TTL_MS = 6 * 3600 * 1000          # push için canlılık; inbox kalıcı
KANAL = {"scalp": "nexora_scalp_open", "hl": "nexora_hl_open"}

_MIGRATIONS = {
    1: [
        """CREATE TABLE IF NOT EXISTS nc_robot(
             owner TEXT NOT NULL, grp TEXT NOT NULL CHECK(grp IN ('scalp','hl')),
             intent TEXT NOT NULL DEFAULT 'STOPPED',
             op_state TEXT NOT NULL DEFAULT 'IDLE',
             latches TEXT NOT NULL DEFAULT '[]',
             intent_rev INTEGER NOT NULL DEFAULT 0,
             config_rev INTEGER NOT NULL DEFAULT 0,
             config_json TEXT NOT NULL DEFAULT '{}',
             updated_ms INTEGER NOT NULL,
             PRIMARY KEY(owner, grp))""",
        """CREATE TABLE IF NOT EXISTS nc_command(
             command_id TEXT PRIMARY KEY, owner TEXT NOT NULL, grp TEXT NOT NULL,
             action TEXT NOT NULL, result_json TEXT NOT NULL, created_ms INTEGER NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS nc_trade(
             trade_id TEXT PRIMARY KEY, owner TEXT NOT NULL, grp TEXT NOT NULL,
             signal_id TEXT NOT NULL, asset TEXT NOT NULL,
             direction TEXT NOT NULL CHECK(direction IN ('LONG','SHORT')),
             horizon_min INTEGER NOT NULL, amount_usd TEXT NOT NULL, leverage INTEGER NOT NULL,
             tp_target_usd TEXT, sl_target_usd TEXT, model_hash TEXT, config_rev INTEGER NOT NULL,
             status TEXT NOT NULL CHECK(status IN ('PENDING','OPEN','CLOSED','CANCELLED','INVALID')),
             entry_price TEXT, entry_evidence TEXT, requested_ms INTEGER NOT NULL,
             opened_ms INTEGER, closed_ms INTEGER, close_reason TEXT, outcome TEXT, pnl_usd TEXT,
             UNIQUE(owner, grp, signal_id))""",
        "CREATE INDEX IF NOT EXISTS nc_trade_open ON nc_trade(owner, grp, status)",
        """CREATE TABLE IF NOT EXISTS nc_outbox(
             seq INTEGER PRIMARY KEY AUTOINCREMENT,
             event_id TEXT NOT NULL UNIQUE, owner TEXT NOT NULL, grp TEXT NOT NULL,
             trade_id TEXT NOT NULL, event_type TEXT NOT NULL, payload_json TEXT NOT NULL,
             created_ms INTEGER NOT NULL,
             state TEXT NOT NULL DEFAULT 'PENDING' CHECK(state IN ('PENDING','LEASED','DELIVERED','FAILED')),
             attempts INTEGER NOT NULL DEFAULT 0, lease_until_ms INTEGER NOT NULL DEFAULT 0,
             next_try_ms INTEGER NOT NULL DEFAULT 0, last_error TEXT,
             UNIQUE(trade_id, event_type))""",
        "CREATE INDEX IF NOT EXISTS nc_outbox_owner ON nc_outbox(owner, seq)",
        "CREATE INDEX IF NOT EXISTS nc_outbox_state ON nc_outbox(state, next_try_ms)",
        """CREATE TABLE IF NOT EXISTS nc_ack(
             owner TEXT NOT NULL, device_id TEXT NOT NULL, event_id TEXT NOT NULL,
             acked_ms INTEGER NOT NULL, PRIMARY KEY(owner, device_id, event_id))""",
        """CREATE TABLE IF NOT EXISTS nc_prefs(
             owner TEXT PRIMARY KEY, scalp_open INTEGER NOT NULL DEFAULT 1,
             hl_open INTEGER NOT NULL DEFAULT 1, updated_ms INTEGER NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS nc_device(
             owner TEXT NOT NULL, device_id TEXT NOT NULL, platform TEXT NOT NULL,
             token_sha256 TEXT, active INTEGER NOT NULL DEFAULT 1,
             start_cursor INTEGER NOT NULL, registered_ms INTEGER NOT NULL, revoked_ms INTEGER,
             PRIMARY KEY(owner, device_id))""",
    ],
}


class DepoHatasi(Exception):
    def __init__(self, kod: str, mesaj: str, http: int = 400):
        super().__init__(mesaj)
        self.kod, self.mesaj, self.http = kod, mesaj, http


def simdi_ms() -> int:
    return int(time.time() * 1000)


def ac(yol: str, timeout_s: float = 5.0) -> sqlite3.Connection:
    c = sqlite3.connect(yol, timeout=timeout_s, isolation_level=None, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute(f"PRAGMA busy_timeout={int(timeout_s * 1000)}")
    return c


def migrate(c: sqlite3.Connection) -> int:
    """Eklemeli, transactional, günlüklü. Tekrar çalıştırmak güvenli."""
    c.execute("CREATE TABLE IF NOT EXISTS nc_migration(version INTEGER PRIMARY KEY, applied_ms INTEGER NOT NULL)")
    mevcut = c.execute("SELECT COALESCE(MAX(version),0) FROM nc_migration").fetchone()[0]
    for v in sorted(_MIGRATIONS):
        if v <= mevcut:
            continue
        c.execute("BEGIN IMMEDIATE")
        try:
            for sql in _MIGRATIONS[v]:
                c.execute(sql)
            c.execute("INSERT INTO nc_migration VALUES(?,?)", (v, simdi_ms()))
            c.execute("COMMIT")
        except Exception:
            c.execute("ROLLBACK")
            raise
    return c.execute("SELECT MAX(version) FROM nc_migration").fetchone()[0]


def yedekle(c: sqlite3.Connection, hedef_yol: str) -> None:
    """SQLite backup API (aktif DB'nin ham kopyası değil)."""
    h = sqlite3.connect(hedef_yol)
    try:
        c.backup(h)
    finally:
        h.close()


def event_id(owner: str, grp: str, trade_id: str, event_type: str) -> str:
    return hashlib.sha256(json.dumps([owner, grp, trade_id, event_type]).encode()).hexdigest()


class _Tx:
    def __init__(self, c):
        self.c = c

    def __enter__(self):
        try:
            self.c.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as e:            # kilitli → fail closed
            raise DepoHatasi("DB_BUSY", "veritabanı meşgul; işlem yapılmadı", 503) from e
        return self.c

    def __exit__(self, et, ev, tb):
        self.c.execute("ROLLBACK" if et else "COMMIT")
        return False


# ------------------------------------------------------------------ robot / komut
VARSAYILAN = {
    "scalp": {"mode": "auto", "horizons": [1, 3, 5], "stake": "10", "risk_enabled": True,
              "loss_pct": "10", "payout": "0.85", "daily_profit_pct": None, "loss_streak_limit": None},
    "hl": {"horizons": [15, 30, 60, 120, 180, 240], "stake": "100", "leverage": 1,
           "tp_pct": "5", "sl_pct": "10", "risk_enabled": True, "loss_pct": "10"},
}


def robot(c: sqlite3.Connection, owner: str, grp: str) -> sqlite3.Row:
    if grp not in GROUPS:
        raise DepoHatasi("BAD_GROUP", "grup scalp/hl olmalı")
    r = c.execute("SELECT * FROM nc_robot WHERE owner=? AND grp=?", (owner, grp)).fetchone()
    if r is None:
        c.execute("INSERT OR IGNORE INTO nc_robot(owner,grp,config_json,updated_ms) VALUES(?,?,?,?)",
                  (owner, grp, json.dumps(VARSAYILAN[grp]), simdi_ms()))
        r = c.execute("SELECT * FROM nc_robot WHERE owner=? AND grp=?", (owner, grp)).fetchone()
    return r


def config_dogrula(grp: str, cfg: dict) -> dict:
    out = dict(VARSAYILAN[grp])
    out.update({k: v for k, v in cfg.items() if k in out})
    try:
        st = M.pozitif(str(out["stake"]), "stake")
        lp = M.pozitif(str(out["loss_pct"]), "loss_pct")
        hz = sorted({int(h) for h in out["horizons"]})
        if grp == "hl":
            M.pozitif(str(out["sl_pct"]), "sl_pct")
            tp = Decimal(str(out["tp_pct"]))
            lev = int(out["leverage"])
    except (M.MuhasebeHatasi, ArithmeticError, TypeError, ValueError) as e:
        raise DepoHatasi("BAD_CONFIG", str(e)) from e
    if not (Decimal(1) <= st <= Decimal(1000)) or lp > 100:
        raise DepoHatasi("BAD_CONFIG", "stake 1..1000, loss_pct 0..100")
    izin = M.SCALP_HORIZONS if grp == "scalp" else M.HL_HORIZONS
    if not hz or any(h not in izin for h in hz):
        raise DepoHatasi("BAD_CONFIG", f"vade {izin} içinden olmalı")
    out["horizons"] = hz
    if grp == "hl":
        if lev not in M.HL_LEVERAGES:
            raise DepoHatasi("BAD_CONFIG", "kaldıraç 1/2/3")
        if tp not in [Decimal(x) for x in M.HL_TP_PCTS]:
            raise DepoHatasi("BAD_CONFIG", "TP 3/5/10/20")
        out["leverage"], out["tp_pct"], out["sl_pct"] = lev, str(tp), str(out["sl_pct"])
    if grp == "scalp":                      # V21: APK'nın gönderdiği risk ayarları sessizce düşürülmez
        dp, ls = out.get("daily_profit_pct"), out.get("loss_streak_limit")
        try:
            dp = None if dp is None else Decimal(str(dp))
            ls = None if ls is None else int(ls)
        except (ArithmeticError, TypeError, ValueError) as e:
            raise DepoHatasi("BAD_CONFIG", "daily_profit_pct / loss_streak_limit") from e
        if (dp is not None and not (Decimal(0) < dp <= 100)) or (ls is not None and not (1 <= ls <= 100)) \
                or isinstance(out.get("loss_streak_limit"), bool):
            raise DepoHatasi("BAD_CONFIG", "daily_profit_pct 0..100, loss_streak_limit 1..100")
        out["daily_profit_pct"], out["loss_streak_limit"] = (None if dp is None else str(dp)), ls
    out["stake"], out["loss_pct"] = str(st), str(lp)
    return out


def komut(c: sqlite3.Connection, owner: str, grp: str, command_id: str, action: str,
          config: Optional[dict] = None, beklenen_rev: Optional[int] = None) -> dict:
    """START / STOP / PAUSE / RESUME / CONFIG / RESET_LATCH. Idempotent; CAS; STOP önceliği."""
    if not isinstance(command_id, str) or not command_id or len(command_id) > 128:
        raise DepoHatasi("BAD_COMMAND_ID", "command_id 1..128 karakter")
    with _Tx(c):
        eski = c.execute("SELECT result_json, owner, grp, action FROM nc_command WHERE command_id=?",
                         (command_id,)).fetchone()
        if eski is not None:
            if (eski["owner"], eski["grp"], eski["action"]) != (owner, grp, action):
                raise DepoHatasi("COMMAND_ID_REUSED", "command_id başka komutla kullanılmış", 409)
            return json.loads(eski["result_json"]) | {"duplicate": True}
        r = robot(c, owner, grp)
        latches = set(json.loads(r["latches"]))
        intent, irev, crev = r["intent"], r["intent_rev"], r["config_rev"]
        cfg = json.loads(r["config_json"])
        acik = c.execute("SELECT COUNT(*) FROM nc_trade WHERE owner=? AND grp=? AND status IN ('PENDING','OPEN')",
                         (owner, grp)).fetchone()[0]
        if action == "STOP":                 # CAS'a tabi değil: her zaman uygulanır
            intent, irev = "STOPPED", irev + 1
            latches.add("USER_STOP")
            c.execute("UPDATE nc_trade SET status='CANCELLED', close_reason='USER_STOP', closed_ms=? "
                      "WHERE owner=? AND grp=? AND status='PENDING'", (simdi_ms(), owner, grp))
            sonuc = {"ok": True, "state": "STOPPED"}
        elif action == "START":
            if beklenen_rev is not None and beklenen_rev != crev:
                sonuc = {"ok": False, "code": "CONFIG_REV_CONFLICT"}
            elif latches - {"USER_STOP"}:
                sonuc = {"ok": False, "code": "LATCHED", "latches": sorted(latches)}
            elif config is not None and acik:
                sonuc = {"ok": False, "code": "CONFIG_LOCKED"}
            else:
                if config is not None:
                    cfg, crev = config_dogrula(grp, config), crev + 1
                latches.discard("USER_STOP")
                intent, irev = "RUNNING", irev + 1
                sonuc = {"ok": True, "state": "RUNNING"}
        elif action == "PAUSE":              # V22: yeni giriş yok, açık pozisyon korunur, PENDING iptal
            if intent != "RUNNING":
                sonuc = {"ok": False, "code": "NOT_RUNNING"}
            else:
                intent, irev = "PAUSED", irev + 1
                c.execute("UPDATE nc_trade SET status='CANCELLED', close_reason='USER_PAUSE', closed_ms=? "
                          "WHERE owner=? AND grp=? AND status='PENDING'", (simdi_ms(), owner, grp))
                sonuc = {"ok": True, "state": "PAUSED"}
        elif action == "RESUME":             # kilit (risk/kâr) varsa devam yok; USER_STOP zaten PAUSED'da olmaz
            if intent != "PAUSED":
                sonuc = {"ok": False, "code": "NOT_PAUSED"}
            elif latches:
                sonuc = {"ok": False, "code": "LATCHED", "latches": sorted(latches)}
            else:
                intent, irev = "RUNNING", irev + 1
                sonuc = {"ok": True, "state": "RUNNING"}
        elif action == "CONFIG":
            if beklenen_rev is None or beklenen_rev != crev:
                sonuc = {"ok": False, "code": "CONFIG_REV_CONFLICT"}
            elif intent == "RUNNING" or acik:
                sonuc = {"ok": False, "code": "CONFIG_LOCKED"}
            else:
                cfg, crev = config_dogrula(grp, config or {}), crev + 1
                sonuc = {"ok": True}
        elif action == "RESET_LATCH":
            latches -= {"RISK_STOP", "PROFIT_LOCK"}
            sonuc = {"ok": True, "latches": sorted(latches)}
        else:
            raise DepoHatasi("BAD_ACTION", "START/STOP/PAUSE/RESUME/CONFIG/RESET_LATCH")
        c.execute("UPDATE nc_robot SET intent=?, intent_rev=?, config_rev=?, config_json=?, latches=?, updated_ms=? "
                  "WHERE owner=? AND grp=?", (intent, irev, crev, json.dumps(cfg), json.dumps(sorted(latches)),
                                              simdi_ms(), owner, grp))
        sonuc = sonuc | {"intent_revision": irev, "config_revision": crev}
        c.execute("INSERT INTO nc_command VALUES(?,?,?,?,?,?)",
                  (command_id, owner, grp, action, json.dumps(sonuc), simdi_ms()))
        return sonuc


def latch_ekle(c: sqlite3.Connection, owner: str, grp: str, latch: str) -> None:
    if latch not in ("RISK_STOP", "PROFIT_LOCK", "USER_STOP"):
        raise DepoHatasi("BAD_LATCH", "bilinmeyen kilit")
    with _Tx(c):
        r = robot(c, owner, grp)
        s = set(json.loads(r["latches"])) | {latch}
        c.execute("UPDATE nc_robot SET latches=?, updated_ms=? WHERE owner=? AND grp=?",
                  (json.dumps(sorted(s)), simdi_ms(), owner, grp))


# ------------------------------------------------------------------ işlem yaşam döngüsü
def trade_iste(c: sqlite3.Connection, owner: str, grp: str, signal_id: str, asset: str,
               direction: str, horizon_min: int, model_hash: str, beklenen_intent_rev: int) -> Optional[str]:
    """Sinyal → PENDING. Robot RUNNING değilse, kilit varsa, intent_rev değiştiyse (gecikmiş
    sinyal yeni STOP'u ezemez) veya açık pozisyon varsa None (tek açık pozisyon/robot)."""
    return _trade_iste(c, owner, grp, signal_id, asset, direction, horizon_min, model_hash,
                       beklenen_intent_rev, None)["trade_id"]


def risk_ozeti(c: sqlite3.Connection, owner: str, grp: str, sermaye, cfg: dict, now_ms: int) -> dict:
    """Risk girdileri DEFTERDEN (çağıranın transaction'ı içinde) türetilir; dışarıdan önceden hesaplanmış
    durum kabul edilmez (TOCTOU yok). Rezerv: PENDING/OPEN işlemlerin amount_usd toplamı (rezerv kimliği trade_id)."""
    gun_bas = (now_ms // R.GUN_MS) * R.GUN_MS
    kapali = c.execute("SELECT outcome, pnl_usd, closed_ms FROM nc_trade WHERE owner=? AND grp=? AND status='CLOSED' "
                       "ORDER BY closed_ms, trade_id", (owner, grp)).fetchall()
    toplam = sum((M.dec(x["pnl_usd"]) for x in kapali if x["pnl_usd"] is not None), Decimal(0))
    bugun = sum((M.dec(x["pnl_usd"]) for x in kapali if x["pnl_usd"] is not None and x["closed_ms"] >= gun_bas),
                Decimal(0))
    seri = 0
    for x in kapali:
        seri = R.seri_sonrasi(seri, x["outcome"]) if x["outcome"] in ("WIN", "LOSS", "TIE", "INVALID", "VOID") else seri
    rezerv = sum((M.dec(x[0]) for x in c.execute(
        "SELECT amount_usd FROM nc_trade WHERE owner=? AND grp=? AND status IN ('PENDING','OPEN')", (owner, grp))),
        Decimal(0))
    baz = M.dec(str(sermaye))
    bakiye = baz + toplam
    return {"gun": now_ms // R.GUN_MS, "e0": bakiye - bugun, "bakiye": bakiye, "gunluk_kar": bugun, "seri": seri,
            "rezerv": rezerv, "serbest": bakiye - rezerv}


def trade_iste_riskli(c: sqlite3.Connection, owner: str, grp: str, signal_id: str, asset: str, direction: str,
                      horizon_min: int, model_hash: str, beklenen_intent_rev: int, sermaye) -> dict:
    """V21 V20-02: niyet/revizyon/kilit kontrolü + risk kabulü + rezerv + PENDING kaydı TEK transaction'da.
    Risk sınırları robotun kaydedilmiş config'inden gelir (risk_enabled, loss_pct, daily_profit_pct,
    loss_streak_limit); burada değiştirilmez. Döner: {ok, trade_id, code, risk}."""
    return _trade_iste(c, owner, grp, signal_id, asset, direction, horizon_min, model_hash,
                       beklenen_intent_rev, sermaye)


def _trade_iste(c, owner, grp, signal_id, asset, direction, horizon_min, model_hash, beklenen_intent_rev,
                sermaye) -> dict:
    if direction not in ("LONG", "SHORT"):
        raise DepoHatasi("BAD_DIRECTION", "LONG/SHORT")
    red = lambda kod, **k: {"ok": False, "trade_id": None, "code": kod, **k}
    with _Tx(c):
        r = robot(c, owner, grp)
        if r["intent"] != "RUNNING":
            return red("NOT_RUNNING")
        if json.loads(r["latches"]):
            return red("LATCHED")
        if r["intent_rev"] != beklenen_intent_rev:
            return red("INTENT_REV_CHANGED")
        if c.execute("SELECT 1 FROM nc_trade WHERE owner=? AND grp=? AND status IN ('PENDING','OPEN')",
                     (owner, grp)).fetchone():
            return red("POSITION_OPEN")
        cfg = json.loads(r["config_json"])
        if int(horizon_min) not in cfg["horizons"]:
            return red("BAD_HORIZON")
        ro = None
        if sermaye is not None:
            ro = risk_ozeti(c, owner, grp, sermaye, cfg, simdi_ms())
            ayar = R.RiskAyari(
                zarar_limit_pct=M.dec(str(cfg["loss_pct"])) if cfg.get("risk_enabled", True) else Decimal(10 ** 9),
                kar_kilit_pct=None if cfg.get("daily_profit_pct") is None else M.dec(str(cfg["daily_profit_pct"])),
                seri_limit=cfg.get("loss_streak_limit"))
            d = R.RiskDurumu(gun=ro["gun"], e0=ro["e0"], bakiye=ro["bakiye"], gunluk_kar=ro["gunluk_kar"], seri=ro["seri"])
            if ayar.seri_limit is not None and ro["seri"] >= ayar.seri_limit:
                return red("LOSS_STREAK", risk={k: str(v) for k, v in ro.items()})
            if ayar.kar_kilit_pct is not None and ro["gunluk_kar"] >= ro["e0"] * ayar.kar_kilit_pct / 100:
                return red("PROFIT_LOCK", risk={k: str(v) for k, v in ro.items()})
            izin, kod = R.giris_izni(d, ayar, cfg["stake"], ro["serbest"], ro["rezerv"])
            if not izin:
                return red(kod, risk={k: str(v) for k, v in ro.items()})
        lev = int(cfg.get("leverage", 1))
        tp = sl = None
        if grp == "hl":
            h = M.hedefler(cfg["stake"], cfg["tp_pct"], cfg["sl_pct"], lev)
            tp, sl = str(M.q2(h.tp_usd)), str(M.q2(h.sl_usd))
        tid = hashlib.sha256(json.dumps([owner, grp, signal_id]).encode()).hexdigest()[:32]
        try:
            c.execute("INSERT INTO nc_trade(trade_id,owner,grp,signal_id,asset,direction,horizon_min,amount_usd,"
                      "leverage,tp_target_usd,sl_target_usd,model_hash,config_rev,status,requested_ms) "
                      "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'PENDING',?)",
                      (tid, owner, grp, signal_id, asset, direction, int(horizon_min), cfg["stake"], lev,
                       tp, sl, model_hash, r["config_rev"], simdi_ms()))
        except sqlite3.IntegrityError:
            return red("DUPLICATE_SIGNAL")   # aynı sinyal ikinci kez
        return {"ok": True, "trade_id": tid, "code": "RESERVED",
                "risk": None if ro is None else {k: str(v) for k, v in ro.items()}}


def _payload(t: sqlite3.Row, created_ms: int) -> dict:
    p = {"schema": EVENT_SCHEMA, "type": "TRADE_OPENED", "group": t["grp"], "trade_id": t["trade_id"],
         "asset": t["asset"], "direction": t["direction"], "horizon_min": t["horizon_min"],
         "entry_price": t["entry_price"], "mode": "VIRTUAL_PROXY_ONLY", "orders_enabled": False,
         "created_at_utc_ms": created_ms, "channel": KANAL[t["grp"]]}
    if t["grp"] == "hl":
        p |= {"nominal_usd": t["amount_usd"], "leverage": t["leverage"],
              "margin_usd": str(M.q2(Decimal(t["amount_usd"]) / t["leverage"])),
              "tp_target_usd": t["tp_target_usd"], "sl_target_usd": t["sl_target_usd"]}
    else:
        p |= {"stake_usd": t["amount_usd"], "payout": "0.85"}
    return p


def commit_open(c: sqlite3.Connection, trade_id: str, entry_price, kanit: dict,
                kanit_dogrulandi: bool) -> Optional[str]:
    """PENDING→OPEN + outbox aynı transaction. Kanıt yoksa/robot durduysa OPEN olmaz.
    Döner: event_id veya None."""
    if not kanit_dogrulandi:
        return None
    ep = str(M.pozitif(str(entry_price), "entry_price"))
    with _Tx(c):
        t = c.execute("SELECT * FROM nc_trade WHERE trade_id=?", (trade_id,)).fetchone()
        if t is None or t["status"] != "PENDING":
            return None
        r = robot(c, t["owner"], t["grp"])
        if r["intent"] != "RUNNING" or json.loads(r["latches"]):
            c.execute("UPDATE nc_trade SET status='CANCELLED', close_reason='STOPPED_BEFORE_OPEN', closed_ms=? "
                      "WHERE trade_id=?", (simdi_ms(), trade_id))
            return None
        now = simdi_ms()
        c.execute("UPDATE nc_trade SET status='OPEN', entry_price=?, entry_evidence=?, opened_ms=? "
                  "WHERE trade_id=? AND status='PENDING'", (ep, json.dumps(kanit, sort_keys=True), now, trade_id))
        t = c.execute("SELECT * FROM nc_trade WHERE trade_id=?", (trade_id,)).fetchone()
        eid = event_id(t["owner"], t["grp"], trade_id, "TRADE_OPENED")
        p = _payload(t, now) | {"event_id": eid}
        c.execute("INSERT INTO nc_outbox(event_id,owner,grp,trade_id,event_type,payload_json,created_ms) "
                  "VALUES(?,?,?,?,?,?,?)", (eid, t["owner"], t["grp"], trade_id, "TRADE_OPENED",
                                            json.dumps(p, sort_keys=True), now))
        return eid


def kapat(c: sqlite3.Connection, trade_id: str, outcome: str, pnl_usd, close_reason: str) -> bool:
    """OPEN→CLOSED; defter satırı kapanışta bir kez yazılır, sonra değişmez."""
    p = str(M.dec(str(pnl_usd)))
    with _Tx(c):
        n = c.execute("UPDATE nc_trade SET status='CLOSED', outcome=?, pnl_usd=?, close_reason=?, closed_ms=? "
                      "WHERE trade_id=? AND status='OPEN'", (outcome, p, close_reason, simdi_ms(), trade_id)).rowcount
        return n == 1


# ------------------------------------------------------------------ outbox worker
def lease_al(c: sqlite3.Connection, limit: int = 20, lease_ms: int = 30_000, now: Optional[int] = None) -> list:
    now = simdi_ms() if now is None else now
    with _Tx(c):
        ids = [r[0] for r in c.execute(
            "SELECT event_id FROM nc_outbox WHERE (state='PENDING' AND next_try_ms<=?) "
            "OR (state='LEASED' AND lease_until_ms<=?) ORDER BY seq LIMIT ?", (now, now, int(limit)))]
        for e in ids:
            c.execute("UPDATE nc_outbox SET state='LEASED', lease_until_ms=?, attempts=attempts+1 WHERE event_id=?",
                      (now + lease_ms, e))
        if not ids:
            return []
        return [dict(r) for r in c.execute(
            f"SELECT * FROM nc_outbox WHERE event_id IN ({','.join('?' * len(ids))}) ORDER BY seq", ids)]


def teslim_edildi(c: sqlite3.Connection, eid: str) -> None:
    with _Tx(c):
        c.execute("UPDATE nc_outbox SET state='DELIVERED', last_error=NULL WHERE event_id=?", (eid,))


def teslim_hatasi(c: sqlite3.Connection, eid: str, hata: str, now: Optional[int] = None,
                  jitter_ms: int = 0) -> str:
    """Sınırlı yeniden deneme: üstel geri çekilme + jitter; MAX_ATTEMPTS sonrası FAILED.
    İşlem durumunu geri almaz."""
    now = simdi_ms() if now is None else now
    with _Tx(c):
        r = c.execute("SELECT attempts FROM nc_outbox WHERE event_id=?", (eid,)).fetchone()
        if r is None:
            return "MISSING"
        st = "FAILED" if r[0] >= MAX_ATTEMPTS else "PENDING"
        bekle = min(2 ** r[0] * 1000, 15 * 60_000) + max(0, int(jitter_ms))
        c.execute("UPDATE nc_outbox SET state=?, next_try_ms=?, last_error=? WHERE event_id=?",
                  (st, now + bekle, hata[:200], eid))
        return st


def worker_turu(c: sqlite3.Connection, gonder, now: Optional[int] = None) -> dict:
    """gonder(payload)->bool. Ağ çağrısı transaction DIŞINDA. FCM yoksa gonder=inbox_only."""
    now = simdi_ms() if now is None else now
    say = {"delivered": 0, "retry": 0, "failed": 0, "expired": 0}
    for ev in lease_al(c, now=now):
        if now - ev["created_ms"] > EVENT_TTL_MS:          # bayat olay canlı push edilmez
            teslim_edildi(c, ev["event_id"])
            say["expired"] += 1
            continue
        try:
            ok = bool(gonder(json.loads(ev["payload_json"])))
            hata = "" if ok else "delivery_rejected"
        except Exception as e:                              # taşıma hatası; ayrıntı loglanmaz
            ok, hata = False, type(e).__name__
        if ok:
            teslim_edildi(c, ev["event_id"])
            say["delivered"] += 1
        else:
            say["failed" if teslim_hatasi(c, ev["event_id"], hata, now) == "FAILED" else "retry"] += 1
    return say


def inbox_only(_payload: dict) -> bool:
    """FCM erişimi yok (BLOCKED): olay inbox'ta kalır, istemci /events ile çeker."""
    return True


# ------------------------------------------------------------------ istemci uçları
def tercihler(c: sqlite3.Connection, owner: str) -> dict:
    r = c.execute("SELECT scalp_open, hl_open FROM nc_prefs WHERE owner=?", (owner,)).fetchone()
    return {"scalp_open": bool(r[0]) if r else True, "hl_open": bool(r[1]) if r else True}


def tercih_yaz(c: sqlite3.Connection, owner: str, scalp_open: bool, hl_open: bool) -> dict:
    with _Tx(c):
        c.execute("INSERT INTO nc_prefs VALUES(?,?,?,?) ON CONFLICT(owner) DO UPDATE SET "
                  "scalp_open=excluded.scalp_open, hl_open=excluded.hl_open, updated_ms=excluded.updated_ms",
                  (owner, int(bool(scalp_open)), int(bool(hl_open)), simdi_ms()))
    return tercihler(c, owner)


def son_cursor(c: sqlite3.Connection, owner: str) -> int:
    return c.execute("SELECT COALESCE(MAX(seq),0) FROM nc_outbox WHERE owner=?", (owner,)).fetchone()[0]


def cihaz_kaydet(c: sqlite3.Connection, owner: str, device_id: str, platform: str,
                 push_token: Optional[str] = None) -> dict:
    """Yeni cihaz geçmişi PUSH olarak almaz: start_cursor = şimdiki son olay.
    Token yalnız sha256 olarak saklanır, loglanmaz."""
    if not isinstance(device_id, str) or not device_id or len(device_id) > 128:
        raise DepoHatasi("BAD_DEVICE", "device_id 1..128")
    th = hashlib.sha256(push_token.encode()).hexdigest() if push_token else None
    with _Tx(c):
        cur = son_cursor(c, owner)
        c.execute("INSERT INTO nc_device(owner,device_id,platform,token_sha256,active,start_cursor,registered_ms) "
                  "VALUES(?,?,?,?,1,?,?) ON CONFLICT(owner,device_id) DO UPDATE SET active=1, revoked_ms=NULL, "
                  "token_sha256=COALESCE(excluded.token_sha256, nc_device.token_sha256)",
                  (owner, device_id, str(platform)[:32], th, cur, simdi_ms()))
        r = c.execute("SELECT start_cursor FROM nc_device WHERE owner=? AND device_id=?", (owner, device_id)).fetchone()
    return {"device_id": device_id, "start_cursor": r[0], "push_transport": "INBOX_POLLING_ONLY",
            "push_blocker": "FCM_NOT_CONFIGURED"}


def cihaz_sil(c: sqlite3.Connection, owner: str, device_id: str) -> bool:
    with _Tx(c):
        return c.execute("UPDATE nc_device SET active=0, token_sha256=NULL, revoked_ms=? WHERE owner=? AND device_id=?",
                         (simdi_ms(), owner, device_id)).rowcount == 1


def olaylar(c: sqlite3.Connection, owner: str, cursor: Optional[int], limit: int = 50,
            device_id: Optional[str] = None, now: Optional[int] = None) -> dict:
    """cursor=None → olay döndürmez, yalnız güncel cursor (backfill push yok).
    push=True yalnız: TTL içinde, tercih açık ve olay cihazın start_cursor'ından sonra."""
    limit = max(1, min(100, int(limit)))
    now = simdi_ms() if now is None else now
    if cursor is None:
        return {"events": [], "next_cursor": son_cursor(c, owner), "unread": 0, "has_more": False}
    cursor = max(0, int(cursor))
    pref = tercihler(c, owner)
    start = 0
    if device_id:
        d = c.execute("SELECT start_cursor, active FROM nc_device WHERE owner=? AND device_id=?",
                      (owner, device_id)).fetchone()
        if d is None or not d["active"]:
            raise DepoHatasi("DEVICE_NOT_REGISTERED", "cihaz kayıtlı değil", 403)
        start = d["start_cursor"]
    rows = c.execute("SELECT seq, event_id, grp, payload_json, created_ms FROM nc_outbox WHERE owner=? AND seq>? "
                     "ORDER BY seq LIMIT ?", (owner, cursor, limit + 1)).fetchall()
    more = len(rows) > limit
    rows = rows[:limit]
    acked = set()
    if device_id and rows:
        acked = {r[0] for r in c.execute(
            f"SELECT event_id FROM nc_ack WHERE owner=? AND device_id=? AND event_id IN ({','.join('?' * len(rows))})",
            [owner, device_id] + [r["event_id"] for r in rows])}
    ev = []
    for r in rows:
        p = json.loads(r["payload_json"])
        ok_pref = pref["scalp_open" if r["grp"] == "scalp" else "hl_open"]
        p["push"] = bool(ok_pref and r["seq"] > start and now - r["created_ms"] <= EVENT_TTL_MS)
        p["acked"] = r["event_id"] in acked
        p["seq"] = r["seq"]
        ev.append(p)
    unread = 0
    if device_id:
        unread = c.execute("SELECT COUNT(*) FROM nc_outbox o WHERE owner=? AND seq>? AND NOT EXISTS("
                           "SELECT 1 FROM nc_ack a WHERE a.owner=o.owner AND a.device_id=? AND a.event_id=o.event_id)",
                           (owner, start, device_id)).fetchone()[0]
    return {"events": ev, "next_cursor": ev[-1]["seq"] if ev else cursor, "unread": unread, "has_more": more}


def ack(c: sqlite3.Connection, owner: str, device_id: str, event_ids: list) -> int:
    if not isinstance(event_ids, list) or len(event_ids) > 100:
        raise DepoHatasi("BAD_ACK", "event_ids liste, en fazla 100")
    n = 0
    with _Tx(c):
        for e in event_ids:
            if not isinstance(e, str) or len(e) != 64:
                continue
            if c.execute("SELECT 1 FROM nc_outbox WHERE owner=? AND event_id=?", (owner, e)).fetchone():
                n += c.execute("INSERT OR IGNORE INTO nc_ack VALUES(?,?,?,?)",
                               (owner, device_id, e, simdi_ms())).rowcount
    return n


def trade_detay(c: sqlite3.Connection, owner: str, trade_id: str) -> Optional[dict]:
    r = c.execute("SELECT * FROM nc_trade WHERE owner=? AND trade_id=?", (owner, trade_id)).fetchone()
    return dict(r) if r else None
