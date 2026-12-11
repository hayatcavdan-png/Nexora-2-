"""V20 Aşama 02/03/18: merkezi yetki politikası + robot yaşam döngüsü (sahte motor ile)."""
import os
import sys
import threading

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora_claude import yetki                      # noqa: E402
from nexora_claude.robot_yasam import RobotYasam     # noqa: E402

K = yetki.Baglam(rol="kurucu")
U = yetki.Baglam(rol="uye")
ONCE = yetki.MUHUR_ACILIS_MS - 60_000
SONRA = yetki.MUHUR_ACILIS_MS + 60_000


class Motor:
    def __init__(self):
        self.calisan, self.baslatma, self.durdurma = set(), 0, 0
        self.hata_baslat = self.hata_durdur = self.hata_devam = None
        self.saglik = True
        self.baslat_kanca = None

    def baslat(self, g):
        if self.baslat_kanca:
            self.baslat_kanca(g)
        if self.hata_baslat:
            raise self.hata_baslat
        self.baslatma += 1
        self.calisan.add(g)

    def durdur(self, g):
        if self.hata_durdur:
            raise self.hata_durdur
        self.durdurma += 1
        self.calisan.discard(g)

    def duraklat(self, g):
        pass

    def devam(self, g):
        if self.hata_devam:
            raise self.hata_devam

    def saglikli(self, g):
        return self.saglik and g in self.calisan


# ---------------- politika ----------------
@pytest.mark.parametrize("e", sorted(yetki.SERBEST))
def test_arastirma_kilidi_robot_servisini_engellemez(e):
    for b in (K, U, yetki.Baglam()):
        assert yetki.karar(e, b).izin


@pytest.mark.parametrize("b", [K, yetki.Baglam(rol="kurucu", onaylar=frozenset({"real_orders"}))])
def test_gercek_emir_her_zaman_red(b):
    k = yetki.karar("GERCEK_EMIR", b)
    assert not k.izin and k.kod == "REAL_ORDERS_DISABLED"


def test_sanal_emir_rol_ve_niyet_ister():
    assert yetki.karar("SANAL_EMIR", U).kod == "FORBIDDEN_ROLE"
    assert yetki.karar("SANAL_EMIR", K).kod == "ROBOT_NOT_RUNNING"
    assert yetki.karar("SANAL_EMIR", yetki.Baglam(rol="kurucu", robot_niyeti="RUNNING")).izin


def test_muhur_tarih_tek_basina_yetki_degil():
    assert yetki.karar("MUHURLU_TEST_AC", yetki.Baglam(rol="kurucu", now_ms=ONCE)).kod == "SEALED_LOCKED"
    k = yetki.karar("MUHURLU_TEST_AC", yetki.Baglam(rol="kurucu", now_ms=SONRA))
    assert not k.izin and k.kod == "SEALED_APPROVAL_REQUIRED"
    assert not yetki.karar("MUHURLU_TEST_AC", yetki.Baglam(rol="uye", now_ms=SONRA,
                                                          onaylar=frozenset({"sealed_open"}))).izin
    assert yetki.karar("MUHURLU_TEST_AC", yetki.Baglam(rol="kurucu", now_ms=SONRA,
                                                      onaylar=frozenset({"sealed_open"}))).izin


@pytest.mark.parametrize("amac", ["training", "optimization", "threshold", "model_selection"])
@pytest.mark.parametrize("gun", ["2026-12-07", "2026-12-11", "2026-12-17"])
def test_muhurlu_pencere_egitimde_yasak(amac, gun):
    k = yetki.veri_izni(amac, gun, yetki.Baglam(rol="kurucu", now_ms=SONRA, onaylar=frozenset({"sealed_open"})))
    assert not k.izin and k.kod == "SEALED_DATA_NO_TRAINING"


def test_pencere_disi_egitim_verisi_serbest_ve_arsiv_sha_sabit():
    assert yetki.veri_izni("training", "2026-12-01", K).izin
    assert yetki.MUHUR_ARSIV_SHA256 == "cdd362686fa8ea19318e497ed17cfe267d62de85858fe3bfa076eef5c9abb6b7"


def test_egitim_model_ve_bilinmeyen_eylem_red():
    assert not yetki.karar("MODEL_EGITIM", K).izin
    assert not yetki.karar("URETIM_MODEL", K).izin
    k = yetki.karar("SIL_HER_SEYI", K)
    assert not k.izin and k.kod == "UNKNOWN_ACTION"


# ---------------- yaşam döngüsü ----------------
def test_gecerli_baslat_durdur_tekrar_baslat():
    m = Motor(); r = RobotYasam(m)
    a = r.baslat("scalp", K)
    assert a["state"] == "RUNNING" and a["running"] and a["orders_enabled"] is False
    assert r.durdur("scalp")["state"] == "STOPPED"
    assert r.baslat("scalp", K)["state"] == "RUNNING"
    assert m.baslatma == 2 and r.durum("scalp")["engine_starts"] == 2
    assert r.durum("hl")["state"] == "STOPPED"                       # gruplar bağımsız


