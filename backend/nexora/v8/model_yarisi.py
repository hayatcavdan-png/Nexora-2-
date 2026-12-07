"""27 AI motoru — profil başına GERÇEK model yarışı + artefakt kaydet / yeniden yükle / tahmin doğrulaması.

Yarışan 8 aday (aynı özellik matrisi, aynı iç katlar, aynı maliyet):
  taban            : sınıf oranı (bilgi yok) — her model bunu geçmek zorunda
  lojistik         : scikit-learn LogisticRegression (StandardScaler)
  lightgbm         : LightGBM (ml_adaptor.LightGBM parametreleri)
  xgboost          : XGBoost (ml_adaptor.XGBoost parametreleri)
  river            : River çevrimiçi lojistik (sırayla learn_one; yalnız eğitim satırları)
  topluluk         : lojistik + lightgbm + xgboost olasılık ortalaması
  rejim_uyarlamali : volatilite rejimi (eşik YALNIZ eğitimden) başına ayrı lojistik
  optuna_lightgbm  : Optuna TPE + MedianPruner ile LightGBM hiperparametresi (iç-iç katlar; erken budama)

Seçim YALNIZ geliştirme bölgesinin iç (ileri yürüyen, purge + embargo) katdışı sonuçlarıyla yapılır:
  1. katdışı log-loss tabanı geçmeli, 2. maliyet sonrası katdışı ortalama getiri blok-bootstrap alt sınırı > 0, etkin örneklem
  yeterli ve Holm (8 aday) düzeltmeli p < 0,05. Hiçbiri geçmezse politika = İŞLEMSİZ (no-trade); dış blok yine raporlanır.
Dış blok TEK kez, seçilen modelle değerlendirilir. Artefakt diske yerel biçimde yazılır (LightGBM metin, XGBoost JSON,
sklearn/River pickle), SHA-256'lanır, yeniden yüklenir ve tahminlerin orijinalle aynı olduğu (|Δp| ≤ 1e-9) doğrulanır.
Kütüphanesi olmayan aday ENV_BLOCKED olarak raporlanır (başka modele sessiz düşüş yok).
"""
import hashlib, json, os, pickle, time, warnings

import numpy as np

from nexora.v8 import egitim as E
from nexora.v8 import istatistik as IST
from nexora.v8 import ml_adaptor as MA

YARIS_SURUM = "v8-model-yarisi-2"   # 2: aile yönü + eksik aile satırı dışarıda + örtüşmeyen dış sayımı
ADAYLAR = ("taban", "lojistik", "lightgbm", "xgboost", "river", "topluluk", "rejim_uyarlamali", "optuna_lightgbm")
TOHUM = MA.TOHUM
ALFA = 0.05
warnings.filterwarnings("ignore", message="X does not have valid feature names")


def _sha_dosya(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for p in iter(lambda: f.read(1 << 20), b""): h.update(p)
    return h.hexdigest()


# ----------------------------------------------------------------------------------------------------------- adaylar
class Taban:
    ad = "taban"
    def fit(self, X, y, **_): self.q = float(np.clip(np.mean(y), 1e-4, 1 - 1e-4)); return self
    def p(self, X): return np.full(len(X), self.q)
    def kaydet(self, d): return _pickle(self, d)


class SkLojistik:
    ad = "lojistik"
    def fit(self, X, y, **_):
        sk = MA._gerekli(self.ad, "sklearn")
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        self.surum = sk.__version__
        self.m = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=500)).fit(X, y.astype(int)); return self
    def p(self, X): return self.m.predict_proba(X)[:, 1]
    def kaydet(self, d): return _pickle(self, d)


class Lgbm:
    ad = "lightgbm"
    def __init__(self, **param): self.param = param
    def fit(self, X, y, **_): self.m = MA.LightGBM(**self.param).fit(X, y); return self
    def p(self, X): return self.m.p(X)
    def kaydet(self, d):
        yol = os.path.join(d, f"{self.ad}.txt"); self.m.m.booster_.save_model(yol); return [yol]
    @staticmethod
    def yukle(yollar):
        import lightgbm as lgb
        b = lgb.Booster(model_file=yollar[0]); return lambda X: b.predict(np.asarray(X, float))


