"""V23: gerçek motor adaptörü sözleşmesi, sentetik motorun üretimde açılamaması, komut–revizyon–motor bağı.
Üretim yok, emir yok. Gerçek üretim modülü bu depoda yok: uyum testi NEXORA_GERCEK_MOTOR_MODUL verilince ona karşı koşar."""
import errno
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora_claude import depo, gercek_motor, kontrol, sunucu_baglama as SB      # noqa: E402
from nexora_claude.robot_yasam import RobotYasam                                    # noqa: E402
from test_kontrol_zinciri import LEG_HL, LEG_SCALP, O, Ortam                         # noqa: E402

ORTAM = ("NEXORA_ROBOT_MOTOR", "NEXORA_ORTAM", "NEXORA_HOST", "NEXORA_GERCEK_MOTOR_MODUL", "NEXORA_GELISTIRME_MODEL_HASH")


@pytest.fixture(autouse=True)
def temiz(monkeypatch):
    for k in ORTAM:
        monkeypatch.delenv(k, raising=False)


# ---------------- V23-04: sentetik motor üretimde açılamaz ----------------
@pytest.mark.parametrize("motor,ortam,host", [
    ("gelistirme", None, None), ("gelistirme", "uretim", None), ("gelistirme", "gelistirme", "100.64.1.2"),
    ("gelistirme", "gelistirme", "0.0.0.0"), (None, "gelistirme", None), ("GELISTIRME", "gelistirme", None),
])
def test_sentetik_motor_kosullar_tam_degilse_reddedilir(monkeypatch, motor, ortam, host):
    monkeypatch.setenv("NEXORA_GERCEK_MOTOR_MODUL", "olmayan_motor_v23")
    for k, v in (("NEXORA_ROBOT_MOTOR", motor), ("NEXORA_ORTAM", ortam), ("NEXORA_HOST", host)):
        if v is not None:
            monkeypatch.setenv(k, v)
    with pytest.raises(SB.MotorYapilandirmaHatasi):
        m = SB.motor_sec()
        assert not isinstance(m, SB.GelistirmeMotoru)          # sentetik dışı (gerçek) yol da kaynak yoksa hata verir


@pytest.mark.parametrize("host", [None, "127.0.0.1", "localhost", "::1"])
def test_sentetik_motor_yalniz_acik_gelistirme_ve_loopback(monkeypatch, host):
    monkeypatch.setenv("NEXORA_ROBOT_MOTOR", "gelistirme"); monkeypatch.setenv("NEXORA_ORTAM", "gelistirme")
    if host:
        monkeypatch.setenv("NEXORA_HOST", host)
    assert isinstance(SB.motor_sec(), SB.GelistirmeMotoru)


def test_gercek_motor_kaynagi_yoksa_fail_closed_ve_dosyalar_adlandirilir(tmp_path, monkeypatch):
    monkeypatch.setenv("NEXORA_GERCEK_MOTOR_MODUL", "olmayan_motor_v23")         # V25: varsayılan modül artık depoda
    with pytest.raises(SB.MotorYapilandirmaHatasi) as e:
        SB.motor_sec()
    assert e.value.kod == "ENGINE_SOURCE_MISSING"
    for ad in gercek_motor.GEREKLI_KAYNAKLAR:
        assert ad in e.value.mesaj
    b = SB.Baglama(str(tmp_path / "b.sqlite3"))                                    # zincir kurulur ama motor yok
    s, r = b.isle("POST", "/nexora-robot/control", "", b'{"group":"hl","action":"start"}', "kurucu")
    assert s == 503 and r["error"]["code"] == "ENGINE_SOURCE_MISSING"
    s, r = b.isle("GET", "/nexora-robot", "", b"", "kurucu")
    assert s == 503 and r["error"]["code"] == "ENGINE_SOURCE_MISSING"
    b.c.close()


def test_sunucu_baslangici_yanlis_yapilandirmada_durur(monkeypatch, tmp_path):
    monkeypatch.setenv("NEXORA_CLAUDE_DB", str(tmp_path / "bas.sqlite3"))
    monkeypatch.setenv("NEXORA_ROBOT_MOTOR", "gelistirme"); monkeypatch.setenv("NEXORA_ORTAM", "gelistirme")
    try:
        SB.sifirla()
        with pytest.raises(SystemExit):
            SB.baslangic_dogrula("100.64.1.2")                                     # Tailscale adresinde sentetik YOK
        SB.sifirla(); SB.baslangic_dogrula("127.0.0.1")                            # yerel geliştirme: serbest
        monkeypatch.delenv("NEXORA_ROBOT_MOTOR")
        monkeypatch.setenv("NEXORA_GERCEK_MOTOR_MODUL", "olmayan_motor_v23")
        SB.sifirla()                                                               # her süreç başlangıcı temiz
        with pytest.raises(SystemExit):
            SB.baslangic_dogrula("127.0.0.1")                                      # gerçek motor seçili, kaynak yok
    finally:
        SB.sifirla()


