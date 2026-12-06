"""Madde 5: 27 profil için çalıştırılabilir eğitim hattı (araştırma). Canlı motora / PAPER'a hiçbir şey yüklemez.

Akış (profil başına): OHLCV (1 dk, UTC) → profil mumuna hizalı birleştirme (yalnız tam mumlar) → etiket (sonraki mum açılışında
giriş, `vade` mum sonra kapanışta çıkış; label_available_at = çıkış mumunun kapanışı) → geliştirme / fiziksel holdout (purge)
→ geliştirme içinde ileri yürüyen iç katlar → SINIRLI parametre araması (Optuna varsa TPE, yoksa aynı arayüzle tohumlu rastgele
arama) → lojistik taban (+ isteğe bağlı LightGBM / XGBoost adaptörü) → seçilen parametrelerle geliştirmenin tamamında eğitim →
holdout'ta TEK değerlendirme → ablasyon (2/3/5/7/10/15 gösterge; ileri seçim YALNIZ iç katlarla) → rejim profili →
serileştirilmiş artefakt (yeniden yüklenip aynı olasılığı verdiği ölçülür).

Göstergeler gerçek periyot / eşik / çarpan parametreleriyle NumPy'da, yalnız geçmişle hesaplanır (ısınma bitmeden eksik).
Aile şartı AKTİVASYONDA uygulanır: model ≥ EN_AZ_AILE bağımsız aileden gösterge içermiyorsa `aktivasyon.izin=False`.
Fixture verisiyle çalıştırılan sonuç `kanit_turu="fixture"` taşır ve performans kanıtı değildir.
"""
import hashlib, json, math, os, time

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as _sw

from nexora.v8 import istatistik as IST, kalibrasyon as KAL, maliyet as MAL

EN_AZ_AILE = 10
ABLASYON_K = (2, 3, 5, 7, 10, 15)
MALIYET_PCT = dict(hl=MAL.gidis_donus_pct("hl"), btc=MAL.gidis_donus_pct("btc"))   # tek maliyet sözleşmesi (lab = paper)
ODEME = 0.85                                                  # scalping ikili ödeme (havuz_lab ile aynı)
BUTCE = dict(deneme=40, sure_sn=600, satir=400_000, ic_kat=3)  # varsayılan kaynak bütçesi
UST_SINIR = dict(deneme=500, sure_sn=7200, satir=5_000_000, ic_kat=6)
YOK = np.iinfo(np.int64).max


# ---------------------------------------------------------------------- yardımcılar (nedensel)
def _ema(x, n):
    out = np.full(len(x), np.nan); k = 2 / (n + 1)
    if len(x) < n: return out
    v = float(np.mean(x[:n])); out[n - 1] = v
    for i in range(n, len(x)):
        v += k * (x[i] - v); out[i] = v
    return out


def _wilder(x, n):
    out = np.full(len(x), np.nan)
    if len(x) <= n: return out
    v = float(np.mean(x[1:n + 1])); out[n] = v
    for i in range(n + 1, len(x)):
        v += (x[i] - v) / n; out[i] = v
    return out