class Xgb:
    ad = "xgboost"
    def fit(self, X, y, **_): self.m = MA.XGBoost().fit(X, y); return self
    def p(self, X): return self.m.p(X)
    def kaydet(self, d):
        # Booster üzerinden (XGBClassifier.save_model xgboost 3.0.2 + sklearn 1.9 ile _estimator_type hatası verir)
        yol = os.path.join(d, f"{self.ad}.json"); self.m.m.get_booster().save_model(yol); return [yol]
    @staticmethod
    def yukle(yollar):
        import xgboost as xgb                    # yerel Booster (XGBClassifier.load_model sklearn 1.9 ile _estimator_type hatası verir)
        b = xgb.Booster(); b.load_model(yollar[0])
        return lambda X: b.predict(xgb.DMatrix(np.asarray(X, float)))


class RiverModel:
    """River çevrimiçi lojistik; eğitim satırları zaman sırasıyla bir kez learn_one (gecikmeli etiket: satır etiketi eğitim
    bölgesinde zaten olgun — ic_katlar purge eder)."""
    ad = "river"
    def fit(self, X, y, **_):
        MA._gerekli(self.ad, "river")
        from river import linear_model, optim, preprocessing
        self.m = preprocessing.StandardScaler() | linear_model.LogisticRegression(optimizer=optim.SGD(0.02), l2=1e-3)
        for x, t in zip(X, y): self.m.learn_one({f"x{i}": float(v) for i, v in enumerate(x)}, bool(t))
        return self
    def p(self, X):
        return np.array([float(self.m.predict_proba_one({f"x{i}": float(v) for i, v in enumerate(x)}).get(True, 0.5)) for x in X])
    def kaydet(self, d): return _pickle(self, d)


class Topluluk:
    ad = "topluluk"
    def fit(self, X, y, **_):
        self.parca = [SkLojistik().fit(X, y), Lgbm().fit(X, y), Xgb().fit(X, y)]; return self
    def p(self, X): return np.mean([m.p(X) for m in self.parca], axis=0)
    def kaydet(self, d):                          # parçalar yerel biçimde (LightGBM/XGBoost nesneleri pickle'lanmaz)
        return [y for m in self.parca for y in m.kaydet(d)]
    @staticmethod
    def yukle(yollar):
        fs = [_yukle("lojistik", [yollar[0]]), Lgbm.yukle([yollar[1]]), Xgb.yukle([yollar[2]])]
        return lambda X: np.mean([f(X) for f in fs], axis=0)


class Rejim:
    """Volatilite rejimi (son sütun = rejim ölçüsü, model girdisi DEĞİL); eşik eğitim medyanı. Rejim başına lojistik."""
    ad = "rejim_uyarlamali"
    EN_AZ = 200
    def fit(self, X, y, rejim=None, **_):
        r = np.asarray(rejim, float); self.esik = float(np.nanmedian(r)); self.genel = SkLojistik().fit(X, y); self.m = {}
        for k, mask in ((0, r <= self.esik), (1, r > self.esik)):
            self.m[k] = SkLojistik().fit(X[mask], y[mask]) if mask.sum() >= self.EN_AZ and len(set(y[mask].tolist())) == 2 else self.genel
        return self
    def p(self, X, rejim=None):
        if rejim is None: return self.genel.p(X)
        r = np.asarray(rejim, float); out = np.empty(len(X))
        for k, mask in ((0, r <= self.esik), (1, r > self.esik)):
            if mask.any(): out[mask] = self.m[k].p(X[mask])
        return out
    def kaydet(self, d): return _pickle(self, d)


