"""research_runner.py için 'TypeError: cannot pickle 'module' object' yaması (Kaggle).

KÖK NEDEN: Eski ml_adaptor sınıfları kütüphane modülünü örnek özniteliğinde tutuyordu (self.lgb = lightgbm, self.xgb = xgboost,
self.rv = river). pickle/joblib modül nesnesini serileştiremez → model kaydı çöker, başarılı eğitim boşa gider.
Düzeltme iki katmanlı:
  1) nexora/v8/ml_adaptor.py artık modül SAKLAMAZ (kullanımda _gerekli() ile içe aktarır).
  2) Bu yama, research_runner'daki pickle.dump/joblib.dump çağrılarının yerine kullanılacak güvenli kaydetme/yükleme sağlar:
     - LightGBM → yerel .lgb.txt, XGBoost → yerel .xgb.json (Booster), sklearn/River → modül taraması sonrası pickle
     - her kayıtta SHA-256 + yeniden yükleme sonrası tahmin eşitliği doğrulaması
     - modül nesnesi bulunursa yol listesiyle ModulNesnesi hatası (dosya yarım yazılmaz).

KULLANIM (research_runner.py içinde):
    import research_runner_yamasi as Y
    Y.yama_uygula()                                      # pickle.dump / joblib.dump öncesi modül taraması (erken, açık hata)
    kayit = Y.guvenli_kaydet(model, "ciktilar/BTC_HL_001", X_ornek=X_val[:256])
    p = Y.guvenli_yukle(kayit, "ciktilar/BTC_HL_001")(X_yeni)
"""
import hashlib, importlib, json, os, pickle, sys

_BURASI = os.path.dirname(os.path.abspath(__file__))
for _y in (os.path.join(_BURASI, "backend"), os.path.join(_BURASI, "..", "backend")):
    if os.path.isdir(os.path.join(_y, "nexora")) and _y not in sys.path: sys.path.insert(0, _y)

from nexora.v8 import ml_adaptor as MA   # noqa: E402

ModulNesnesi = MA.ModulNesnesi
modul_ara = MA.modul_ara
YAMA_SURUM = "rr-yama-1"


def _tur(model):
    ad = type(model).__module__.split(".")[0]
    if isinstance(model, (MA.LightGBM, MA.XGBoost)): return "adaptor"
    if ad == "lightgbm": return "lightgbm"
    if ad == "xgboost": return "xgboost"
    return "pickle"


def _lgb_booster(model):
    return model.booster_ if hasattr(model, "booster_") else model


def _xgb_booster(model):
    return model.get_booster() if hasattr(model, "get_booster") else model


def _tahminci(model):
    """Kaydetmeden ÖNCEKİ tahmin işlevi (eşitlik karşılaştırması için)."""
    import numpy as np
    if isinstance(model, (MA.River, MA.CevrimiciLojistik)):
        return lambda X: np.array([model.p(list(x)) for x in np.asarray(X, float)])
    if hasattr(model, "p"): return lambda X: np.asarray(model.p(np.asarray(X, float)))
    if hasattr(model, "predict_proba"): return lambda X: model.predict_proba(np.asarray(X, float))[:, 1]
    if type(model).__module__.startswith("xgboost"):
        xgb = importlib.import_module("xgboost"); return lambda X: model.predict(xgb.DMatrix(np.asarray(X, float)))
    return lambda X: model.predict(np.asarray(X, float))


def guvenli_kaydet(model, klasor, ad=None, X_ornek=None, tol=1e-9):
    """Modeli modülsüz, yeniden üretilebilir biçimde yazar. X_ornek verilirse yükle→tahmin eşitliği zorunludur.
    Dönüş: dict(tur, dosya, sha256, yama, esitlik?) — kayıt <ad>.kayit.json olarak da yazılır."""
    os.makedirs(klasor, exist_ok=True)
    ad = ad or getattr(model, "ad", type(model).__name__)
    t = _tur(model)
    if t == "lightgbm":
        yol = os.path.join(klasor, f"{ad}.lgb.txt"); _lgb_booster(model).save_model(yol)
        kayit = dict(tur="lightgbm", dosya=os.path.basename(yol), sha256=MA._sha_dosya(yol))
    elif t == "xgboost":
        yol = os.path.join(klasor, f"{ad}.xgb.json"); _xgb_booster(model).save_model(yol)
        kayit = dict(tur="xgboost", dosya=os.path.basename(yol), sha256=MA._sha_dosya(yol))
    else:
        kayit = MA.kaydet(model, klasor, ad)        # adaptör: yerel biçim; diğerleri: modül taraması + pickle
    kayit["yama"] = YAMA_SURUM
    if X_ornek is not None:
        tl = max(tol, 1e-6) if kayit["tur"] == "xgboost" else tol
        e = MA.esitlik(_tahminci(model)(X_ornek), guvenli_yukle(kayit, klasor)(X_ornek), tol=tl)
        kayit["esitlik"] = e
        if not e["tamam"]: raise ValueError(f"{ad}: yeniden yükleme tahmini farklı (azami fark {e['azami_fark']:.3g})")
    with open(os.path.join(klasor, f"{ad}.kayit.json"), "w") as f: json.dump(kayit, f, indent=1)
    return kayit


def guvenli_yukle(kayit, klasor):
    """SHA-256 doğrulayarak tahmin işlevi p(X) döndürür. kayit yerine '<ad>.kayit.json' yolu da verilebilir."""
    if isinstance(kayit, str):
        with open(kayit) as f: kayit = json.load(f)
    return MA.yukle(kayit, klasor)


_ORJ = {}


def _korumali(orj, ad):
    def sar(obj, *a, **k):
        bulunan = modul_ara(obj)
        if bulunan: raise ModulNesnesi(f"{ad}: modül nesnesi serileştirilemez → {bulunan[:5]} "
                                       "(research_runner_yamasi.guvenli_kaydet kullanın)")
        return orj(obj, *a, **k)
    sar.__wrapped__ = orj
    return sar


def yama_uygula():
    """pickle.dump / pickle.dumps / joblib.dump öncesi modül taraması ekler (idempotent). Davranış aksi halde aynıdır."""
    if _ORJ: return False
    _ORJ["pickle.dump"], _ORJ["pickle.dumps"] = pickle.dump, pickle.dumps
    pickle.dump, pickle.dumps = _korumali(pickle.dump, "pickle.dump"), _korumali(pickle.dumps, "pickle.dumps")
    try:
        jl = importlib.import_module("joblib"); _ORJ["joblib.dump"] = jl.dump; jl.dump = _korumali(jl.dump, "joblib.dump")
    except ImportError:
        pass
    return True


def yama_kaldir():
    if not _ORJ: return False
    pickle.dump, pickle.dumps = _ORJ.pop("pickle.dump"), _ORJ.pop("pickle.dumps")
    if "joblib.dump" in _ORJ: importlib.import_module("joblib").dump = _ORJ.pop("joblib.dump")
    return True


def dosya_sha(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for p in iter(lambda: f.read(1 << 20), b""): h.update(p)
    return h.hexdigest()