def _sma(x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        c = np.cumsum(np.insert(x.astype(np.float64), 0, 0.0)); out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def _rmax(x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n: out[n - 1:] = _sw(x, n).max(axis=1)
    return out


def _rmin(x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n: out[n - 1:] = _sw(x, n).min(axis=1)
    return out


def _tr(h, l, c):
    c1 = np.concatenate([[c[0]], c[:-1]])
    return np.maximum(h, c1) - np.minimum(l, c1)


def _bant(a, alt, ust):
    v = np.where(a > ust, 1.0, np.where(a < alt, -1.0, 0.0)); v[np.isnan(a)] = np.nan
    return v


def _fark(a, b):
    z = a - b; v = np.sign(z); v[np.isnan(z)] = np.nan
    return v


def _rsi(c, n):
    d = np.diff(c, prepend=c[0]); au, ad = _wilder(np.where(d > 0, d, 0.0), n), _wilder(np.where(d < 0, -d, 0.0), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(ad == 0, np.where(au == 0, 50.0, 100.0), 100 - 100 / (1 + au / ad))


# ---------------------------------------------------------------------- parametrik gösterge uzayı
def _f_ema_x(o, p): return _fark(_ema(o["c"], p["hizli"]), _ema(o["c"], max(p["yavas"], p["hizli"] + 1)))


def _f_rsi(o, p):
    r = _rsi(o["c"], p["n"]); r[: p["n"]] = np.nan
    return _bant(r, p["alt"], p["ust"])


def _f_roc(o, p):
    c = o["c"]; n = p["n"]; r = np.full(len(c), np.nan); r[n:] = c[n:] / c[:-n] - 1
    return _bant(r, -p["esik"], p["esik"])


def _f_macd(o, p):
    m = _ema(o["c"], p["hizli"]) - _ema(o["c"], max(p["yavas"], p["hizli"] + 1)); ok = ~np.isnan(m)
    s = np.full(len(m), np.nan); s[ok] = _ema(m[ok], p["sinyal"])
    return _fark(m, s)


def _f_bollinger(o, p):
    c = o["c"]; m = _sma(c, p["n"]); sd = np.sqrt(np.maximum(_sma(c * c, p["n"]) - m * m, 0))
    with np.errstate(divide="ignore", invalid="ignore"):
        return _bant((c - m) / np.where(sd > 0, sd, np.nan), -p["k"], p["k"])


def _f_donchian(o, p):
    n = p["n"]; c = o["c"]
    ust = np.concatenate([[np.nan], _rmax(o["h"], n)[:-1]]); alt = np.concatenate([[np.nan], _rmin(o["l"], n)[:-1]])
    v = np.where(c > ust, 1.0, np.where(c < alt, -1.0, 0.0)); v[np.isnan(ust)] = np.nan
    return v


def _f_supertrend(o, p):
    h, l, c = o["h"], o["l"], o["c"]; atr = _wilder(_tr(h, l, c), p["n"]); hl2 = (h + l) / 2
    out = np.full(len(c), np.nan); yon = 1; ust = alt = None
    for i in range(len(c)):
        if np.isnan(atr[i]): continue
        u, a = hl2[i] + p["carpan"] * atr[i], hl2[i] - p["carpan"] * atr[i]
        if ust is not None:
            yon = 1 if c[i] > ust else -1 if c[i] < alt else yon
            u = min(u, ust) if c[i - 1] <= ust else u; a = max(a, alt) if c[i - 1] >= alt else a
        ust, alt = u, a; out[i] = yon
    return out


def _f_adx(o, p):
    h, l, c = o["h"], o["l"], o["c"]; up = np.diff(h, prepend=h[0]); dn = -np.diff(l, prepend=l[0])
    tr = _wilder(_tr(h, l, c), p["n"])
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = _wilder(np.where((up > dn) & (up > 0), up, 0.0), p["n"]) / tr
        mdi = _wilder(np.where((dn > up) & (dn > 0), dn, 0.0), p["n"]) / tr
        dx = np.abs(pdi - mdi) / np.where(pdi + mdi > 0, pdi + mdi, np.nan) * 100
    ok = ~np.isnan(dx); adx = np.full(len(c), np.nan); adx[ok] = _wilder(dx[ok], p["n"])
    v = np.where(adx > p["esik"], np.sign(pdi - mdi), 0.0); v[np.isnan(adx)] = np.nan
    return v


def _f_stoch(o, p):
    hh, ll = _rmax(o["h"], p["n"]), _rmin(o["l"], p["n"])
    with np.errstate(divide="ignore", invalid="ignore"):
        return _bant((o["c"] - ll) / np.where(hh > ll, hh - ll, np.nan) * 100, p["alt"], p["ust"])


def _f_cci(o, p):
    tp = (o["h"] + o["l"] + o["c"]) / 3; n = p["n"]; m = _sma(tp, n); md = np.full(len(tp), np.nan)
    if len(tp) >= n: md[n - 1:] = np.abs(_sw(tp, n) - m[n - 1:, None]).mean(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return _bant((tp - m) / (0.015 * np.where(md > 0, md, np.nan)), -p["esik"], p["esik"])


def _f_obv(o, p):
    obv = np.cumsum(np.sign(np.diff(o["c"], prepend=o["c"][0])) * o["v"])
    return _fark(obv, _ema(obv, p["n"]))


def _f_mfi(o, p):
    tp = (o["h"] + o["l"] + o["c"]) / 3; mf = tp * o["v"]; d = np.diff(tp, prepend=tp[0])
    pos, neg = _sma(np.where(d > 0, mf, 0.0), p["n"]), _sma(np.where(d < 0, mf, 0.0), p["n"])
    with np.errstate(divide="ignore", invalid="ignore"):
        m = np.where(neg == 0, np.where(pos == 0, 50.0, 100.0), 100 - 100 / (1 + pos / neg))
    m[np.isnan(pos)] = np.nan
    return _bant(m, p["alt"], p["ust"])


def _f_vwap_sapma(o, p):
    tp = (o["h"] + o["l"] + o["c"]) / 3; pv, v = _sma(tp * o["v"], p["n"]), _sma(o["v"], p["n"])
    with np.errstate(divide="ignore", invalid="ignore"):
        vw = pv / np.where(v > 0, v, np.nan)
        return _bant((o["c"] - vw) / vw * 100, -p["esik"], p["esik"])


def _f_govde(o, p):
    with np.errstate(divide="ignore", invalid="ignore"):
        g = (o["c"] - o["o"]) / np.where(o["h"] > o["l"], o["h"] - o["l"], np.nan)
    return _bant(_sma(np.nan_to_num(g), p["n"]), -p["esik"], p["esik"])


def _f_atr_kirilim(o, p):
    atr = _wilder(_tr(o["h"], o["l"], o["c"]), p["n"]); c1 = np.concatenate([[np.nan], o["c"][:-1]])
    with np.errstate(divide="ignore", invalid="ignore"):
        return _bant((o["c"] - c1) / atr, -p["carpan"], p["carpan"])


# kod: (fonksiyon, aile (gosterge_havuzu aile sınıflaması), {parametre: (alt, üst, tip)})
UZAY = dict(
    ema_x=(_f_ema_x, "trend", dict(hizli=(3, 40, int), yavas=(20, 200, int))),
    supertrend=(_f_supertrend, "trend", dict(n=(5, 40, int), carpan=(1.0, 5.0, float))),
    donchian=(_f_donchian, "trend", dict(n=(10, 100, int))),
    adx=(_f_adx, "trend_guc", dict(n=(7, 30, int), esik=(15.0, 40.0, float))),
    rsi=(_f_rsi, "momentum", dict(n=(5, 30, int), alt=(15.0, 45.0, float), ust=(55.0, 85.0, float))),
    roc=(_f_roc, "momentum", dict(n=(3, 60, int), esik=(0.0, 0.01, float))),
    macd=(_f_macd, "momentum", dict(hizli=(5, 20, int), yavas=(20, 60, int), sinyal=(5, 15, int))),
    stoch=(_f_stoch, "momentum", dict(n=(5, 30, int), alt=(10.0, 40.0, float), ust=(60.0, 90.0, float))),
    cci=(_f_cci, "momentum", dict(n=(10, 50, int), esik=(50.0, 200.0, float))),
    bollinger=(_f_bollinger, "volatilite", dict(n=(10, 50, int), k=(1.0, 3.0, float))),
    atr_kirilim=(_f_atr_kirilim, "volatilite", dict(n=(7, 30, int), carpan=(0.3, 2.0, float))),
    obv=(_f_obv, "hacim", dict(n=(10, 100, int))),
    mfi=(_f_mfi, "hacim", dict(n=(7, 30, int), alt=(15.0, 45.0, float), ust=(55.0, 85.0, float))),
    vwap_sapma=(_f_vwap_sapma, "deger", dict(n=(10, 200, int), esik=(0.0, 1.0, float))),
    govde=(_f_govde, "fiyat", dict(n=(1, 10, int), esik=(0.0, 0.5, float))),
)


def ozellikler(o, params, kodlar):
    """(X, eksik) — X: oy matrisi (eksik → 0), eksik: bool matris (ısınma / veri yok)."""
    if not kodlar: return np.zeros((len(o["c"]), 0)), np.zeros((len(o["c"]), 0), bool)
    M = np.stack([UZAY[k][0](o, params[k]) for k in kodlar], axis=1)
    eksik = np.isnan(M)
    return np.where(eksik, 0.0, M), eksik


# ---------------------------------------------------------------------- veri, etiket, bölme
def birlestir(m1, bar_dk):
    """1 dk OHLCV (dict t,o,h,l,c,v; t = başlangıç, UTC sn) → bar_dk mumları; yalnız TAM (bütün dakikaları olan) mumlar."""
    sn = bar_dk * 60; t = np.asarray(m1["t"], np.int64)
    if not len(t) or np.any(t % 60) or np.any(np.diff(t) <= 0): raise ValueError("1 dk zamanları boş / hizasız / sırasız / tekrarlı")
    b = t - t % sn; u, ilk, say = np.unique(b, return_index=True, return_counts=True)
    tam = say == bar_dk; son = ilk + say - 1
    f = lambda k: np.asarray(m1[k], np.float64)
    return dict(t=u[tam], o=f("o")[ilk[tam]], c=f("c")[son[tam]], h=np.maximum.reduceat(f("h"), ilk)[tam],
                l=np.minimum.reduceat(f("l"), ilk)[tam], v=np.add.reduceat(f("v"), ilk)[tam])


def etiket(o, bar_sn, vade):
    """Giriş = sonraki mum açılışı, çıkış = `vade` mum sonraki kapanış (i+vade). Boşluklu pencereler etiketsiz (NaN).
    Dönüş: y (+1/−1/0), ret, label_available_at (çıkış mumunun kapanışı; etiketsizse YOK)."""
    n = len(o["t"]); t = o["t"]; y = np.full(n, np.nan); ret = np.full(n, np.nan); hazir = np.full(n, YOK, np.int64)
    if n > vade:
        i = np.arange(n - vade); ok = t[i + vade] == t[i] + vade * bar_sn
        i = i[ok]; g, c = o["o"][i + 1], o["c"][i + vade]
        y[i] = np.sign(c - g); ret[i] = c / g - 1; hazir[i] = t[i + vade] + bar_sn
    return y, ret, hazir


def bolme(t, hazir, holdout_oran=0.3):
    """Geliştirme / fiziksel holdout: geliştirme satırının etiketi holdout başlamadan hazır olmalı (purge)."""
    s0 = int(t[int(len(t) * (1 - holdout_oran))])
    return hazir < s0, (t >= s0) & (hazir < YOK), s0


def ic_katlar(t, hazir, gelistirme, n_kat):
    ix = np.flatnonzero(gelistirme); n = len(ix)
    sinir = [int(round(i * n / (n_kat + 1))) for i in range(n_kat + 2)]
    for k in range(1, n_kat + 1):
        va = ix[sinir[k]:sinir[k + 1]]
        if not len(va): continue
        tr = ix[:sinir[k]]; tr = tr[hazir[tr] <= t[va[0]]]           # eğitim etiketi doğrulama başlamadan hazır
        if len(tr) >= 50: yield tr, va


# ---------------------------------------------------------------------- modeller
def lojistik(X, y, l2=1.0, tekrar=25):
    Xb = np.hstack([np.ones((len(X), 1)), X]); w = np.zeros(Xb.shape[1]); R = l2 * np.eye(Xb.shape[1]); R[0, 0] = 0
    for _ in range(tekrar):
        p = 1 / (1 + np.exp(-np.clip(Xb @ w, -30, 30)))
        w -= np.linalg.solve((Xb * (p * (1 - p))[:, None]).T @ Xb + R, Xb.T @ (p - y) + R @ w)
    return w


class Model:
    """Ortak arayüz: fit(X, y01) / olasilik(X) / sozluk(); sozluk JSON'a yazılır, yukle() ile aynı olasılık."""

    def __init__(self, tur="lojistik", w=None, ham=None):
        self.tur, self.w, self.ham = tur, w, ham

    def fit(self, X, y):
        if self.tur == "lojistik":
            self.w = np.array([KAL.nicemle(x) for x in lojistik(X, y)])
        elif self.tur == "lightgbm":
            import lightgbm as lgb
            b = lgb.train(dict(objective="binary", num_leaves=7, learning_rate=0.05, min_data_in_leaf=50, bagging_fraction=0.8,
                               bagging_freq=1, seed=7, verbose=-1, num_threads=1, deterministic=True),
                          lgb.Dataset(X, y), num_boost_round=60)               # yerel API: scikit-learn gerekmez
            self.ham = b.model_to_string()
        elif self.tur == "xgboost":
            import xgboost as xgb
            b = xgb.train(dict(objective="binary:logistic", max_depth=3, eta=0.05, subsample=0.8, nthread=1, seed=7),
                          xgb.DMatrix(X, label=y), num_boost_round=60)
            self.ham = bytes(b.save_raw("json")).decode()
        else:
            raise ValueError(f"bilinmeyen model: {self.tur}")
        return self

    def olasilik(self, X):
        if self.tur == "lojistik":
            return 1 / (1 + np.exp(-np.clip(self.w[0] + X @ self.w[1:], -30, 30)))
        if self.tur == "lightgbm":
            import lightgbm as lgb
            return lgb.Booster(model_str=self.ham).predict(X)
        import xgboost as xgb
        b = xgb.Booster(); b.load_model(bytearray(self.ham.encode())); return b.predict(xgb.DMatrix(X))

    def sozluk(self):
        return dict(tur=self.tur, w=None if self.w is None else [float(x) for x in self.w], ham=self.ham)

    @classmethod
    def yukle(cls, d):
        return cls(d["tur"], None if d.get("w") is None else np.array(d["w"]), d.get("ham"))


def adaptorler():
    """{ad: kurulu mu} — LightGBM / XGBoost / River isteğe bağlı; kurulu olmak eğitim kanıtı sayılmaz."""
    out = {"lojistik": True}
    for ad in ("lightgbm", "xgboost", "river"):
        try:
            __import__(ad); out[ad] = True
        except ImportError:
            out[ad] = False
    return out


# ---------------------------------------------------------------------- ölçüm
def olc(p, y, ret, grup, esik=0.0):
    """Etiketli (y ≠ 0) satırlarda log-kayıp, taban oran log-kaybı, isabet ve maliyet / ödeme SONRASI beklenen değer + blok CI."""
    m = ~np.isnan(y) & (y != 0)
    if m.sum() < 20: return dict(n=int(m.sum()))
    yy = (y[m] > 0).astype(float); pp = np.clip(p[m], 1e-6, 1 - 1e-6); q = float(np.clip(yy.mean(), 1e-6, 1 - 1e-6))
    ll = float(-np.mean(yy * np.log(pp) + (1 - yy) * np.log(1 - pp))); ll0 = float(-(q * math.log(q) + (1 - q) * math.log(1 - q)))
    yon = np.where(pp - 0.5 > esik, 1, np.where(0.5 - pp > esik, -1, 0)); s = yon != 0; gercek = np.where(yy > 0, 1, -1)
    if grup == "scalping": r = np.where(s, np.where(yon == gercek, ODEME, -1.0), 0.0)
    else: r = np.where(s, yon * ret[m] * 100 - MALIYET_PCT[grup], 0.0)
    ci = IST.blok_ci(r[s].tolist(), B=300) if s.sum() >= 2 else {}
    return dict(n=int(m.sum()), islem=int(s.sum()), log_kayip=round(ll, 6), taban_log_kayip=round(ll0, 6), dlog=round(ll0 - ll, 6),
                isabet=round(float((yon[s] == gercek[s]).mean()), 4) if s.any() else None,
                ev=round(float(r[s].mean()), 6) if s.any() else None, ev_ci_alt=ci.get("alt"), p_blok=ci.get("p_tek"),
                n_etkin=ci.get("n_etkin"), brier=KAL.brier(pp.tolist(), yy.astype(int).tolist()))


# ---------------------------------------------------------------------- arama
def varsayilan(kod):
    return {a: (tp((lo + hi) / 2) if tp is int else round((lo + hi) / 2, 4)) for a, (lo, hi, tp) in UZAY[kod][2].items()}


def _ic_puan(o, y, t, hazir, gel, kodlar, params, tur, n_kat):
    X, _ = ozellikler(o, params, kodlar); puan = []
    for tr, va in ic_katlar(t, hazir, gel, n_kat):
        trm = tr[~np.isnan(y[tr]) & (y[tr] != 0)]
        if len(trm) < 50: continue
        r = olc(Model(tur).fit(X[trm], (y[trm] > 0).astype(float)).olasilik(X[va]), y[va], np.zeros(len(va)), "btc")
        if "dlog" in r: puan.append(r["dlog"])
    return float(np.median(puan)) if puan else -1e9


def ara(o, y, t, hazir, gel, kodlar, butce, tohum=7, tur="lojistik", motor="otomatik"):
    """Sınırlı arama (deneme sayısı + süre). Amaç: iç katlarda katdışı Δlog-kayıp ortancası. İlk deneme varsayılan orta noktalar.
    Dönüş: (en iyi parametreler, kayıt listesi, motor adı)."""
    bas = time.time(); kayit = []
    puanla = lambda p: kayit.append(dict(p=p, puan=_ic_puan(o, y, t, hazir, gel, kodlar, p, tur, butce["ic_kat"]))) or kayit[-1]["puan"]
    try:
        if motor == "yerel": raise ImportError
        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)

        def amac(tr):
            return puanla({k: {a: (tr.suggest_int(f"{k}.{a}", lo, hi) if tp is int else tr.suggest_float(f"{k}.{a}", lo, hi))
                               for a, (lo, hi, tp) in UZAY[k][2].items()} for k in kodlar})
        st = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=tohum))
        st.enqueue_trial({f"{k}.{a}": v for k in kodlar for a, v in varsayilan(k).items()})
        st.optimize(amac, n_trials=butce["deneme"], timeout=butce["sure_sn"]); ad = f"optuna-tpe {optuna.__version__}"
    except ImportError:
        rng = np.random.default_rng(tohum); ad = "yerel-rastgele"
        for i in range(butce["deneme"]):
            if i and time.time() - bas > butce["sure_sn"]: break
            puanla({k: (varsayilan(k) if i == 0 else {a: (int(rng.integers(lo, hi + 1)) if tp is int else round(float(rng.uniform(lo, hi)), 4))
                                                       for a, (lo, hi, tp) in UZAY[k][2].items()}) for k in kodlar})
    en = max(kayit, key=lambda r: r["puan"])
    return en["p"], kayit, ad


# ---------------------------------------------------------------------- hat
def _hash(*arr):
    h = hashlib.sha256()
    for a in arr: h.update(np.ascontiguousarray(a).tobytes())
    return h.hexdigest()[:16]


def rejim_profili(o, p, y, ret, grup, maske):
    """Holdout içinde rejim kırılımı: oynaklık (ATR% için GEÇMİŞ 500 mumun 33/66 yüzdeliği) × trend (EMA 100'ün 10 mum eğimi)."""
    atrp = _wilder(_tr(o["h"], o["l"], o["c"]), 14) / o["c"]; n = len(atrp)
    s1 = np.full(n, np.nan); s2 = np.full(n, np.nan)
    for i in range(500, n, 25):                                  # 25 mumda bir güncellenen, yalnız geçmişten eşik (ileri doldurma)
        w = atrp[i - 500:i]; w = w[~np.isnan(w)]
        if len(w) > 100: s1[i:i + 25], s2[i:i + 25] = np.percentile(w, [33, 66])
    vol = np.where(np.isnan(s1), "", np.where(atrp < s1, "dusuk", np.where(atrp < s2, "orta", "yuksek")))
    e = _ema(o["c"], 100); egim = np.sign(e - np.concatenate([[np.nan] * 10, e[:-10]]))
    out = {}
    for v in ("dusuk", "orta", "yuksek"):
        for tr_, ad in ((1, "yukari"), (-1, "asagi")):
            m = maske & (vol == v) & (egim == tr_)
            r = olc(p[m], y[m], ret[m], grup) if m.sum() >= 20 else dict(n=int(m.sum()))
            out[f"{v}_{ad}"] = {k: r.get(k) for k in ("n", "islem", "dlog", "isabet", "ev")}
    return out


def calistir(m1, profil, butce=None, tohum=7, tur="lojistik", motor="otomatik", kodlar=None, kanit_turu="gercek_veri", vade=1,
             ablasyon=True, onbellek=None):
    """profil: dict(id, grup, mum_dk). Dönüş: JSON'a yazılabilir artefakt. Hiçbir canlı dosyaya / veritabanına yazmaz.
    onbellek: nexora.v8.onbellek.BarOnbellek — aynı feed'in bar birleştirmesi profiller arasında paylaşılır (madde 9)."""
    butce = {k: min(v, UST_SINIR[k]) for k, v in dict(BUTCE, **(butce or {})).items()}
    bas = time.time(); grup = profil["grup"]; bar = int(profil["mum_dk"])
    o = onbellek.al(m1, bar, birlestir) if onbellek is not None else birlestir(m1, bar)
    if len(o["t"]) > butce["satir"]: o = {k: v[-butce["satir"]:] for k, v in o.items()}
    if len(o["t"]) < 600: raise ValueError(f"{profil['id']}: yetersiz tam mum ({len(o['t'])} < 600)")
    y, ret, hazir = etiket(o, bar * 60, vade); t = o["t"]
    gel, hold, s0 = bolme(t, hazir)
    kodlar = list(kodlar or UZAY)
    params, kayit, motor_ad = ara(o, y, t, hazir, gel, kodlar, butce, tohum, tur, motor)
    X, eksik = ozellikler(o, params, kodlar)
    egm = gel & ~np.isnan(y) & (y != 0)
    m = Model(tur).fit(X[egm], (y[egm] > 0).astype(float))
    art = m.sozluk(); m2 = Model.yukle(json.loads(json.dumps(art)))            # serileştirilmiş = değerlendirilen
    p = m2.olasilik(X); parite = float(np.max(np.abs(p - m.olasilik(X))))
    abl = []
    if ablasyon:                                                                # ileri seçim YALNIZ iç katlarla
        secili, kalan = [], list(kodlar)
        for k in ABLASYON_K:
            if k > len(kodlar): abl.append(dict(k=k, durum="gösterge sayısı yetersiz", mevcut=len(kodlar))); continue
            while len(secili) < k:
                en = max(kalan, key=lambda c: _ic_puan(o, y, t, hazir, gel, secili + [c], params, tur, butce["ic_kat"]))
                secili.append(en); kalan.remove(en)
            Xa, _ = ozellikler(o, params, secili); ma = Model(tur).fit(Xa[egm], (y[egm] > 0).astype(float))
            abl.append(dict(k=k, gostergeler=list(secili), aile=len({UZAY[c][1] for c in secili}),
                            ic_puan=_ic_puan(o, y, t, hazir, gel, secili, params, tur, butce["ic_kat"]),
                            holdout_yalniz_rapor=olc(ma.olasilik(Xa[hold]), y[hold], ret[hold], grup)))
    aile = sorted({UZAY[c][1] for c in kodlar})
    neden = ([f"bağımsız aile {len(aile)} < {EN_AZ_AILE}"] if len(aile) < EN_AZ_AILE else [])
    if kanit_turu != "gercek_veri": neden.append(f"kanıt türü {kanit_turu}: performans kanıtı değil")
    neden += ["holdout bu çalıştırmada açıldı → onay için YENİ, kullanılmamış dış dönem gerekir", "manuel onay yok"]
    return dict(
        surum="v8-egitim-1", profil=profil["id"], grup=grup, mum_dk=bar, vade_mum=vade, kanit_turu=kanit_turu,
        veri=dict(mum=int(len(t)), t_ilk=int(t[0]), t_son=int(t[-1]), holdout_baslangic=s0, veri_hash=_hash(t, o["c"], o["v"])),
        arama=dict(motor=motor_ad, deneme=len(kayit), butce=butce, en_iyi_ic_puan=max(r["puan"] for r in kayit),
                   amac="iç katlarda katdışı Δlog-kayıp ortancası (taban orana göre)"),
        gostergeler=kodlar, parametre=params, aileler=aile, model=art,
        model_hash=KAL.model_hash(dict(m=art, p=params, k=kodlar)), serilestirme_parite_maks=parite,
        katki=(sorted(([c, float(w)] for c, w in zip(kodlar, m.w[1:])), key=lambda z: -abs(z[1])) if tur == "lojistik" else None),
        gelistirme=olc(p[egm], y[egm], ret[egm], grup), holdout=olc(p[hold], y[hold], ret[hold], grup), ablasyon=abl,
        rejim=rejim_profili(o, p, y, ret, grup, hold), eksik_oran=round(float(eksik[hold].mean()), 4) if hold.any() else None,
        adaptorler=adaptorler(), sure_sn=round(time.time() - bas, 2), kod_hash=kod_hash(),
        aktivasyon=dict(izin=False, neden=neden))


def kod_hash():
    with open(os.path.abspath(__file__), "rb") as f: return hashlib.sha256(f.read()).hexdigest()[:16]


def fixture(n_dk=60 * 24 * 20, tohum=1, t0=1_795_996_800):
    """Sentetik 1 dk OHLCV (12 saatte bir sürüklenme değiştiren rastgele yürüyüş). YALNIZ işlev testi: kanit_turu='fixture'."""
    r = np.random.default_rng(tohum); mu = np.repeat(r.normal(0, 2e-4, n_dk // 720 + 1), 720)[:n_dk]
    c = 100 * np.exp(np.cumsum(mu + r.normal(0, 1e-3, n_dk))); o = np.concatenate([[100.0], c[:-1]])
    h = np.maximum(o, c) * (1 + np.abs(r.normal(0, 3e-4, n_dk))); l = np.minimum(o, c) * (1 - np.abs(r.normal(0, 3e-4, n_dk)))
    return dict(t=t0 + 60 * np.arange(n_dk, dtype=np.int64), o=o, h=h, l=l, c=c, v=r.uniform(1, 50, n_dk))
