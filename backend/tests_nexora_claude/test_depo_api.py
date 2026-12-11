"""Doc 09/10/11: durum makinesi, OPEN commit + outbox, olay akışı, yarışlar, crash, dedup, API."""
import json
import os
import sqlite3
import sys
import threading

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora_claude import depo, api                 # noqa: E402

O = "kurucu"


class _C(sqlite3.Connection):
    yol = ""


@pytest.fixture
def db(tmp_path):
    yol = str(tmp_path / "nc.sqlite3")
    c = sqlite3.connect(yol, timeout=5, isolation_level=None, check_same_thread=False, factory=_C)
    c.row_factory = sqlite3.Row
    assert depo.migrate(c) == 1
    assert depo.migrate(c) == 1                      # idempotent
    c.yol = yol
    return c


def _calistir(c, grp="hl", config=None):
    r = depo.komut(c, O, grp, f"start-{grp}-{os.urandom(4).hex()}", "START", config)
    assert r["ok"], r
    return r["intent_revision"]


def _ac(c, grp="hl", sig="s1", h=None, asset="ETH", yon="LONG"):
    irev = depo.robot(c, O, grp)["intent_rev"]
    h = h or (15 if grp == "hl" else 1)
    tid = depo.trade_iste(c, O, grp, sig, asset, yon, h, "f55c3ebd", irev)
    assert tid
    eid = depo.commit_open(c, tid, "2500.5", {"bid": "2500.4", "ask": "2500.6", "src": "synthetic"}, True)
    return tid, eid


# ------------------------------------------------------------ OPEN + outbox
@pytest.mark.parametrize("grp,h", [("scalp", 1), ("scalp", 3), ("scalp", 5), ("hl", 15), ("hl", 30),
                                   ("hl", 60), ("hl", 120), ("hl", 180), ("hl", 240)])
@pytest.mark.parametrize("yon", ["LONG", "SHORT"])
def test_open_bildirimi_her_vade_ve_yon(db, grp, h, yon):
    _calistir(db, grp, {"horizons": [h], "stake": "50", "leverage": 3, "tp_pct": "5"} if grp == "hl"
              else {"horizons": [h], "stake": "25"})
    tid, eid = _ac(db, grp, h=h, yon=yon)
    assert eid == depo.event_id(O, grp, tid, "TRADE_OPENED")
    ev = depo.olaylar(db, O, 0)["events"]
    assert len(ev) == 1
    p = ev[0]
    assert p["type"] == "TRADE_OPENED" and p["direction"] == yon and p["horizon_min"] == h
    assert p["channel"] == ("nexora_hl_open" if grp == "hl" else "nexora_scalp_open")
    assert p["orders_enabled"] is False and p["mode"] == "VIRTUAL_PROXY_ONLY"
    if grp == "hl":
        assert (p["nominal_usd"], p["leverage"], p["margin_usd"]) == ("50", 3, "16.67")
        assert (p["tp_target_usd"], p["sl_target_usd"]) == ("2.50", "-5.00")
    else:
        assert p["stake_usd"] == "25" and p["payout"] == "0.85"


def test_pending_bildirim_uretmez_ve_kanitsiz_open_olmaz(db):
    _calistir(db)
    tid = depo.trade_iste(db, O, "hl", "s1", "BTC", "LONG", 15, "m", depo.robot(db, O, "hl")["intent_rev"])
    assert depo.olaylar(db, O, 0)["events"] == []
    assert depo.commit_open(db, tid, "100", {}, False) is None
    assert depo.trade_detay(db, O, tid)["status"] == "PENDING"
    assert depo.olaylar(db, O, 0)["events"] == []


def test_cift_commit_tek_olay(db):
    _calistir(db)
    tid, eid = _ac(db)
    assert depo.commit_open(db, tid, "2500.5", {}, True) is None
    assert db.execute("SELECT COUNT(*) FROM nc_outbox").fetchone()[0] == 1


