"""Kapanış (ek görev): gerçek model adaptörleri — LightGBM, XGBoost (toplu eğitim/tahmin), River (olgun etiketle çevrimiçi öğrenme).

Ortak arayüz (toplu): fit(X, y) → self, p(X) → P(y=1), artefakt() → JSON (hiperparametre, sürüm, ağaç/öznitelik özeti, kayıt
hash'i). Çevrimiçi: ogren(x, y, karar_at, etiket_at, simdi) — etiket label_available_at'ten ÖNCE öğretilemez; p(x).

Güvenli hata: kütüphane kurulu değilse AdaptorYok (açık neden + kurulum dosyası) yükselir; hiçbir adaptör yokken "var" görünmez,
sessizce başka modele düşülmez. `durum()` her adaptörün gerçek içe aktarma sonucunu ve sürümünü verir (import denemesi; taklit yok).

Belirlenimcilik: sabit tohum, tek iş parçacığı (n_jobs / nthread = 1), deterministic seçenekleri. Model ikili dosyası artefakta
gömülmez; artefakt modelin metin dökümünün SHA-256'sını ve özetini taşır (yeniden üretim için hiperparametre + veri hash'i).
"""
import hashlib, importlib, json, math

KURULUM_DOSYASI = "backend/requirements-ml.txt"
TOHUM = 20261205


class AdaptorYok(RuntimeError):
    """İstenen model kütüphanesi bu ortamda yok. Çağıran DATA/ENV engeli olarak kaydeder; başka modele sessizce düşmez."""

    def __init__(self, ad, neden):
        super().__init__(f"{ad}: {neden} — kurulum: pip install -r {KURULUM_DOSYASI}")
        self.ad, self.neden = ad, neden


def _ice_aktar(modul):
    try:
        return importlib.import_module(modul), None
    except Exception as e:                      # ImportError yanında derlenmiş kütüphane (libgomp vb.) hataları da
        return None, f"{type(e).__name__}: {str(e)[:160]}"


def durum():
    """{ad: dict(var, surum | neden)} — gerçek içe aktarma denemesi."""
    out = {}
    for ad, modul in (("lightgbm", "lightgbm"), ("xgboost", "xgboost"), ("river", "river"), ("optuna", "optuna"),
                      ("sklearn", "sklearn")):
        m, hata = _ice_aktar(modul)
        out[ad] = dict(var=True, surum=getattr(m, "__version__", "?")) if m else dict(var=False, neden=hata)
    out["lojistik"] = dict(var=True, surum="numpy referans"); out["cevrimici_lojistik"] = dict(var=True, surum="yerel (saf Python)")
    return out


def _gerekli(ad, modul):
    m, hata = _ice_aktar(modul)
    if m is None: raise AdaptorYok(ad, f"kurulu değil / yüklenemedi ({hata})")
    return m


def _sha(metin):
    return hashlib.sha256(metin.encode() if isinstance(metin, str) else metin).hexdigest()[:16]


# ------------------------------------------------------------------------------------------------------------ LightGBM
class LightGBM:
    ad = "lightgbm"
    PARAM = dict(n_estimators=200, learning_rate=0.05, num_leaves=15, max_depth=4, min_child_samples=40, subsample=0.8,
                 subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, random_state=TOHUM, n_jobs=1, deterministic=True,
                 force_col_wise=True, verbose=-1)

    def __init__(self, **k):
        self.lgb = _gerekli(self.ad, "lightgbm"); self.param = dict(self.PARAM, **k)

    def fit(self, X, y):
        import numpy as np
        y = np.asarray(y).astype(int)
        if len(set(y.tolist())) < 2: raise ValueError("lightgbm: eğitimde tek sınıf var")
        self.m = self.lgb.LGBMClassifier(**self.param).fit(np.asarray(X, float), y); return self

    def p(self, X):
        import numpy as np
        return self.m.predict_proba(np.asarray(X, float))[:, 1]

    def artefakt(self):
        b = self.m.booster_; dump = b.model_to_string()
        return dict(tur=self.ad, surum=self.lgb.__version__, param={k: v for k, v in self.param.items()}, agac=b.num_trees(),
                    onem=[float(x) for x in b.feature_importance(importance_type="gain")], model_sha=_sha(dump))


