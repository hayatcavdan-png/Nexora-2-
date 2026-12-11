"""NEXORA CLAUDE araştırma hattı (YALNIZ GELİŞTİRME VERİSİ; üretim yolunda çağrılmaz).

Kullanım:  python -m nexora_claude.arastirma BARS.csv VOTES.csv.gz KATALOG.json CIKTI_DIZINI

Adımlar
  1. Sızıntı korumaları: 2026-12-11 ve sonrası tarih → durdur. Gün bazlı kronolojik FIT/VAL/TEST ayrımı
     (önceki TOPLU araştırmasıyla aynı günler). Etiket ufku gün içinde kalır; günler bitişik değil.
     Örtüşmeyen örnekleme: yalnız (t/60s) mod h == 0 olan mumlar → bağımsıza yakın n.
  2. 105 kart: FIT üzerinde kapsama, hücre bazlı isabet (+ Wilson), oy korelasyonu, |ρ| kümeleri
     (ortalama bağlantı, mesafe 1−|ρ| ≤ 0.2), küme temsilcisi, PASİF/REDUNDANT havuz.
  3. Parametre/yön optimizasyonu: her (coin, vade, LONG/SHORT) için temsilci kartların yönelimi
     (trend +1 / karşıt −1) FIT'te seçilir, VAL'de aynı ayarla ölçülür.
  4. Hücre (coin×vade = 27 profil) adayları: NXI (özgün indikatör), POOL (küme oyları), BASELINE (sabit oran).
     L2-C seçimi ve Platt kalibrasyonu VAL; TEST yalnız bir kez raporlanır.
  5. Onay kapısı (Scalping): TEST karar sayısı ≥ 100, karar isabeti Wilson alt sınırı > 1/1.85, ECE ≤ 0.05.
     Hyperliquid: funding ve BBO arşivde yok → RESEARCH_ONLY (asla APPROVED değil). Aksi halde HOLD.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys

import numpy as np
import pandas as pd
from sklearn.cluster import AgglomerativeClustering
from sklearn.linear_model import LogisticRegression

from . import gosterge as G

HORIZONS = (1, 3, 5, 15, 30, 60, 120, 180, 240)
SCALP_H = (1, 3, 5)
EMBARGO_START = "2026-12-11"
DEFAULT_SPLIT = {
    "fit": ["2025-12-15", "2025-12-27", "2026-01-07", "2026-01-19", "2026-01-30", "2026-04-25", "2026-05-07", "2026-05-18"],
    "val": ["2026-05-30", "2026-07-11", "2026-07-22"],
    "test": ["2026-10-03", "2026-10-14", "2026-11-06"],
}
C_GRID = (0.01, 0.1, 1.0)
CAL_EDGES = (0.5, 0.55, 0.6, 0.65, 0.7, 1.0)
MIN_N = {"fit": 300, "val": 100, "test": 100}
HL_FEE_BPS_ROUNDTRIP = 9.0          # varsayım: 2 × 4.5 bps taker; spread/funding ayrıca bilinmiyor
CLUSTER_DIST = 0.2
MIN_PAIR_N = 30                      # korelasyon için ortak (eksiksiz) gözlem alt sınırı
MIN_POOL_COVERAGE = 0.5              # POOL girdilerinin bu oranından azı varsa karar WAIT (eksik ≠ nötr)


class SizintiHatasi(RuntimeError):
    pass


def sha256_dosya(yol: str) -> str:
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def wilson_alt(k: float, n: float) -> float:
    return G.wilson_sinir(k / n, n)[0] if n > 0 else 0.0


def ece(p: np.ndarray, y: np.ndarray, bins: int = 10) -> float:
    if len(p) == 0:
        return float("nan")
    idx = np.minimum((p * bins).astype(int), bins - 1)
    tot = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            tot += m.mean() * abs(p[m].mean() - y[m].mean())
    return float(tot)


def logloss(p: np.ndarray, y: np.ndarray) -> float:
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())


# ------------------------------------------------------------------ veri
def yukle(bars_yol: str, votes_yol: str, split: dict) -> tuple:
    bars = pd.read_csv(bars_yol)
    votes = pd.read_csv(votes_yol)
    for ad, d in (("bars", bars), ("votes", votes)):
        if (d["date_utc"] >= EMBARGO_START).any():
            raise SizintiHatasi(f"{ad}: {EMBARGO_START} sonrası ayrılmış veri — kullanılamaz")
    gunler = [g for k in ("fit", "val", "test") for g in split[k]]
    if len(set(gunler)) != len(gunler):
        raise SizintiHatasi("aynı gün birden çok bölmede")
    if max(split["fit"]) >= min(split["val"]) or max(split["val"]) >= min(split["test"]):
        raise SizintiHatasi("bölmeler kronolojik değil")
    zaman_tutarliligi(bars)
    b1 = bars[bars.tf == 1].sort_values(["asset", "t"]).reset_index(drop=True)
    v1 = votes[votes.tf == 1].drop(columns=["tf", "streak", "available"], errors="ignore")
    return b1, v1


def zaman_tutarliligi(d: pd.DataFrame) -> None:
    """V21 V20-03: date_utc, t'nin (mum açılış, ms) UTC tarihi olmalı; uyuşmazlık sahte tarih/sızıntı demektir."""
    if d.empty:
        return
    gercek = pd.to_datetime(d["t"], unit="ms", utc=True).dt.strftime("%Y-%m-%d")
    bozuk = (gercek.values != d["date_utc"].astype(str).values)
    if bozuk.any():
        raise SizintiHatasi(f"date_utc ile timestamp uyuşmuyor: {int(bozuk.sum())} satır")


