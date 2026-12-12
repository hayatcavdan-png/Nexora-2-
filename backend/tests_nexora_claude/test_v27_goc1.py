"""V27 madde 6: Migration-1 uyumluluğu — YALNIZ geçici, izole SQLite. Üretim DB kopyası yok → üretim uyumu KOŞULLU.
Kullanıcı kanıtı: üretim robot DB'si 'migration 1, 11 tablo'. Aynı dosyada depo v1 (nc_* 7 + nc_migration) +
motor (robot, trades) + sqlite_sequence = 11 tablo; bu test o şemanın bu kodla birebir oluştuğunu doğrular."""
import importlib, os, sqlite3, sys, threading

import pytest

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(BURASI)); sys.path.insert(0, BURASI)
from nexora_claude import depo                                             # noqa: E402
from test_kontrol_zinciri import LEG_HL, LEG_SCALP, O, Ortam              # noqa: E402

BODY = {"scalp": LEG_SCALP, "hl": LEG_HL}
TABLOLAR_11 = {"nc_migration", "nc_robot", "nc_command", "nc_trade", "nc_outbox", "nc_ack", "nc_prefs", "nc_device",
               "robot", "trades", "sqlite_sequence"}


@pytest.fixture
def R(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXORA_ROBOT_DB", str(tmp_path / "robot.sqlite3"))
    for m in ("nexora_robot", "nexora_robot_motor"):
        sys.modules.pop(m, None)
    yield importlib.import_module("nexora_robot")
    for m in ("nexora_robot", "nexora_robot_motor"):
        sys.modules.pop(m, None)


def _tablolar(c):
    return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _say(c):
    return {t: c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in sorted(_tablolar(c))}


def _doldur(c):
    depo.migrate(c)
    c.execute("INSERT INTO nc_robot(owner,grp,intent,latches,updated_ms) VALUES('o','hl','RUNNING','[\"RISK_STOP\"]',1)")
    c.execute("INSERT INTO nc_command VALUES('cmd-1','o','hl','START','{}',1)")
    c.execute("INSERT INTO nc_outbox(event_id,owner,grp,trade_id,event_type,payload_json,created_ms) "
              "VALUES('e1','o','hl','t1','OPEN','{}',1)")


def test_v1_ve_motor_ayni_dosyada_11_tablo(tmp_path, R):
    yol = str(tmp_path / "robot.sqlite3")
    c = depo.ac(yol)
    assert depo.migrate(c) == 1
    with R.tx(yol):
        pass
    assert _tablolar(c) == TABLOLAR_11 and len(TABLOLAR_11) == 11
    assert [tuple(r) for r in c.execute("SELECT version FROM nc_migration")] == [(1,)]
    assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_idempotent_ve_veri_kaybi_yok(tmp_path, R):
    yol = str(tmp_path / "robot.sqlite3")
    c = depo.ac(yol); _doldur(c)
    with R.tx(yol):
        pass
    once = _say(c)
    for _ in range(3):
        assert depo.migrate(c) == 1
        with R.tx(yol):
            pass
    assert _say(c) == once and c.execute("SELECT COUNT(*) FROM nc_migration").fetchone()[0] == 1
    assert c.execute("SELECT latches FROM nc_robot").fetchone()[0] == '["RISK_STOP"]'


def test_motor_adaptoru_gocu_mevcut_v1_db_yi_bozmaz(tmp_path, R):
    """_goc() (nexora_robot_motor) işlem dışında depo.migrate çağırır: v1 DB'de yeni tablo/sürüm eklemez."""
    yol = tmp_path / "robot.sqlite3"
    c = depo.ac(str(yol)); _doldur(c)
    with R.tx(str(yol)):
        pass
    once = _say(c)
    M = importlib.import_module("nexora_robot_motor")
    motor = M.GercekRobotMotoru(db=str(yol))
    motor._goc(); motor._goc()
    assert _say(c) == once


def test_basarisiz_goc_geri_alinir(tmp_path, monkeypatch):
    c = depo.ac(str(tmp_path / "k.sqlite3")); _doldur(c)
    once = _say(c)
    monkeypatch.setitem(depo._MIGRATIONS, 2, ["CREATE TABLE nc_v2_deneme(x INTEGER)", "BU GECERSIZ SQL"])
    with pytest.raises(sqlite3.OperationalError):
        depo.migrate(c)
    assert "nc_v2_deneme" not in _tablolar(c)
    assert c.execute("SELECT MAX(version) FROM nc_migration").fetchone()[0] == 1 and _say(c) == once
    assert not c.in_transaction


def test_tek_yazar_kilitliyken_goc_fail_closed(tmp_path, monkeypatch):
    yol = str(tmp_path / "k.sqlite3")
    c = depo.ac(yol); _doldur(c)
    yazar = depo.ac(yol); yazar.execute("BEGIN IMMEDIATE")
    monkeypatch.setitem(depo._MIGRATIONS, 2, ["CREATE TABLE nc_v2_deneme(x INTEGER)"])
    ikinci = depo.ac(yol, timeout_s=0.2)
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        depo.migrate(ikinci)
    assert c.execute("SELECT MAX(version) FROM nc_migration").fetchone()[0] == 1
    yazar.execute("ROLLBACK")
    assert depo.migrate(ikinci) == 2 and "nc_v2_deneme" in _tablolar(c)


def test_eszamanli_goc_tek_kez_uygulanir(tmp_path, monkeypatch):
    yol = str(tmp_path / "k.sqlite3")
    depo.migrate(depo.ac(yol))
    monkeypatch.setitem(depo._MIGRATIONS, 2, ["CREATE TABLE IF NOT EXISTS nc_v2_deneme(x INTEGER)"])
    sonuc, hata = [], []

    def calis():
        try:
            sonuc.append(depo.migrate(depo.ac(yol, timeout_s=5)))
        except sqlite3.Error as e:                                 # yarış: ikinci yazar aynı sürümü eklemeye çalışırsa
            hata.append(type(e).__name__)
    ts = [threading.Thread(target=calis) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    c = depo.ac(yol)
    assert c.execute("SELECT COUNT(*) FROM nc_migration WHERE version=2").fetchone()[0] == 1
    assert all(s == 2 for s in sonuc) and set(hata) <= {"IntegrityError"}


def test_yedek_geri_yukleme_provasi(tmp_path, R):
    yol = str(tmp_path / "robot.sqlite3")
    c = depo.ac(yol); _doldur(c)
    with R.tx(yol):
        pass
    once = _say(c)
    depo.yedekle(c, str(tmp_path / "yedek.sqlite3"))
    c.execute("DELETE FROM nc_command")                            # kaza simülasyonu
    geri = sqlite3.connect(str(tmp_path / "yedek.sqlite3"))
    hedef = sqlite3.connect(str(tmp_path / "geri.sqlite3"))
    geri.backup(hedef)
    assert hedef.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert _say(hedef) == once


# ---------- yeniden başlatma / STOP / risk kilidi / APK uzlaşması ----------
@pytest.mark.parametrize("g", ["scalp", "hl"])
def test_restart_sonrasi_kilit_korunur_stop_calisir(tmp_path, g):
    o = Ortam(tmp_path)
    assert o.post(dict(BODY[g]))[1]["verified"]
    depo.latch_ekle(o.c, O, g, "RISK_STOP")
    o.c.close()
    o2 = Ortam(tmp_path)                                           # süreç yeniden başladı: yeni motor, aynı DB
    rb = o2.get()[1]["robots"][g]
    assert not (rb["running"] is True and rb["worker_fresh"] is True and rb["worker_state"] == "RUNNING")
    assert "RISK_STOP" in depo.robot(o2.c, O, g)["latches"]
    s, r = o2.post({"group": g, "action": "stop", "command_id": f"stop-{g}"})
    assert s == 200 and not r["robot"]["running"]
    s, r = o2.post(dict(BODY[g], command_id="yeniden"))
    assert s == 409 and r["error"]["code"] == "LATCHED"            # kilit kendiliğinden kalkmaz
    assert "RISK_STOP" in depo.robot(o2.c, O, g)["latches"]


@pytest.mark.parametrize("g", ["scalp", "hl"])
def test_restart_sonrasi_durum_zarfi_apk_sozlesmesine_uyar(tmp_path, g):
    o = Ortam(tmp_path)
    o.post(dict(BODY[g]))
    o.c.close()
    o2 = Ortam(tmp_path)
    s, d = o2.get()
    assert s == 200 and d["schema"] == "nexora.robot.proxy.v1" and d["mode"] == d["scope"] == "VIRTUAL_PROXY_ONLY"
    assert d["orders_enabled"] is False
    rb = d["robots"][g]
    for alan in ("running", "worker_state", "worker_fresh", "intent", "intent_revision", "reason"):
        assert alan in rb, alan
    assert rb["intent_revision"] >= 1                              # niyet sürümü kaybolmadı (APK geçiş kanıtı)
    assert not (rb["running"] is True and rb["worker_state"] != "RUNNING")   # APK durumCeliskisi üretmez