# ------------------------------------------------------------------------------------------------------------ XGBoost
class XGBoost:
    ad = "xgboost"
    PARAM = dict(n_estimators=200, learning_rate=0.05, max_depth=4, min_child_weight=5.0, subsample=0.8, colsample_bytree=0.8,
                 reg_lambda=1.0, tree_method="hist", random_state=TOHUM, n_jobs=1, objective="binary:logistic",
                 eval_metric="logloss")

    def __init__(self, **k):
        self.xgb = _gerekli(self.ad, "xgboost"); self.param = dict(self.PARAM, **k)

    def fit(self, X, y):
        import numpy as np
        y = np.asarray(y).astype(int)
        if len(set(y.tolist())) < 2: raise ValueError("xgboost: eğitimde tek sınıf var")
        self.m = self.xgb.XGBClassifier(**self.param).fit(np.asarray(X, float), y); return self

    def p(self, X):
        import numpy as np
        return self.m.predict_proba(np.asarray(X, float))[:, 1]

    def artefakt(self):
        b = self.m.get_booster(); dump = "\n".join(b.get_dump())
        return dict(tur=self.ad, surum=self.xgb.__version__, param=dict(self.param), agac=len(b.get_dump()),
                    onem={k: float(v) for k, v in b.get_score(importance_type="gain").items()}, model_sha=_sha(dump))


# ------------------------------------------------------------------------------------------------------------ çevrimiçi
class _OlgunKuyruk:
    """Gecikmeli etiket disiplini: tahmin anında (karar_at) görülen x saklanır; etiket ancak simdi ≥ etiket_at iken öğretilir.
    Erken gelen etiket ValueError; aynı karar ikinci kez öğretilmez."""

    def __init__(self):
        self.ogrenilen = set(); self.say = 0

    def kontrol(self, anahtar, karar_at, etiket_at, simdi):
        if not (karar_at < etiket_at): raise ValueError("karar_at < etiket_at olmalı")
        if simdi < etiket_at: raise ValueError("etiket henüz olgun değil (label_available_at gelmedi)")
        if anahtar in self.ogrenilen: return False
        self.ogrenilen.add(anahtar); self.say += 1; return True


class CevrimiciLojistik:
    """Yerel (saf Python) çevrimiçi lojistik: L2'li SGD. River yokken kullanılan, adıyla raporlanan ayrı yöntemdir (River değil)."""
    ad = "cevrimici_lojistik"

    def __init__(self, n, lr=0.05, l2=1e-3):
        self.w = [0.0] * (n + 1); self.lr, self.l2 = lr, l2; self.k = _OlgunKuyruk()

    def p(self, x):
        z = self.w[0] + sum(a * b for a, b in zip(self.w[1:], x)); return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))

    def ogren(self, x, y, karar_at, etiket_at, simdi, anahtar=None):
        if not self.k.kontrol(anahtar or karar_at, karar_at, etiket_at, simdi): return False
        g = self.p(x) - float(y)
        self.w[0] -= self.lr * g
        for i, xi in enumerate(x, 1): self.w[i] -= self.lr * (g * xi + self.l2 * self.w[i])
        return True

    def artefakt(self):
        return dict(tur=self.ad, w=[round(v, 10) for v in self.w], ogrenilen=self.k.say)


class River:
    """River çevrimiçi lojistik regresyon (StandardScaler | LogisticRegression). Yalnız olgun etiketle learn_one."""
    ad = "river"

    def __init__(self, n=None, lr=0.05, l2=1e-3):
        rv = _gerekli(self.ad, "river")
        from river import linear_model, optim, preprocessing
        self.rv = rv
        self.m = preprocessing.StandardScaler() | linear_model.LogisticRegression(optimizer=optim.SGD(lr), l2=l2)
        self.k = _OlgunKuyruk()

    @staticmethod
    def _d(x):
        return {f"x{i}": float(v) for i, v in enumerate(x)}

    def p(self, x):
        return float(self.m.predict_proba_one(self._d(x)).get(True, 0.5))

    def ogren(self, x, y, karar_at, etiket_at, simdi, anahtar=None):
        if not self.k.kontrol(anahtar or karar_at, karar_at, etiket_at, simdi): return False
        self.m.learn_one(self._d(x), bool(y)); return True

    def artefakt(self):
        lr = self.m["LogisticRegression"]
        return dict(tur=self.ad, surum=self.rv.__version__, w={k: float(v) for k, v in lr.weights.items()},
                    b=float(lr.intercept), ogrenilen=self.k.say)


def cevrimici(n, tercih="river"):
    """River varsa River; yoksa AdaptorYok (tercih='river') ya da açıkça yerel yöntem (tercih='yerel')."""
    if tercih == "yerel": return CevrimiciLojistik(n)
    return River(n)


TOPLU = dict(lightgbm=LightGBM, xgboost=XGBoost)


def toplu(ad, **k):
    if ad not in TOPLU: raise ValueError(f"bilinmeyen toplu adaptör: {ad}")
    return TOPLU[ad](**k)


def ozet():
    return json.loads(json.dumps(durum()))