def etiketle(b1: pd.DataFrame) -> pd.DataFrame:
    """Etiket sözleşmesi (V21 V20-03):
    - karar: t mumunun KAPANIŞI (t+1 dk'da kullanılabilir); özellikler yalnız ≤ t kapalı mumlardan
    - giriş: t+1 dk mumunun AÇILIŞI (karardan sonra mümkün ilk dolum)
    - çıkış: t+h dk mumunun kapanışı (h dk tutma); etiket t+(h+1) dk'da kullanılabilir
    - aradaki h mumdan biri eksikse (gap) etiket YOK (NaN) — sıfır/nötr değildir."""
    out = []
    for asset, d in b1.groupby("asset", sort=True):
        d = d.sort_values("t").reset_index(drop=True)
        ts = d.t.values.astype("int64")
        acilis = dict(zip(ts.tolist(), d.open.values.tolist()))
        kapanis = dict(zip(ts.tolist(), d.close.values.tolist()))
        var = set(ts.tolist())
        feats = G.ozellikler(d[["t", "open", "high", "low", "close", "volume", "buy_volume"]].to_dict("records"))
        fdf = pd.DataFrame([f if f else {} for f in feats], columns=list(G.FEATURES))
        dakika = ts // 60_000
        for h in HORIZONS:
            # [t+1, t+h] aralığındaki tüm dakikalar mevcut mu? (sıralı benzersiz dakikalarda konum farkı)
            sira = pd.Series(np.arange(len(ts)), index=dakika)
            ret = []
            for i, t in enumerate(ts.tolist()):
                g, x = acilis.get(t + 60_000), kapanis.get(t + h * 60_000)
                if g is None or x is None or g <= 0:
                    ret.append(np.nan)
                    continue
                j = sira.get(dakika[i] + h)
                ret.append((x / g - 1) * 1e4 if j is not None and j - i == h else np.nan)
            fdf[f"ret_{h}"] = ret
        fdf["asset"], fdf["t"], fdf["date_utc"] = asset, d.t.values, d.date_utc.values
        out.append(fdf)
    return pd.concat(out, ignore_index=True)


def bolme(df: pd.DataFrame, split: dict) -> pd.Series:
    m = pd.Series("drop", index=df.index)
    for k in ("fit", "val", "test"):
        m[df.date_utc.isin(split[k])] = k
    return m


