"""V27 tazelik haritası sınır testleri (eşikler DEĞİŞTİRİLMEDİ; yalnız mevcut sınırların davranışı kanıtlanır).

  sınır                      kaynak                                   kural (ms hassasiyeti)
  işçi nabzı 60 sn           kontrol.ESIK heartbeat_s                 yaş <= 60.000 taze, > 60.000 WORKER_STALE
  besleme 90 sn              kontrol.ESIK feed_s                      yaş <= 90.000 taze, > 90.000 FEED_STALE
  gelecek zaman              kontrol.GELECEK_TOLERANS_MS (2 sn)       > +2.000 ms → FUTURE_TIMESTAMP (taze değil)
  motor işçisi 180 sn        nexora_robot.worker_fresh                0 <= now-updated <= 180.000 ms
  gözlem özeti 180 sn        nexora_observation_api (test_v27_rapor_gozlem.py)  -5 <= yaş <= 180 sn
  rapor anlık görüntüsü      report_snapshot TTL*3                    YALNIZ rapor; kontrol kararında kullanılmaz (aşağıda statik kanıt)
15 sn zamanlayıcı nominaldir (OnUnitActiveSec=15s): 60 sn = 4 tik, 180 sn = 12 tik pay; gerçek tik aralığı ölçülmedi.
"""
import ast, importlib, os, sys

import pytest

BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(BURASI)
sys.path.insert(0, BURASI); sys.path.insert(0, KOK)
from nexora_claude import depo, kontrol                                      # noqa: E402
from test_kontrol_zinciri import LEG_HL, LEG_SCALP, O, T0, Ortam, taze       # noqa: E402

BODY = {"scalp": LEG_SCALP, "hl": LEG_HL}


def test_esikler_degismedi():
    assert kontrol.ESIK == {"scalp": {"feed_s": 90, "heartbeat_s": 60}, "hl": {"feed_s": 90, "heartbeat_s": 60}}
    assert kontrol.GELECEK_TOLERANS_MS == 2_000


@pytest.mark.parametrize("g", ["scalp", "hl"])
@pytest.mark.parametrize("yas_ms,taze_mi", [(59_000, True), (60_000, True), (60_001, False), (61_000, False)])
def test_nabiz_60(g, yas_ms, taze_mi):
    o = kontrol.isci_ozeti(g, taze(worker_heartbeat_ms=T0 - yas_ms), T0)
    assert o["worker_fresh"] is taze_mi
    assert o["data_reason"] == (None if taze_mi else "WORKER_STALE")
    if not taze_mi:
        assert o["model_state"] == "DATA_ERROR"


@pytest.mark.parametrize("g", ["scalp", "hl"])
@pytest.mark.parametrize("yas_ms,taze_mi", [(89_000, True), (90_000, True), (90_001, False), (91_000, False)])
def test_besleme_90(g, yas_ms, taze_mi):
    o = kontrol.isci_ozeti(g, taze(feed_recv_ms=T0 - yas_ms), T0)
    assert o["worker_fresh"] is taze_mi
    assert o["data_reason"] == (None if taze_mi else "FEED_STALE")


@pytest.mark.parametrize("ileri_ms,neden", [(1_999, None), (2_000, None), (2_001, "FUTURE_TIMESTAMP"), (60_000, "FUTURE_TIMESTAMP")])
@pytest.mark.parametrize("alan", kontrol.ZAMAN_ALANLARI)
def test_gelecek_zaman(alan, ileri_ms, neden):
    o = kontrol.isci_ozeti("hl", taze(**{alan: T0 + ileri_ms}), T0)
    assert o["data_reason"] == neden and o["worker_fresh"] is (neden is None)
    if neden:
        assert alan in o["future_timestamp_fields"]


def test_gecikme_onceligi_nabiz_beslemeden_once():
    o = kontrol.isci_ozeti("hl", taze(worker_heartbeat_ms=T0 - 61_000, feed_recv_ms=T0 - 91_000), T0)
    assert o["data_reason"] == "WORKER_STALE"
    o = kontrol.isci_ozeti("hl", taze(feed_recv_ms=T0 - 91_000, first_missing_seq=7), T0)
    assert o["data_reason"] == "CONTINUITY_LOST"                   # boşluk bayatlıktan önce raporlanır


@pytest.mark.parametrize("eksik,neden", [("worker_heartbeat_ms", "WORKER_STALE"), ("feed_recv_ms", "FEED_STALE")])
def test_yeniden_baslatma_bilinmeyen_zaman_fail_closed(eksik, neden):
    """Restart sonrası nabız/besleme henüz yok: bilinmeyen değer sıfır (taze) DEĞİLDİR."""
    o = kontrol.isci_ozeti("scalp", taze(**{eksik: None}), T0)
    assert o["worker_fresh"] is False and o["data_reason"] == neden