# ---------------- V23-03: gerçek motor adaptörü sözleşmesi ----------------
def test_adaptor_sentetik_etiketli_gozlemi_kabul_etmez():
    class M:
        orders_enabled = False
        def baslat(self, g): pass
        def durdur(self, g): pass
        def duraklat(self, g): pass
        def devam(self, g): pass
        def saglikli(self, g): return True
        def gozlem(self, g): return {"source": "DEVELOPMENT_SYNTHETIC", "model_hash": "x"}
    a = gercek_motor.GercekMotorAdaptoru(M())
    assert a.gozlem("hl") == {} and a.gozlem("scalp") == {}                       # model yok → START reddedilir


def test_adaptor_emir_acik_motoru_reddeder():
    class M:
        orders_enabled = True
        def baslat(self, g): pass
        def durdur(self, g): pass
        def duraklat(self, g): pass
        def devam(self, g): pass
        def saglikli(self, g): return True
        def gozlem(self, g): return {}
    with pytest.raises(gercek_motor.MotorSozlesmeHatasi):
        gercek_motor.GercekMotorAdaptoru(M())


def test_adaptor_eksik_yontem_ve_istisnali_gozlem():
    class Eksik:
        orders_enabled = False
        def baslat(self, g): pass
    with pytest.raises(gercek_motor.MotorSozlesmeHatasi):
        gercek_motor.GercekMotorAdaptoru(Eksik())

    class Patlayan:
        orders_enabled = False
        def baslat(self, g): pass
        def durdur(self, g): pass
        def duraklat(self, g): pass
        def devam(self, g): pass
        def saglikli(self, g): raise RuntimeError("x")
        def gozlem(self, g): raise RuntimeError("observer down")
    a = gercek_motor.GercekMotorAdaptoru(Patlayan())
    assert a.gozlem("hl") == {} and a.saglikli("hl") is False


def test_adaptor_emir_alani_belirsiz_motoru_reddeder():
    class M:
        def baslat(self, g): pass
        def durdur(self, g): pass
        def duraklat(self, g): pass
        def devam(self, g): pass
        def saglikli(self, g): return True
        def gozlem(self, g): return {}
    with pytest.raises(gercek_motor.MotorSozlesmeHatasi):                           # bilinmeyen değer "kapalı" değildir
        gercek_motor.GercekMotorAdaptoru(M())


def _uyum(tmp_path, modul):
    import importlib
    m = gercek_motor.GercekMotorAdaptoru(importlib.import_module(modul).motor_olustur())
    o = Ortam(tmp_path)
    o.yasam = RobotYasam(m)
    o.z = kontrol.KontrolZinciri(o.c, o.yasam, m.gozlem)
    for g, body in (("scalp", LEG_SCALP), ("hl", LEG_HL)):
        for eylem, b, kosul in (
                ("START", dict(body, command_id=f"u-s-{g}"), lambda r: r["running"] and r["worker_fresh"]),
                ("PAUSE", {"group": g, "action": "pause", "command_id": f"u-p-{g}"}, lambda r: r["worker_state"] == "PAUSED"),
                ("RESUME", {"group": g, "action": "resume", "command_id": f"u-r-{g}"}, lambda r: r["running"]),
                ("STOP", {"group": g, "action": "stop", "command_id": f"u-t-{g}"}, lambda r: not r["running"])):
            s, r = o.post(b)
            assert s == 200 and r["verified"], (modul, g, eylem, r.get("error"))
            assert kosul(o.get()[1]["robots"][g]), (modul, g, eylem)


def test_adaptor_uyum_zinciri_uretim_bicimli_test_ikizi(tmp_path):
    _uyum(tmp_path, "sahte_uretim_motoru")


