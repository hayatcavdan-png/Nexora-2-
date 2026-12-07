"""Python model_paketi ile LightGBM / XGBoost / sklearn(+Platt) paketleri ve beklenen tahminleri üretir (eksik değer NaN dahil)."""
import hashlib, json, os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "backend"))
import lightgbm, xgboost
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from nexora.v8 import egitim as E, model_paketi as P

d = sys.argv[1]; os.makedirs(d, exist_ok=True)
r = np.random.RandomState(11); X = r.randn(2000, 6); y = (X[:, 0] - 0.7 * X[:, 2] + 0.3 * X[:, 4] ** 2 + r.randn(2000) * 0.8 > 0).astype(int)
Xn = X.copy(); Xn[r.rand(*X.shape) < 0.05] = np.nan
secim = [(k, E.VARSAYILAN[k]) for k, *_ in E.OZELLIKLER][:6]
mods = dict(lgb=lightgbm.LGBMClassifier(n_estimators=200, num_leaves=31, verbose=-1).fit(Xn, y),
            xgb=xgboost.XGBClassifier(n_estimators=200, max_depth=6).fit(Xn, y),
            skl=make_pipeline(StandardScaler(), LogisticRegression()).fit(X, y))
T = r.randn(500, 6) * 1.5; Tn = T.copy(); Tn[r.rand(*T.shape) < 0.1] = np.nan
for ad, m in mods.items():
    p = P.paketle(m, "HL_015", 15, secim, kalibrasyon=dict(platt=[0.9, 0.05]) if ad == "skl" else None)
    yol = os.path.join(d, f"{ad}.nexora-model.json"); P.yaz(p, yol)
    G = T if ad == "skl" else Tn
    with open(os.path.join(d, f"{ad}.beklenen.json"), "w") as f:
        json.dump(dict(X=[[None if v != v else float(v) for v in row] for row in G], p=[float(v) for v in P.tahmin(P.oku(yol), G)],
                       sha=hashlib.sha256(open(yol, "rb").read()).hexdigest(), isinma=p["isinma_bar"]), f)
