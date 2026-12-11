"""V21 ACC-01/02/05: muhasebe fixture'ları (sentetik; üretim defterine yazılmaz).
Muhasebe örnekleri araştırma örneklerinden ayrıdır; sonuçlar kazanç kanıtı değildir."""
import os
import sqlite3
import sys
from decimal import Decimal

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora_claude import depo, muhasebe as M          # noqa: E402

O = "kurucu-1"
K = {"bid": "100", "ask": "100", "src": "synthetic"}


def test_ornek_2_long_100_110_ucret_funding():
    # 2 birim (nominal 200) LONG 100→110; ücret 10+10 bps = 0.20 + 0.22 = 0.42; funding -0.50
    r = M.hl_pnl("LONG", "200", "100", "110", "10", "10", [("100", "0.0025")])
    assert r.miktar == 2 and r.brut == Decimal("20") and r.ucret == Decimal("0.42")
    assert r.funding == Decimal("-0.50") and r.net == Decimal("19.08") and r.durum == "NET_KNOWN"


def test_funding_bilinmiyorsa_net_null_sifir_degil():
    r = M.hl_pnl("LONG", "200", "100", "110", "10", "10", None)
    assert r.funding is None and r.net is None and r.durum == "FUNDING_UNKNOWN"
    assert r.proxy_funding_haric == Decimal("19.58")                       # ayrı alan; net olarak sunulmaz


def test_funding_kanitli_bos_liste_sifir():
    r = M.hl_pnl("SHORT", "200", "100", "90", "0", "0", [])
    assert r.funding == 0 and r.net == Decimal("20") and r.durum == "NET_KNOWN"


def test_ayrik_iki_giris_iki_maliyet():
    """ACC-02: iki ayrı girişte her birinin giriş+çıkış ücreti ayrı tahakkuk eder (eksik maliyet yok)."""
    a = M.hl_pnl("LONG", "100", "100", "110", "10", "10", [])
    b = M.hl_pnl("LONG", "100", "105", "110", "10", "10", [])
    tek = M.hl_pnl("LONG", "100", "100", "110", "10", "10", [])
    assert a.ucret > 0 and b.ucret > 0
    assert a.ucret + b.ucret > tek.ucret                                    # ikinci girişin maliyeti düşmez
    assert a.net + b.net == a.brut + b.brut - a.ucret - b.ucret


@pytest.fixture
def c(tmp_path):
    c = sqlite3.connect(str(tmp_path / "m.sqlite3"), timeout=5, isolation_level=None, check_same_thread=False)
    c.row_factory = sqlite3.Row
    depo.migrate(c)
    return c


def _islem(c, sig, pnl, sonuc):
    irev = depo.robot(c, O, "hl")["intent_rev"]
    r = depo.trade_iste_riskli(c, O, "hl", sig, "ETH", "LONG", 15, "m1", irev, "1000")
    assert r["ok"], r
    assert depo.commit_open(c, r["trade_id"], "100", K, True)
    assert depo.kapat(c, r["trade_id"], sonuc, pnl, "HORIZON")
    return r["trade_id"]


def test_kapanis_idempotent_ve_mutabakat(c):
    assert depo.komut(c, O, "hl", "s1", "START", {"stake": "100", "loss_pct": "100"})["ok"]
    t1 = _islem(c, "a", "19.08", "WIN")
    _islem(c, "b", "-4.42", "LOSS")
    assert depo.kapat(c, t1, "WIN", "999", "HORIZON") is False             # ikinci kapanış defteri değiştirmez
    assert c.execute("SELECT pnl_usd FROM nc_trade WHERE trade_id=?", (t1,)).fetchone()[0] == "19.08"
    with depo._Tx(c):
        ro = depo.risk_ozeti(c, O, "hl", "1000", {}, depo.simdi_ms())
    assert ro["bakiye"] == Decimal("1014.66") and ro["rezerv"] == 0 and ro["serbest"] == ro["bakiye"]
    assert ro["seri"] == 1


def test_rezerv_acik_islemde_nakitten_dusulur(c):
    depo.komut(c, O, "hl", "s1", "START", {"stake": "100", "loss_pct": "100"})
    irev = depo.robot(c, O, "hl")["intent_rev"]
    depo.trade_iste_riskli(c, O, "hl", "x", "ETH", "LONG", 15, "m1", irev, "1000")
    with depo._Tx(c):
        ro = depo.risk_ozeti(c, O, "hl", "1000", {}, depo.simdi_ms())
    assert ro["rezerv"] == Decimal("100") and ro["serbest"] == Decimal("900") and ro["bakiye"] == Decimal("1000")