class OptunaLgbm:
    """Optuna TPE + MedianPruner: iç-iç (yalnız verilen eğitim satırları) 3 ileri katta log-loss; her kat sonrası rapor → budama."""
    ad = "optuna_lightgbm"
    def __init__(self, deneme=8): self.deneme = deneme
    def fit(self, X, y, **_):
        optuna = MA._gerekli(self.ad, "optuna"); optuna.logging.set_verbosity(optuna.logging.WARNING)
        n = len(X); s = [int(n * f) for f in (0.4, 0.6, 0.8, 1.0)]
        def amac(tr):
            prm = dict(num_leaves=tr.suggest_int("num_leaves", 4, 31), learning_rate=tr.suggest_float("learning_rate", 0.01, 0.2, log=True),
                       n_estimators=tr.suggest_int("n_estimators", 50, 300, step=50),
                       min_child_samples=tr.suggest_int("min_child_samples", 20, 200, log=True))
            ll = []
            for k in range(3):
                a, b = s[k], s[k + 1]
                if len(set(y[:a].tolist())) < 2 or b <= a: continue
                m = MA.LightGBM(**prm).fit(X[:a], y[:a]); ll.append(E.logloss(m.p(X[a:b]), y[a:b]))
                tr.report(float(np.mean(ll)), k)
                if tr.should_prune(): raise optuna.TrialPruned()
            return float(np.mean(ll)) if ll else 9.0
        st = optuna.create_study(direction="minimize", sampler=optuna.samplers.TPESampler(seed=TOHUM),
                                 pruner=optuna.pruners.MedianPruner(n_startup_trials=3, n_warmup_steps=0))
        st.optimize(amac, n_trials=self.deneme)
        self.en_iyi = dict(st.best_params); self.budanan = sum(1 for t in st.trials if t.state.name == "PRUNED")
        self.m = Lgbm(**self.en_iyi).fit(X, y); return self
    def p(self, X): return self.m.p(X)
    def kaydet(self, d):
        yol = self.m.kaydet(d)[0]; y2 = os.path.join(d, "optuna_lightgbm.txt"); os.replace(yol, y2)
        with open(os.path.join(d, "optuna_en_iyi.json"), "w") as f: json.dump(dict(param=self.en_iyi, budanan=self.budanan), f)
        return [y2, os.path.join(d, "optuna_en_iyi.json")]
    @staticmethod
    def yukle(yollar): return Lgbm.yukle(yollar[:1])


SINIF = dict(taban=Taban, lojistik=SkLojistik, lightgbm=Lgbm, xgboost=Xgb, river=RiverModel, topluluk=Topluluk,
             rejim_uyarlamali=Rejim, optuna_lightgbm=OptunaLgbm)


def _pickle(m, d):
    yol = os.path.join(d, f"{m.ad}.pkl")
    with open(yol, "wb") as f: pickle.dump(m, f, protocol=pickle.HIGHEST_PROTOCOL)
    return [yol]


def _yukle(ad, yollar, beklenen=None):
    """beklenen {dosya adı: sha256}: verilirse HER dosya yüklenmeden önce doğrulanır (pickle dahil; değişmiş dosya açılmaz)."""
    if beklenen is not None:
        for y in yollar:
            if beklenen.get(os.path.basename(y)) != _sha_dosya(y): raise ValueError(f"{os.path.basename(y)}: SHA-256 tutmuyor, yüklenmez")
    S = SINIF[ad]
    if hasattr(S, "yukle"): return S.yukle(yollar)
    with open(yollar[0], "rb") as f: m = pickle.load(f)                # yalnız bu modülün KENDİ yazdığı artefakt
    return m.p


def _olustur(ad, butce):
    return OptunaLgbm(deneme=butce) if ad == "optuna_lightgbm" else SINIF[ad]()


def _p(m, X, rejim):
    return m.p(X, rejim=rejim) if isinstance(m, Rejim) else m.p(X)


# ----------------------------------------------------------------------------------------------------------- yarış
def rejim_olcusu(a, n=50):
    """Gerçekleşmiş volatilite (son n bar log getiri std) — yalnız geçmiş barlar (nedensel)."""
    c = a["c"]; r = np.diff(np.log(c), prepend=np.log(c[0])); out = np.full(len(c), np.nan)
    cs = np.cumsum(r); cs2 = np.cumsum(r * r)
    for i in range(n, len(c)):
        s1 = cs[i] - cs[i - n]; s2 = cs2[i] - cs2[i - n]; out[i] = np.sqrt(max(s2 / n - (s1 / n) ** 2, 0.0))
    return np.nan_to_num(out, nan=0.0)


