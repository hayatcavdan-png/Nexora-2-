"""V26: üretim server.py robot yolları (V26 kurtarılan kaynaktan taşındı) — kontrol zinciri KAPALIYKEN, gerçek server.py
HTTP üzerinden, GERÇEK nexora_robot_api + nexora_robot + robot_bridge, geçici motor veritabanı. Emir yok, üretim yok."""
import os, sys, tempfile, threading, urllib.error, urllib.request
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_v22_sunucu_e2e import ANAHTAR, _cagir                          # noqa: E402

MODULLER = ("nexora_robot", "nexora_robot_api", "nexora_robot_motor", "nexora_claude.robot_bridge")


@pytest.fixture
def uretim(monkeypatch, tmp_path):
    eski = os.getcwd()
    for m in MODULLER:
        sys.modules.pop(m, None)
    monkeypatch.setenv("NEXORA_ROBOT_DB", str(tmp_path / "robot.sqlite3"))
    import robot_e2e_sunucu
    srv = robot_e2e_sunucu.kur(ANAHTAR, tempfile.mkdtemp(prefix="nx_v26_"))
    os.environ["NEXORA_KONTROL_ZINCIRI"] = "0"                   # üretim varsayılanı: zincir kapalı
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", tmp_path / "robot.sqlite3"
    srv.shutdown(); srv.server_close(); os.chdir(eski)
    for k in ("NEXORA_KONTROL_ZINCIRI", "NEXORA_CLAUDE_DB", "NEXORA_GELISTIRME_MODEL_HASH", "NEXORA_HOST",
              "NEXORA_ROBOT_MOTOR", "NEXORA_ORTAM"):
        os.environ.pop(k, None)
    for m in MODULLER:
        sys.modules.pop(m, None)


def _ham(base, yol, govde: bytes, anahtar=ANAHTAR):
    req = urllib.request.Request(base + yol, data=govde, headers={"X-API-Key": anahtar}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_yetki_ve_db_yokken_kodlu_503(uretim):
    base, db = uretim
    assert _cagir(base, "/nexora-robot", anahtar=None)[0] == 401
    assert _cagir(base, "/nexora-robot", anahtar="yanlis-anahtar-000000000")[0] == 401
    s, r = _cagir(base, "/nexora-robot")                          # okuma salt-okunur: DB yaratılmaz
    assert s == 503 and r["orders_enabled"] is False and not db.exists()
    assert _cagir(base, "/nexora-robot?x=1")[0] == 403


@pytest.mark.parametrize("g,govde", [("scalp", {"stake": 10}), ("hl", {"stake": 100, "leverage": 2, "tp_pct": 5})])
def test_baslat_bayat_veride_guvenli_bekleme_acik_neden_ve_durdur(uretim, g, govde):
    base, _ = uretim
    s, r = _cagir(base, "/nexora-robot/control", dict(govde, group=g, action="start"))
    assert s == 200, r
    rb = r["robots"][g]
    assert rb["running"] is True and rb["reason"] == "PAUSED_DATA" and rb["pause_cause"] == "FEED_STALE"  # işçi yok
    diger = "hl" if g == "scalp" else "scalp"
    assert r["robots"][diger]["running"] is False
    s, r2 = _cagir(base, "/nexora-robot/control", dict(govde, group=g, action="start"))
    assert s == 400 and r2["hata"] == "STOP_OR_SETTLE_FIRST"     # üretim: ikinci start çift başlatma yapmaz (400)
    s, r = _cagir(base, "/nexora-robot")
    assert s == 200 and r["robots"][g]["running"] is True and r["robots"][g]["pause_cause"] == "FEED_STALE"
    s, r = _cagir(base, "/nexora-robot/control", {"group": g, "action": "stop"})
    assert s == 200 and r["robots"][g]["running"] is False and r["robots"][g]["reason"] == "USER_STOP"
    s, r = _cagir(base, "/nexora-robot/control", {"group": g, "action": "stop"})
    assert s == 200 and r["robots"][g]["reason"] == "USER_STOP"   # stop idempotent


@pytest.mark.parametrize("govde,kod", [
    ({"group": "hl", "action": "start", "mode": "real"}, 400),
    ({"group": "hl", "action": "start", "orders_enabled": True}, 400),
    ({"group": "hl", "action": "pause"}, 400),
    ({"group": "btc", "action": "start"}, 400),
    ({"group": "hl", "action": "start", "tp_pct": 7}, 400),
    ({"group": "hl", "action": "start", "leverage": 5}, 400),
])
def test_kontrol_dogrulama_reddeder(uretim, govde, kod):
    s, _ = _cagir(uretim[0], "/nexora-robot/control", govde)
    assert s == kod


def test_kontrol_govde_ve_sorgu_sinirlari(uretim):
    base, _ = uretim
    assert _ham(base, "/nexora-robot/control", b"") == 400
    assert _ham(base, "/nexora-robot/control", b"x" * 4097) == 400
    assert _ham(base, "/nexora-robot/control", b"{bozuk") == 400
    assert _ham(base, "/nexora-robot/control?a=1", b'{"group":"hl","action":"stop"}') == 403


def test_bildirim_kopru_yollari(uretim):
    base, _ = uretim
    _cagir(base, "/nexora-robot/control", {"group": "hl", "action": "stop"})      # motor DB'si kurulur
    s, r = _cagir(base, "/nexora-robot/trades/" + "z" * 32)
    assert s == 400 and r["error"]["code"] == "BAD_TRADE_ID"
    s, r = _cagir(base, "/nexora-robot/trades/" + "0" * 32)
    assert s == 503 and r["error"]["code"] == "DB_UNAVAILABLE"    # BULGU-V26-1: nc_outbox göçü yokken 503 (fail-closed)
    from contextlib import closing
    from nexora_claude import depo
    with closing(depo.ac(str(uretim[1]))) as c:                  # adaptörün başlatmadan önce yaptığı göç
        depo.migrate(c)
    assert _cagir(base, "/nexora-robot/trades/" + "0" * 32)[0] == 404
    assert _ham(base, "/nexora-robot/events/ack?x=1", b'{"device_id":"d","event_ids":[]}') == 403
    assert _ham(base, "/nexora-robot/events/ack", b"x" * 16385) == 400
    assert _cagir(base, "/nexora-robot/events", anahtar=None)[0] == 401
