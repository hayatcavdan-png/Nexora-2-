"""V21 V20-03 / I21-01: etiket zaman zinciri, split-edge purge, gap, date_utc uyumu, eksik ≠ nötr.
Yalnız sentetik mumlar; mühürlü veri yok, eğitim yok, model/eşik değişmez."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora_claude import arastirma as A          # noqa: E402

T0 = 1_780_000_000_000 - (1_780_000_000_000 % 86_400_000)      # UTC gün başı (2026)


def mumlar(n=300, asset="ETH", t0=T0, eksik=(), seed=1):
    r = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(r.normal(0, 1e-3, n)))
    o = np.concatenate([[100.0], c[:-1]]) * (1 + r.normal(0, 2e-4, n))
    t = t0 + np.arange(n) * 60_000
    d = pd.DataFrame(dict(asset=asset, tf=1, t=t, open=o, high=np.maximum(o, c) * 1.0005, low=np.minimum(o, c) * 0.9995,
                          close=c, volume=10.0, buy_volume=5.0))
    d["date_utc"] = pd.to_datetime(d.t, unit="ms", utc=True).dt.strftime("%Y-%m-%d")
    return d[~d.index.isin(eksik)].reset_index(drop=True)


def gun(ms):
    return pd.to_datetime(ms, unit="ms", utc=True).strftime("%Y-%m-%d")


def test_date_utc_uyumsuzlugu_reddedilir():
    d = mumlar(10)
    A.zaman_tutarliligi(d)
    d.loc[3, "date_utc"] = "2026-01-01"
    with pytest.raises(A.SizintiHatasi):
        A.zaman_tutarliligi(d)


def test_giris_sonraki_mum_acilisi_cikis_h_kapanisi():
    d = mumlar(50)
    e = A.etiketle(d)
    i, h = 10, 5
    beklenen = (d.close[i + h] / d.open[i + 1] - 1) * 1e4
    assert e.loc[i, f"ret_{h}"] == pytest.approx(beklenen)
    assert e.loc[i, f"ret_{h}"] != pytest.approx((d.close[i + h] / d.close[i] - 1) * 1e4)   # karar fiyatı değil


def test_gelecek_mutasyonu_ozellikleri_degistirmez():
    d = mumlar(200)
    a = A.etiketle(d)
    d2 = d.copy()
    d2.loc[150:, ["open", "high", "low", "close"]] *= 3.0                 # gelecek bozuldu
    b = A.etiketle(d2)
    ozl = list(A.G.FEATURES)
    pd.testing.assert_frame_equal(a.loc[:149, ozl], b.loc[:149, ozl])     # ≤149 özellikleri aynı
    assert a.loc[146, "ret_5"] != b.loc[146, "ret_5"]                      # çıkış 151 mutasyonlu: etiket değişir
    pd.testing.assert_series_equal(a.loc[:144, "ret_5"], b.loc[:144, "ret_5"])   # ≤149'da biten etiket aynı


def test_gap_etiketi_yok_sifir_degil():
    d = mumlar(60, eksik=(30,))                                            # 30. dakika yok
    e = A.etiketle(d).set_index("t")
    t = lambda k: T0 + k * 60_000
    assert np.isnan(e.loc[t(27), "ret_3"])                                 # yol 28..30: gap
    assert np.isnan(e.loc[t(29), "ret_1"])                                 # giriş mumu (30) yok
    assert not np.isnan(e.loc[t(31), "ret_3"])


def test_split_edge_purge():
    d = mumlar(2 * 1440 + 10)                                              # iki gün
    e = A.etiketle(d)
    g1, g2 = gun(T0), gun(T0 + 86_400_000)
    split = {"fit": [g1], "val": [g2], "test": []}
    e["split"] = A.bolme(e, split)
    p = A.purge(e, split)
    son_fit = T0 + 1439 * 60_000
    satir = lambda t: p.index[p.t == t][0]
    assert np.isnan(p.loc[satir(son_fit - 4 * 60_000), "ret_5"])           # hedef val gününde → silindi
    assert not np.isnan(p.loc[satir(son_fit - 6 * 60_000), "ret_5"])       # tamamen fit içinde
    assert not np.isnan(p.loc[satir(T0 + 86_400_000 + 60_000), "ret_5"])   # val içinde
    assert not np.isnan(e.loc[satir(son_fit - 4 * 60_000), "ret_5"])       # girdi değişmedi (kopya)
    for h in A.HORIZONS:
        ok = p[f"ret_{h}"].notna()
        hedef = pd.to_datetime(p.t[ok] + (h + 1) * 60_000 - 1, unit="ms", utc=True).dt.strftime("%Y-%m-%d")
        assert (hedef.map({g1: "fit", g2: "val"}).values == p.split[ok].values).all()


def test_eksik_notr_sayilmaz_korelasyonda():
    n = 400
    r = np.random.default_rng(3)
    x = r.normal(size=n)
    b = x + r.normal(scale=0.01, size=n)
    b[::2] = np.nan                                                        # B'nin yarısı eksik
    vm = pd.DataFrame({"A": x, "B": b})
    eski = vm.fillna(0).corr().loc["A", "B"]                               # eski davranış: eksik=0 → zayıflar
    yeni = vm.corr(min_periods=A.MIN_PAIR_N).loc["A", "B"]
    assert yeni > 0.99 and eski < 0.8


def test_az_ortak_gozlem_iliski_bilinmiyor():
    vm = pd.DataFrame({"A": [1.0, 2, 3, np.nan, np.nan], "B": [np.nan, np.nan, 1.0, 2, 3]})
    assert np.isnan(vm.corr(min_periods=A.MIN_PAIR_N).loc["A", "B"])


def test_ambargo_reddedilir(tmp_path):
    d = mumlar(5)
    d.loc[0, "date_utc"] = A.EMBARGO_START
    d.to_csv(tmp_path / "b.csv", index=False)
    d.assign(card1=1.0).to_csv(tmp_path / "v.csv", index=False)
    with pytest.raises(A.SizintiHatasi):
        A.yukle(str(tmp_path / "b.csv"), str(tmp_path / "v.csv"), A.DEFAULT_SPLIT)


def test_profil_secimi_kapsama_maskesiyle_calisir():
    d = mumlar(3 * 1440)
    e = A.etiketle(d)
    gunler = sorted(e.date_utc.unique())
    split = {"fit": [gunler[0]], "val": [gunler[1]], "test": [gunler[2]]}
    e["split"] = A.bolme(e, split)
    e = A.purge(e, split)
    r = np.random.default_rng(5)
    e["cluster_0"] = r.normal(size=len(e))
    e.loc[e.index % 3 == 0, "cluster_0"] = np.nan                          # kapsama %67
    ps, cells = A.profil_secimi(e, ["cluster_0"])
    assert len(ps) == len(A.HORIZONS) and set(ps.columns) >= {"selected", "status"}
    assert "val_logloss_POOL" in ps.columns or (ps.status == "INSUFFICIENT_DATA").all()
