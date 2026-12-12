"""V21 P0: Scalping/HL kontrol zinciri — izole uçtan uca (API → yetki → depo → işçi → durum) testleri.

Üretim yok, emir yok, sentetik telemetri. Aynı senaryolar Android JVM testinin okuduğu sözleşme fixture'larını
üretir (android/app/src/test/resources/robot_contract); fixture'lar güncel değilse test kırılır.
Yeniden üretmek için: NEXORA_KONTRAT_YAZ=1 pytest tests_nexora_claude/test_kontrol_zinciri.py
"""
import json
import os
import sqlite3
import sys
import threading

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora_claude import api, depo, kontrol             # noqa: E402
from nexora_claude.robot_yasam import RobotYasam          # noqa: E402

O = "kurucu-1"
T0 = 1_797_000_000_000                                     # sabit sentetik saat (ms)
FIX = os.path.join(os.path.dirname(__file__), "..", "..", "android", "app", "src", "test", "resources", "robot_contract")


class Saat:
    def __init__(self):
        self.ms = T0

    def __call__(self):
        return self.ms


def taze(**k):
    d = dict(model_hash="m-hash-01", feature_hash="f-hash-01", model_state="HOLD",
             feed_exchange_ms=T0 - 1500, feed_recv_ms=T0 - 1000, observer_pub_ms=T0 - 800,
             worker_heartbeat_ms=T0 - 2000, decision_ms=T0 - 3000, first_missing_seq=None, warmup_left=0)
    d.update(k)
    return d


class Motor:
    def __init__(self):
        self.calisan, self.baslatma, self.hata = set(), 0, None
        self.kanca = None

    def baslat(self, g):
        if self.kanca:
            self.kanca(g)
        if self.hata:
            raise self.hata
        self.baslatma += 1
        self.calisan.add(g)

    def durdur(self, g):
        self.calisan.discard(g)

    def duraklat(self, g):
        pass

    def devam(self, g):
        pass

    def saglikli(self, g):
        return g in self.calisan


class Ortam:
    def __init__(self, tmp_path, za=10.0, motor_saat=None):
        c = sqlite3.connect(str(tmp_path / "k.sqlite3"), timeout=5, isolation_level=None, check_same_thread=False)
        c.row_factory = sqlite3.Row
        depo.migrate(c)
        self.c, self.motor, self.saat = c, Motor(), Saat()
        self.gz = {"scalp": taze(), "hl": taze()}
        kw = {"saat": motor_saat} if motor_saat else {}
        self.yasam = RobotYasam(self.motor, baslatma_zaman_asimi_s=za, **kw)
        self.z = kontrol.KontrolZinciri(c, self.yasam, lambda g: self.gz[g], saat=self.saat)

    def post(self, body, rol="kurucu", owner=O, path="/nexora-robot/control"):
        return api.isle(self.c, "POST", path, {}, body, owner, hiz=api.Hiz(10_000), zincir=self.z, rol=rol)

    def get(self, owner=O):
        return api.isle(self.c, "GET", "/nexora-robot", {}, None, owner, hiz=api.Hiz(10_000), zincir=self.z, rol="kurucu")


LEG_SCALP = {"group": "scalp", "action": "start", "mode": "auto", "horizons": [1, 3, 5], "stake": 10,
             "risk_enabled": True, "loss_pct": 10, "leverage": 1, "daily_profit_pct": 5, "loss_streak_limit": 3}
LEG_HL = {"group": "hl", "action": "start", "mode": "auto", "horizons": [15, 30, 60, 120, 180, 240], "stake": 100,
          "risk_enabled": True, "loss_pct": 10, "leverage": 2, "tp_pct": 5}


@pytest.fixture
def o(tmp_path):
    return Ortam(tmp_path)


