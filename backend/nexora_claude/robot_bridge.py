"""Transactional notifications and risk policy for the existing virtual robots."""
from contextlib import closing
import hashlib
import json
import sqlite3

from . import api, depo, muhasebe

OWNER = "kurucu"
ROUTES = {
    "GET": {"/nexora-robot/events", "/nexora-robot/notifications/preferences"},
    "POST": {"/nexora-robot/events/ack", "/nexora-robot/notifications/preferences",
             "/nexora-robot/devices/register", "/nexora-robot/devices/unregister"},
}


def handles(method, path):
    return path in ROUTES.get(method, ()) or (
        method == "GET" and path.startswith("/nexora-robot/trades/")
    )


def opened(conn, trade, now):
    if not conn.in_transaction or trade["status"] != "open":
        raise ValueError("committed opening transaction required")
    depo.migrate(conn)
    tid = hashlib.sha256(trade["id"].encode()).hexdigest()[:32]
    group = trade["g"]
    eid = depo.event_id(OWNER, group, tid, "TRADE_OPENED")
    event = {
        "schema": depo.EVENT_SCHEMA, "type": "TRADE_OPENED", "event_id": eid,
        "trade_id": tid, "group": group, "asset": trade["asset"],
        "direction": trade["direction"], "horizon_min": trade["horizon"],
        "entry_price": str(trade["entry_price"]), "mode": "VIRTUAL_PROXY_ONLY",
        "orders_enabled": False, "created_at_utc_ms": now, "channel": depo.KANAL[group],
    }
    amount = muhasebe.dec(str(trade["stake"]))
    if group == "hl":
        leverage = trade["leverage"]
        event.update(nominal_usd=str(amount), leverage=leverage,
                     margin_usd=str(muhasebe.q2(amount / muhasebe.dec(str(leverage)))))
        if "tp_pct" in trade:
            targets = muhasebe.hedefler(amount, str(trade["tp_pct"]), str(trade["sl_pct"]))
            event.update(tp_target_usd=str(muhasebe.q2(targets.tp_usd)),
                         sl_target_usd=str(muhasebe.q2(targets.sl_usd)))
    else:
        event.update(stake_usd=str(amount), payout=str(muhasebe.PAYOUT))
    conn.execute(
        "INSERT INTO nc_outbox(event_id,owner,grp,trade_id,event_type,payload_json,created_ms) "
        "VALUES(?,?,?,?,?,?,?) ON CONFLICT(event_id) DO NOTHING",
        (eid, OWNER, group, tid, "TRADE_OPENED", json.dumps(event), now),
    )


def events(method, route, query, body, *, path=None):
    if not handles(method, route):
        return api.hata(404, "NOT_FOUND", "bilinmeyen uç")
    if path is None:
        from nexora_robot import DB
        path = DB
    try:
        with closing(depo.ac(path, timeout_s=0.5)) as conn:
            if method == "POST" and route == "/nexora-robot/devices/register":
                depo.migrate(conn)
            if route.startswith("/nexora-robot/trades/"):
                tid = route.rsplit("/", 1)[-1]
                if len(tid) != 32 or any(c not in "0123456789abcdef" for c in tid):
                    return api.hata(400, "BAD_TRADE_ID", "geçersiz trade_id")
                row = conn.execute(
                    "SELECT payload_json FROM nc_outbox WHERE event_id=? AND owner=?",
                    (depo.event_id(OWNER, "scalp", tid, "TRADE_OPENED"), OWNER),
                ).fetchone()
                if row is None:
                    row = conn.execute(
                        "SELECT payload_json FROM nc_outbox WHERE event_id=? AND owner=?",
                        (depo.event_id(OWNER, "hl", tid, "TRADE_OPENED"), OWNER),
                    ).fetchone()
                return (200, api.zarf(json.loads(row[0]))) if row else api.hata(404, "NOT_FOUND", "işlem yok")
            return api.isle(conn, method, route, query, body, OWNER)
    except sqlite3.OperationalError:
        return api.hata(503, "DB_UNAVAILABLE", "veritabanı geçici olarak kullanılamıyor")


def exit_reason(trade, pnl, expiry, account_stop):
    if account_stop:
        return "LOSS_LIMIT"
    if "tp_pct" not in trade:
        return "EXPIRY" if expiry else "HOLD"
    targets = muhasebe.hedefler(str(trade["stake"]), str(trade["tp_pct"]), str(trade["sl_pct"]))
    return muhasebe.cikis_nedeni(str(pnl), targets, True, expiry)


def scalp_risk(state, now, *, pnl=None):
    cfg = state["config"]
    day = now // 86_400_000
    previous_equity = state["equity"] if pnl is None else state["equity"] - pnl
    daily = state.setdefault("scalp_risk", dict(day=day, opening=previous_equity, pnl=0, streak=0))
    if daily["day"] < day:
        daily.update(day=day, opening=previous_equity, pnl=0)
    if pnl is not None:
        daily["pnl"] += pnl
        if pnl < 0:
            daily["streak"] += 1
        elif pnl > 0:
            daily["streak"] = 0
    if not cfg["risk_enabled"]:
        return None
    if daily.get("latch"):
        return daily["latch"]
    target = cfg.get("daily_profit_pct")
    limit = cfg.get("loss_streak_limit")
    if target is not None and daily["pnl"] >= daily["opening"] * target / 100:
        daily["latch"] = "PROFIT_LOCK"
    elif limit is not None and daily["streak"] >= limit:
        daily["latch"] = "LOSS_STREAK"
    elif pnl is None and cfg["stake"] > daily["opening"] * cfg["loss_pct"] / 100 + daily["pnl"] + 1e-9:
        daily["latch"] = "LOSS_BUDGET"
    return daily.get("latch")
