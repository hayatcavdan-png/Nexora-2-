"""Doc 03/11: muhasebe + risk. Bağımsız referans (master referans/math_core.py) ile çapraz kontrol."""
import itertools
import os
import sys
from decimal import Decimal as D

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora_claude import muhasebe as M          # noqa: E402
from nexora_claude import risk as R              # noqa: E402
from tests_nexora_claude import referans_math_core as REF   # noqa: E402

HORIZONS = M.SCALP_HORIZONS + M.HL_HORIZONS      # 9 vade


# ------------------------------------------------------------- scalping
@pytest.mark.parametrize("stake", ["10", "25", "50", "100"])
@pytest.mark.parametrize("sonuc", ["WIN", "LOSS", "TIE", "INVALID", "VOID"])
def test_scalp_pnl_referans_ile_ayni(stake, sonuc):
    assert M.scalp_pnl(sonuc, stake) == REF.scalp_pnl(stake, sonuc)


def test_breakeven_ve_ev():
    assert abs(M.BREAKEVEN_P - D("0.540540540540")) < D("1e-12")
    assert M.scalp_ev(M.BREAKEVEN_P, 1 - M.BREAKEVEN_P) == pytest.approx(0, abs=1e-30)
    assert M.scalp_ev(D("0.5"), D("0.5")) < 0


def test_float_reddedilir():
    with pytest.raises(M.MuhasebeHatasi):
        M.scalp_pnl("WIN", 10.0)
    with pytest.raises(M.MuhasebeHatasi):
        M.dec("nan")


@pytest.mark.parametrize("yon,g,c,beklenen", [
    ("LONG", "100", "101", "WIN"), ("LONG", "100", "99", "LOSS"), ("LONG", "100", "100", "TIE"),
    ("SHORT", "100", "99", "WIN"), ("SHORT", "100", "101", "LOSS"), ("SHORT", "100", "100", "TIE"),
    ("LONG", None, "1", "INVALID")])
def test_scalp_sonuc(yon, g, c, beklenen):
    assert M.scalp_sonuc(yon, g, c) == beklenen


# ------------------------------------------------------------- hyperliquid
@pytest.mark.parametrize("lev", [1, 2, 3])
def test_hl_tp_sl_nominal_uzerinden(lev):
    h = M.hedefler("50", "5", "10", lev)
    assert h.sl_usd == D("-5") and h.tp_usd == D("2.5")          # kaldıraçtan bağımsız
    assert h.teminat == D(50) / lev
    ref = REF.targets("50", 5, 10, lev)
    assert (ref["tp"], ref["sl"], ref["margin"]) == (h.tp_usd, h.sl_usd, h.teminat)


@pytest.mark.parametrize("yon,giris,cikis", list(itertools.product(
    ["LONG", "SHORT"], ["100", "2500.5"], ["99", "101", "2600"])))
def test_hl_pnl_referans_ile_ayni(yon, giris, cikis):
    olay = [("100", "0.0001"), ("101", "-0.00005")]
    r = M.hl_pnl(yon, "50", giris, cikis, "4.5", "4.5", olay)
    q = D(50) / D(giris)
    fund = sum((REF.funding_cash(yon, q, o, rt) for o, rt in olay), D(0))
    ref = REF.hl_pnl("50", yon, giris, cikis, D("4.5") / 10000, D("4.5") / 10000, fund)
    assert r.miktar == ref["qty"] and r.brut == ref["gross"]
    assert r.ucret == ref["fees"] and r.net == ref["net"]
    assert r.durum == "NET_KNOWN"


def test_funding_bilinmiyorsa_net_yok_sifir_degil():
    r = M.hl_pnl("LONG", "50", "100", "110", "4.5", "4.5", None)
    assert r.net is None and r.funding is None and r.durum == "FUNDING_UNKNOWN"
    assert r.proxy_funding_haric == r.brut - r.ucret
    bos = M.hl_pnl("LONG", "50", "100", "110", "4.5", "4.5", [])
    assert bos.funding == 0 and bos.net == bos.proxy_funding_haric


def test_icra_fiyati_spread_bir_kez():
    assert M.icra_fiyati("LONG", "99", "101", "0", True) == D("101")
    assert M.icra_fiyati("LONG", "99", "101", "0", False) == D("99")
    assert M.icra_fiyati("SHORT", "99", "101", "0", True) == D("99")
    assert M.icra_fiyati("SHORT", "99", "101", "10", False) == D("101") * D("1.001")
    with pytest.raises(M.MuhasebeHatasi):
        M.icra_fiyati("LONG", "101", "99", "0", True)      # çapraz kitap


@pytest.mark.parametrize("net,valid,exp,amb,beklenen", [
    ("-5", True, False, False, "STOP_LOSS"), ("-6", True, True, False, "STOP_LOSS"),
    ("1", True, True, False, "EXPIRY"), ("3", True, True, False, "EXPIRY"),
    ("2.5", True, False, False, "TAKE_PROFIT"), ("1", True, False, False, "HOLD"),
    (None, True, False, False, "WAIT_EVIDENCE"), ("1", False, False, False, "WAIT_EVIDENCE"),
    ("3", True, False, True, "INVALID_AMBIGUOUS")])