# ---------------- geçerli zincir: iki motor ayrı ----------------
@pytest.mark.parametrize("body", [LEG_SCALP, LEG_HL], ids=["scalp", "hl"])
def test_legacy_start_stop_dogrulanmis_isci(o, body):
    g = body["group"]
    s, r = o.post(dict(body))
    assert s == 200 and r["ok"] and r["verified"] and r["ack"]["accepted"]
    assert r["robot"]["running"] and r["robot"]["trading_ready"] and r["robot"]["worker_state"] == "RUNNING"
    assert r["orders_enabled"] is False and r["schema"] == kontrol.SCHEMA
    st = o.get()[1]["robots"]
    assert st[g]["running"] and not st["hl" if g == "scalp" else "scalp"]["running"]     # gruplar bağımsız
    s, r = o.post({"group": g, "action": "stop"})
    assert s == 200 and r["verified"] and not r["robot"]["running"] and r["robot"]["reason"] == "USER_STOP"


def test_legacy_risk_ayarlari_kaybolmaz(o):
    o.post(dict(LEG_SCALP))
    cfg = o.get()[1]["robots"]["scalp"]["config"]
    assert cfg["daily_profit_pct"] == "5" and cfg["loss_streak_limit"] == 3 and cfg["horizons"] == [1, 3, 5]
    o.post(dict(LEG_HL))
    h = o.get()[1]["robots"]["hl"]["config"]
    assert h["leverage"] == 2 and h["tp_pct"] == "5"


def test_v2_ve_legacy_ayni_zincir(o):
    s, r = o.post({"group": "hl", "action": "START", "command_id": "cmd-v2-1", "config": {"stake": "50"}},
                  path="/nexora-robot/v2/control")
    assert s == 200 and r["verified"] and r["command_id"] == "cmd-v2-1"
    assert r["correlation"] == kontrol.maske("cmd-v2-1") and "cmd-v2-1" not in json.dumps(o.z.olaylar())


def test_ack_running_degildir_isci_baslamazsa(o):
    o.motor.hata = ConnectionError()
    s, r = o.post(dict(LEG_HL))
    assert s == 503 and not r["ok"] and r["ack"]["accepted"]                 # niyet kaydı var...
    assert r["error"]["code"] == "ENGINE_START_FAILED" and not r["robot"]["running"]   # ...ama RUNNING değil
    assert r["robot"]["intent"] == "RUNNING" and r["robot"]["worker_state"] == "ERROR"


# ---------------- zorunlu negatif senaryolar ----------------
def test_tekrar_tiklama_tek_isci(o):
    for _ in range(3):
        s, r = o.post(dict(LEG_SCALP))
        assert s == 200 and r["robot"]["running"]
    assert o.motor.baslatma == 1


def test_ayni_command_id_idempotent_ve_baska_komutla_red(o):
    b = {"group": "hl", "action": "START", "command_id": "c-1"}
    r1, r2 = o.post(dict(b))[1], o.post(dict(b))[1]
    assert r2["ack"]["duplicate"] and r1["ack"]["intent_revision"] == r2["ack"]["intent_revision"]
    s, r = o.post({"group": "hl", "action": "STOP", "command_id": "c-1"})
    assert s == 409 and r["error"]["code"] == "COMMAND_ID_REUSED"


def test_eszamanli_tiklama_tek_isci(o):
    bar = threading.Event()
    o.motor.kanca = lambda g: bar.wait(0.2)
    ts = [threading.Thread(target=o.post, args=(dict(LEG_HL),)) for _ in range(6)]
    [t.start() for t in ts]
    bar.set()
    [t.join() for t in ts]
    assert o.motor.baslatma == 1 and o.get()[1]["robots"]["hl"]["running"]


@pytest.mark.parametrize("g", ["btc", "", None, "SCALP"])
def test_yanlis_grup(o, g):
    s, r = o.post({"group": g, "action": "start"})
    assert s == 400 and r["error"]["code"] == "BAD_GROUP" and o.motor.baslatma == 0


def test_yanlis_eylem_ve_revision(o):
    assert o.post({"group": "hl", "action": "launch"})[1]["error"]["code"] == "BAD_ACTION"
    assert o.post({"group": "hl", "action": "START", "command_id": "x", "config_revision": "1"})[1]["error"]["code"] == "BAD_REVISION"


