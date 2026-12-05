"""Sürümlü, taşınabilir model paketi ("nexora-model/1", JSON) + HAFİF tahmin motoru.

Amaç: ağır eğitim Kaggle'da (4 CPU / 30 GiB); üretim sunucusu ve Android yalnız bu JSON'u okur. Paket kütüphane nesnesi, pickle
veya Python modülü İÇERMEZ (yalnız sayılar ve dizgiler) → "cannot pickle module" sınıfı hatalar ve keyfi kod yükleme imkânsız.

İçerik: profil, mum_dk, tahmin ufku, gösterge kodları + parametreleri + ölçülmüş ısınma, özellik sırası, model:
  lojistik     : ölçekleyici (ortalama, ölçek) + katsayı + kesişim (scikit-learn StandardScaler+LogisticRegression'dan)
  agac_toplami : düğüm dizileri [özellik, eşik, sol, sağ, eksik_sol, yaprak] + taban marj (LightGBM dump_model / XGBoost JSON)
kalibrasyon (Platt a,b), karar eşiği, eğitim/veri bilgisi, SHA-256 (gövde üzerinden).
Hafif motor yalnız NumPy + json kullanır; dosya boyutu ve ağaç/düğüm sayısı sınırlıdır; bellek sınırı alt süreçte RLIMIT_AS ile
uygulanabilir (`sinirli_tahmin`).
"""
import hashlib, json, math, os

import numpy as np

PAKET_SURUM = "nexora-model/1"
EN_BUYUK_BAYT = 8 * 1024 * 1024
EN_COK_AGAC = 2000
EN_COK_DUGUM = 400_000