def purge(df: pd.DataFrame, split: dict) -> pd.DataFrame:
    """Hedef (etiketin kullanılabilir olduğu an, t+(h+1) dk) girişle AYNI bölmede değilse etiket silinir:
    bitişik bölmeler arasında etiket sızıntısı olmaz. Yeni kopya döner."""
    gun_bolme = {g: k for k in ("fit", "val", "test") for g in split[k]}
    out = df.copy()
    for h in HORIZONS:
        son = pd.to_datetime(out.t.astype("int64") + (h + 1) * 60_000 - 1, unit="ms", utc=True).dt.strftime("%Y-%m-%d")
        hedef = son.map(lambda g: gun_bolme.get(g, "drop"))
        out.loc[(hedef.values != out.split.values) | (out.split.values == "drop"), f"ret_{h}"] = np.nan
    return out


# ------------------------------------------------------------------ kart havuzu
def kart_analizi(df: pd.DataFrame, cards: list, katalog: dict) -> tuple:
    fit = df[df.split == "fit"]
    vm = fit[cards].astype(float)
    cov = vm.notna().mean()
    # V21 I21-01: eksik ≠ nötr. Korelasyon yalnız iki kartın da mevcut olduğu satırlarda (pairwise);
    # yetersiz ortak gözlem → ilişki bilinmiyor (0 = bağımsız varsayımı, kümelemeye zorla katılmaz)
    corr = vm.corr(min_periods=MIN_PAIR_N).fillna(0).values
    np.fill_diagonal(corr, 1.0)
    sabit = (vm.std(skipna=True).fillna(0).values == 0)
    dist = np.clip(1 - np.abs(corr), 0, 1)
    lab = AgglomerativeClustering(n_clusters=None, metric="precomputed", linkage="average",
                                  distance_threshold=CLUSTER_DIST).fit(dist).labels_
    satir = []
    for i, k in enumerate(cards):
        edges, best_lo = [], 0.0
        for asset in sorted(df.asset.unique()):
            for h in HORIZONS:
                r = fit[(fit.asset == asset) & (fit.t // 60_000 % h == 0)]
                v, y = r[k].values.astype(float), r[f"ret_{h}"].values
                m = ~np.isnan(v) & (v != 0) & ~np.isnan(y) & (y != 0)
                n = int(m.sum())
                if n < 30:
                    continue
                hit = int((np.sign(v[m]) == np.sign(y[m])).sum())
                rate = hit / n
                edges.append(abs(rate - 0.5))
                best_lo = max(best_lo, wilson_alt(max(hit, n - hit), n))
        kat = katalog.get(k, {})
        satir.append(dict(card=k, name=kat.get("name"), family=kat.get("family"), data=kat.get("data"),
                          coverage_fit=round(float(cov[k]), 4), cluster=int(lab[i]), constant_fit=bool(sabit[i]),
                          mean_abs_edge=round(float(np.mean(edges)), 5) if edges else None,
                          best_wilson_low=round(best_lo, 5), cells_n30=len(edges)))
    kr = pd.DataFrame(satir)
    kr["score"] = kr.coverage_fit * kr.mean_abs_edge.fillna(0)
    rep = kr.sort_values(["cluster", "score"], ascending=[True, False]).groupby("cluster").head(1).card.tolist()

    def durum(r):
        if r.coverage_fit == 0:
            return "NO_DATA"
        if r.constant_fit or r.coverage_fit < 0.5 or r.best_wilson_low <= 0.5:
            return "PASSIVE"
        return "ACTIVE_REP" if r.card in rep else "REDUNDANT"
    kr["status"] = kr.apply(durum, axis=1)
    kumeler = {}
    for c, g in kr.groupby("cluster"):
        kumeler[int(c)] = dict(members=g.card.tolist(), families=sorted(set(map(str, g.family))),
                               representative=g.sort_values("score", ascending=False).card.iloc[0])
    return kr, kumeler, corr


def yon_optimizasyonu(df: pd.DataFrame, reps: list) -> pd.DataFrame:
    """(coin, vade, LONG/SHORT) × temsilci kart: yönelim FIT'te seçilir, VAL'de aynı ayarla ölçülür."""
    rows = []
    for asset in sorted(df.asset.unique()):
        for h in HORIZONS:
            d = df[(df.asset == asset) & (df.t // 60_000 % h == 0) & df[f"ret_{h}"].notna() & (df[f"ret_{h}"] != 0)]
            for k in reps:
                for yon, s_hedef in (("LONG", 1), ("SHORT", -1)):
                    best = None
                    for o in (1, -1):
                        f = d[d.split == "fit"]
                        m = (o * f[k] == s_hedef)
                        n = int(m.sum())
                        if n < 30:
                            continue
                        hit = int((np.sign(f.loc[m, f"ret_{h}"]) == s_hedef).sum())
                        lo = wilson_alt(hit, n)
                        if best is None or lo > best[3]:
                            best = (o, n, hit / n, lo)
                    if best is None:
                        continue
                    v = d[d.split == "val"]
                    mv = (best[0] * v[k] == s_hedef)
                    nv = int(mv.sum())
                    pv = float((np.sign(v.loc[mv, f"ret_{h}"]) == s_hedef).mean()) if nv else None
                    rows.append(dict(asset=asset, horizon=h, direction=yon, card=k, orientation=best[0],
                                     fit_n=best[1], fit_precision=round(best[2], 4), fit_wilson_low=round(best[3], 4),
                                     val_n=nv, val_precision=None if pv is None else round(pv, 4)))
    t = pd.DataFrame(rows)
    if t.empty:
        return t
    return (t.sort_values("fit_wilson_low", ascending=False)
             .groupby(["asset", "horizon", "direction"]).head(5).sort_values(["asset", "horizon", "direction"]))


# ------------------------------------------------------------------ hücre modelleri
def _platt(p: np.ndarray, y: np.ndarray) -> tuple:
    lg = np.log(np.clip(p, 1e-6, 1 - 1e-6) / np.clip(1 - p, 1e-6, 1))
    m = LogisticRegression(C=1e6, max_iter=1000).fit(lg.reshape(-1, 1), y)
    return float(m.coef_[0][0]), float(m.intercept_[0])


def _uygula_platt(p, a, b):
    lg = np.log(np.clip(p, 1e-6, 1 - 1e-6) / np.clip(1 - p, 1e-6, 1))
    return 1 / (1 + np.exp(-(a * lg + b)))


def _aday(Xf, yf, Xv, yv):
    mu, sd = Xf.mean(0), Xf.std(0)
    sd[sd == 0] = 1.0
    best = None
    for C in C_GRID:
        m = LogisticRegression(C=C, max_iter=2000).fit((Xf - mu) / sd, yf)
        pv = m.predict_proba((Xv - mu) / sd)[:, 1]
        ll = logloss(pv, yv)
        if best is None or ll < best[0]:
            best = (ll, C, m, pv)
    a, b = _platt(best[3], yv)
    return dict(C=best[1], model=best[2], mu=mu, sd=sd, platt_a=a, platt_b=b,
                val_logloss=logloss(_uygula_platt(best[3], a, b), yv))


def _tahmin(c, X):
    return _uygula_platt(c["model"].predict_proba((X - c["mu"]) / c["sd"])[:, 1], c["platt_a"], c["platt_b"])


def _cal_bins(p, y):
    pw = np.maximum(p, 1 - p)
    win = np.where(p >= 0.5, y, 1 - y)
    return [[lo, hi, int(((pw >= lo) & (pw <= hi)).sum()), int(win[(pw >= lo) & (pw <= hi)].sum())]
            for lo, hi in zip(CAL_EDGES[:-1], CAL_EDGES[1:])]


def _kararlar(p, cal):
    pw = np.maximum(p, 1 - p)
    lo = np.array([G.wilson_sinir(x, next((b[2] for b in cal if b[0] <= x <= b[1]), 0))[0] for x in pw])
    return lo > G.BREAKEVEN


def profil_secimi(df: pd.DataFrame, pool_cols: list) -> tuple:
    rows, cells = [], {}
    for asset in sorted(df.asset.unique()):
        for h in HORIZONS:
            d = df[(df.asset == asset) & (df.t // 60_000 % h == 0) & df[f"ret_{h}"].notna() & (df[f"ret_{h}"] != 0)
                   & df[list(G.FEATURES)].notna().all(axis=1)]
            parts = {k: d[d.split == k] for k in ("fit", "val", "test")}
            ns = {k: len(v) for k, v in parts.items()}
            base = dict(asset=asset, horizon=h, n_fit=ns["fit"], n_val=ns["val"], n_test=ns["test"])
            key = f"{asset}|{h}"
            if any(ns[k] < MIN_N[k] for k in ns):
                rows.append(base | dict(selected="HOLD", status="INSUFFICIENT_DATA"))
                cells[key] = dict(status="INSUFFICIENT_DATA")
                continue
            y = {k: (v[f"ret_{h}"].values > 0).astype(int) for k, v in parts.items()}
            br = y["fit"].mean()
            adaylar = {"BASELINE": dict(val_logloss=logloss(np.full(ns["val"], br), y["val"]))}
            Xn = {k: v[list(G.FEATURES)].values.astype(float) for k, v in parts.items()}
            adaylar["NXI"] = _aday(Xn["fit"], y["fit"], Xn["val"], y["val"])
            if pool_cols:
                # eksik değer 0'a çekilir AMA ayrı kapsama maskesiyle (eksik ≠ nötr); kapsaması düşük satır WAIT
                Xp = {k: np.hstack([v[pool_cols].fillna(0).values.astype(float),
                                    v[pool_cols].isna().values.astype(float)]) for k, v in parts.items()}
                pool_kapsam = {k: v[pool_cols].notna().mean(axis=1).values for k, v in parts.items()}
                adaylar["POOL"] = _aday(Xp["fit"], y["fit"], Xp["val"], y["val"])
            sec = min(adaylar, key=lambda k: adaylar[k]["val_logloss"])
            if sec != "BASELINE" and adaylar[sec]["val_logloss"] > adaylar["BASELINE"]["val_logloss"] - 1e-3:
                sec = "BASELINE"
            # TEST: tüm adaylar bir kez raporlanır (seçim VAL'de yapıldı)
            rep = base | {"val_logloss_" + k: round(v["val_logloss"], 5) for k, v in adaylar.items()}
            for k, c in adaylar.items():
                if k == "BASELINE":
                    pt = np.full(ns["test"], br)
                else:
                    pt = _tahmin(c, Xn["test"] if k == "NXI" else Xp["test"])
                rep[f"test_brier_{k}"] = round(float(((pt - y["test"]) ** 2).mean()), 5)
                rep[f"test_ece_{k}"] = round(ece(pt, y["test"]), 5)
            status, extra = "HOLD_BASELINE", {}
            if sec != "BASELINE":
                c = adaylar[sec]
                pv = _tahmin(c, Xn["val"] if sec == "NXI" else Xp["val"])
                cal = _cal_bins(pv, y["val"])
                pt = _tahmin(c, Xn["test"] if sec == "NXI" else Xp["test"])
                dec = _kararlar(pt, cal)
                if sec == "POOL":
                    wait = pool_kapsam["test"] < MIN_POOL_COVERAGE
                    extra["test_wait_low_coverage"] = int((dec & wait).sum())
                    dec = dec & ~wait
                win = np.where(pt >= 0.5, y["test"], 1 - y["test"])[dec]
                nd, wd = int(dec.sum()), int(win.sum())
                lo = wilson_alt(wd, nd)
                ece_t = ece(pt, y["test"])
                rt = parts["test"][f"ret_{h}"].values[dec]
                sgn = np.where(pt[dec] >= 0.5, 1, -1)
                extra = extra | dict(test_decisions=nd, test_win_rate=round(wd / nd, 4) if nd else None,
                             test_wilson_low=round(lo, 4), test_ece_selected=round(ece_t, 4),
                             test_proxy_net_bps_ex_funding=round(float((sgn * rt).mean() - HL_FEE_BPS_ROUNDTRIP), 3) if nd else None)
                if h in SCALP_H:
                    ok = nd >= MIN_N["test"] and lo > G.BREAKEVEN and ece_t <= 0.05
                    status = "APPROVED" if ok else "REJECTED_GATE"
                else:
                    status = "RESEARCH_ONLY_FUNDING_UNKNOWN"
                if sec == "NXI":
                    m = c["model"]
                    cells[key] = dict(status=status, C=c["C"], coef=m.coef_[0].tolist(), intercept=float(m.intercept_[0]),
                                      mu=c["mu"].tolist(), sd=c["sd"].tolist(), platt_a=c["platt_a"], platt_b=c["platt_b"],
                                      cal_bins=cal, mean_abs_ret_bps=float(np.abs(parts["fit"][f"ret_{h}"]).mean()),
                                      cost_bps=HL_FEE_BPS_ROUNDTRIP)
            if key not in cells:
                cells[key] = dict(status=status if sec == "BASELINE" else status + "_" + sec)
            rows.append(rep | extra | dict(selected=sec, status=status))
    return pd.DataFrame(rows), cells


def calistir(bars_yol: str, votes_yol: str, katalog_yol: str, cikti: str, split: dict = DEFAULT_SPLIT) -> dict:
    os.makedirs(cikti, exist_ok=True)
    katalog = {c["card"]: c for c in json.load(open(katalog_yol, encoding="utf-8"))["cards"]}
    b1, v1 = yukle(bars_yol, votes_yol, split)
    cards = [c for c in v1.columns if c in katalog]
    df = etiketle(b1).merge(v1[["asset", "t"] + cards], on=["asset", "t"], how="left", validate="one_to_one")
    df["split"] = bolme(df, split)
    df = purge(df, split)
    kr, kumeler, _ = kart_analizi(df, cards, katalog)
    reps = kr[kr.status == "ACTIVE_REP"].card.tolist()
    yo = yon_optimizasyonu(df, reps)
    pool_cols = []
    for cid, k in kumeler.items():
        uyeler = [m for m in k["members"] if kr.set_index("card").loc[m, "status"] in ("ACTIVE_REP", "REDUNDANT")]
        if uyeler:
            col = f"cluster_{cid}"
            df[col] = df[uyeler].astype(float).mean(axis=1)
            pool_cols.append(col)
    ps, cells = profil_secimi(df, pool_cols)
    model = dict(schema="nexora.nxi.model.v1", features=list(G.FEATURES), split=split, embargo_start=EMBARGO_START,
                 ob_trained=False, data_sha256=sha256_dosya(bars_yol), cells=cells,
                 note="DEVELOPMENT_ONLY; APPROVED yalnız TEST kapısını geçen Scalping hücreleri; HL funding bilinmiyor")
    model["sha256"] = G.model_hash(model)
    json.dump(model, open(os.path.join(cikti, "nxi_model.json"), "w"), indent=1)
    kr.to_csv(os.path.join(cikti, "kart_raporu.csv"), index=False)
    yo.to_csv(os.path.join(cikti, "yon_parametre_optimizasyonu.csv"), index=False)
    ps.to_csv(os.path.join(cikti, "profil_secimi.csv"), index=False)
    json.dump(kumeler, open(os.path.join(cikti, "kume_raporu.json"), "w"), indent=1, ensure_ascii=False)
    ozet = dict(scope="DEVELOPMENT_ONLY", financial_approval=False, orders_enabled=False, embargo_respected=True,
                split=split, rows=int(len(df)), cards=len(cards),
                card_status=kr.status.value_counts().to_dict(), clusters=len(kumeler), active_reps=len(reps),
                families=kr.family.value_counts().to_dict(),
                profiles=len(ps), profile_status=ps.status.value_counts().to_dict(),
                selected=ps.selected.value_counts().to_dict(), approved=int((ps.status == "APPROVED").sum()),
                model_sha256=model["sha256"], bars_sha256=model["data_sha256"], votes_sha256=sha256_dosya(votes_yol),
                orderbook="UNAVAILABLE_IN_ARCHIVE_NOT_FABRICATED", funding="UNAVAILABLE_HL_NEVER_APPROVED")
    json.dump(ozet, open(os.path.join(cikti, "ozet.json"), "w"), indent=1, ensure_ascii=False)
    return ozet


if __name__ == "__main__":
    print(json.dumps(calistir(*sys.argv[1:5]), indent=1, ensure_ascii=False))