def test_yanlis_sema_govde(o):
    s, r = o.post(["start"])
    assert s == 400 and r["error"]["code"] == "BAD_GROUP"
    s, r = o.post({"group": "scalp", "action": "start", "stake": "çok"})
    assert s == 400 and r["error"]["code"] == "BAD_CONFIG" and o.motor.baslatma == 0


def test_yetkisiz_ve_oturumsuz(o):
    assert o.post(dict(LEG_HL), rol="uye")[0] == 403
    assert o.post(dict(LEG_HL), rol=None)[0] == 403
    assert o.post(dict(LEG_HL), owner=None)[0] == 401
    assert o.motor.baslatma == 0


def test_zaman_asimi(tmp_path):
    zaman = iter([0, 0, 0, 0, 20, 20, 20, 20, 20, 20, 20])
    o = Ortam(tmp_path, za=10, motor_saat=lambda: next(zaman, 20))
    s, r = o.post(dict(LEG_SCALP))
    assert s == 503 and r["error"]["code"] == "ENGINE_TIMEOUT" and not r["robot"]["running"]


@pytest.mark.parametrize("gz,neden", [
    (dict(feed_recv_ms=T0 - 600_000), "FEED_STALE"),
    (dict(first_missing_seq=4182), "CONTINUITY_LOST"),
    (dict(worker_heartbeat_ms=T0 - 300_000), "WORKER_STALE"),
    (dict(worker_heartbeat_ms=None), "WORKER_STALE"),
    (dict(feed_recv_ms=None), "FEED_STALE"),
    (dict(source_503=True), "SOURCE_UNAVAILABLE"),
], ids=["stale", "gap", "heartbeat", "heartbeat_yok", "feed_yok", "cache503"])
def test_stale_gap_503_yok_sayilmaz(o, gz, neden):
    o.gz["hl"] = taze(**gz)
    s, r = o.post(dict(LEG_HL))
    rb = r["robot"]
    assert s == 200 and rb["running"] and not rb["trading_ready"] and not rb["worker_fresh"]
    assert rb["reason"] == "PAUSED_DATA" and rb["pause_cause"] == neden and rb["model_state"] == "DATA_ERROR"


def test_warmup_ve_hold_ayri(o):
    o.gz["scalp"] = taze(warmup_left=7)
    rb = o.post(dict(LEG_SCALP))[1]["robot"]
    assert rb["running"] and rb["worker_fresh"] and rb["reason"] == "WARMUP" and rb["model_state"] == "WARMUP"
    o.gz["scalp"] = taze(model_state="HOLD")
    rb = o.get()[1]["robots"]["scalp"]
    assert rb["trading_ready"] and rb["reason"] == "" and rb["model_state"] == "HOLD"


def test_model_eksik_baslatmaz(o):
    o.gz["hl"] = taze(model_hash=None)
    s, r = o.post(dict(LEG_HL))
    assert s == 409 and r["error"]["code"] == "MODEL_MISSING" and o.motor.baslatma == 0
    assert r["robot"]["intent"] == "STOPPED"                                     # niyet yazılmadı


def test_manuel_stop_veri_toparlaninca_kalkmaz(o):
    o.post(dict(LEG_HL))
    o.gz["hl"] = taze(feed_recv_ms=T0 - 600_000)
    o.post({"group": "hl", "action": "stop"})
    o.gz["hl"] = taze()                                                          # veri toparlandı
    rb = o.get()[1]["robots"]["hl"]
    assert not rb["running"] and rb["reason"] == "USER_STOP" and "USER_STOP" in rb["latches"]


def test_stop_onceligi_kilit_ve_veri_bagimsiz(o):
    o.post(dict(LEG_HL))
    depo.latch_ekle(o.c, O, "hl", "RISK_STOP")
    o.gz["hl"] = taze(model_hash=None, source_503=True)
    s, r = o.post({"group": "hl", "action": "stop"})
    assert s == 200 and r["verified"] and not r["robot"]["running"]


def test_risk_vetosu_baslatmayi_engeller_ve_kaldirilmaz(o):
    depo.latch_ekle(o.c, O, "scalp", "RISK_STOP")
    s, r = o.post(dict(LEG_SCALP))
    assert s == 409 and r["error"]["code"] == "LATCHED" and "RISK_STOP" in r["error"]["message"]
    assert o.motor.baslatma == 0 and r["robot"]["reason"] == "RISK_STOP"
    o.gz["scalp"] = taze()
    assert o.post(dict(LEG_SCALP))[0] == 409                                     # veri iyi olsa da kilit kalır