def test_adaptor_uyum_zinciri_gercek_modul(tmp_path, monkeypatch):
    """V26: robot_bridge geldi; GERÇEK modül her koşuda sınanır. Genel V23 uyum dizisi duraklat/devam ve hazır model
    varsayar; gerçek motor ikisini de UYDURMAZ: işçi verisi yokken START → 409 MODEL_MISSING (niyet yazılmaz),
    PAUSE → 409 PAUSE_UNSUPPORTED. Tam döngü gerçek bridge ile test_v26_gercek_bridge.py'de."""
    import importlib, sys as _sys
    for m in ("nexora_robot", "nexora_robot_motor"):
        _sys.modules.pop(m, None)
    monkeypatch.setenv("NEXORA_ROBOT_DB", str(tmp_path / "robot.sqlite3"))
    modul = os.environ.get("NEXORA_GERCEK_MOTOR_MODUL_UYUM") or "nexora_robot_motor"
    try:
        mot = importlib.import_module(modul).motor_olustur()
        with importlib.import_module("nexora_robot").tx(str(tmp_path / "robot.sqlite3")):
            pass                                                  # işçi kurdu, henüz gözlem yok
        m = gercek_motor.GercekMotorAdaptoru(mot)
        o = Ortam(tmp_path)
        o.yasam = RobotYasam(m, kilit_sorgu=m.kilitler)
        o.z = kontrol.KontrolZinciri(o.c, o.yasam, m.gozlem)
        for g, body in (("scalp", LEG_SCALP), ("hl", LEG_HL)):
            s, r = o.post(dict(body, command_id=f"u-s-{g}"))
            assert s == 409 and r["error"]["code"] == "MODEL_MISSING", (g, s, r.get("error"))
            assert o.get()[1]["robots"][g]["intent"] != "RUNNING"
            s, r = o.post({"group": g, "action": "pause", "command_id": f"u-p-{g}"})
            assert s == 409 and r["error"]["code"] == "PAUSE_UNSUPPORTED"
    finally:
        for m in ("nexora_robot", "nexora_robot_motor"):
            _sys.modules.pop(m, None)


def test_gercek_motor_modulu_ortamdan_yuklenir(monkeypatch, tmp_path):
    monkeypatch.setenv("NEXORA_GERCEK_MOTOR_MODUL", "sahte_uretim_motoru")
    m = SB.motor_sec()
    assert isinstance(m, gercek_motor.GercekMotorAdaptoru)


# ---------------- V23-07: komut kimliği + revizyon + motor durumu aynı komuta ait ----------------
@pytest.fixture
def o(tmp_path):
    return Ortam(tmp_path)


def test_isci_revizyonu_ve_korelasyonu_komuta_bagli(o):
    for b in (dict(LEG_HL, command_id="c1"), {"group": "hl", "action": "pause", "command_id": "c2"},
              {"group": "hl", "action": "resume", "command_id": "c3"}, {"group": "hl", "action": "stop", "command_id": "c4"}):
        s, r = o.post(b)
        rb = r["robot"]
        assert s == 200 and rb["worker_revision"] == r["ack"]["intent_revision"] == rb["intent_revision"]
        assert rb["worker_correlation"] == kontrol.maske(b["command_id"]) == r["correlation"]


def test_isci_basarisizsa_revizyon_ilerlemez(o):
    o.post(dict(LEG_HL, command_id="c1"))
    def patla(g):
        raise RuntimeError("pause failed")
    o.motor.duraklat = patla
    s, r = o.post({"group": "hl", "action": "pause", "command_id": "c2"})
    assert s == 503 and r["robot"]["worker_revision"] == 1 and r["robot"]["intent_revision"] == 2
    assert r["robot"]["worker_correlation"] == kontrol.maske("c1")


def test_yeni_zincirde_isci_revizyonu_bilinmiyor(o):
    rb = o.get()[1]["robots"]["scalp"]
    assert rb["worker_revision"] is None and rb["worker_correlation"] is None     # bilinmeyen 0 değildir


# ---------------- V23-01: bağlanma hatası gizlenmez ----------------
def test_bind_hatasi_nedeni_dogru_soylenir():
    sys.modules.pop("server", None)
    os.environ.setdefault("NEXORA_API_KEY", "k")
    import server
    m = server._bind_hatasi(OSError(errno.EADDRNOTAVAIL, "x"), "100.64.1.2", 8000)
    assert "100.64.1.2" in m and "Tailscale" in m and "kullanımda" not in m
    assert "kullanımda" in server._bind_hatasi(OSError(errno.EADDRINUSE, "x"), "127.0.0.1", 8000)
    assert "errno" in server._bind_hatasi(OSError(errno.EACCES, "x"), "127.0.0.1", 80)


