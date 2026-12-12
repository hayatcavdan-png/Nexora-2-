"""V30 Görev 2: üretim biçimli (11 tablo, PRAGMA user_version=0) veritabanında migration / çift işlem / çift muhasebe /
veri kaybı / tekrar migration riskleri. YALNIZ geçici, izole SQLite (tmp_path). Üretim DB'si açılmaz; emir yok.

V27 goc1 testlerini (11 tablo birlikteliği, idempotent göç, geri alma, eşzamanlı göç, yedek/geri yükleme) TEKRARLAMAZ;
burada ek olarak: user_version ↔ nc_migration ayrımı, eski (yalnız robot/trades) DB'nin ilk göçü, gerçek motor +
gerçek bridge altında tek-defter muhasebe, yeniden başlatma + tekrar göç sonrası tekillik ve tutarsız göç günlüğü."""
import hashlib, json, os, sys
from contextlib import closing

import pytest

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(BURASI)); sys.path.insert(0, BURASI)
from nexora_claude import depo                                                     # noqa: E402
from test_kontrol_zinciri import LEG_SCALP, LEG_HL                                 # noqa: E402
from test_v25_gercek_motor import M, T, isci, zincir                               # noqa: E402
from test_v26_gercek_bridge import gmotor, kosu, islemler, temiz_ortam             # noqa: E402,F401

TABLOLAR_11 = {"nc_migration", "nc_robot", "nc_command", "nc_trade", "nc_outbox", "nc_ack", "nc_prefs", "nc_device",
               "robot", "trades", "sqlite_sequence"}
NC_V1 = TABLOLAR_11 - {"robot", "trades", "sqlite_sequence", "nc_migration"}


def _tablolar(c):
    return {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _dokum(c, tablo):
    return [tuple(r) for r in c.execute(f'SELECT * FROM "{tablo}" ORDER BY 1')]


def _uretim_bicimli(x):
    """Üretimdeki 11 tablo + user_version=0: önce motor (robot/trades), sonra depo v1."""
    with x.R.tx(x.db):
        pass
    with closing(depo.ac(x.db)) as c:
        assert depo.migrate(c) == 1
        assert _tablolar(c) == TABLOLAR_11
        assert c.execute("PRAGMA user_version").fetchone()[0] == 0


def _robot(x, g):
    with x.R.tx(x.db) as c:
        return x.R.get(c, g)


# --- 1) Sürüm kaynağı: PRAGMA user_version DEĞİL, nc_migration ----------------------------------------------------
def test_user_version_migrationdan_bagimsiz_ve_dokunulmaz(gmotor):
    x = gmotor
    _uretim_bicimli(x)
    with closing(depo.ac(x.db)) as c:
        c.execute("PRAGMA user_version=7")                       # yabancı bir araç değiştirmiş olsun
        once = {t: _dokum(c, t) for t in TABLOLAR_11}
        assert depo.migrate(c) == 1                              # user_version'a bakmaz, yeniden uygulamaz
        assert {t: _dokum(c, t) for t in TABLOLAR_11} == once
        assert c.execute("PRAGMA user_version").fetchone()[0] == 7   # göç user_version'ı yazmaz
        c.execute("PRAGMA user_version=0")
    with x.R.tx(x.db):                                           # motor da user_version yazmaz
        pass
    with closing(depo.ac(x.db)) as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 0
        assert [r[0] for r in _dokum(c, "nc_migration")] == [1]


# --- 2) Eski DB (yalnız motor tabloları, nc_* yok) ilk göçte veri kaybetmez --------------------------------------
def test_eski_motor_db_ilk_goc_veri_kaybi_yok(gmotor):
    x = gmotor
    with x.R.tx(x.db) as c:
        s = x.R.get(c, "hl"); s["equity"] = 987.65; x.R.save(c, "hl", s)
        c.execute("INSERT INTO trades VALUES('eski-1','hl',?)",
                  (json.dumps({"id": "eski-1", "status": "CLOSED", "pnl": -12.35}),))
    with closing(depo.ac(x.db)) as c:
        assert "nc_migration" not in _tablolar(c)
        once = {t: _dokum(c, t) for t in ("robot", "trades")}
        assert depo.migrate(c) == 1
        assert NC_V1 | {"nc_migration", "robot", "trades"} <= _tablolar(c)
        assert {t: _dokum(c, t) for t in ("robot", "trades")} == once
        assert all(c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] == 0 for t in NC_V1)
    assert _robot(x, "hl")["equity"] == pytest.approx(987.65)


