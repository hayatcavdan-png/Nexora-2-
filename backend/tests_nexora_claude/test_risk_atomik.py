"""V21 V20-02: risk kabulü + rezerv + niyet + PENDING aynı transaction; OPEN+outbox aynı transaction.
Yalnız izole sentetik DB; üretimde pozisyon/emir yok. Risk sınırları değiştirilmez (config'ten okunur)."""
import os
import sqlite3
import sys
import threading

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora_claude import depo                       # noqa: E402

O = "kurucu-1"
K = {"bid": "100", "ask": "100.1", "src": "synthetic"}


def baglan(yol):
    c = sqlite3.connect(yol, timeout=5, isolation_level=None, check_same_thread=False)
    c.row_factory = sqlite3.Row
    return c


@pytest.fixture
def c(tmp_path):
    c = baglan(str(tmp_path / "r.sqlite3"))
    c.execute("PRAGMA journal_mode=WAL")
    depo.migrate(c)
    return c


def calistir(c, grp="scalp", cfg=None):
    r = depo.komut(c, O, grp, "s-" + os.urandom(4).hex(), "START", cfg)
    assert r["ok"], r
    return r["intent_revision"]


def iste(c, sig, irev, grp="scalp", sermaye="100", h=1):
    return depo.trade_iste_riskli(c, O, grp, sig, "ETH", "LONG", h, "m1", irev, sermaye)


def kapat_zarar(c, tid, pnl):
    depo.commit_open(c, tid, "100", K, True)
    assert depo.kapat(c, tid, "LOSS" if float(pnl) < 0 else "WIN", pnl, "HORIZON")


def test_kabul_rezerv_kaydi_tek_satir(c):
    irev = calistir(c)
    r = iste(c, "sig1", irev)
    assert r["ok"] and r["code"] == "RESERVED" and r["risk"]["rezerv"] == "0"
    t = c.execute("SELECT status, amount_usd FROM nc_trade WHERE trade_id=?", (r["trade_id"],)).fetchone()
    assert t["status"] == "PENDING" and t["amount_usd"] == "10"
    assert iste(c, "sig2", irev)["code"] == "POSITION_OPEN"          # rezerv açıkken ikinci giriş yok


def test_zarar_butcesi_defterden(c):
    irev = calistir(c, cfg={"stake": "10", "loss_pct": "10"})
    r = iste(c, "a", irev, sermaye="100")
    kapat_zarar(c, r["trade_id"], "-5")                               # gün içi -5; bütçe 100*10% -5 = 5 < 10
    r2 = iste(c, "b", irev, sermaye="100")
    assert not r2["ok"] and r2["code"] == "LOSS_BUDGET" and r2["risk"]["gunluk_kar"] == "-5"


def test_sermayeyi_asan_stake_reddedilir(c):
    # loss_pct ≤ 100 olduğundan bütçe ≤ sermaye: sermayeyi aşan stake önce LOSS_BUDGET'e takılır
    irev = calistir(c, cfg={"stake": "50", "loss_pct": "100"})
    r = iste(c, "a", irev, sermaye="40")
    assert not r["ok"] and r["code"] == "LOSS_BUDGET" and r["risk"]["serbest"] == "40"


def test_seri_limiti_configten(c):
    irev = calistir(c, cfg={"stake": "1", "loss_pct": "100", "loss_streak_limit": 2})
    for s in ("a", "b"):
        kapat_zarar(c, iste(c, s, irev, sermaye="1000")["trade_id"], "-1")
    assert iste(c, "c", irev, sermaye="1000")["code"] == "LOSS_STREAK"


def test_kar_kilidi(c):
    irev = calistir(c, cfg={"stake": "1", "loss_pct": "100", "daily_profit_pct": "1"})
    kapat_zarar(c, iste(c, "a", irev, sermaye="100")["trade_id"], "2")
    assert iste(c, "b", irev, sermaye="100")["code"] == "PROFIT_LOCK"


def test_duplicate_sinyal(c):
    irev = calistir(c)
    r = iste(c, "x", irev)
    depo.commit_open(c, r["trade_id"], "100", K, True)
    depo.kapat(c, r["trade_id"], "WIN", "1", "HORIZON")
    assert iste(c, "x", irev)["code"] == "DUPLICATE_SIGNAL"