def yaris(X, y01, ret, karar, etiket, gel, dis, prof, maliyet, rejim, klasor=None, butce=8, adaylar=ADAYLAR, esik=0.02):
    """Dönüş: dict(adaylar{ad: katdışı metrikler | ENV_BLOCKED | hata}, secilen, politika, dis, artefakt)."""
    bas = time.time(); emb = prof.tf * prof.ufuk_bar
    katlar = E.ic_katlar(karar, etiket, gel, 3, emb)
    if not katlar: return dict(surum=YARIS_SURUM, durum="TRAINING_FAILED", neden="iç kat oluşturulamadı (geliştirme satırı az)")
    sonuc = {}
    for ad in adaylar:
        t0 = time.time()
        try:
            op, oy, orr = [], [], []
            for tr, va in katlar:
                if len(set(y01[tr].tolist())) < 2: continue
                m = _olustur(ad, butce).fit(X[tr], y01[tr], rejim=rejim[tr])
                op.append(_p(m, X[va], rejim[va])); oy.append(y01[va]); orr.append(ret[va])
            if not op: raise ValueError("katlarda iki sınıf yok")
            op, oy, orr = np.concatenate(op), np.concatenate(oy), np.concatenate(orr)
            _, r = E._degerlendir(op, oy, orr, esik, prof, maliyet)
            ci = IST.blok_ci(r.tolist(), B=400)
            sonuc[ad] = dict(durum="OK", logloss=round(E.logloss(op, oy), 6), brier=round(float(np.mean((op - oy) ** 2)), 6),
                             ece=round(E.ece(op, oy), 6), isabet=round(float(np.mean((op > 0.5) == (oy > 0.5))), 4),
                             net_ort=ci["ort"], net_alt=ci["alt"], net_ust=ci["ust"], n_etkin=ci["n_etkin"], p_tek=ci.get("p_tek"),
                             n=int(len(oy)), sure_sn=round(time.time() - t0, 2))
        except MA.AdaptorYok as e:
            sonuc[ad] = dict(durum="ENV_BLOCKED", neden=e.neden[:160])
        except Exception as e:
            sonuc[ad] = dict(durum="HATA", neden=f"{type(e).__name__}: {str(e)[:160]}")
    tamam = [a for a in sonuc if sonuc[a]["durum"] == "OK"]
    taban_ll = sonuc.get("taban", {}).get("logloss")
    ps = [sonuc[a].get("p_tek") if sonuc[a].get("p_tek") is not None else 1.0 for a in tamam]
    for a, ph in zip(tamam, IST.holm(ps, m=len(adaylar))): sonuc[a]["p_holm"] = round(ph, 6)
    uygun = []
    for a in tamam:
        s = sonuc[a]; ned = []
        if a == "taban": ned.append("taban (karşılaştırma ölçütü)")
        if taban_ll is not None and s["logloss"] >= taban_ll: ned.append("log-loss tabanı geçmedi")
        ok, k = IST.kabul(dict(alt=s["net_alt"], n_etkin=s["n_etkin"]))
        if not ok: ned.append(f"maliyet sonrası getiri: {k}")
        if s["p_holm"] >= ALFA: ned.append(f"Holm p={s['p_holm']} ≥ {ALFA}")
        s["secim_engeli"] = ned
        if not ned: uygun.append(a)
    secilen = min(uygun, key=lambda a: sonuc[a]["logloss"]) if uygun else None
    # nihai model: seçilen; yoksa log-loss'u en iyi aday yalnız RAPOR için eğitilir (politika yine İŞLEMSİZ)
    rapor = secilen or (min((a for a in tamam if a != "taban"), key=lambda a: sonuc[a]["logloss"]) if len(tamam) > 1 else None)
    out = dict(surum=YARIS_SURUM, adaylar=sonuc, secilen=secilen, politika="model" if secilen else "islemsiz",
               politika_neden=None if secilen else "hiçbir aday iç katlarda tabanı + maliyet sonrası kabul ölçütünü geçmedi",
               rapor_modeli=rapor, sure_sn=None)
    if rapor is None:
        out["sure_sn"] = round(time.time() - bas, 2); return out
    m = _olustur(rapor, butce).fit(X[gel], y01[gel], rejim=rejim[gel])
    pd = _p(m, X[dis], rejim[dis]); yon, r = E._degerlendir(pd, y01[dis], ret[dis], esik, prof, maliyet)
    if not secilen: yon = np.zeros_like(yon); r = np.zeros_like(r)        # işlemsiz politika: dış blokta işlem yok
    ci = IST.blok_ci(r.tolist(), B=400)
    out["dis"] = dict(n=int(len(dis)), islem=int((yon != 0).sum()), logloss=round(E.logloss(pd, y01[dis]), 6),
                      isabet=round(float(np.mean((pd > 0.5) == (y01[dis] > 0.5))), 4), ece=round(E.ece(pd, y01[dis]), 6),
                      net_ort=ci["ort"], net_alt=ci["alt"], net_ust=ci["ust"], azami_dusus=_azami_dusus(r),
                      yeni_holdout=False, not_="dış blok geliştirme sonu; önceki dış dönemler yeniden kullanılmadı ama YENİ bağımsız test değil")
    if klasor:
        out["artefakt"] = kaydet_dogrula(m, rapor, klasor, X[dis][:256], rejim[dis][:256])
    out["sure_sn"] = round(time.time() - bas, 2)
    return out