# ---------- motor işçisi 180 sn ----------
@pytest.fixture
def R(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXORA_ROBOT_DB", str(tmp_path / "robot.sqlite3"))
    sys.modules.pop("nexora_robot", None)
    m = importlib.import_module("nexora_robot")
    yield m
    sys.modules.pop("nexora_robot", None)


@pytest.mark.parametrize("yas_ms,taze_mi", [(0, True), (179_000, True), (180_000, True), (180_001, False),
                                            (181_000, False), (-1, False)])
def test_motor_isci_180(R, yas_ms, taze_mi):
    now = 1_800_000_000_000
    assert R.worker_fresh({"worker_ok": True, "updated": now - yas_ms}, now) is taze_mi


@pytest.mark.parametrize("ok", [False, None, 1, "true"])
def test_motor_isci_ok_tam_true_olmali(R, ok):
    now = 1_800_000_000_000
    assert R.worker_fresh({"worker_ok": ok, "updated": now}, now) is False


# ---------- STOP her bayatlıkta erişilebilir; risk kilidi kendiliğinden kalkmaz ----------
@pytest.mark.parametrize("g", ["scalp", "hl"])
@pytest.mark.parametrize("bozuk", [dict(worker_heartbeat_ms=T0 - 61_000), dict(feed_recv_ms=T0 - 91_000),
                                   dict(feed_recv_ms=T0 + 10_000), dict(worker_heartbeat_ms=None),
                                   dict(first_missing_seq=3)],
                         ids=["nabiz61", "besleme91", "gelecek", "restart", "bosluk"])
def test_stop_bayatlikta_erisilebilir(tmp_path, g, bozuk):
    o = Ortam(tmp_path)
    assert o.post(dict(BODY[g]))[1]["verified"]
    o.gz[g] = taze(**bozuk)
    s, r = o.post({"group": g, "action": "stop", "command_id": f"stop-{g}"})
    assert s == 200 and r["verified"] and not r["robot"]["running"] and r["robot"]["worker_state"] == "STOPPED"
    assert g not in o.motor.calisan


@pytest.mark.parametrize("g", ["scalp", "hl"])
def test_risk_kilidi_stop_ve_taze_veriyle_kalkmaz(tmp_path, g):
    o = Ortam(tmp_path)
    o.post(dict(BODY[g]))
    depo.latch_ekle(o.c, O, g, "RISK_STOP")
    o.gz[g] = taze(worker_heartbeat_ms=T0 - 61_000)
    assert o.post({"group": g, "action": "stop", "command_id": "s1"})[0] == 200
    o.gz[g] = taze()                                               # veri yeniden taze
    s, r = o.post(dict(BODY[g], command_id="yeniden"))
    assert s == 409 and r["error"]["code"] == "LATCHED"
    assert "RISK_STOP" in depo.robot(o.c, O, g)["latches"]


# ---------- report_snapshot / önbellek kontrol yolunda yok (statik) ----------
KONTROL_MODULLERI = ["nexora_claude/kontrol.py", "nexora_claude/sunucu_baglama.py", "nexora_claude/robot_yasam.py",
                     "nexora_claude/risk.py", "nexora_claude/depo.py", "nexora_robot_motor.py", "nexora_robot.py",
                     "nexora_claude/robot_bridge.py"]
YASAK = ("report_snapshot", "arka_onbellek")


@pytest.mark.parametrize("yol", KONTROL_MODULLERI)
def test_kontrol_modulleri_rapor_onbellegi_kullanmaz(yol):
    agac = ast.parse(open(os.path.join(KOK, yol), encoding="utf-8").read())
    adlar = set()
    for d in ast.walk(agac):
        if isinstance(d, ast.Import):
            adlar |= {a.name for a in d.names}
        elif isinstance(d, ast.ImportFrom):
            adlar |= {d.module or ""} | {a.name for a in d.names}
    assert not [a for a in adlar if any(y in a for y in YASAK)], yol


def test_server_robot_yollari_snapshot_kullanmaz():
    kaynak = open(os.path.join(KOK, "server.py"), encoding="utf-8").read()
    snap = [s.strip() for s in kaynak.splitlines() if "_report_snapshot(" in s and "def _report_snapshot" not in s]
    assert snap and all("nexora-robot" not in s for s in snap)
    assert {s.split('"')[1] for s in snap} == {"/hazirlik", "/gecmis", "/defter", "/saglik", "/rapor"}
