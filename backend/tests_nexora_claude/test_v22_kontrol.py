"""V22: duraklat/devam sözleşmesi, gelecek tarihli telemetri, geçiş süre sınırı, mode+scope zarfı.
İzole: sentetik telemetri, sahte motor; üretim yok, emir yok."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora_claude import depo, kontrol, yetki                 # noqa: E402
from nexora_claude.robot_yasam import RobotYasam               # noqa: E402
from test_kontrol_zinciri import LEG_HL, LEG_SCALP, O, T0, Ortam, taze   # noqa: E402

BODY = {"scalp": LEG_SCALP, "hl": LEG_HL}


@pytest.fixture
def o(tmp_path):
    return Ortam(tmp_path)


# ---------------- V22-10: duraklat / devam ----------------
@pytest.mark.parametrize("g", ["scalp", "hl"])
def test_duraklat_devam_dogrulanmis_gecis(o, g):
    assert o.post(dict(BODY[g]))[1]["verified"]
    s, r = o.post({"group": g, "action": "pause", "command_id": f"p-{g}"})
    rb = r["robot"]
    assert s == 200 and r["ok"] and r["verified"] and r["action"] == "PAUSE"
    assert not rb["running"] and rb["worker_state"] == "PAUSED" and rb["intent"] == "PAUSED" and rb["reason"] == "USER_PAUSE"
    assert g in o.motor.calisan                                   # işçi ayakta, yalnız yeni giriş yok
    s, r = o.post({"group": g, "action": "resume", "command_id": f"r-{g}"})
    rb = r["robot"]
    assert s == 200 and r["verified"] and rb["running"] and rb["worker_state"] == "RUNNING" and rb["intent"] == "RUNNING"
    assert rb["intent_revision"] == 3                              # start, pause, resume → her biri yeni niyet sürümü


def test_duraklat_calismayan_robot_reddedilir(o):
    s, r = o.post({"group": "hl", "action": "pause"})
    assert s == 409 and r["error"]["code"] == "NOT_RUNNING" and not r["ok"]


def test_devam_duraklatilmamis_robot_reddedilir(o):
    o.post(dict(LEG_HL))
    s, r = o.post({"group": "hl", "action": "resume"})
    assert s == 409 and r["error"]["code"] == "NOT_PAUSED"


def test_devam_risk_kilidini_asamaz(o):
    o.post(dict(LEG_SCALP)); o.post({"group": "scalp", "action": "pause"})
    depo.latch_ekle(o.c, O, "scalp", "RISK_STOP")
    s, r = o.post({"group": "scalp", "action": "resume"})
    assert s == 409 and r["error"]["code"] == "LATCHED" and r["robot"]["worker_state"] == "PAUSED"
    assert not r["robot"]["running"]


def test_devam_model_yoksa_reddedilir(o):
    o.post(dict(LEG_HL)); o.post({"group": "hl", "action": "pause"})
    o.gz["hl"] = taze(model_hash=None)
    s, r = o.post({"group": "hl", "action": "resume"})
    assert s == 409 and r["error"]["code"] == "MODEL_MISSING" and r["robot"]["intent"] == "PAUSED"


def test_duraklatilmis_robot_durdurulabilir(o):
    o.post(dict(LEG_HL)); o.post({"group": "hl", "action": "pause"})
    s, r = o.post({"group": "hl", "action": "stop"})
    assert s == 200 and r["verified"] and r["robot"]["worker_state"] == "STOPPED" and r["robot"]["reason"] == "USER_STOP"
    assert "hl" not in o.motor.calisan


def test_motor_duraklatamazsa_basari_denmez(o):
    o.post(dict(LEG_HL))
    def patla(g):
        raise RuntimeError("pause failed")
    o.motor.duraklat = patla
    s, r = o.post({"group": "hl", "action": "pause"})
    assert s == 503 and r["error"]["code"] == "ENGINE_PAUSE_FAILED" and not r["ok"]


def test_duraklat_bekleyen_islemi_iptal_eder_acik_pozisyona_dokunmaz(o):
    o.post(dict(LEG_HL))
    irev = depo.robot(o.c, O, "hl")["intent_rev"]
    tid = depo.trade_iste(o.c, O, "hl", "sig-p1", "BTC", "LONG", 15, "m-hash-01", irev)
    assert tid
    o.post({"group": "hl", "action": "pause"})
    t = o.c.execute("SELECT status, close_reason FROM nc_trade WHERE trade_id=?", (tid,)).fetchone()
    assert (t["status"], t["close_reason"]) == ("CANCELLED", "USER_PAUSE")
    assert depo.trade_iste(o.c, O, "hl", "sig-p2", "BTC", "LONG", 15, "m-hash-01",
                           depo.robot(o.c, O, "hl")["intent_rev"]) is None     # duraklatılmışken yeni giriş yok


# ---------------- V22-08: gelecek tarihli telemetri ----------------
@pytest.mark.parametrize("alan", ["feed_recv_ms", "worker_heartbeat_ms", "feed_exchange_ms", "decision_ms"])
def test_gelecek_tarihli_zaman_taze_sayilmaz(o, alan):
    o.gz["hl"] = taze(**{alan: T0 + 600_000})
    rb = o.post(dict(LEG_HL))[1]["robot"]
    assert rb["running"] and not rb["worker_fresh"] and not rb["trading_ready"]
    assert rb["reason"] == "PAUSED_DATA" and rb["pause_cause"] == "FUTURE_TIMESTAMP"
    assert alan in rb["future_timestamp_fields"]


def test_gelecek_tarih_yasi_sifir_ya_da_negatif_gosterilmez(o):
    o.gz["scalp"] = taze(feed_recv_ms=T0 + 600_000)
    rb = o.get()[1]["robots"]["scalp"]
    assert rb["feed_age_s"] is None                                # bilinmeyen değer sıfır değildir


def test_tolerans_ici_saat_farki_kabul(o):
    o.gz["scalp"] = taze(feed_recv_ms=T0 + kontrol.GELECEK_TOLERANS_MS - 1)
    rb = o.post(dict(LEG_SCALP))[1]["robot"]
    assert rb["worker_fresh"] and rb["trading_ready"] and rb["future_timestamp_fields"] == []


# ---------------- V22-03: mode + scope ----------------
def test_zarf_mode_ve_scope_ayni(o):
    st = o.get()[1]
    assert st["mode"] == st["scope"] == "VIRTUAL_PROXY_ONLY" and st["orders_enabled"] is False
    r = o.post(dict(LEG_HL))[1]
    assert r["mode"] == r["scope"] == "VIRTUAL_PROXY_ONLY" and r["orders_enabled"] is False
    r = o.post({"group": "btc", "action": "start"})[1]
    assert r["mode"] == r["scope"] == "VIRTUAL_PROXY_ONLY"
    assert st["robots"]["hl"]["telemetry_source"] == "UNKNOWN"     # kaynağı bilinmeyen telemetri etiketlenir


# ---------------- V22-06: geçiş süre sınırı ----------------
class SaatS:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


@pytest.mark.parametrize("gecis", ["STARTING", "STOPPING", "PAUSING"])
def test_asili_gecis_suresi_dolunca_error(gecis):
    class M:
        def saglikli(self, g):
            return True
    s = SaatS()
    y = RobotYasam(M(), baslatma_zaman_asimi_s=10, saat=s)
    with y._k:
        y._set("hl", gecis)
    s.t = 19.0
    assert y.durum("hl")["state"] == gecis                          # sınır içinde: geçiş sürüyor
    s.t = 21.0
    d = y.durum("hl")
    assert d["state"] == "ERROR" and d["code"] == "TRANSITION_TIMEOUT:" + gecis and not d["running"]


def test_yanlis_grup_duraklat_devam():
    class M:
        def saglikli(self, g):
            return True
    y = RobotYasam(M())
    assert y.duraklat("btc")["error"]["code"] == "BAD_GROUP"
    assert y.devam("btc", yetki.Baglam(rol="kurucu"))["error"]["code"] == "BAD_GROUP"


def test_uye_duraklatamaz(o):
    o.post(dict(LEG_HL))
    s, r = o.post({"group": "hl", "action": "pause"}, rol="uye")
    assert s == 403 and o.get()[1]["robots"]["hl"]["running"]


# ---------------- V22-03/07: APK ayar aralığı ile depo aralığı aynı ----------------
def test_kayip_serisi_araligi_apk_ile_ayni():
    assert depo.config_dogrula("scalp", {"loss_streak_limit": 100})["loss_streak_limit"] == 100
    for kotu in (0, 101):
        with pytest.raises(depo.DepoHatasi):
            depo.config_dogrula("scalp", {"loss_streak_limit": kotu})


# ---------------- V22 inceleme düzeltmeleri ----------------
def test_tekrarlanan_resume_kimligi_kilidi_asamaz(o):
    """Bulgu 1: eski command_id yeniden gönderilirse işçi eylemi TEKRAR çalışmaz (kilit/STOP atlanamaz)."""
    o.post(dict(LEG_SCALP))
    o.post({"group": "scalp", "action": "pause", "command_id": "p1"})
    assert o.post({"group": "scalp", "action": "resume", "command_id": "R"})[1]["verified"]
    o.post({"group": "scalp", "action": "pause", "command_id": "p2"})
    depo.latch_ekle(o.c, O, "scalp", "RISK_STOP")
    s, r = o.post({"group": "scalp", "action": "resume", "command_id": "R"})          # istemci yeniden denemesi
    assert s == 409 and r["error"]["code"] == "COMMAND_SUPERSEDED" and not r["ok"]
    assert o.yasam.durum("scalp")["state"] == "PAUSED"                               # işçi devam ETMEDİ


def test_eski_start_kimligi_stop_sonrasi_baslatmaz(o):
    o.post({"group": "hl", "action": "start", "command_id": "S"})
    o.post({"group": "hl", "action": "stop", "command_id": "T"})
    baslatma = o.motor.baslatma
    s, r = o.post({"group": "hl", "action": "start", "command_id": "S"})
    assert s == 409 and r["error"]["code"] == "COMMAND_SUPERSEDED"
    assert o.motor.baslatma == baslatma and "hl" not in o.motor.calisan


def test_ayni_kimlik_hemen_tekrar_idempotent_ve_isciye_gitmez(o):
    o.post({"group": "hl", "action": "start", "command_id": "S"})
    baslatma = o.motor.baslatma
    s, r = o.post({"group": "hl", "action": "start", "command_id": "S"})
    assert s == 200 and r["ack"]["duplicate"] and r["verified"] and o.motor.baslatma == baslatma


def test_duraklatilmis_robotta_risk_kilidi_gizlenmez(o):
    """Bulgu 2: PAUSED robotta sonradan gelen risk kilidi USER_PAUSE arkasına saklanmaz."""
    o.post(dict(LEG_HL)); o.post({"group": "hl", "action": "pause"})
    depo.latch_ekle(o.c, O, "hl", "RISK_STOP")
    assert o.get()[1]["robots"]["hl"]["reason"] == "RISK_STOP"


def test_sunucu_baglamasi_isci_kilidini_depodan_okur(tmp_path, monkeypatch):
    from nexora_claude import sunucu_baglama
    monkeypatch.setenv("NEXORA_GELISTIRME_MODEL_HASH", "dev")
    monkeypatch.setenv("NEXORA_ROBOT_DB", str(tmp_path / "yok" / "robot.sqlite3"))   # V26: gerçek motor; DB yok → açık kilit
    for k in ("NEXORA_ROBOT_MOTOR", "NEXORA_ORTAM", "NEXORA_HOST", "NEXORA_GERCEK_MOTOR_MODUL"):   # sıra bağımsızlığı
        monkeypatch.delenv(k, raising=False)
    for m in ("nexora_robot", "nexora_robot_motor", "nexora_robot_api"):
        monkeypatch.delitem(sys.modules, m, raising=False)
    sunucu_baglama.sifirla()
    b = sunucu_baglama.Baglama(str(tmp_path / "b.sqlite3"))
    depo.latch_ekle(b.c, sunucu_baglama.SAHIP, "hl", "RISK_STOP")
    assert b.yasam.kilit_sorgu("hl") == ["RISK_STOP", "ENGINE_DB_MISSING"]
    assert b.yasam.kilit_sorgu("scalp") == ["ENGINE_DB_MISSING"]
    b.c.close()