def test_isci_sagliksiz_running_degil(o):
    o.post(dict(LEG_HL))
    o.motor.calisan.discard("hl")
    rb = o.get()[1]["robots"]["hl"]
    assert not rb["running"] and rb["reason"] == "ENGINE_UNHEALTHY" and rb["intent"] == "RUNNING"


def test_telemetri_istisnasi_fail_closed(o):
    def patla(g):
        raise RuntimeError("observer down")
    o.z.gozlem = patla
    s, r = o.post(dict(LEG_HL))
    assert s == 409 and r["error"]["code"] == "MODEL_MISSING"


def test_bilinmeyen_none_sifir_degil(o):
    o.gz["hl"] = taze(decision_ms=None, observer_pub_ms=None)
    rb = o.get()[1]["robots"]["hl"]
    assert rb["decision_age_s"] is None and rb["decision_utc"] is None and rb["observer_age_s"] is None


def test_olay_zinciri_maskeli_utc_sirali(o):
    o.post({"group": "scalp", "action": "START", "command_id": "gizli-cmd-77"})
    ev = o.z.olaylar()
    assert [e["event"] for e in ev] == ["REQUEST", "ACK", "WORKER"]
    assert all(e["corr"] == kontrol.maske("gizli-cmd-77") and e["utc"].endswith("Z") for e in ev)
    assert "gizli-cmd-77" not in json.dumps(ev) and O not in json.dumps(ev)


def test_zincirsiz_eski_davranis_degismedi(o):
    s, _ = api.isle(o.c, "POST", "/nexora-robot/control", {}, dict(LEG_HL), O, hiz=api.Hiz(10_000))
    assert s == 404


# ---------------- Android sözleşme fixture'ları ----------------
def _maskele(j):
    """Eski APK komutlarında command_id rastgele üretilir: işçi korelasyonu deterministik olsun diye maskelenir (varlığı korunur)."""
    if isinstance(j, dict):
        return {k: ("MASKED" if k == "worker_correlation" and v is not None else _maskele(v)) for k, v in j.items()}
    return j


def _senaryolar(tmp_path):
    out = {}

    def kaydet(ad, o, body, eylem, hazirla=None):
        if hazirla:
            hazirla(o)
        s, r = o.post(body)
        r = _maskele(dict(r, correlation="MASKED"))
        out[ad] = {"action": eylem, "http": s, "control": r, "state": _maskele(o.get()[1])}

    def yeni(i):
        p = tmp_path / f"s{i}"
        p.mkdir()
        return Ortam(p)

    kaydet("start_ok_hl", yeni(1), dict(LEG_HL), "start")
    kaydet("start_ok_scalp", yeni(2), dict(LEG_SCALP), "start")
    o = yeni(3); o.post(dict(LEG_HL))
    kaydet("stop_ok_hl", o, {"group": "hl", "action": "stop"}, "stop")
    o = yeni(4); o.post(dict(LEG_SCALP))
    kaydet("start_tekrar_scalp", o, dict(LEG_SCALP), "start")
    kaydet("yanlis_grup", yeni(5), {"group": "btc", "action": "start"}, "start")
    kaydet("model_eksik_hl", yeni(6), dict(LEG_HL), "start", lambda o: o.gz.__setitem__("hl", taze(model_hash=None)))
    kaydet("risk_vetosu_scalp", yeni(7), dict(LEG_SCALP), "start", lambda o: depo.latch_ekle(o.c, O, "scalp", "RISK_STOP"))
    kaydet("stale_hl", yeni(8), dict(LEG_HL), "start", lambda o: o.gz.__setitem__("hl", taze(feed_recv_ms=T0 - 600_000)))
    kaydet("gap_scalp", yeni(9), dict(LEG_SCALP), "start", lambda o: o.gz.__setitem__("scalp", taze(first_missing_seq=11)))
    kaydet("warmup_scalp", yeni(10), dict(LEG_SCALP), "start", lambda o: o.gz.__setitem__("scalp", taze(warmup_left=7)))
    kaydet("isci_hata_hl", yeni(11), dict(LEG_HL), "start", lambda o: setattr(o.motor, "hata", ConnectionError()))
    o = yeni(12); o.post(dict(LEG_HL))
    o.gz["hl"] = taze(feed_recv_ms=T0 - 600_000)
    kaydet("manuel_stop_hl", o, {"group": "hl", "action": "stop"}, "stop", lambda o: o.gz.__setitem__("hl", taze()))
    # V22: duraklat/devam + gelecek tarihli telemetri
    o = yeni(13); o.post(dict(LEG_HL))
    kaydet("pause_ok_hl", o, {"group": "hl", "action": "pause", "command_id": "fx-p13"}, "pause")
    o = yeni(14); o.post(dict(LEG_SCALP)); o.post({"group": "scalp", "action": "pause"})
    kaydet("resume_ok_scalp", o, {"group": "scalp", "action": "resume", "command_id": "fx-r14"}, "resume")
    kaydet("pause_red_scalp", yeni(15), {"group": "scalp", "action": "pause"}, "pause")
    kaydet("future_ts_hl", yeni(16), dict(LEG_HL), "start", lambda o: o.gz.__setitem__("hl", taze(feed_recv_ms=T0 + 600_000)))
    return out


