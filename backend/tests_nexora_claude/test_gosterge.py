"""NXI özgün indikatör + araştırma hattı: önek (geleceği görmeme), sızıntı korumaları, HOLD kuralları."""
import json
import math
import os
import random
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora_claude import gosterge as G        # noqa: E402
from nexora_claude import arastirma as A       # noqa: E402

T0 = 1_765_756_920_000


def _bars(n=200, seed=1, bosluk=()):
    rnd, c, out, t = random.Random(seed), 100.0, [], T0
    for i in range(n):
        t += 60_000 * (3 if i in bosluk else 1)
        o = c
        c = c * math.exp(rnd.gauss(0, 0.001))
        v = rnd.uniform(5, 50)
        out.append(dict(t=t, open=o, high=max(o, c), low=min(o, c), close=c, volume=v, buy_volume=v * rnd.random()))
    return out


def test_onek_gelecegi_gormez():
    b = _bars(150)
    tam = G.ozellikler(b)
    for k in (70, 100, 149):
        assert G.ozellikler(b[: k + 1])[-1] == tam[k]


def test_isinma_ve_uzun_bosluk_sifirlar():
    f = G.ozellikler(_bars(130, bosluk=()))
    assert all(x is None for x in f[: G.WARMUP - 1]) and f[G.WARMUP - 1] is not None
    b = _bars(130)
    b[100:] = [dict(x, t=x["t"] + 10 * 60_000) for x in b[100:]]          # 11 dk boşluk
    f = G.ozellikler(b)
    assert f[100] is None and f[99] is not None
    kisa = G.ozellikler(_bars(130, bosluk=(80,)))                          # 3 dk boşluk: devam
    assert kisa[80] is not None


def test_ozellik_kumesi_ve_sinirlar():
    f = G.ozellikler(_bars(100))[-1]
    assert set(f) == set(G.FEATURES)
    assert all(-5 <= v <= 5 for v in f.values())
    assert not set(G.OPTIONAL_UNTRAINED) & set(G.FEATURES)                # OB/spread uydurulmaz


def _model(status="APPROVED", n_bin=10_000, h="1"):
    cell = dict(status=status, coef=[0.0] * len(G.FEATURES), intercept=0.0, mu=[0.0] * len(G.FEATURES),
                sd=[1.0] * len(G.FEATURES), platt_a=1.0, platt_b=3.0, cal_bins=[[0.5, 1.0, n_bin, 0]],
                mean_abs_ret_bps=20.0, cost_bps=9.0)
    m = dict(schema="nexora.nxi.model.v1", features=list(G.FEATURES), cells={f"BTC|{h}": cell})
    m["sha256"] = G.model_hash(m)
    return m


def test_model_hash_kurcalama():
    m = _model()
    m["cells"]["BTC|1"]["intercept"] = 5.0
    with pytest.raises(ValueError):
        G.NexoraGosterge(m)


def test_karar_kurallari():
    b = _bars(100)
    now = b[-1]["t"] + 60_000
    g = G.NexoraGosterge(_model())
    k = g.karar("BTC", 1, b, now)
    assert k["decision"] == "LONG" and k["p_lower"] > G.BREAKEVEN and k["orders_enabled"] is False
    assert G.NexoraGosterge(_model(n_bin=5)).karar("BTC", 1, b, now)["decision"] == "HOLD"   # belirsizlik
    assert G.NexoraGosterge(_model("REJECTED_GATE")).karar("BTC", 1, b, now)["reason"] == "CELL_NOT_APPROVED"
    assert g.karar("ETH", 1, b, now)["reason"] == "CELL_UNKNOWN"
    assert g.karar("BTC", 1, b, now + 10 * 60_000)["reason"] == "DATA_STALE"
    assert g.karar("BTC", 1, b[:30], b[29]["t"] + 60_000)["reason"] == "WARMUP_OR_GAP"
    hl = G.NexoraGosterge(_model(h="15"))
    assert hl.karar("BTC", 15, b, now)["reason"] == "FUNDING_UNKNOWN"
    assert hl.karar("BTC", 15, b, now, funding_known=True)["decision"] == "LONG"


def _csv(tmp_path, tarih):
    bars = tmp_path / "bars.csv"
    bars.write_text("asset,date_utc,tf,t,open,high,low,close,volume,buy_volume,inner_ambiguity\n"
                    f"BTC,{tarih},1,{T0},1,1,1,1,1,1,0\n")
    votes = tmp_path / "votes.csv"
    votes.write_text(f"asset,date_utc,tf,t,streak,available,ema_9_21\nBTC,{tarih},1,{T0},0,1,1\n")
    return str(bars), str(votes)


def test_ambargo_verisi_reddedilir(tmp_path):
    b, v = _csv(tmp_path, "2026-12-12")
    with pytest.raises(A.SizintiHatasi):
        A.yukle(b, v, A.DEFAULT_SPLIT)


def test_bolmeler_kronolojik_ve_ayrik(tmp_path):
    b, v = _csv(tmp_path, "2026-01-07")
    with pytest.raises(A.SizintiHatasi):
        A.yukle(b, v, dict(fit=["2026-05-01"], val=["2026-04-01"], test=["2026-06-01"]))
    with pytest.raises(A.SizintiHatasi):
        A.yukle(b, v, dict(fit=["2026-01-01"], val=["2026-01-01"], test=["2026-06-01"]))


def test_wilson_ve_ece():
    assert A.wilson_alt(0, 0) == 0.0
    lo = A.wilson_alt(60, 100)
    assert 0.50 < lo < 0.60
    import numpy as np
    p = np.array([0.9] * 10)
    y = np.array([1] * 9 + [0])
    assert A.ece(p, y) == pytest.approx(0.0, abs=1e-9)


GERCEK = os.environ.get("NEXORA_TOPLU_EVIDENCE")


@pytest.mark.skipif(not GERCEK, reason="geliştirme arşivi yolu verilmedi")
def test_gercek_arsiv_hatti(tmp_path):
    kat = os.path.join(os.path.dirname(__file__), "..", "nexora_claude", "veri", "kart_katalogu.json")
    oz = A.calistir(os.path.join(GERCEK, "bars.csv"), os.path.join(GERCEK, "multi_tf_votes.csv.gz"), kat, str(tmp_path))
    assert oz["profiles"] == 27 and oz["cards"] == 105 and oz["embargo_respected"]
    m = json.load(open(tmp_path / "nxi_model.json"))
    G.NexoraGosterge(m)                                                      # hash doğrulanır
    for k, c in m["cells"].items():
        if int(k.split("|")[1]) not in (1, 3, 5):
            assert c["status"] != "APPROVED"                                  # HL funding yok → asla onay