# --- 3) Tek defter: işlem ve PnL yalnız trades/robot'ta; nc_trade'e yazılmaz; outbox yalnız bildirim -------------
def _tek_defter_dogrula(x, g):
    tr = islemler(x, g)
    ids = [p["id"] for p in tr]
    assert len(ids) == len(set(ids)), "aynı işlem iki kez kaydedildi"
    with closing(depo.ac(x.db)) as c:
        assert c.execute("SELECT COUNT(*) FROM nc_trade").fetchone()[0] == 0, "ikinci defter (nc_trade) yazıldı"
        ob = [tuple(r) for r in c.execute("SELECT trade_id, event_type FROM nc_outbox WHERE grp=?", (g,))]
    acik = _robot(x, g)["pending"]                               # açık pozisyon kapanana dek robot.pending'de durur
    acilmis = [p for p in tr if p["status"] in ("open", "CLOSED", "VOID")]
    if acik and acik["status"] == "open":
        assert acik["id"] not in ids, "açık pozisyon hem pending hem trades'te (çift kayıt)"
        acilmis.append(acik)
    beklenen = sorted(hashlib.sha256(p["id"].encode()).hexdigest()[:32] for p in acilmis)
    assert sorted(t for t, _ in ob) == beklenen, "outbox ↔ trades eşleşmesi bozuk (yetim, eksik veya çift olay)"
    assert {e for _, e in ob} <= {"TRADE_OPENED"}
    return [p for p in tr if p["status"] == "CLOSED"]


def test_scalp_uretim_bicimli_db_tek_defter_cift_muhasebe_yok(tmp_path, gmotor):
    x = gmotor
    _uretim_bicimli(x)
    o = zincir(tmp_path, x)
    kosu(x, o, "scalp", LEG_SCALP, lambda k: 100.0 + 0.5 * (k + 1), 3, "v30-s1")
    kap = _tek_defter_dogrula(x, "scalp")
    assert kap, islemler(x, "scalp")
    assert _robot(x, "scalp")["equity"] == pytest.approx(1000.0 + sum(p["pnl"] for p in kap))   # PnL bir kez


def test_hl_uretim_bicimli_db_tek_defter(tmp_path, gmotor):
    x = gmotor
    _uretim_bicimli(x)
    o = zincir(tmp_path, x)
    kosu(x, o, "hl", LEG_HL, lambda k: 100.0 + 0.8 * (k + 1), 17, "v30-h1")
    kap = _tek_defter_dogrula(x, "hl")
    assert kap and kap[0]["exit_reason"] == "TAKE_PROFIT", kap
    assert _robot(x, "hl")["equity"] == pytest.approx(1000.0 + sum(p["pnl"] for p in kap))


# --- 4) Yeniden başlatma + tekrar göç + aynı kayıtların yeniden işlenmesi: çift işlem / çift PnL yok -------------
def test_yeniden_baslatma_tekrar_goc_ve_replay_cift_islem_yok(tmp_path, gmotor):
    x = gmotor
    _uretim_bicimli(x)
    o = zincir(tmp_path, x)
    kay = kosu(x, o, "scalp", LEG_SCALP, lambda k: 100.0 + 0.5 * (k + 1), 3, "v30-r1")
    izlenen = ("nc_migration", "nc_trade", "nc_outbox", "trades")
    with closing(depo.ac(x.db)) as c:
        once = {t: _dokum(c, t) for t in izlenen}
    esit_once = _robot(x, "scalp")["equity"]
    for _ in range(3):                                           # süreç yeniden başlar: her açılışta göç
        with closing(depo.ac(x.db)) as c:
            assert depo.migrate(c) == 1
        zincir(tmp_path, x)
        x.m = x.NM.GercekRobotMotoru(saat=lambda: x.saat["t"])
    isci(x, kay[-25:], T + 5 * M + 63_000)                        # aynı gözlem kayıtları yeniden işlenir
    with closing(depo.ac(x.db)) as c:
        assert {t: _dokum(c, t) for t in izlenen} == once
    assert _robot(x, "scalp")["equity"] == pytest.approx(esit_once)
    _tek_defter_dogrula(x, "scalp")


# --- 5) Tutarsız göç günlüğü: nc_migration=1 ama tablo eksik → sessiz onarım yok, işlem KAPALI başarısız ----------
def test_gunluk_var_tablo_eksik_ise_islem_kapali_basarisiz(gmotor):
    x = gmotor
    _uretim_bicimli(x)
    with closing(depo.ac(x.db)) as c:
        c.execute("DROP TABLE nc_outbox")
        assert depo.migrate(c) == 1 and "nc_outbox" not in _tablolar(c)   # göç günlüğe güvenir, onarmaz
    p = {"id": "x-1", "g": "scalp", "status": "open", "asset": "BTC", "direction": "LONG", "horizon": 1,
         "entry_price": 100.0, "stake": 10}
    with pytest.raises(Exception, match="nc_outbox"):
        with x.R.tx(x.db) as c:                                  # açılış bildirimsiz commit EDİLMEZ
            c.execute("INSERT INTO trades VALUES('x-1','scalp','{}')")
            x.B.opened(c, p, T)
    with x.R.tx(x.db) as c:
        assert c.execute("SELECT COUNT(*) FROM trades WHERE id='x-1'").fetchone()[0] == 0   # geri alındı


# --- 6) İleri sürüm (geri alma sonrası eski kod): göç düşürmez, veriyi silmez ------------------------------------
def test_ileri_surum_gunlugu_eski_kodla_dusurulmez(gmotor):
    x = gmotor
    _uretim_bicimli(x)
    with closing(depo.ac(x.db)) as c:
        c.execute("INSERT INTO nc_migration VALUES(2, 1)")
        once = {t: _dokum(c, t) for t in TABLOLAR_11}
        assert depo.migrate(c) == 2
        assert {t: _dokum(c, t) for t in TABLOLAR_11} == once