def test_cift_baslatma_ikinci_motor_yok():
    m = Motor(); r = RobotYasam(m)
    r.baslat("hl", K)
    d = r.baslat("hl", K)
    assert d.get("duplicate") and m.baslatma == 1


def test_eszamanli_baslatma_tek_motor():
    m = Motor(); r = RobotYasam(m)
    bariyer = threading.Event()
    m.baslat_kanca = lambda g: bariyer.wait(0.2)
    ts = [threading.Thread(target=r.baslat, args=("scalp", K)) for _ in range(8)]
    [t.start() for t in ts]; bariyer.set(); [t.join() for t in ts]
    assert m.baslatma == 1 and r.durum("scalp")["state"] == "RUNNING"


def test_yetkisiz_baslatma_blocked_motor_dokunulmaz():
    m = Motor(); r = RobotYasam(m)
    d = r.baslat("scalp", U)
    assert not d["ok"] and d["state"] == "BLOCKED" and d["error"]["code"] == "FORBIDDEN_ROLE"
    assert m.baslatma == 0


def test_guvenlik_kilidi_blocked_kod_gorunur():
    m = Motor(); r = RobotYasam(m, kilit_sorgu=lambda g: ["LOSS_LIMIT"])
    d = r.baslat("hl", K)
    assert d["state"] == "BLOCKED" and d["error"]["code"] == "LATCHED" and "LOSS_LIMIT" in d["error"]["message"]
    assert m.baslatma == 0


@pytest.mark.parametrize("exc", [ConnectionError(), TimeoutError(), FileNotFoundError("model.json"), KeyError("veri")])
def test_motor_hatasi_error_ve_temizlik(exc):
    """Ağ kesintisi / sunucu hatası / eksik model / eksik veri → ERROR, sahte RUNNING yok."""
    m = Motor(); m.hata_baslat = exc; r = RobotYasam(m)
    d = r.baslat("scalp", K)
    assert not d["ok"] and d["state"] == "ERROR" and d["error"]["code"] == "ENGINE_START_FAILED"
    assert type(exc).__name__ in d["error"]["message"]
    assert r.durum("scalp")["running"] is False
    m.hata_baslat = None
    assert r.baslat("scalp", K)["state"] == "RUNNING"                # ERROR'dan kurtarma


def test_baslatma_zaman_asimi():
    zaman = iter([0, 0, 0, 0, 20, 20, 20, 20, 20])
    m = Motor(); r = RobotYasam(m, baslatma_zaman_asimi_s=10, saat=lambda: next(zaman, 20))
    d = r.baslat("hl", K)
    assert d["state"] == "ERROR" and d["error"]["code"] == "ENGINE_TIMEOUT" and m.durdurma == 1


def test_saglıksiz_motor_error():
    m = Motor(); r = RobotYasam(m)
    r.baslat("scalp", K); m.saglik = False
    d = r.durum("scalp")
    assert d["state"] == "ERROR" and d["code"] == "ENGINE_UNHEALTHY" and not d["running"]


def test_baslatma_sirasinda_stop_kazanir():
    m = Motor(); r = RobotYasam(m)
    m.baslat_kanca = lambda g: r.durdur(g)
    d = r.baslat("scalp", K)
    assert not d["ok"] and d["error"]["code"] == "STOPPED_DURING_START"
    assert r.durum("scalp")["state"] == "STOPPED" and "scalp" not in m.calisan


def test_durdur_idempotent_ve_hata():
    m = Motor(); r = RobotYasam(m)
    assert r.durdur("hl").get("duplicate")
    r.baslat("hl", K); m.hata_durdur = RuntimeError()
    d = r.durdur("hl")
    assert d["state"] == "ERROR" and d["error"]["code"] == "ENGINE_STOP_FAILED"


def test_duraklat_devam():
    m = Motor(); r = RobotYasam(m)
    assert r.duraklat("scalp")["error"]["code"] == "NOT_RUNNING"
    r.baslat("scalp", K)
    assert r.duraklat("scalp")["state"] == "PAUSED"
    assert r.devam("scalp", U)["error"]["code"] == "FORBIDDEN_ROLE"
    r2 = RobotYasam(Motor()); r2.baslat("hl", K); r2.duraklat("hl")
    assert r2.devam("hl", K)["state"] == "RUNNING"


def test_devam_motor_hatasi_error():
    m = Motor(); r = RobotYasam(m)
    r.baslat("hl", K); r.duraklat("hl"); m.hata_devam = ConnectionError()
    d = r.devam("hl", K)
    assert d["state"] == "ERROR" and d["error"]["code"] == "ENGINE_RESUME_FAILED"


@pytest.mark.parametrize("fn", ["baslat", "durdur", "duraklat", "devam", "durum"])
def test_gecersiz_grup(fn):
    r = RobotYasam(Motor())
    args = ("x", K) if fn in ("baslat", "devam") else ("x",)
    assert getattr(r, fn)(*args)["error"]["code"] == "BAD_GROUP"
