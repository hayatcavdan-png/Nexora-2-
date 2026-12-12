"""V31: deploy/v32/robot_defter_denetim.py — eski (robot/trades) ve yeni (nc_*) defter tutarlılığı, SALT OKUNUR.
Senaryo DB'si GERÇEK motor + gerçek bridge ile üretilir (test_v30 _senaryo); üretim DB'sine dokunulmaz.
Boş nc_trade bir BAŞARI kanıtı sayılmaz: karar robot/trades/nc_outbox değişmezlerinden verilir."""
import hashlib, importlib.util, json, os, sqlite3, subprocess, sys
from contextlib import closing

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_kontrol_zinciri import LEG_SCALP, LEG_HL                       # noqa: E402
from test_v26_gercek_bridge import gmotor, temiz_ortam                   # noqa: E402,F401
from test_v30_tekil_ornek import _senaryo                                # noqa: E402

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BETIK = os.path.join(KOK, "deploy", "v32", "robot_defter_denetim.py")
_s = importlib.util.spec_from_file_location("robot_defter_denetim", BETIK)
D = importlib.util.module_from_spec(_s); _s.loader.exec_module(D)


def _sha(yol):
    return hashlib.sha256(open(yol, "rb").read()).hexdigest()


@pytest.fixture
def senaryo_db(tmp_path, gmotor):
    """scalp: kâr al ile kapanan işlem; hl: açık/kapalı işlem — gerçek motorla üretilir, 11 tablo."""
    db = gmotor.db
    _senaryo(gmotor, db, LEG_SCALP, lambda k: 100.0 + 0.5 * (k + 1), 3, False)
    _senaryo(gmotor, db, LEG_HL, lambda k: 100.0 + 0.8 * (k + 1), 17, False)
    with closing(sqlite3.connect(db)) as c:                                # WAL'ı ana dosyaya kat (yedek kopya biçimi)
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)"); c.execute("PRAGMA journal_mode=DELETE")
    return db


def test_gercek_motor_defteri_tutarli_ve_nc_trade_bos_basari_sayilmaz(senaryo_db):
    kod, r = D.denetle(senaryo_db)
    assert kod == 0 and r["karar"] == "TUTARLI", r
    assert r["tablo_sayisi"] == 11 and r["eksik_tablo"] == [] and r["nc_migration"] == [1]
    assert r["nc_trade_satir"] == 0 and "KANITLAMAZ" in r["nc_trade_yorumu"]
    toplam = sum(g["islem"] for g in r["gruplar"].values())
    assert toplam >= 1 and sum(g["bildirim"] for g in r["gruplar"].values()) >= 1   # boş defter değil


def test_denetim_salt_okunur_dosya_baytlari_degismez(senaryo_db):
    once = _sha(senaryo_db); dosyalar = sorted(os.listdir(os.path.dirname(senaryo_db)))
    D.denetle(senaryo_db)
    assert _sha(senaryo_db) == once and sorted(os.listdir(os.path.dirname(senaryo_db))) == dosyalar


def _boz(db, sql, *a):
    with closing(sqlite3.connect(db)) as c:
        c.execute(sql, a); c.commit()


def test_equity_kurcalanirsa_tutarsiz(senaryo_db):
    with closing(sqlite3.connect(senaryo_db)) as c:
        s = json.loads(c.execute("SELECT data FROM robot WHERE g='scalp'").fetchone()[0])
    s["equity"] = float(s["equity"]) + 5.0                                  # çift muhasebe benzetimi
    _boz(senaryo_db, "UPDATE robot SET data=? WHERE g='scalp'", json.dumps(s))
    kod, r = D.denetle(senaryo_db)
    assert kod == 1 and any("scalp: equity" in b for b in r["bulgular"]), r


def test_yetim_bildirim_tutarsiz(senaryo_db):
    _boz(senaryo_db, "INSERT INTO nc_outbox(event_id,owner,grp,trade_id,event_type,payload_json,created_ms) "
                     "VALUES('yetim','o','hl',?, 'TRADE_OPENED','{}',1)", "f" * 32)
    kod, r = D.denetle(senaryo_db)
    assert kod == 1 and any("yetim" in b for b in r["bulgular"]), r


def test_nc_trade_satiri_ikinci_defter_yazari_olarak_tutarsiz(senaryo_db):
    _boz(senaryo_db, "INSERT INTO nc_trade(trade_id,owner,grp,signal_id,asset,direction,horizon_min,amount_usd,"
                     "leverage,config_rev,status,requested_ms) VALUES('t','o','scalp','s','BTC','LONG',5,'10',1,1,"
                     "'OPEN',1)")
    kod, r = D.denetle(senaryo_db)
    assert kod == 1 and any("ikinci defter" in b for b in r["bulgular"]), r


def test_kanit_yoksa_karar_verilmez(tmp_path):
    kod, r = D.denetle(str(tmp_path / "yok.sqlite3"))
    assert kod == 2 and r["karar"] == "KANIT_YOK"
    bos = tmp_path / "bos.sqlite3"
    with closing(sqlite3.connect(bos)) as c:
        c.execute("CREATE TABLE robot(g TEXT)")
    kod, r = D.denetle(str(bos))
    assert kod == 2 and r["neden"] == "tablo eksik"


def test_komut_satiri_cikis_kodlari(senaryo_db, tmp_path):
    ok = subprocess.run([sys.executable, "-I", BETIK, senaryo_db], capture_output=True, text=True)
    assert ok.returncode == 0 and json.loads(ok.stdout)["karar"] == "TUTARLI"
    yok = subprocess.run([sys.executable, "-I", BETIK, str(tmp_path / "yok")], capture_output=True, text=True)
    assert yok.returncode == 2


def test_bos_defter_basari_sayilmaz_kanit_yok(tmp_path, gmotor):
    from nexora_claude import depo
    with gmotor.R.tx(gmotor.db):
        pass
    with closing(depo.ac(gmotor.db)) as c:
        depo.migrate(c)
    with gmotor.R.tx(gmotor.db) as c:
        gmotor.R.process(c, [], 1)
    kod, r = D.denetle(gmotor.db)
    assert kod == 2 and r["karar"] == "KANIT_YOK" and "defter boş" in r["neden"], r


def test_grup_satiri_eksik_veya_dosya_bozuk_kanit_yok(senaryo_db, tmp_path):
    _boz(senaryo_db, "DELETE FROM robot WHERE g='hl'")
    kod, r = D.denetle(senaryo_db)
    assert kod == 2 and "'hl' satırı yok" in r["neden"], r
    bozuk = tmp_path / "bozuk.sqlite3"
    bozuk.write_bytes(b"SQLite format 3\x00" + b"\xff" * 4000)
    kod, r = D.denetle(str(bozuk))
    assert kod == 2 and r["karar"] == "KANIT_YOK", r