def test_cikis_onceligi(net, valid, exp, amb, beklenen):
    h = M.hedefler("50", "5", "10", 3)
    assert M.cikis_nedeni(net, h, valid, exp, amb) == beklenen
    if not amb:
        assert REF.exit_reason(net, h.tp_usd, h.sl_usd, valid=valid, expired=exp) == beklenen


@pytest.mark.parametrize("h", HORIZONS)
@pytest.mark.parametrize("yon", ["LONG", "SHORT"])
@pytest.mark.parametrize("hareket", ["up", "down", "flat"])
def test_matris_9_vade_x_yon_x_sonuc(h, yon, hareket):
    """Doc 11: 9 vade × LONG/SHORT × sonuç. Scalp vadelerinde ikili sonuç, HL'de net K/Z işareti."""
    g = D(100)
    c = {"up": D(102), "down": D(98), "flat": D(100)}[hareket]
    lehte = (hareket == "up") == (yon == "LONG") and hareket != "flat"
    if h in M.SCALP_HORIZONS:
        s = M.scalp_sonuc(yon, g, c)
        assert s == ("TIE" if hareket == "flat" else ("WIN" if lehte else "LOSS"))
    else:
        r = M.hl_pnl(yon, "100", g, c, "0", "0", [])
        assert (r.net > 0) == lehte and (r.net == 0) == (hareket == "flat")


def test_max_dusus():
    assert M.max_dusus(["100", "110", "90", "95", "120", "100"]) == D(20)
    assert M.max_dusus_oran(["100", "110", "90"]) == REF.max_drawdown([D(100), D(110), D(90)])


# ------------------------------------------------------------- risk
def test_zarar_butcesi_referans():
    for args in [("1000", "10", "0", "0"), ("1000", "10", "-60", "25"), ("1000", "5", "-80", "0")]:
        assert R.zarar_butcesi(*args) == REF.loss_budget(*args)


@pytest.mark.parametrize("seq,beklenen", [
    (["LOSS", "LOSS"], 2), (["LOSS", "WIN"], 0), (["LOSS", "TIE", "INVALID", "VOID"], 1)])
def test_seri(seq, beklenen):
    s = r = 0
    for x in seq:
        s, r = R.seri_sonrasi(s, x), REF.streak_after(r, x)
        assert s == r
    assert s == beklenen


def _d(**kw):
    base = dict(gun=0, e0=D(1000), bakiye=D(1000))
    base.update(kw)
    return R.RiskDurumu(**base)


def test_risk_stop_kilidi_gun_devrinde_kalir():
    ayar = R.RiskAyari(zarar_limit_pct=D(5))
    d = _d()
    for _ in range(5):
        d = R.sonuc_uygula(d, ayar, "LOSS", "-10")
    assert "RISK_STOP" in d.kilitler and d.seri == 5
    d2 = R.gun_devri(d, R.GUN_MS * 3)
    assert d2.e0 == D(950) and d2.gunluk_kar == 0 and "RISK_STOP" in d2.kilitler and d2.seri == 5
    assert R.giris_izni(d2, ayar, "10", "950")[0] is False
    d3 = R.kilit_kaldir(d2, "RISK_STOP")
    assert R.giris_izni(d3, ayar, "10", "950") == (True, "OK")


def test_kar_kilidi_ve_seri_limiti():
    ayar = R.RiskAyari(kar_kilit_pct=D(3), seri_limit=2)
    d = R.sonuc_uygula(_d(), ayar, "WIN", "30")
    assert "PROFIT_LOCK" in d.kilitler
    d = R.sonuc_uygula(R.sonuc_uygula(_d(), ayar, "LOSS", "-1"), ayar, "LOSS", "-1")
    assert "RISK_STOP" in d.kilitler


def test_giris_butce_ve_nakit():
    ayar = R.RiskAyari(zarar_limit_pct=D(10))
    d = _d(gunluk_kar=D(-95))
    assert R.giris_izni(d, ayar, "10", "1000") == (False, "LOSS_BUDGET")
    assert R.giris_izni(_d(), ayar, "10", "5") == (False, "FREE_CASH")
    assert REF.scalp_entry_ok("10", "1000", R.zarar_butcesi(D(1000), 10, D(-95), 0), latched=False) is False


def test_invalid_bakiyeyi_degistirmez_martingale_yok():
    ayar = R.RiskAyari()
    d = R.sonuc_uygula(_d(), ayar, "INVALID", M.scalp_pnl("INVALID", "10"))
    assert d.bakiye == D(1000) and d.seri == 0
    # stake sonuçtan bağımsız: risk modülünde stake'i büyüten bir fonksiyon yok
    assert not any("martingale" in n.lower() or "katla" in n.lower() for n in dir(R))
