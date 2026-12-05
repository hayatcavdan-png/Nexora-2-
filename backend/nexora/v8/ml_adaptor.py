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
        _gerekli(self.ad, "lightgbm"); self.param = dict(self.PARAM, **k)   # modül nesnesi SAKLANMAZ (pickle güvenli)

    def fit(self, X, y):
        import numpy as np
        y = np.asarray(y).astype(int)
        if len(set(y.tolist())) < 2: raise ValueError("lightgbm: eğitimde tek sınıf var")
        self.m = _gerekli(self.ad, "lightgbm").LGBMClassifier(**self.param).fit(np.asarray(X, float), y); return self

    def p(self, X):
        import numpy as np
        return self.m.predict_proba(np.asarray(X, float))[:, 1]

    def artefakt(self):
        b = self.m.booster_; dump = b.model_to_string()
        return dict(tur=self.ad, surum=_gerekli(self.ad, "lightgbm").__version__, param={k: v for k, v in self.param.items()}, agac=b.num_trees(),
                    onem=[float(x) for x in b.feature_importance(importance_type="gain")], model_sha=_sha(dump))


# ------------------------------------------------------------------------------------------------------------ XGBoost
class XGBoost:
    ad = "xgboost"
    PARAM = dict(n_estimators=200, learning_rate=0.05, max_depth=4, min_child_weight=5.0, subsample=0.8, colsample_bytree=0.8,
                 reg_lambda=1.0, tree_method="hist", random_state=TOHUM, n_jobs=1, objective="binary:logistic",
                 eval_metric="logloss")

    def __init__(self, **k):
        _gerekli(self.ad, "xgboost"); self.param = dict(self.PARAM, **k)     # modül nesnesi SAKLANMAZ

    def fit(self, X, y):
        import numpy as np
        y = np.asarray(y).astype(int)
        if len(set(y.tolist())) < 2: raise ValueError("xgboost: eğitimde tek sınıf var")
        self.m = _gerekli(self.ad, "xgboost").XGBClassifier(**self.param).fit(np.asarray(X, float), y); return self

    def p(self, X):
        import numpy as np
        return self.m.predict_proba(np.asarray(X, float))[:, 1]

    def artefakt(self):
        b = self.m.get_booster(); dump = "\n".join(b.get_dump())
        return dict(tur=self.ad, surum=_gerekli(self.ad, "xgboost").__version__, param=dict(self.param), agac=len(b.get_dump()),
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
        _gerekli(self.ad, "river")
        from river import linear_model, optim, preprocessing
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
        return dict(tur=self.ad, surum=_gerekli(self.ad, "river").__version__, w={k: float(v) for k, v in lr.weights.items()},
                    b=float(lr.intercept), ogrenilen=self.k.say)


def cevrimici(n, tercih="river"):
    """River varsa River; yoksa AdaptorYok (tercih='river') ya da açıkça yerel yöntem (tercih='yerel')."""
    if tercih == "yerel": return CevrimiciLojistik(n)
    return River(n)


TOPLU = dict(lightgbm=LightGBM, xgboost=XGBoost)


# ------------------------------------------------------------------------------------- güvenli kaydet / yükle (Kaggle kök neden)
# Kök neden (Dot Kaggle research_runner: "TypeError: cannot pickle 'module' object"): eski adaptörler kütüphane MODÜLÜNÜ örnek
# özniteliğinde tutuyordu (self.lgb / self.xgb / self.rv). Eğitilmiş adaptör pickle/joblib ile kaydedilince modül nesnesi
# serileştirilemez. Düzeltme: (1) adaptörler modül tutmaz (kullanım anında içe aktarır); (2) kaydetme yerel biçimdedir
# (LightGBM metin, XGBoost Booster JSON, River/sklearn yalnız modülsüz nesne pickle); (3) kaydetmeden önce nesne ağacında
# modül / fonksiyon referansı aranır, varsa açık ModulNesnesi hatası (sessiz bozuk dosya yok); (4) yeniden yüklenen modelin
# tahmini orijinalle karşılaştırılır.
class ModulNesnesi(TypeError):
    pass


def modul_ara(nesne, yol="kok", _gor=None, derinlik=0):
    """Nesne ağacında Python modül nesnesi yollarını döndürür (yalnız saf Python öznitelikleri; C uzantı iç durumu taranmaz)."""
    import types
    _gor = set() if _gor is None else _gor
    if id(nesne) in _gor or derinlik > 8: return []
    _gor.add(id(nesne))
    if isinstance(nesne, types.ModuleType): return [yol]
    out = []
    if isinstance(nesne, dict): it = ((f"{yol}[{k!r}]", v) for k, v in nesne.items())
    elif isinstance(nesne, (list, tuple, set, frozenset)): it = ((f"{yol}[{i}]", v) for i, v in enumerate(nesne))
    elif hasattr(nesne, "__dict__") and not isinstance(nesne, type): it = ((f"{yol}.{k}", v) for k, v in vars(nesne).items())
    else: return []
    for y, v in it: out += modul_ara(v, y, _gor, derinlik + 1)
    return out


def _sha_dosya(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for p in iter(lambda: f.read(1 << 20), b""): h.update(p)
    return h.hexdigest()


def kaydet(model, klasor, ad=None):
    """Eğitilmiş adaptörü yerel biçimde yazar. Dönüş: dict(tur, dosyalar{ad: sha256}). Modül referansı varsa ModulNesnesi."""
    import os, pickle
    os.makedirs(klasor, exist_ok=True); ad = ad or getattr(model, "ad", type(model).__name__)
    if isinstance(model, LightGBM):
        yol = os.path.join(klasor, f"{ad}.lgb.txt"); model.m.booster_.save_model(yol); tur = "lightgbm"
    elif isinstance(model, XGBoost):
        yol = os.path.join(klasor, f"{ad}.xgb.json"); model.m.get_booster().save_model(yol); tur = "xgboost"
    else:
        bulunan = modul_ara(model)
        if bulunan: raise ModulNesnesi(f"modelde Python modül nesnesi var, kaydedilmez: {bulunan[:5]}")
        yol = os.path.join(klasor, f"{ad}.pkl"); tur = "pickle"
        with open(yol, "wb") as f: pickle.dump(model, f, protocol=pickle.HIGHEST_PROTOCOL)
    return dict(tur=tur, dosya=os.path.basename(yol), sha256=_sha_dosya(yol))


def yukle(kayit, klasor):
    """kaydet() kaydından tahmin işlevi p(X) döndürür (SHA-256 doğrulanır). pickle yalnız bu hattın KENDİ yazdığı dosya içindir."""
    import os, pickle
    import numpy as np
    yol = os.path.join(klasor, kayit["dosya"])
    if _sha_dosya(yol) != kayit["sha256"]: raise ValueError(f"{kayit['dosya']}: SHA-256 tutmuyor")
    if kayit["tur"] == "lightgbm":
        b = _gerekli("lightgbm", "lightgbm").Booster(model_file=yol); return lambda X: b.predict(np.asarray(X, float))
    if kayit["tur"] == "xgboost":
        xgb = _gerekli("xgboost", "xgboost"); b = xgb.Booster(); b.load_model(yol)
        return lambda X: b.predict(xgb.DMatrix(np.asarray(X, float)))
    with open(yol, "rb") as f: m = pickle.load(f)
    if hasattr(m, "p") and not isinstance(m, (River, CevrimiciLojistik)): return lambda X: np.asarray(m.p(np.asarray(X, float)))
    if hasattr(m, "p"): return lambda X: np.array([m.p(list(x)) for x in np.asarray(X, float)])
    return lambda X: m.predict_proba(np.asarray(X, float))[:, 1]


def esitlik(p0, p1, tol=1e-9):
    """Tahmin eşitliği: dict(tamam, azami_fark)."""
    import numpy as np
    d = float(np.max(np.abs(np.asarray(p0, float) - np.asarray(p1, float)))) if len(p0) else 0.0
    return dict(tamam=d <= tol, azami_fark=d)


def toplu(ad, **k):
    if ad not in TOPLU: raise ValueError(f"bilinmeyen toplu adaptör: {ad}")
    return TOPLU[ad](**k)


def ozet():
    return json.loads(json.dumps(durum()))