def test_stop_onceligi_gecikmis_sinyal_ve_pending(c):
    irev = calistir(c)
    r = iste(c, "p", irev)
    depo.komut(c, O, "scalp", "stop-1", "STOP")
    assert c.execute("SELECT status FROM nc_trade WHERE trade_id=?", (r["trade_id"],)).fetchone()[0] == "CANCELLED"
    assert depo.commit_open(c, r["trade_id"], "100", K, True) is None    # STOP sonrası OPEN olmaz
    assert iste(c, "q", irev)["code"] == "NOT_RUNNING"
    irev2 = calistir(c)
    assert iste(c, "q", irev)["code"] == "INTENT_REV_CHANGED"             # eski revizyonlu sinyal ezemez
    assert iste(c, "q", irev2)["ok"]


def test_kilit_riskten_once(c):
    irev = calistir(c)
    depo.latch_ekle(c, O, "scalp", "RISK_STOP")
    assert iste(c, "a", irev)["code"] == "LATCHED"


def test_belirsiz_sonuc_open_olmaz(c):
    irev = calistir(c)
    r = iste(c, "u", irev)
    assert depo.commit_open(c, r["trade_id"], "100", K, False) is None    # kanıt doğrulanmadı
    assert c.execute("SELECT status FROM nc_trade WHERE trade_id=?", (r["trade_id"],)).fetchone()[0] == "PENDING"
    assert c.execute("SELECT COUNT(*) FROM nc_outbox").fetchone()[0] == 0
    assert iste(c, "v", irev)["code"] == "POSITION_OPEN"                  # belirsiz rezerv serbest bırakılmaz


def test_rollback_hata_aninda_iz_birakmaz(c, monkeypatch):
    irev = calistir(c)

    def patla(*a, **k):
        raise RuntimeError("çökme")
    monkeypatch.setattr(depo.R, "giris_izni", patla)
    with pytest.raises(RuntimeError):
        iste(c, "z", irev)
    assert c.execute("SELECT COUNT(*) FROM nc_trade").fetchone()[0] == 0
    assert not c.in_transaction


def test_open_outbox_atomik_rollback(c, monkeypatch):
    irev = calistir(c)
    r = iste(c, "o", irev)
    orj = depo._payload

    def patla(*a, **k):
        raise RuntimeError("outbox yazılamadı")
    monkeypatch.setattr(depo, "_payload", patla)
    with pytest.raises(RuntimeError):
        depo.commit_open(c, r["trade_id"], "100", K, True)
    assert c.execute("SELECT status FROM nc_trade WHERE trade_id=?", (r["trade_id"],)).fetchone()[0] == "PENDING"
    monkeypatch.setattr(depo, "_payload", orj)
    assert depo.commit_open(c, r["trade_id"], "100", K, True)
    assert c.execute("SELECT COUNT(*) FROM nc_outbox").fetchone()[0] == 1


def test_yaris_ayri_baglantilar_tek_rezerv(tmp_path):
    yol = str(tmp_path / "y.sqlite3")
    c0 = baglan(yol)
    c0.execute("PRAGMA journal_mode=WAL")
    depo.migrate(c0)
    irev = calistir(c0)
    sonuc, bar = [], threading.Barrier(8)

    def is_(i):
        c = baglan(yol)
        bar.wait()
        try:
            sonuc.append(iste(c, f"r{i}", irev)["code"])
        except depo.DepoHatasi as e:
            sonuc.append(e.kod)
    ts = [threading.Thread(target=is_, args=(i,)) for i in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sonuc.count("RESERVED") == 1
    assert set(sonuc) <= {"RESERVED", "POSITION_OPEN", "DB_BUSY"}
    assert c0.execute("SELECT COUNT(*) FROM nc_trade WHERE status='PENDING'").fetchone()[0] == 1


def test_eski_trade_iste_imzasi_korunur(c):
    irev = calistir(c)
    assert depo.trade_iste(c, O, "scalp", "eski", "ETH", "LONG", 1, "m1", irev)
    assert depo.trade_iste(c, O, "scalp", "eski2", "ETH", "LONG", 1, "m1", irev) is None
