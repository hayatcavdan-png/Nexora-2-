"""V22-11/12: gerçek server.py (H) + kontrol zinciri + geliştirme motoru, HTTP üzerinden uçtan uca.
Bayrak kapalıyken server.py davranışı değişmez; açıkken iki robot ayrı ayrı start→pause→resume→stop doğrulanır.
Geçici dizin, 127.0.0.1, sentetik motor; üretim yok, emir yok."""
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

ANAHTAR = "e2e-test-anahtari-0123456789"


def _cagir(base, yol, govde=None, anahtar=ANAHTAR):
    h = {"X-API-Key": anahtar} if anahtar else {}
    req = urllib.request.Request(base + yol, data=None if govde is None else json.dumps(govde).encode(), headers=h,
                                 method="GET" if govde is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


@pytest.fixture
def sunucu(monkeypatch):
    eski = os.getcwd()
    for k in ("NEXORA_API_KEY", "NEXORA_DB", "NEXORA_KONTROL_ZINCIRI", "NEXORA_CLAUDE_DB", "NEXORA_GELISTIRME_MODEL_HASH",
              "NEXORA_HOST", "NEXORA_ROBOT_MOTOR", "NEXORA_ORTAM"):
        monkeypatch.delenv(k, raising=False)
    import robot_e2e_sunucu
    from nexora_claude import sunucu_baglama
    sunucu_baglama.sifirla()
    srv = robot_e2e_sunucu.kur(ANAHTAR, tempfile.mkdtemp(prefix="nx_e2e_"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown(); srv.server_close(); sunucu_baglama.sifirla(); os.chdir(eski)
    for k in ("NEXORA_KONTROL_ZINCIRI", "NEXORA_CLAUDE_DB", "NEXORA_GELISTIRME_MODEL_HASH", "NEXORA_HOST",
              "NEXORA_ROBOT_MOTOR", "NEXORA_ORTAM"):
        os.environ.pop(k, None)


@pytest.mark.parametrize("g,govde", [
    ("scalp", {"group": "scalp", "action": "start", "mode": "auto", "horizons": [1, 3, 5], "stake": 10,
               "risk_enabled": True, "loss_pct": 10, "leverage": 1, "daily_profit_pct": None, "loss_streak_limit": None}),
    ("hl", {"group": "hl", "action": "start", "mode": "auto", "horizons": [15, 30, 60, 120, 180, 240], "stake": 100,
            "risk_enabled": True, "loss_pct": 10, "leverage": 2, "tp_pct": 5}),
], ids=["scalp", "hl"])
def test_yasam_dongusu_uctan_uca(sunucu, g, govde):
    s, st = _cagir(sunucu, "/nexora-robot")
    assert s == 200 and st["mode"] == st["scope"] == "VIRTUAL_PROXY_ONLY" and st["orders_enabled"] is False
    assert not st["robots"][g]["running"] and st["robots"][g]["telemetry_source"] == "DEVELOPMENT_SYNTHETIC"
    adimlar = [("START", govde, lambda r: r["running"] and r["worker_fresh"] and r["worker_state"] == "RUNNING"),
               ("PAUSE", {"group": g, "action": "pause", "command_id": f"e2e-p-{g}"},
                lambda r: not r["running"] and r["worker_state"] == "PAUSED" and r["reason"] == "USER_PAUSE"),
               ("RESUME", {"group": g, "action": "resume", "command_id": f"e2e-r-{g}"},
                lambda r: r["running"] and r["worker_state"] == "RUNNING"),
               ("STOP", {"group": g, "action": "stop", "command_id": f"e2e-s-{g}"},
                lambda r: not r["running"] and r["reason"] == "USER_STOP")]
    rev = 0
    for ad, b, kosul in adimlar:
        s, r = _cagir(sunucu, "/nexora-robot/control", b)
        assert s == 200 and r["ok"] and r["verified"] and r["action"] == ad, (ad, s, r.get("error"))
        assert r["ack"]["intent_revision"] > rev
        rev = r["ack"]["intent_revision"]
        taze = _cagir(sunucu, "/nexora-robot")[1]["robots"][g]           # bağımsız GET ile doğrula
        assert kosul(taze) and taze["intent_revision"] >= rev, (ad, taze)
        diger = _cagir(sunucu, "/nexora-robot")[1]["robots"]["hl" if g == "scalp" else "scalp"]
        assert not diger["running"]                                         # robotlar bağımsız


def test_yetkisiz_ve_yanlis_anahtar(sunucu):
    assert _cagir(sunucu, "/nexora-robot", anahtar=None)[0] == 401
    assert _cagir(sunucu, "/nexora-robot/control", {"group": "hl", "action": "start"}, anahtar="yanlis-anahtar-000000")[0] == 401
    assert not _cagir(sunucu, "/nexora-robot")[1]["robots"]["hl"]["running"]


def test_model_yoksa_baslamaz(sunucu, monkeypatch):
    monkeypatch.setenv("NEXORA_GELISTIRME_MODEL_HASH", "")
    s, r = _cagir(sunucu, "/nexora-robot/control", {"group": "hl", "action": "start"})
    assert s == 409 and r["error"]["code"] == "MODEL_MISSING"
    assert _cagir(sunucu, "/nexora-robot")[1]["robots"]["hl"]["intent"] == "STOPPED"


def test_bozuk_json_ve_yanlis_grup(sunucu):
    req = urllib.request.Request(sunucu + "/nexora-robot/control", data=b"{bozuk", headers={"X-API-Key": ANAHTAR}, method="POST")
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=10)
    assert e.value.code == 400
    assert _cagir(sunucu, "/nexora-robot/control", {"group": "btc", "action": "start"})[0] == 400


def test_sentetik_izni_yoksa_gercek_server_503_verir(sunucu, monkeypatch):
    """V23-04/V26: sentetik izin kaldırılınca gerçek motor adaptörü (robot_bridge dahil) yüklenir; motor veritabanı yok →
    niyet yazılmadan 409 LATCHED, açık neden ENGINE_DB_MISSING (yeni DB yaratılmaz)."""
    from nexora_claude import sunucu_baglama
    monkeypatch.delenv("NEXORA_ROBOT_MOTOR"); sunucu_baglama.sifirla()
    monkeypatch.setenv("NEXORA_ROBOT_DB", os.path.join(tempfile.mkdtemp(prefix="nx_yok_"), "yok", "robot.sqlite3"))
    s, r = _cagir(sunucu, "/nexora-robot/control", {"group": "hl", "action": "start"})
    assert s == 409 and r["error"]["code"] == "LATCHED" and "ENGINE_DB_MISSING" in r["error"]["message"], (s, r)
    monkeypatch.setenv("NEXORA_ROBOT_MOTOR", "gelistirme"); monkeypatch.setenv("NEXORA_HOST", "100.64.0.9"); sunucu_baglama.sifirla()
    s, r = _cagir(sunucu, "/nexora-robot/control", {"group": "hl", "action": "start"})
    assert s == 503 and r["error"]["code"] == "SYNTHETIC_ENGINE_FORBIDDEN"
    sunucu_baglama.sifirla()


def test_bayrak_kapaliyken_uretim_yolu_calisir_zincir_devrede_degil(sunucu, monkeypatch):
    """V26: bayrak kapalıyken üretim server.py'nin robot yolu (nexora_robot_api) çalışır; zincir şeması yok.
    Motor veritabanı yoksa kodlu 503, emir kapalı; yeni DB yaratılmaz."""
    monkeypatch.setenv("NEXORA_KONTROL_ZINCIRI", "0")
    yok = os.path.join(tempfile.mkdtemp(prefix="nx_yok_"), "yok")
    monkeypatch.setenv("NEXORA_ROBOT_DB", os.path.join(yok, "robot.sqlite3"))
    for m in ("nexora_robot", "nexora_robot_api"):
        monkeypatch.delitem(sys.modules, m, raising=False)
    s, r = _cagir(sunucu, "/nexora-robot")
    assert s == 503 and r.get("schema") is None and r["orders_enabled"] is False and r["error_code"]
    s, r = _cagir(sunucu, "/nexora-robot/control", {"group": "hl", "action": "start"})
    assert s == 503 and r["orders_enabled"] is False and not os.path.exists(yok)
    for m in ("nexora_robot", "nexora_robot_api"):
        sys.modules.pop(m, None)