def test_es_zamanli_commit_yarisi_tek_olay(db):
    _calistir(db)
    irev = depo.robot(db, O, "hl")["intent_rev"]
    tid = depo.trade_iste(db, O, "hl", "s9", "ETH", "LONG", 15, "m", irev)
    sonuc, hata = [], []

    def is_():
        c = depo.ac(db.yol, timeout_s=10)
        try:
            sonuc.append(depo.commit_open(c, tid, "10", {}, True))
        except Exception as e:                      # noqa: BLE001
            hata.append(e)
        finally:
            c.close()
    ts = [threading.Thread(target=is_) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not hata
    assert sum(1 for s in sonuc if s) == 1
    assert db.execute("SELECT COUNT(*) FROM nc_outbox").fetchone()[0] == 1


def test_tek_acik_pozisyon_ve_ayni_sinyal(db):
    irev = _calistir(db)
    _ac(db)
    assert depo.trade_iste(db, O, "hl", "s2", "BTC", "LONG", 15, "m", irev) is None
    assert depo.trade_iste(db, O, "hl", "s1", "BTC", "LONG", 15, "m", irev) is None


def test_stop_yarisi_pending_iptal_bildirim_yok(db):
    irev = _calistir(db)
    tid = depo.trade_iste(db, O, "hl", "s1", "ETH", "LONG", 15, "m", irev)
    depo.komut(db, O, "hl", "stop-1", "STOP")
    assert depo.commit_open(db, tid, "10", {}, True) is None
    assert depo.trade_detay(db, O, tid)["status"] == "CANCELLED"
    assert depo.olaylar(db, O, 0)["events"] == []


def test_gecikmis_sinyal_yeni_stopu_ezemez(db):
    eski = _calistir(db)
    depo.komut(db, O, "hl", "stop-1", "STOP")
    depo.komut(db, O, "hl", "start-2", "START")
    assert depo.trade_iste(db, O, "hl", "eski", "ETH", "LONG", 15, "m", eski) is None


def test_crash_rollback_open_ve_outbox_birlikte(db, monkeypatch):
    _calistir(db)
    irev = depo.robot(db, O, "hl")["intent_rev"]
    tid = depo.trade_iste(db, O, "hl", "s1", "ETH", "LONG", 15, "m", irev)
    gercek = depo._payload

    def patla(*a, **k):
        raise RuntimeError("crash between update and outbox insert")
    monkeypatch.setattr(depo, "_payload", patla)
    with pytest.raises(RuntimeError):
        depo.commit_open(db, tid, "10", {}, True)
    assert depo.trade_detay(db, O, tid)["status"] == "PENDING"        # geri alındı
    assert db.execute("SELECT COUNT(*) FROM nc_outbox").fetchone()[0] == 0
    monkeypatch.setattr(depo, "_payload", gercek)
    assert depo.commit_open(db, tid, "10", {}, True)                    # yeniden denemede tek olay
    assert db.execute("SELECT COUNT(*) FROM nc_outbox").fetchone()[0] == 1


def test_db_kilitliyken_fail_closed(db):
    _calistir(db)
    irev = depo.robot(db, O, "hl")["intent_rev"]
    tid = depo.trade_iste(db, O, "hl", "s1", "ETH", "LONG", 15, "m", irev)
    kilit = sqlite3.connect(db.yol, isolation_level=None)
    kilit.execute("BEGIN IMMEDIATE")
    c2 = depo.ac(db.yol, timeout_s=0.1)
    with pytest.raises(depo.DepoHatasi) as e:
        depo.commit_open(c2, tid, "10", {}, True)
    assert e.value.kod == "DB_BUSY"
    kilit.execute("ROLLBACK")
    assert depo.trade_detay(db, O, tid)["status"] == "PENDING"


def test_payload_degismez_ve_kapanis(db):
    _calistir(db)
    tid, eid = _ac(db)
    once = db.execute("SELECT payload_json FROM nc_outbox WHERE event_id=?", (eid,)).fetchone()[0]
    assert depo.kapat(db, tid, "TAKE_PROFIT", "2.61", "TAKE_PROFIT")
    assert not depo.kapat(db, tid, "STOP_LOSS", "-5", "STOP_LOSS")    # ikinci kapanış yok
    assert db.execute("SELECT payload_json FROM nc_outbox WHERE event_id=?", (eid,)).fetchone()[0] == once
    assert depo.trade_detay(db, O, tid)["pnl_usd"] == "2.61"


# ------------------------------------------------------------ komut / CAS / kilit
def test_komut_idempotent_ve_yeniden_kullanim(db):
    a = depo.komut(db, O, "scalp", "c1", "START")
    b = depo.komut(db, O, "scalp", "c1", "START")
    assert b["duplicate"] and b["intent_revision"] == a["intent_revision"]
    with pytest.raises(depo.DepoHatasi) as e:
        depo.komut(db, O, "scalp", "c1", "STOP")
    assert e.value.http == 409


def test_config_cas_ve_kilit(db):
    r = depo.robot(db, O, "hl")
    assert depo.komut(db, O, "hl", "k1", "CONFIG", {"leverage": 2}, r["config_rev"] + 5)["code"] == "CONFIG_REV_CONFLICT"
    ok = depo.komut(db, O, "hl", "k2", "CONFIG", {"leverage": 2}, r["config_rev"])
    assert ok["ok"] and ok["config_revision"] == r["config_rev"] + 1
    _calistir(db)
    assert depo.komut(db, O, "hl", "k3", "CONFIG", {"leverage": 3}, ok["config_revision"])["code"] == "CONFIG_LOCKED"
    with pytest.raises(depo.DepoHatasi):
        depo.config_dogrula("hl", {"leverage": 5})
    with pytest.raises(depo.DepoHatasi):
        depo.config_dogrula("scalp", {"horizons": [2]})


def test_risk_kilidi_start_ile_kalkmaz(db):
    depo.latch_ekle(db, O, "scalp", "RISK_STOP")
    assert depo.komut(db, O, "scalp", "s1", "START")["code"] == "LATCHED"
    db.close()
    c = depo.ac(db.yol)                                   # yeniden başlatma
    assert depo.komut(c, O, "scalp", "s2", "START")["code"] == "LATCHED"
    depo.komut(c, O, "scalp", "r1", "RESET_LATCH")
    assert depo.komut(c, O, "scalp", "s3", "START")["ok"]


# ------------------------------------------------------------ outbox worker
def test_worker_retry_failed_ve_islem_geri_alinmaz(db):
    _calistir(db)
    tid, eid = _ac(db)
    now = depo.simdi_ms()
    for i in range(depo.MAX_ATTEMPTS):
        depo.worker_turu(db, lambda p: False, now=now + i * 1_000_000)
    st = db.execute("SELECT state, attempts FROM nc_outbox").fetchone()
    assert st["state"] == "FAILED" and st["attempts"] == depo.MAX_ATTEMPTS
    assert depo.trade_detay(db, O, tid)["status"] == "OPEN"


def test_worker_lease_suresi_dolunca_yeniden_alinir(db):
    _calistir(db)
    _ac(db)
    now = depo.simdi_ms()
    assert len(depo.lease_al(db, now=now)) == 1
    assert depo.lease_al(db, now=now + 1) == []
    assert len(depo.lease_al(db, now=now + 31_000)) == 1          # crash sonrası at-least-once


def test_worker_inbox_only_ve_ttl(db):
    _calistir(db)
    _ac(db)
    assert depo.worker_turu(db, depo.inbox_only)["delivered"] == 1
    depo.komut(db, O, "hl", "st", "STOP")
    db.execute("UPDATE nc_trade SET status='CLOSED'")
    depo.komut(db, O, "hl", "st2", "START")
    _ac(db, sig="s2")
    assert depo.worker_turu(db, depo.inbox_only, now=depo.simdi_ms() + depo.EVENT_TTL_MS + 1)["expired"] == 1


# ------------------------------------------------------------ istemci akışı
def test_yeni_cihaz_backfill_push_almaz_ama_inbox_gorur(db):
    _calistir(db)
    _ac(db)
    reg = depo.cihaz_kaydet(db, O, "dev-A", "android", "secret-token")
    assert reg["start_cursor"] == 1 and reg["push_blocker"] == "FCM_NOT_CONFIGURED"
    assert "secret-token" not in json.dumps([dict(r) for r in db.execute("SELECT * FROM nc_device")])
    ev = depo.olaylar(db, O, 0, device_id="dev-A")["events"]
    assert len(ev) == 1 and ev[0]["push"] is False                 # geçmiş: inbox, push değil
    assert depo.olaylar(db, O, None)["events"] == []               # cursor yok → yalnız cursor


def test_tercih_kapali_push_false_ack_unread(db):
    reg = depo.cihaz_kaydet(db, O, "dev-A", "android")
    _calistir(db, "scalp")
    _, eid = _ac(db, "scalp")
    depo.tercih_yaz(db, O, scalp_open=False, hl_open=True)
    r = depo.olaylar(db, O, reg["start_cursor"], device_id="dev-A")
    assert r["events"][0]["push"] is False and r["unread"] == 1
    depo.tercih_yaz(db, O, True, True)
    assert depo.olaylar(db, O, 0, device_id="dev-A")["events"][0]["push"] is True
    assert depo.ack(db, O, "dev-A", [eid, eid, "x" * 64, 5]) == 1
    assert depo.ack(db, O, "dev-A", [eid]) == 0
    r = depo.olaylar(db, O, 0, device_id="dev-A")
    assert r["unread"] == 0 and r["events"][0]["acked"] is True
    depo.cihaz_sil(db, O, "dev-A")
    with pytest.raises(depo.DepoHatasi):
        depo.olaylar(db, O, 0, device_id="dev-A")


def test_cursor_sayfalama(db):
    for i in range(5):
        depo.komut(db, O, "scalp", f"st{i}", "START")
        _ac(db, "scalp", sig=f"s{i}")
        db.execute("UPDATE nc_trade SET status='CLOSED' WHERE status='OPEN'")
    r1 = depo.olaylar(db, O, 0, limit=2)
    assert len(r1["events"]) == 2 and r1["has_more"]
    r2 = depo.olaylar(db, O, r1["next_cursor"], limit=10)
    assert len(r2["events"]) == 3 and not r2["has_more"]
    assert len({e["event_id"] for e in r1["events"] + r2["events"]}) == 5


def test_yedek_api(db, tmp_path):
    _calistir(db)
    _ac(db)
    depo.yedekle(db, str(tmp_path / "b.sqlite3"))
    b = sqlite3.connect(str(tmp_path / "b.sqlite3"))
    assert b.execute("SELECT COUNT(*) FROM nc_outbox").fetchone()[0] == 1


# ------------------------------------------------------------ API
def test_api_zarf_auth_limit_hata(db):
    st, r = api.isle(db, "GET", "/nexora-robot/events", {}, None, None)
    assert st == 401 and r["error"]["code"] == "UNAUTHORIZED"
    st, r = api.isle(db, "GET", "/nexora-robot/events", {"limit": ["500"]}, None, O)
    assert st == 400
    st, r = api.isle(db, "GET", "/nexora-robot/events", {"cursor": ["abc"]}, None, O)
    assert st == 400 and r["error"]["code"] == "BAD_PARAM"
    st, r = api.isle(db, "GET", "/nexora-robot/events", {}, None, O)
    for k in ("schema", "generated_at_utc_ms", "source_age_ms", "model_hash", "config_revision"):
        assert k in r
    assert (r["scope"], r["orders_enabled"], r["financial_approval"]) == ("VIRTUAL_PROXY_ONLY", False, False)
    hz = api.Hiz(limit=2)
    codes = [api.isle(db, "GET", "/nexora-robot/notifications/preferences", {}, None, O, hz)[0] for _ in range(3)]
    assert codes == [200, 200, 429]


def test_api_kontrol_ve_olay_akisi(db):
    st, r = api.isle(db, "POST", "/nexora-robot/v2/control",
                     {}, {"group": "hl", "command_id": "a1", "action": "start",
                          "config": {"leverage": 3, "stake": "50", "tp_pct": "5"}}, O)
    assert st == 200 and r["data"]["state"] == "RUNNING"
    st, r = api.isle(db, "POST", "/nexora-robot/devices/register", {}, {"device_id": "d1"}, O)
    cur = r["data"]["start_cursor"]
    tid, eid = _ac(db)
    st, r = api.isle(db, "GET", "/nexora-robot/events", {"cursor": [str(cur)], "device_id": ["d1"]}, None, O)
    assert st == 200 and r["data"]["events"][0]["event_id"] == eid and r["data"]["events"][0]["push"]
    st, r = api.isle(db, "POST", "/nexora-robot/events/ack", {}, {"device_id": "d1", "event_ids": [eid]}, O)
    assert r["data"]["acked"] == 1
    st, r = api.isle(db, "GET", f"/nexora-robot/trades/{tid}", {}, None, O)
    assert st == 200 and r["data"]["status"] == "OPEN"
    assert api.isle(db, "GET", "/nexora-robot/trades/a%2e%2e", {}, None, O)[0] == 400
    assert api.isle(db, "GET", f"/nexora-robot/trades/{tid}", {}, None, "baska")[0] == 404   # sahip kapsamı
    st, r = api.isle(db, "POST", "/nexora-robot/v2/control", {}, {"group": "hl", "command_id": "a2",
                                                                    "action": "config", "config_revision": 0}, O)
    assert st == 409
    st, r = api.isle(db, "POST", "/nexora-robot/v2/control", {}, {"group": "xx", "command_id": "a3", "action": "stop"}, O)
    assert st == 400 and r["error"]["code"] == "BAD_GROUP"
    st, r = api.isle(db, "POST", "/nexora-robot/notifications/preferences", {}, {"scalp_open": "yes"}, O)
    assert st == 400