def _azami_dusus(r):
    if len(r) == 0: return 0.0
    e = np.cumsum(r); return float(np.max(np.maximum.accumulate(np.concatenate([[0.0], e]))[1:] - e)) if len(e) else 0.0


def ortusmeyen(karar, etiket, ix):
    """ix satırlarından açgözlü örtüşmeyen örnek sayısı (karar anı ≥ önceki etiketin erişim anı)."""
    son, n = -1, 0
    for i in ix:
        if karar[i] >= son: n += 1; son = etiket[i]
    return n


def kaydet_dogrula(m, ad, klasor, X_ornek, rejim_ornek):
    """Yerel biçimde yaz → SHA-256 → yeniden yükle → tahmin eşitliği. Dönüş: dict(dosyalar{yol: sha}, yeniden_yukleme)."""
    os.makedirs(klasor, exist_ok=True)
    yollar = m.kaydet(klasor)
    sha = {os.path.basename(y): _sha_dosya(y) for y in yollar}
    p0 = _p(m, X_ornek, rejim_ornek)
    f = _yukle(ad, yollar, beklenen=sha)
    p1 = f(X_ornek, rejim=rejim_ornek) if ad == "rejim_uyarlamali" else f(X_ornek)
    fark = float(np.max(np.abs(np.asarray(p0) - np.asarray(p1)))) if len(p0) else 0.0
    return dict(model=ad, dosyalar=sha, yeniden_yukleme=dict(
        tamam=bool(len(p0) and fark <= (1e-6 if ad in ("xgboost","topluluk") else 1e-9)), azami_fark=fark, n=int(len(p0))))