# ---------------- V23-08: sunucu çelişkili durum yayımlamaz (tüm sözleşme senaryoları) ----------------
def test_sunucu_durum_degismezleri_tum_senaryolarda(tmp_path):
    from test_kontrol_zinciri import _senaryolar
    for ad, v in _senaryolar(tmp_path).items():
        kayitlar = list(v["state"]["robots"].values()) + ([v["control"]["robot"]] if v["control"].get("robot") else [])
        for r in kayitlar:
            assert isinstance(r["running"], bool), ad
            if r["running"]:
                assert r["worker_state"] == "RUNNING" and r["intent"] == "RUNNING", ad
            if r["trading_ready"]:
                assert r["running"] and r["worker_fresh"], ad
            if r["worker_fresh"]:
                assert r["first_missing_seq"] is None and r["heartbeat_age_s"] is not None, ad
                assert r["future_timestamp_fields"] == [] and r["data_reason"] in (None, "WARMUP"), ad
            if r["worker_revision"] is not None:
                assert r["worker_revision"] <= r["intent_revision"], ad


# ---------------- V23 inceleme düzeltmeleri ----------------
def test_isci_revizyonu_geri_gitmez_eszamanli_bitis(o):
    o.z._isci_kaydet("hl", 6, "mB")
    o.z._isci_kaydet("hl", 5, "mA")                       # geç biten eski komut yeniyi ezmez
    assert o.z._isci_komut["hl"] == (6, "mB")


def test_yeniden_baslatma_sonrasi_ayni_komut_tekrari_motor_revizyonunu_kanitlar(o):
    s, r = o.post(dict(LEG_HL, command_id="c1"))
    assert s == 200
    o.z = kontrol.KontrolZinciri(o.c, o.yasam, lambda g: o.gz[g], saat=o.saat)      # süreç yeniden başladı
    assert o.get()[1]["robots"]["hl"]["worker_revision"] is None
    s, r = o.post(dict(LEG_HL, command_id="c1"))
    assert s == 200 and r["ack"]["duplicate"]
    assert r["robot"]["worker_revision"] == r["ack"]["intent_revision"] and r["robot"]["worker_correlation"] == kontrol.maske("c1")


def test_tekrar_motor_istenen_durumda_degilse_kanit_uretmez(o):
    o.post(dict(LEG_HL, command_id="c1"))
    o.z = kontrol.KontrolZinciri(o.c, o.yasam, lambda g: o.gz[g], saat=o.saat)
    o.motor.durdur("hl")                                   # motor aslında çalışmıyor
    s, r = o.post(dict(LEG_HL, command_id="c1"))
    assert r["robot"]["worker_revision"] is None


def test_motor_modulu_ic_import_hatasi_kaynak_eksik_sayilmaz(monkeypatch, tmp_path):
    (tmp_path / "bozuk_motor_v23.py").write_text("import yok_boyle_bagimlilik_v23\n")
    (tmp_path / "patlayan_motor_v23.py").write_text("def motor_olustur():\n    raise RuntimeError('x')\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    for ad in ("bozuk_motor_v23", "patlayan_motor_v23"):
        monkeypatch.setenv("NEXORA_GERCEK_MOTOR_MODUL", ad)
        with pytest.raises(SB.MotorYapilandirmaHatasi) as e:
            SB.motor_sec()
        assert e.value.kod == "ENGINE_CONTRACT_INVALID", ad
    monkeypatch.setenv("NEXORA_GERCEK_MOTOR_MODUL", "hic_olmayan_motor_v23")
    with pytest.raises(SB.MotorYapilandirmaHatasi) as e:
        SB.motor_sec()
    assert e.value.kod == "ENGINE_SOURCE_MISSING"


def test_baslangic_dogrulamasi_motoru_bir_kez_olusturur(monkeypatch, tmp_path):
    (tmp_path / "sayan_motor_v23.py").write_text(
        "import sys\nsys.path.insert(0, %r)\nfrom sahte_uretim_motoru import motor_olustur as _m\nSAYI = [0]\n"
        "def motor_olustur():\n    SAYI[0] += 1\n    return _m()\n" % os.path.dirname(__file__))
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setenv("NEXORA_GERCEK_MOTOR_MODUL", "sayan_motor_v23")
    monkeypatch.setenv("NEXORA_CLAUDE_DB", str(tmp_path / "b.sqlite3"))
    SB.sifirla()
    try:
        SB.baslangic_dogrula("127.0.0.1")
        SB.baglama()
        import sayan_motor_v23
        assert sayan_motor_v23.SAYI[0] == 1
    finally:
        SB.sifirla()