def _govde_sha(p):
    g = {k: v for k, v in p.items() if k != "sha256"}
    return hashlib.sha256(json.dumps(g, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


# ------------------------------------------------------------------------------------------------------------ dışa aktarma
def _lgb_agaclar(booster):
    d = booster.dump_model(); out = []
    for t in d["tree_info"]:
        F, E, L, R, M, Y = [], [], [], [], [], []
        def yaz(n):
            i = len(F); F.append(-1); E.append(0.0); L.append(-1); R.append(-1); M.append(1); Y.append(0.0)
            if "leaf_value" in n: Y[i] = float(n["leaf_value"]); return i
            if n.get("decision_type", "<=") != "<=": raise ValueError("yalnız sayısal '<=' bölünmesi desteklenir")
            F[i] = int(n["split_feature"]); E[i] = float(n["threshold"]); M[i] = 1 if n.get("default_left", True) else 0
            L[i] = yaz(n["left_child"]); R[i] = yaz(n["right_child"]); return i
        yaz(t["tree_structure"]); out.append(dict(f=F, e=E, l=L, r=R, m=M, y=Y, kip="le"))
    return out, 0.0


def _xgb_agaclar(booster):
    cfg = json.loads(booster.save_config()); bs = float(str(cfg["learner"]["learner_model_param"]["base_score"]).strip("[]"))
    taban = math.log(bs / (1 - bs)); out = []
    for s in booster.get_dump(dump_format="json"):
        kok = json.loads(s); F, E, L, R, M, Y = [], [], [], [], [], []
        def yaz(n):
            i = len(F); F.append(-1); E.append(0.0); L.append(-1); R.append(-1); M.append(1); Y.append(0.0)
            if "leaf" in n: Y[i] = float(n["leaf"]); return i
            ch = {c["nodeid"]: c for c in n["children"]}
            F[i] = int(str(n["split"]).lstrip("f")); E[i] = float(n["split_condition"]); M[i] = 1 if n["missing"] == n["yes"] else 0
            L[i] = yaz(ch[n["yes"]]); R[i] = yaz(ch[n["no"]]); return i
        yaz(kok); out.append(dict(f=F, e=E, l=L, r=R, m=M, y=Y, kip="lt"))
    return out, taban


def model_govdesi(model):
    """Eğitilmiş model → taşınabilir gövde. Desteklenen: ml_adaptor.LightGBM / XGBoost, sklearn Pipeline(Scaler+Logistic),
    model_yarisi.SkLojistik / Lgbm / Xgb / OptunaLgbm."""
    ad = type(model).__name__
    if ad in ("SkLojistik",): model = model.m; ad = type(model).__name__
    if ad in ("Lgbm", "Xgb"): model = model.m; ad = type(model).__name__
    if ad == "OptunaLgbm": model = model.m.m; ad = type(model).__name__
    if ad == "LightGBM":
        a, t = _lgb_agaclar(model.m.booster_); return dict(tur="agac_toplami", kaynak="lightgbm", agaclar=a, taban=t)
    if ad == "XGBoost":
        a, t = _xgb_agaclar(model.m.get_booster()); return dict(tur="agac_toplami", kaynak="xgboost", agaclar=a, taban=t)
    if ad in ("LGBMClassifier", "Booster") and type(model).__module__.startswith("lightgbm"):
        a, t = _lgb_agaclar(getattr(model, "booster_", model)); return dict(tur="agac_toplami", kaynak="lightgbm", agaclar=a, taban=t)
    if ad in ("XGBClassifier", "Booster") and type(model).__module__.startswith("xgboost"):
        b = model.get_booster() if hasattr(model, "get_booster") else model
        a, t = _xgb_agaclar(b); return dict(tur="agac_toplami", kaynak="xgboost", agaclar=a, taban=t)
    if ad == "Pipeline":
        sc, lr = model.steps[0][1], model.steps[-1][1]
        return dict(tur="lojistik", kaynak="sklearn", ort=[float(x) for x in sc.mean_], olcek=[float(x) for x in sc.scale_],
                    w=[float(x) for x in lr.coef_[0]], b=float(lr.intercept_[0]))
    raise ValueError(f"taşınabilir paket desteklemiyor: {ad} (River/topluluk/rejim için yerel artefakt kullanılır)")


def paketle(model, profil, mum_dk, secim, ufuk_dk=None, kalibrasyon=None, esik=0.0, egitim=None):
    from nexora.v8 import isinma as IS
    p = dict(surum=PAKET_SURUM, profil=profil, mum_dk=int(mum_dk), tahmin_ufku_dk=ufuk_dk,
             gostergeler=[dict(kod=k, p=v, isinma_bar=IS.gereken_bar(k, v)) for k, v in secim],
             isinma_bar=IS.profil_isinma(secim, mum_dk)["bar"] if secim else 0, ozellik_sirasi=[k for k, _ in secim],
             model=model_govdesi(model), kalibrasyon=kalibrasyon, esik=float(esik), egitim=egitim or {})
    p["sha256"] = _govde_sha(p)
    return p


def yaz(p, yol):
    m = json.dumps(p, sort_keys=True, separators=(",", ":"))
    with open(yol + ".tmp", "w", encoding="utf-8") as f: f.write(m)
    os.replace(yol + ".tmp", yol)
    return hashlib.sha256(m.encode()).hexdigest()


# ------------------------------------------------------------------------------------------------------------ hafif motor
def oku(yol):
    if os.path.getsize(yol) > EN_BUYUK_BAYT: raise ValueError("paket boyut sınırını aşıyor")
    with open(yol, encoding="utf-8") as f: p = json.load(f)
    dogrula(p); return p


def dogrula(p):
    if p.get("surum") != PAKET_SURUM: raise ValueError(f"paket sürümü desteklenmiyor: {p.get('surum')}")
    if _govde_sha(p) != p.get("sha256"): raise ValueError("paket SHA-256 tutmuyor")
    m = p["model"]
    if m["tur"] == "agac_toplami":
        if len(m["agaclar"]) > EN_COK_AGAC or sum(len(a["f"]) for a in m["agaclar"]) > EN_COK_DUGUM: raise ValueError("ağaç sınırı")
    elif m["tur"] != "lojistik": raise ValueError(f"model türü: {m['tur']}")
    return True


def marj(p, X):
    X = np.asarray(X, float); m = p["model"]
    if m["tur"] == "lojistik":
        Z = (X - np.asarray(m["ort"])) / np.asarray(m["olcek"]); return Z @ np.asarray(m["w"]) + m["b"]
    out = np.full(len(X), float(m["taban"]))
    if m.get("kaynak") == "xgboost": X = X.astype(np.float32).astype(float)      # XGBoost eşik karşılaştırması float32'dir
    for a in m["agaclar"]:
        f, e, l, r, mi, y = a["f"], a["e"], a["l"], a["r"], a["m"], a["y"]; le = a["kip"] == "le"
        if not le: e = [float(np.float32(v)) for v in e]
        for i, x in enumerate(X):
            n = 0
            while f[n] >= 0:
                v = x[f[n]]
                if v != v: n = l[n] if mi[n] else r[n]
                else: n = l[n] if ((v <= e[n]) if le else (v < e[n])) else r[n]
            out[i] += y[n]
    return out


def tahmin(p, X):
    """P(yukarı); kalibrasyon varsa Platt uygulanır."""
    z = marj(p, X); pr = 1 / (1 + np.exp(-np.clip(z, -30, 30)))
    k = p.get("kalibrasyon")
    if k and k.get("platt"):
        a, b = k["platt"]; s = np.log(np.clip(pr, 1e-6, 1 - 1e-6) / (1 - np.clip(pr, 1e-6, 1 - 1e-6)))
        pr = 1 / (1 + np.exp(-(a * s + b)))
    return pr


def sinirli_tahmin(yol, X, bellek_mb=256, zaman_sn=20):
    """Ayrı süreçte RLIMIT_AS (+ CPU) sınırıyla yükle ve tahmin et — sunucuda ağır kütüphane / taşma olmadan hafif çıkarım."""
    import subprocess, sys
    kod = ("import json,resource,sys;resource.setrlimit(resource.RLIMIT_AS,(%d,%d));resource.setrlimit(resource.RLIMIT_CPU,(%d,%d));"
           "sys.path.insert(0,%r);from nexora.v8 import model_paketi as P;import numpy as np;"
           "X=json.load(sys.stdin);p=P.oku(%r);print(json.dumps([float(v) for v in P.tahmin(p,np.array(X))]));"
           "print(json.dumps(dict(agir=[m for m in ('lightgbm','xgboost','sklearn','river','optuna') if m in sys.modules])))") % (
        bellek_mb << 20, bellek_mb << 20, zaman_sn, zaman_sn, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), yol)
    r = subprocess.run([sys.executable, "-I", "-c", kod], input=json.dumps(np.asarray(X, float).tolist()), capture_output=True,
                       text=True, timeout=zaman_sn + 10)
    if r.returncode != 0: raise RuntimeError(f"sınırlı tahmin başarısız: {r.stderr[-300:]}")
    satir = r.stdout.strip().splitlines()
    return np.array(json.loads(satir[0])), json.loads(satir[1])
