"""V25 uçtan uca: gerçek server.py (HTTP) + kontrol zinciri + nexora_robot_motor adaptörü + GERÇEK nexora_robot motoru.
Scalping ve Hyperliquid ayrı ayrı. İzole: geçici dizin/DB, 127.0.0.1, gerçek zaman; emir yolu yok.
robot_bridge üretim kaynağı yok → yalnız arabirim ikizi (sahte_robot_bridge). NEXORA_KONTRAT_YAZ=1 → Android fixture'ları yazılır."""
import importlib, json, os, sys, tempfile, threading, time
import pytest

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(BURASI)); sys.path.insert(0, BURASI)
import sahte_robot_bridge                                                    # noqa: E402
from test_v22_sunucu_e2e import ANAHTAR, _cagir                             # noqa: E402
from test_v25_gercek_motor import gozlem_kaydi                              # noqa: E402

FIX = os.path.join(BURASI, "..", "..", "android", "app", "src", "test", "resources", "robot_contract")
M = 60000
LEG = {"scalp": {"group": "scalp", "action": "start", "mode": "auto", "horizons": [1, 3, 5], "stake": 10, "risk_enabled": True,
                 "loss_pct": 10, "leverage": 1, "daily_profit_pct": 5, "loss_streak_limit": 3},
       "hl": {"group": "hl", "action": "start", "mode": "auto", "horizons": [15, 30, 60, 120, 180, 240], "stake": 100,
              "risk_enabled": True, "loss_pct": 10, "leverage": 2, "tp_pct": 5}}
ORTAM = ("NEXORA_API_KEY", "NEXORA_DB", "NEXORA_KONTROL_ZINCIRI", "NEXORA_CLAUDE_DB", "NEXORA_HOST", "NEXORA_ROBOT_MOTOR",
         "NEXORA_ORTAM", "NEXORA_GERCEK_MOTOR_MODUL", "NEXORA_ROBOT_DB", "NEXORA_GELISTIRME_MODEL_HASH")


@pytest.fixture
def gercek(monkeypatch):
    eski = os.getcwd()
    for k in ORTAM:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setitem(sys.modules, "nexora_claude.robot_bridge", sahte_robot_bridge)
    import nexora_claude
    monkeypatch.setattr(nexora_claude, "robot_bridge", sahte_robot_bridge, raising=False)
    for m in ("nexora_robot", "nexora_robot_motor", "server"):
        sys.modules.pop(m, None)
    kok = tempfile.mkdtemp(prefix="nx_v25_")
    monkeypatch.setenv("NEXORA_API_KEY", ANAHTAR); monkeypatch.setenv("NEXORA_DB", os.path.join(kok, "paper.db"))
    monkeypatch.setenv("NEXORA_KONTROL_ZINCIRI", "1"); monkeypatch.setenv("NEXORA_CLAUDE_DB", os.path.join(kok, "c.sqlite3"))
    monkeypatch.setenv("NEXORA_HOST", "127.0.0.1"); monkeypatch.setenv("NEXORA_ROBOT_DB", os.path.join(kok, "robot.sqlite3"))
    monkeypatch.delenv("API_ANAHTARI_KAPALI", raising=False)
    os.chdir(kok)
    from nexora_claude import sunucu_baglama
    sunucu_baglama.sifirla()
    import server
    from http.server import ThreadingHTTPServer
    sunucu_baglama.baslangic_dogrula("127.0.0.1")                    # server.py __main__ ile aynı açılış koruması
    R = importlib.import_module("nexora_robot")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", R, os.path.join(kok, "robot.sqlite3")
    srv.shutdown(); srv.server_close(); sunucu_baglama.sifirla(); os.chdir(eski)
    for m in ("nexora_robot", "nexora_robot_motor", "server"):
        sys.modules.pop(m, None)


def _isci(R, db):
    now = int(time.time() * 1000)
    t = (now - 62_500) // M * M
    with R.tx(db) as c:
        R.process(c, [gozlem_kaydi(R, t - M), gozlem_kaydi(R, t)], now)


def _yaz(ad, action, http, control, state):
    if os.environ.get("NEXORA_KONTRAT_YAZ") == "1":
        with open(os.path.join(FIX, ad + ".json"), "w", encoding="utf-8") as f:
            json.dump({"action": action, "http": http, "control": control, "state": state}, f, ensure_ascii=False, indent=1, sort_keys=True)


@pytest.mark.parametrize("g", ["scalp", "hl"])
def test_gercek_motor_http_uctan_uca(gercek, g):
    base, R, db = gercek
    diger = "hl" if g == "scalp" else "scalp"
    _isci(R, db)
    s, st = _cagir(base, "/nexora-robot")
    rb = st["robots"][g]
    assert s == 200 and st["orders_enabled"] is False and st["scope"] == "VIRTUAL_PROXY_ONLY"
    assert rb["telemetry_source"] == "NEXORA_ROBOT_PROXY_V1" and rb["worker_fresh"] and not rb["running"]
    s, ctl = _cagir(base, "/nexora-robot/control", dict(LEG[g], command_id=f"v25-e2e-start-{g}"))
    assert s == 200 and ctl["verified"], ctl
    _, st = _cagir(base, "/nexora-robot")
    rb = st["robots"][g]
    assert rb["running"] and rb["trading_ready"] and rb["worker_revision"] == ctl["ack"]["intent_revision"]
    assert not st["robots"][diger]["running"]
    with R.tx(db) as c:
        assert R.get(c, g)["running"] is True and R.get(c, diger)["running"] is False
    _yaz(f"real_start_ok_{g}", "start", s, ctl, st)
    s, ctl = _cagir(base, "/nexora-robot/control", {"group": g, "action": "pause", "command_id": f"v25-e2e-pause-{g}"})
    _, st = _cagir(base, "/nexora-robot")
    assert s == 409 and ctl["error"]["code"] == "PAUSE_UNSUPPORTED" and st["robots"][g]["running"]
    _yaz(f"real_pause_unsupported_{g}", "pause", s, ctl, st)
    s, ctl = _cagir(base, "/nexora-robot/control", {"group": g, "action": "stop", "command_id": f"v25-e2e-stop-{g}"})
    _, st = _cagir(base, "/nexora-robot")
    assert s == 200 and ctl["verified"] and not st["robots"][g]["running"]
    with R.tx(db) as c:
        assert R.get(c, g)["running"] is False and R.get(c, g)["reason"] == "USER_STOP"
    _yaz(f"real_stop_ok_{g}", "stop", s, ctl, st)


def test_gercek_motor_kilidi_http_409(gercek):
    base, R, db = gercek
    _isci(R, db)
    with R.tx(db) as c:
        s = R.get(c, "hl"); s.update(running=False, reason="LOSS_LIMIT"); R.save(c, "hl", s)
    s, ctl = _cagir(base, "/nexora-robot/control", dict(LEG["hl"], command_id="v25-e2e-latched"))
    _, st = _cagir(base, "/nexora-robot")
    assert s == 409 and ctl["error"]["code"] == "LATCHED" and "LOSS_LIMIT" in ctl["error"]["message"]
    assert st["robots"]["hl"]["intent"] == "STOPPED"                       # niyet yazılmadı
    _yaz("real_latched_hl", "start", s, ctl, st)