def test_android_sozlesme_fixturelari_guncel(tmp_path):
    sen = _senaryolar(tmp_path)
    yaz = os.environ.get("NEXORA_KONTRAT_YAZ") == "1"
    if yaz:
        os.makedirs(FIX, exist_ok=True)
    for ad, v in sen.items():
        yol = os.path.join(FIX, ad + ".json")
        metin = json.dumps(v, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
        if yaz:
            with open(yol, "w", encoding="utf-8") as f:
                f.write(metin)
        with open(yol, encoding="utf-8") as f:
            assert f.read() == metin, f"{ad} fixture'ı güncel değil (NEXORA_KONTRAT_YAZ=1 ile üret)"


# ---------------- V20-05: negatif yetki matrisi ve sahip ayrımı ----------------
@pytest.mark.parametrize("path", ["/nexora-robot/control", "/nexora-robot/v2/control"])
@pytest.mark.parametrize("rol,owner,kod", [("uye", O, 403), (None, O, 403), ("admin", O, 403),
                                           ("kurucu", None, 401), ("kurucu", "", 401)])
def test_negatif_yetki_matrisi(o, path, rol, owner, kod):
    for eylem in ("start", "stop"):
        s, r = o.post({"group": "hl", "action": eylem, "command_id": f"n-{eylem}-{rol}-{owner}"}, rol=rol, owner=owner, path=path)
        assert s == kod and not r.get("ok", False)
    assert o.motor.baslatma == 0


def test_sahip_ayrimi(tmp_path):
    o = Ortam(tmp_path)
    o.z.sahip = "sahip-A"
    assert o.post(dict(LEG_HL), owner="sahip-A")[0] == 200
    s, r = o.post({"group": "hl", "action": "stop"}, owner="sahip-B")
    assert s == 403 and r["error"]["code"] == "FOREIGN_OWNER"
    assert "hl" in o.motor.calisan                                             # A'nın işçisi durmadı
    a = o.get(owner="sahip-A")[1]["robots"]["hl"]
    assert a["running"] and a["intent"] == "RUNNING"
    b = o.get(owner="sahip-B")[1]
    assert b["robots"] == {} and b["error"]["code"] == "FOREIGN_OWNER"         # telemetri sızmaz


def test_sahipsiz_zincirde_baska_sahip_isciyi_durdurabilirdi_belgesi(o):
    """sahip=None yalnız test içindir: işçi grup başına tek olduğundan üretim bağlamasında sahip ZORUNLU."""
    o.post(dict(LEG_HL), owner="sahip-A")
    o.post({"group": "hl", "action": "stop"}, owner="sahip-B")
    assert "hl" not in o.motor.calisan