def profil_yarisi(mumlar_1dk, prof, secim, klasor=None, butce=8, dis_oran=0.2, adaylar=ADAYLAR, onbellek=None, havuz=False):
    """egitim.egit'in seçtiği göstergelerle (secim=[(kod,p)]) aynı bölme / etiketle yarış. Ağ yok."""
    b = E.utc_birlestir(mumlar_1dk, prof.mum_dk)
    if len(b) < 400: return dict(surum=YARIS_SURUM, durum="DATA_BLOCKED", neden=f"yetersiz tam UTC bar ({len(b)})")
    a = dict(t=b[:, 0].astype(np.int64), o=b[:, 1], h=b[:, 2], l=b[:, 3], c=b[:, 4], v=b[:, 5])
    a["_tf"] = prof.tf                                  # boşluk sıfırlama her zaman açık (gösterge boşluk üzerinden hesaplanmaz)
    y, ret, karar, etiket = E.etiketle(a, prof)
    gel_m, dis_m = E.bolumle(karar, etiket, dis_oran)
    gel = np.flatnonzero(gel_m & (y != 0)); dis = np.flatnonzero(dis_m & (y != 0))
    from nexora.v8 import isinma as IS
    isn = IS.profil_isinma(secim, prof.mum_dk)
    if "_tf" in a:
        valid=E.koruma(a,prof,max(147,isn["bar"],getattr(prof,"_dot_warmup",147)))
        gel,dis=gel[valid[gel]],dis[valid[dis]]
    else: gel=gel[gel>=isn["bar"]]; dis=dis[dis>=isn["bar"]]
    if not len(gel) or not len(dis): return dict(durum="DATA_BLOCKED",neden="gap-reset sonrası geliştirme/tanı kararı yok")
    X = onbellek.X(a, prof.mum_dk, secim) if onbellek is not None else E._X(a, secim)   # paylaşımlı gösterge önbelleği
    y01 = (y > 0).astype(float)
    havuz_bilgi = None
    if havuz:                                    # 121 nedensel kart oyu → veri güdümlü aile (YALNIZ geliştirme satırları) → aile başına 1 özellik
        from nexora.v8 import aile as AI, havuz_ozellik as HO
        if "_tf" in a:
            chunks=E.parcalar(a["t"],prof.tf)
            kodlar=HO.uygun_kartlar()[0]
            V=np.concatenate([HO.oy_matrisi(b[ii],kodlar)[0] for ii in chunks])
            katlar=E.ic_katlar(karar,etiket,gel,3,prof.tf*prof.ufuk_bar)
            if not katlar: return dict(durum="DATA_BLOCKED",neden="aile haritası için ilk eğitim katı yok")
            harita=HO.aileler(V,kodlar,katlar[0][0])
        else:
            V,kodlar=HO.oy_matrisi(b)
            harita=HO.aileler(V,kodlar,gel)
        Xa, adlar = HO.aile_ozellikleri(V, kodlar, harita["harita"], harita.get("yon"))
        kap = HO.aile_kapsama(V, kodlar, harita["harita"])            # ailesi verisiz satır = eksik bilgi, nötr değil → dışarıda
        eksik_satir = dict(gelistirme=int((~kap[gel]).sum()), dis=int((~kap[dis]).sum()))
        gel, dis = gel[kap[gel]], dis[kap[dis]]
        if not len(gel) or not len(dis): return dict(durum="DATA_BLOCKED", neden="aile verisi eksik satırlar çıkarıldıktan sonra karar yok")
        X = np.hstack([X, Xa]); ok, neden = AI.kabul(harita)
        havuz_bilgi = dict(surum=HO.HAVUZ_SURUM, kart=len(kodlar), aile=harita["aile_sayisi"], meff=harita["meff"],
                           capraz_en_buyuk_rho=harita["capraz_en_buyuk_rho"], aile_kabul=ok, neden=neden, harita=harita["harita"],
                           yon=harita.get("yon"), bilgisiz=harita.get("bilgisiz"), veri_yok=harita.get("veri_yok"),
                           en_buyuk_aile=harita.get("en_buyuk_aile"), en_buyuk_aile_payi=harita.get("en_buyuk_aile_payi"),
                           psd_duzeltildi=harita.get("psd_duzeltildi"), eksik_bilgi_satiri=eksik_satir)
    rejim = np.concatenate([rejim_olcusu({"c":a["c"][ii]}) for ii in E.parcalar(a["t"],prof.tf)]) if "_tf" in a else rejim_olcusu(a)
    out = yaris(X, y01, np.nan_to_num(ret), karar, etiket, gel, dis, prof, E.UCRET_PCT.get(prof.grup, 0.0), rejim,
                klasor=klasor, butce=butce, adaylar=adaylar)
    if havuz_bilgi is not None:
        out["havuz"] = havuz_bilgi
        if not havuz_bilgi["aile_kabul"] and out.get("politika") == "model":     # ≥10 bağımsız aile + Meff şartı düşürülmez
            out["politika"] = "islemsiz"; out["politika_neden"] = f"bağımsız aile şartı: {havuz_bilgi['neden']}"
            out["secilen"] = None
            if out.get("dis"): out["dis"].update(islem=0, net_ort=0.0, net_alt=0.0, net_ust=0.0, azami_dusus=0.0)
    out.update(isinma=isn, veri=dict(bar=int(len(b)), gelistirme=int(len(gel)), dis=int(len(dis)),
                                     dis_ortusmeyen=ortusmeyen(karar, etiket, dis),
                                     t_ilk=int(a["t"][0]), t_son=int(a["t"][-1])))
    out.setdefault("durum", "TRAINED" if out.get("rapor_modeli") else "TRAINING_FAILED")
    return out
