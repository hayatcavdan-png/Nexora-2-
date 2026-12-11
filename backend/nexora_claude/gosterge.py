"""NEXORA özgün indikatörü (NXI) — nedensel özellikler + dondurulmuş model çıkarımı.

Codex arayüzü:  NexoraGosterge(model_json).karar(asset, horizon_min, bars, now_ms, obi=None, spread_bps=None,
                                                funding_known=False) -> dict
Yalnız KAPANMIŞ 1 dk mumlar kullanılır (eksik dakika doldurulmaz; pencereler "son N mevcut mum"); t anındaki özellik yalnız t ve öncesine bakar (önek testi).
Emir defteri (obi) ve spread arşivde YOK: eğitimde kullanılmadı, uydurulmaz. Model bu özelliklerle
eğitilmediyse çıkarımda yok sayılır ve kartta `ob_used=false` yazar.

Formüller (σ30: son 30 log-getirinin RMS'i, en az 1e-6):
  er10      = |c_t − c_{t−10}| / Σ_{9}|Δc|                         (Kaufman verim oranı)
  kama_t    = kama_{t−1} + (er·(2/3−2/31)+2/31)²·(c_t − kama_{t−1})
  trend     = ln(kama_t/kama_{t−3}) / σ30                         (adaptif trend, oynaklıkla normalize)
  mom5      = ln(c_t/c_{t−5}) / (σ30·√5);  dmom = mom5_t − mom5_{t−3}
  taker     = EMA5(2·buy/vol − 1)                                  (taker baskısı)
  cvd10     = Σ10(2·buy − vol) / Σ10 vol                           (CVD eğimi)
  vol_z     = ln(σ30/σ60)                                          (oynaklık rejimi)
  mtf15     = ln(c_t/c_{t−15})/(σ30·√15);  mtf60 = ln(c_t/c_{t−60})/(σ60·√60)
  mtf_agree = (sgn mom5 + sgn mtf15 + sgn mtf60)/3
  rejim     : TREND er10>0.4 · RANGE er10<0.2 · HIVOL vol_z>0.25 (göstergeler 0/1)
  etkileşim : trend·TREND, mom5·RANGE, taker·HIVOL                  (rejim ağırlıkları modelde öğrenilir)
Olasılık: p = σ(b + Σ w·z), z=(x−μ)/s (μ,s yalnız FIT); Platt kalibrasyonu yalnız VAL; belirsizlik:
kalibrasyon kovası sayısı n ile Wilson alt/üst sınırı. Scalping kararı alt sınır > 1/1.85 ise.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Optional, Sequence

BREAKEVEN = 1 / 1.85
WARMUP = 61
MAX_GAP_MS = 300_000      # >5 dk boşlukta durum sıfırlanır; kısa boşluklar uydurma mumla DOLDURULMAZ
FEATURES = ("trend", "er10", "mom5", "dmom", "taker", "cvd10", "vol_z", "mtf15", "mtf60", "mtf_agree",
            "rg_trend", "rg_range", "rg_hivol", "trend_x_trend", "mom_x_range", "taker_x_hivol")
OPTIONAL_UNTRAINED = ("obi", "spread_bps")
Z95 = 1.959963984540054


def _clip(x: float, a: float = -5.0, b: float = 5.0) -> float:
    return a if x < a else b if x > b else x


def _sgn(x: float) -> int:
    return (x > 0) - (x < 0)


def ozellikler(bars: Sequence[dict]) -> list:
    """Her mum için özellik sözlüğü veya None (ısınma / boşluk sonrası). Boşlukta durum sıfırlanır."""
    out, seg = [], []
    kama = ema_t = None
    mom_hist: list = []
    for i, b in enumerate(bars):
        if seg and not 0 < b["t"] - seg[-1]["t"] <= MAX_GAP_MS:
            seg, kama, ema_t, mom_hist = [], None, None, []
        seg.append(b)
        c = float(b["close"])
        v = float(b["volume"])
        tk = (2 * float(b["buy_volume"]) / v - 1) if v > 0 else 0.0
        ema_t = tk if ema_t is None else ema_t + (2 / 6) * (tk - ema_t)
        n = len(seg)
        if n >= 11:
            ch = abs(c - float(seg[-11]["close"]))
            yol = sum(abs(float(seg[-k]["close"]) - float(seg[-k - 1]["close"])) for k in range(1, 11))
            er = ch / yol if yol > 0 else 0.0
        else:
            er = 0.0
        sc = (er * (2 / 3 - 2 / 31) + 2 / 31) ** 2
        kama = c if kama is None else kama + sc * (c - kama)
        seg[-1] = dict(b, _kama=kama)
        if n < WARMUP:
            mom_hist.append(None)
            out.append(None)
            continue
        cl = [float(x["close"]) for x in seg[-61:]]
        r = [math.log(cl[k] / cl[k - 1]) for k in range(1, 61)]
        s30 = max(math.sqrt(sum(x * x for x in r[-30:]) / 30), 1e-6)
        s60 = max(math.sqrt(sum(x * x for x in r) / 60), 1e-6)
        k3 = seg[-4]["_kama"]
        trend = math.log(kama / k3) / s30 if k3 and k3 > 0 else 0.0
        mom5 = math.log(c / cl[-6]) / (s30 * math.sqrt(5))
        prev = mom_hist[-3] if len(mom_hist) >= 3 and mom_hist[-3] is not None else None
        dmom = mom5 - prev if prev is not None else 0.0
        mom_hist.append(mom5)
        sv = sum(float(x["volume"]) for x in seg[-10:])
        cvd = sum(2 * float(x["buy_volume"]) - float(x["volume"]) for x in seg[-10:]) / sv if sv > 0 else 0.0
        vol_z = math.log(s30 / s60)
        mtf15 = math.log(c / cl[-16]) / (s30 * math.sqrt(15))
        mtf60 = math.log(c / cl[0]) / (s60 * math.sqrt(60))
        rg_t, rg_r, rg_h = float(er > 0.4), float(er < 0.2), float(vol_z > 0.25)
        f = dict(trend=trend, er10=er, mom5=mom5, dmom=dmom, taker=ema_t, cvd10=cvd, vol_z=vol_z, mtf15=mtf15,
                 mtf60=mtf60, mtf_agree=(_sgn(mom5) + _sgn(mtf15) + _sgn(mtf60)) / 3, rg_trend=rg_t,
                 rg_range=rg_r, rg_hivol=rg_h)
        f["trend_x_trend"], f["mom_x_range"], f["taker_x_hivol"] = trend * rg_t, mom5 * rg_r, ema_t * rg_h
        out.append({k: _clip(float(x)) for k, x in f.items()})
    return out


def rejim_adi(f: dict) -> str:
    if f["rg_hivol"]:
        return "HIGH_VOL"
    return "TREND" if f["rg_trend"] else "RANGE" if f["rg_range"] else "MIXED"


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x)) if x >= 0 else math.exp(x) / (1 + math.exp(x))


def wilson_sinir(p: float, n: float, z: float = Z95) -> tuple:
    if n <= 0:
        return 0.0, 1.0
    d = 1 + z * z / n
    m = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, m - h), min(1.0, m + h)


def model_hash(model: dict) -> str:
    gov = {k: v for k, v in model.items() if k != "sha256"}
    return hashlib.sha256(json.dumps(gov, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class NexoraGosterge:
    """Dondurulmuş NXI modeli. Hücre (asset|horizon) APPROVED değilse karar HOLD'dur."""

    def __init__(self, model: dict):
        if model.get("schema") != "nexora.nxi.model.v1":
            raise ValueError("model şeması tanınmadı")
        if model.get("sha256") != model_hash(model):
            raise ValueError("model hash uyuşmuyor")
        self.m, self.hash = model, model["sha256"]

    def olasilik(self, cell: dict, f: dict) -> float:
        z = sum(w * ((f[k] - mu) / sd) for k, w, mu, sd in zip(self.m["features"], cell["coef"], cell["mu"], cell["sd"]))
        p = sigmoid(cell["intercept"] + z)
        lg = math.log(max(p, 1e-9) / max(1 - p, 1e-9))
        return sigmoid(cell["platt_a"] * lg + cell["platt_b"])

    def karar(self, asset: str, horizon_min: int, bars: Sequence[dict], now_ms: int, obi: Optional[float] = None,
              spread_bps: Optional[float] = None, funding_known: bool = False) -> dict:
        base = {"schema": "nexora.nxi.decision.v1", "asset": asset, "horizon_min": horizon_min, "model_hash": self.hash,
                "decision": "HOLD", "p_up": None, "p_win": None, "p_lower": None, "p_upper": None, "regime": None,
                "ob_used": False, "orders_enabled": False, "financial_approval": False}
        cell = self.m["cells"].get(f"{asset}|{horizon_min}")
        if not cell or cell.get("status") != "APPROVED":
            return base | {"reason": "CELL_NOT_APPROVED" if cell else "CELL_UNKNOWN"}
        if not bars or now_ms - (bars[-1]["t"] + 60_000) > 120_000:
            return base | {"reason": "DATA_STALE"}
        fs = ozellikler(bars[-(WARMUP + 5):])
        f = fs[-1] if fs else None
        if f is None:
            return base | {"reason": "WARMUP_OR_GAP"}
        p = self.olasilik(cell, f)
        yon = "LONG" if p >= 0.5 else "SHORT"
        pw = max(p, 1 - p)
        n = next((b[2] for b in cell["cal_bins"] if b[0] <= pw <= b[1]), 0)
        lo, hi = wilson_sinir(pw, n)
        out = base | {"p_up": p, "p_win": pw, "p_lower": lo, "p_upper": hi, "regime": rejim_adi(f),
                      "uncertainty": hi - lo, "direction": yon}
        if horizon_min in (1, 3, 5):
            return out | ({"decision": yon, "reason": "LOWER_BOUND_ABOVE_BREAKEVEN"} if lo > BREAKEVEN
                          else {"reason": "BELOW_BREAKEVEN"})
        if not funding_known:
            return out | {"reason": "FUNDING_UNKNOWN"}
        edge = (2 * lo - 1) * cell.get("mean_abs_ret_bps", 0.0) - cell.get("cost_bps", float("inf"))
        return out | ({"decision": yon, "reason": "NET_EDGE_POSITIVE", "edge_bps": edge} if edge > 0
                      else {"reason": "NET_EDGE_NOT_POSITIVE", "edge_bps": edge})
