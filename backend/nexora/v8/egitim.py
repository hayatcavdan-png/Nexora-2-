"""Kapanış görevi 5: 27 profil için ÇALIŞTIRILABİLİR eğitim hattı (çevrimdışı; üretim sunucusunda ağır eğitim yok).

Akış (her profil ayrı): mum → UTC hizalı birleştirme (180 dk = tam UTC 3 saat) → parametreli özellik ailesi → İÇ walk-forward
(purge + embargo, etiket erişim anı) içinde parametre araması → aile/küme seçimi → model (lojistik referans | hafif GBM adaptörü)
→ iç katlarda Platt kalibrasyonu → DIŞ (geliştirme sonu) blokta tek değerlendirme → ablasyon + kombinasyon araştırması → artefakt.

Kurallar:
  - Dış blok seçim/optimizasyon/kalibrasyonda HİÇ okunmaz; yalnız son değerlendirme. Bu blok yeni holdout DEĞİLDİR (tarih defteri);
    sonuç en çok RESEARCH olur. VALIDATED / APPROVED bu modülde üretilemez.
  - Parametre araması bütçelidir (deneme sayısı artefakta yazılır). Optuna kuruluysa TPE adaptörü, yoksa tohumlu rastgele arama;
    hangisinin kullanıldığı artefakttadır. Paket kurulu olması eğitim kanıtı sayılmaz.
  - Model adaptörleri: 'lojistik' (numpy, referans) her zaman; 'gbm' scikit-learn HistGradientBoosting kuruluysa; LightGBM /
    XGBoost / River yalnız kuruluysa kayda girer (yoksa YOK olarak raporlanır, taklit edilmez).
  - Skor ≠ olasılık: olasılık iddiası yalnız iç katlarda kalibre edilmiş ve dış blokta ECE raporlanmış modelde 'kalibre' etiketiyle.
  - ≥ 10 bağımsız aile şartı aktivasyon içindir: aile sayısı yetmezse model 'arastirma' kalır, gölgeye yüklenmez.
"""
import hashlib, json, math, os, random, time
from dataclasses import asdict, dataclass, field

import numpy as np

from nexora.v8 import istatistik as IST

EGITIM_SURUM = "v8-egitim-3"   # 3: göstergeye özgü ısınma (seçim sonrası satır maskesi); kapsam="genis" aşamalı arama; 2: Scalping sabit ödeme → HL perp maliyetli getiri; SC tahmin ufku ayrı
# gidiş-dönüş maliyet varsayımı % (lab sözleşmesi; gerçek maliyet değil). Scalping artık HL perp PAPER sözleşmesi (scalp_urun):
# 2 × (taker + kayma varsayımı) + BTC/ETH/SOL için en geniş spread vekili — sabit ödeme yok.
from nexora.v8 import scalp_urun as _SU
UCRET_PCT = dict(hl=0.13, btc=0.20,
                 scalping=round(2 * (_SU.TAKER_PCT + _SU.KAYMA_VARSAYIM_PCT) + max(_SU.SPREAD_VARSAYIM_PCT.values()), 6))
ODEME = None                                         # ARŞİV: sabit ödeme (0,85) modeli kaldırıldı; v8 eğitimi kullanmaz
EN_AZ_AILE = 10
KOMBINASYON = (2, 3, 5, 7, 10, 15)


# ---------------------------------------------------------------------------------------------------------------- veri
def utc_birlestir(mumlar, dk):
    """1 dk mumları UTC sınırına hizalı `dk` dakikalık mumlara birleştirir. Mum başlangıcı t % (dk·60) == 0; bir dakika bile eksikse
    o mum ÜRETİLMEZ (boşluk doldurulmaz). İlk O, en yüksek H, en düşük L, son C, toplam V. Dönüş: numpy (t, o, h, l, c, v)."""
    if dk == 1:
        a = np.asarray([m[:6] for m in mumlar], float); return a
    sn = dk * 60; kova = {}
    for m in mumlar:
        t = int(m[0]); b = t - t % sn; kova.setdefault(b, []).append(m)
    out = []
    for b in sorted(kova):
        ms = sorted(kova[b], key=lambda x: x[0])
        if len(ms) != dk or ms[0][0] != b or any(ms[i][0] != b + 60 * i for i in range(dk)): continue
        out.append((b, ms[0][1], max(x[2] for x in ms), min(x[3] for x in ms), ms[-1][4], sum(x[5] for x in ms)))
    return np.asarray(out, float).reshape(-1, 6)


def sentetik_1dk(n, tohum=1, rejim=True, t0=1795996800):
    """Test/fixture: rejim değiştiren sentetik 1 dk seri (gerçek piyasa değildir; performans iddiası için kullanılamaz)."""
    r = np.random.default_rng(tohum); egilim = np.repeat(r.normal(0, 3e-4, n // 600 + 1), 600)[:n] if rejim else np.zeros(n)
    ret = egilim + r.normal(0, 1.2e-3, n); c = 100 * np.exp(np.cumsum(ret)); o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) * (1 + np.abs(r.normal(0, 4e-4, n))); l = np.minimum(o, c) * (1 - np.abs(r.normal(0, 4e-4, n)))
    v = r.uniform(5, 50, n)
    return [(t0 + 60 * i, float(o[i]), float(h[i]), float(l[i]), float(c[i]), float(v[i])) for i in range(n)]


# ---------------------------------------------------------------------------------------------------------------- özellikler
def _ema(x, n):
    out = np.full(len(x), np.nan); k = 2 / (n + 1)
    if len(x) < n: return out
    v = x[:n].mean(); out[n - 1] = v
    for i in range(n, len(x)): v += k * (x[i] - v); out[i] = v
    return out


def _sma(x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n: c = np.cumsum(np.r_[0.0, x]); out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def _rsi(c, n):
    d = np.diff(c, prepend=c[0]); u = np.where(d > 0, d, 0.0); dn = np.where(d < 0, -d, 0.0)
    au, ad = _wilder(u, n), _wilder(dn, n)
    with np.errstate(divide="ignore", invalid="ignore"): return 100 - 100 / (1 + au / ad)


def _wilder(x, n):
    out = np.full(len(x), np.nan)
    if len(x) < n + 1: return out
    v = x[1:n + 1].mean(); out[n] = v
    for i in range(n + 1, len(x)): v += (x[i] - v) / n; out[i] = v
    return out


def _isaret(x):
    return np.where(np.isnan(x), np.nan, np.sign(x))


def _maxmin(x, n, f):
    out = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)): out[i] = f(x[i - n + 1:i + 1])
    return out


# (kod, aile, parametre uzayı {ad: (alt, üst, tam_sayı)}, hesap(a, p) → −1/0/+1/NaN, Dot kimliği)
def _f_ema_x(a, p): f, s = int(p["hizli"]), int(p["yavas"]); return _isaret(_ema(a["c"], f) - _ema(a["c"], max(s, f + 1)))
def _f_sma(a, p): return _isaret(a["c"] - _sma(a["c"], int(p["n"])))
def _f_rsi(a, p):
    r = _rsi(a["c"], int(p["n"])); lo, hi = p["alt"], p["ust"]
    return np.where(np.isnan(r), np.nan, np.where(r < lo, 1.0, np.where(r > hi, -1.0, 0.0)))
def _f_macd(a, p):
    m = _ema(a["c"], int(p["hizli"])) - _ema(a["c"], int(p["yavas"])); s = _ema(np.nan_to_num(m), int(p["sinyal"]))
    s[np.isnan(m)] = np.nan; return _isaret(m - s)
def _f_roc(a, p): n = int(p["n"]); c = a["c"]; r = np.full(len(c), np.nan); r[n:] = c[n:] / c[:-n] - 1; return _isaret(r)
def _f_donchian(a, p):
    n = int(p["n"]); hi = np.r_[np.nan, _maxmin(a["h"], n, np.max)[:-1]]; lo = np.r_[np.nan, _maxmin(a["l"], n, np.min)[:-1]]
    return np.where(np.isnan(hi), np.nan, np.where(a["c"] > hi, 1.0, np.where(a["c"] < lo, -1.0, 0.0)))
def _f_boll(a, p):
    n, k = int(p["n"]), p["k"]; m = _sma(a["c"], n); sd = np.full(len(m), np.nan)
    for i in range(n - 1, len(m)): sd[i] = a["c"][i - n + 1:i + 1].std()
    return np.where(np.isnan(m), np.nan, np.where(a["c"] < m - k * sd, 1.0, np.where(a["c"] > m + k * sd, -1.0, 0.0)))
def _f_stoch(a, p):
    n = int(p["n"]); hh, ll = _maxmin(a["h"], n, np.max), _maxmin(a["l"], n, np.min)
    with np.errstate(invalid="ignore", divide="ignore"): k = 100 * (a["c"] - ll) / (hh - ll)
    d = _sma(np.nan_to_num(k, nan=50.0), int(p["d"])); d[np.isnan(k)] = np.nan
    return _isaret(k - d)
def _f_obv(a, p):
    d = np.sign(np.diff(a["c"], prepend=a["c"][0])); obv = np.cumsum(d * a["v"]); n = int(p["n"])
    r = np.full(len(obv), np.nan); r[n:] = obv[n:] - obv[:-n]; return _isaret(r)
def _f_atr_mom(a, p):
    n = int(p["n"]); tr = np.maximum(a["h"] - a["l"], np.abs(a["h"] - np.r_[a["c"][0], a["c"][:-1]]))
    atr = _wilder(tr, 14); r = np.full(len(a["c"]), np.nan); r[n:] = (a["c"][n:] - a["c"][:-n])
    return np.where(np.isnan(atr), np.nan, np.where(r > p["k"] * atr, 1.0, np.where(r < -p["k"] * atr, -1.0, 0.0)))
def _f_vwap_sapma(a, p):
    n = int(p["n"]); pv = _sma(a["c"] * a["v"], n); vv = _sma(a["v"], n)
    with np.errstate(invalid="ignore", divide="ignore"): return _isaret(a["c"] - pv / vv)
def _f_ters_donus(a, p):
    n = int(p["n"]); z = np.full(len(a["c"]), np.nan); c = a["c"]
    for i in range(n, len(c)):
        w = np.diff(np.log(c[i - n:i + 1])); s = w.std()
        z[i] = 0.0 if s == 0 else -np.sign(w.sum()) * (abs(w.sum()) / (s * math.sqrt(n)) > p["z"])
    return z


OZELLIKLER = (
    ("ema_x", "trend", dict(hizli=(3, 24, True), yavas=(10, 100, True)), _f_ema_x, "EMA"),
    ("sma_fiyat", "trend", dict(n=(5, 120, True)), _f_sma, "SMA"),
    ("rsi_aralik", "osilator", dict(n=(5, 40, True), alt=(15, 45, False), ust=(55, 85, False)), _f_rsi, "RSI"),
    ("macd", "momentum", dict(hizli=(4, 24, True), yavas=(12, 80, True), sinyal=(3, 20, True)), _f_macd, "MACD"),
    ("roc", "getiri_momentum", dict(n=(2, 100, True)), _f_roc, "ROC"),
    ("donchian", "kirilim", dict(n=(5, 120, True)), _f_donchian, "DONCHIAN"),
    ("bollinger", "volatilite_bant", dict(n=(5, 60, True), k=(1.5, 3.5, False)), _f_boll, "BBANDS"),
    ("stoch", "aralik_stokastik", dict(n=(5, 40, True), d=(2, 12, True)), _f_stoch, "STOCH"),
    ("obv_egim", "hacim", dict(n=(3, 60, True)), _f_obv, "OBV"),
    ("atr_momentum", "volatilite_normalize", dict(n=(3, 40, True), k=(0.5, 3.0, False)), _f_atr_mom, "ATR"),
    ("vwap_sapma", "deger", dict(n=(10, 120, True)), _f_vwap_sapma, "VWAP"),
    ("ters_donus", "ortalamaya_donus", dict(n=(5, 60, True), z=(0.5, 3.0, False)), _f_ters_donus, None),
)
OZ = {k: (a, u, f, d) for k, a, u, f, d in OZELLIKLER}
VARSAYILAN = dict(ema_x=dict(hizli=12, yavas=26), sma_fiyat=dict(n=30), rsi_aralik=dict(n=14, alt=30, ust=70),
                  macd=dict(hizli=12, yavas=26, sinyal=9), roc=dict(n=10), donchian=dict(n=20), bollinger=dict(n=20, k=2.0),
                  stoch=dict(n=14, d=3), obv_egim=dict(n=10), atr_momentum=dict(n=10, k=1.0), vwap_sapma=dict(n=30),
                  ters_donus=dict(n=20, z=1.5))
# Geniş parametre kapsamı (master komut §6): 29 ek parametrik aile OZ'ye eklenir ama OZELLIKLER'e EKLENMEZ → varsayılan ("temel")
# eğitim, motor27, scalp_lab_perp davranışı değişmez; yalnız egit(kapsam="genis") aşamalı aramada kullanılır.
from nexora.v8 import parametre_zekasi as _PZ
for _k, (_aile, _uzay, _f, _vars, *_r) in _PZ.GENIS.items():
    OZ[_k] = (_aile, _uzay, _f, None); VARSAYILAN[_k] = dict(_vars)
GENIS_K = 6                                          # aşama 2'ye geçen en iyi geniş aile sayısı


def parcalar(t, tf):
    return np.split(np.arange(len(t)), np.flatnonzero(np.diff(t) != tf) + 1)

def koruma(a, prof, isinma=147):
    """Gap-reset masks; stride anchored to UTC grid (not to compressed row count)."""
    t = a["t"]; ok = np.zeros(len(t), dtype=bool)
    for ii in parcalar(t, prof.tf):
        ok[ii[isinma:]] = True
    return ok & ((t // prof.tf) % prof.karar_bar == 0)

def ozellik(a, kod, p):
    tf = a.get("_tf")
    if tf is None: return OZ[kod][2](a, p)
    out = np.full(len(a["t"]), np.nan)
    from nexora.v8 import isinma as IS
    w = max(147, IS.gereken_bar(kod, p))
    for ii in parcalar(a["t"], tf):
        if len(ii) <= w: continue
        sl = slice(ii[0], ii[-1]+1)
        seg = {k:v[sl] for k,v in a.items() if k != "_tf"}
        f = np.array(OZ[kod][2](seg, p), dtype=float, copy=True)
        f[:w] = np.nan
        out[sl] = f
    return out


# ---------------------------------------------------------------------------------------------------------------- etiket / katlar
@dataclass
class Profil:
    id: str
    grup: str
    mum_dk: int
    ufuk_bar: int = 1                 # tahmin ufku (bar); vade = ufuk (HL/BTC pozisyon tutma, SC sabit vade varsayımı)
    karar_bar: int = 1                # karar sıklığı (bar)

    @property
    def tf(self): return self.mum_dk * 60


def etiketle(a, prof):
    """y: ufuk sonunda yön (+1/−1, eşit 0), ret: ileri getiri, karar_at = bar kapanışı, etiket_at = karar + ufuk + 60 sn."""
    c, t = a["c"], a["t"]; u = prof.ufuk_bar; n = len(c)
    ret = np.full(n, np.nan); ret[:n - u] = c[u:] / c[:-u] - 1
    # ileri bar gerçekten ardışık değilse (UTC boşluk) etiket yok
    ok = np.zeros(n, bool); ok[:n - u] = (t[u:] - t[:-u]) == u * prof.tf
    ret[~ok] = np.nan
    y = np.where(np.isnan(ret), 0, np.sign(ret)).astype(np.int8)
    karar = t + prof.tf; etiket = karar + u * prof.tf + 60
    return y, ret, karar, etiket


def bolumle(karar, etiket, dis_oran=0.2):
    """Geliştirme (iç) ve dış blok: dış blok son %dis_oran; geliştirme satırının ETİKETİ dış blok başlamadan bilinmeli (purge)."""
    sinir = karar[int(len(karar) * (1 - dis_oran))]
    return etiket < sinir, karar >= sinir


def ic_katlar(karar, etiket, ix, n_kat=3, embargo=0):
    """İleri yürüyen iç katlar (yalnız ix içinde): eğitim etiketi doğrulama başlamadan + embargo bilinir."""
    n = len(ix)
    if n < 4 * n_kat: return []
    s = [int(round(i * n / (n_kat + 1))) for i in range(n_kat + 2)]; out = []
    for k in range(1, n_kat + 1):
        va = ix[s[k]:s[k + 1]]; bas = karar[va[0]]
        tr = ix[:s[k]]; tr = tr[etiket[tr] + embargo <= bas]
        if len(tr) and len(va): out.append((tr, va))
    return out


# ---------------------------------------------------------------------------------------------------------------- modeller
def _lojistik(X, y, l2=1.0, tekrar=25):
    Xb = np.hstack([np.ones((len(X), 1)), X]); w = np.zeros(Xb.shape[1]); R = l2 * np.eye(Xb.shape[1]); R[0, 0] = 0
    for _ in range(tekrar):
        p = 1 / (1 + np.exp(-np.clip(Xb @ w, -30, 30)))
        w -= np.linalg.solve((Xb * (p * (1 - p))[:, None]).T @ Xb + R, Xb.T @ (p - y) + R @ w)
    return w


class Lojistik:
    ad = "lojistik"
    def fit(self, X, y): self.w = _lojistik(X, y.astype(float)); return self
    def p(self, X): return 1 / (1 + np.exp(-np.clip(self.w[0] + X @ self.w[1:], -30, 30)))
    def artefakt(self): return dict(tur=self.ad, w=[float(x) for x in self.w])


class HafifGBM:
    ad = "gbm"
    def fit(self, X, y):
        from sklearn.ensemble import HistGradientBoostingClassifier
        self.m = HistGradientBoostingClassifier(max_iter=60, max_depth=3, learning_rate=0.05, l2_regularization=1.0,
                                                random_state=20261205).fit(X, y.astype(int)); return self
    def p(self, X): return self.m.predict_proba(X)[:, 1]
    def artefakt(self): return dict(tur=self.ad, not_="sklearn HistGradientBoosting; ağırlıklar artefakta serileştirilmez (pickle yok)")


def adaptorler():
    """{ad: (sınıf | None, durum)} — gerçek içe aktarma denemesiyle. Kurulu olmayan adaptör YOK (neden ile) raporlanır;
    LightGBM / XGBoost gerçek fit/predict sınıflarıdır (nexora.v8.ml_adaptor), River çevrimiçi öğrenme içindir (toplu değil)."""
    from nexora.v8 import ml_adaptor as MA
    d = MA.durum(); out = dict(lojistik=(Lojistik, "var (numpy referans)"))
    out["gbm"] = (HafifGBM, f"var (scikit-learn {d['sklearn'].get('surum')})") if d["sklearn"]["var"] else (None, "YOK: scikit-learn")
    for ad in ("lightgbm", "xgboost"):
        out[ad] = (MA.TOPLU[ad], f"var ({d[ad]['surum']})") if d[ad]["var"] else (None, f"YOK: {d[ad]['neden']}")
    out["river"] = (None, f"var ({d['river']['surum']}) — çevrimiçi (Master yaşam döngüsü)" if d["river"]["var"]
                    else f"YOK: {d['river']['neden']}")
    out["optuna"] = (None, f"var ({d['optuna']['surum']}) — parametre araması" if d["optuna"]["var"] else f"YOK: {d['optuna']['neden']}")
    return out


def platt(p, y):
    """İç katdışı tahminlerden Platt ölçekleme (a, b): p' = σ(a·logit(p) + b)."""
    z = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    w = _lojistik(z[:, None], y.astype(float), l2=1e-3); return float(w[1]), float(w[0])


def platt_uygula(p, ab):
    a, b = ab; z = np.log(np.clip(p, 1e-6, 1 - 1e-6) / (1 - np.clip(p, 1e-6, 1 - 1e-6)))
    return 1 / (1 + np.exp(-(a * z + b)))


def logloss(p, y):
    p = np.clip(p, 1e-9, 1 - 1e-9); return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def ece(p, y, kutu=10):
    b = np.minimum((p * kutu).astype(int), kutu - 1); e = 0.0
    for k in range(kutu):
        m = b == k
        if m.any(): e += m.mean() * abs(p[m].mean() - y[m].mean())
    return float(e)


# ---------------------------------------------------------------------------------------------------------------- arama
class _Rastgele:
    ad = "tohumlu-rastgele"
    def __init__(self, tohum): self.r = random.Random(tohum)
    def oner(self, uzay):
        return {k: (self.r.randint(int(a), int(b)) if tam else round(self.r.uniform(a, b), 3)) for k, (a, b, tam) in uzay.items()}


def _optuna_var():
    import importlib.util as u
    return u.find_spec("optuna") is not None


def optuna_deposu(url):
    """Kalıcı Optuna deposu. SQLite: kilit beklemesi 60 sn (paralel işçiler). Şema yaratma yarışını önlemek için süreç havuzundan
    ÖNCE bir kez çağrılmalıdır (kaggle_egitim.main)."""
    import optuna
    if isinstance(url, str) and url.startswith("sqlite"):
        return optuna.storages.RDBStorage(url, engine_kwargs=dict(connect_args=dict(timeout=60)))
    return url


def ara(a, y, karar, etiket, gel, kod, butce, tohum, embargo, maliyet, yontem_zorla=None, depo=None, calisma=None):
    """Bir özelliğin parametresini YALNIZ geliştirme iç katlarında seçer. Amaç: katdışı yön isabetinin baz orandan farkı (|z|);
    ters bilgi de bilgidir (işaret modelde öğrenilir). Dönüş: (en iyi p, deneme listesi, yöntem)."""
    uzay = OZ[kod][1]
    def puan(p):
        if "yavas" in p and "hizli" in p and p["yavas"] <= p["hizli"]: return None
        if "ust" in p and "alt" in p and p["ust"] <= p["alt"]: return None
        f = ozellik(a, kod, p); zs = []
        for tr, va in ic_katlar(karar, etiket, gel, 3, embargo):
            m = va[(~np.isnan(f[va])) & (f[va] != 0) & (y[va] != 0)]
            if len(m) < 30: return None
            dog = (np.sign(f[m]) == y[m]).mean(); q = 0.5
            zs.append((dog - q) / math.sqrt(q * (1 - q) / len(m)))
        return float(np.median(np.abs(zs))) if zs else None
    denemeler = []
    if yontem_zorla == "optuna" and not _optuna_var():
        from nexora.v8.ml_adaptor import AdaptorYok
        raise AdaptorYok("optuna", "kurulu değil")
    if _optuna_var() and yontem_zorla != "rastgele":
        import optuna
        optuna.logging.set_verbosity(optuna.logging.WARNING)
        def obj(tr):
            p = {k: (tr.suggest_int(k, int(lo), int(hi)) if tam else tr.suggest_float(k, lo, hi)) for k, (lo, hi, tam) in uzay.items()}
            s = puan(p); denemeler.append(dict(p=p, puan=s)); return -1e9 if s is None else s
        if depo:                                   # kalıcı Optuna kontrol noktası: tamamlanan denemeler TEKRAR çalıştırılmaz
            st = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=tohum), storage=optuna_deposu(depo),
                                     study_name=f"{calisma}:{kod}", load_if_exists=True)
            biten = [t for t in st.trials if t.state.name == "COMPLETE"]
            kalan = max(0, butce - len(biten))
            if kalan: st.optimize(obj, n_trials=kalan)
            denemeler[:] = [dict(p=t.params, puan=None if t.value is None or t.value <= -1e8 else float(t.value))
                            for t in st.trials if t.state.name == "COMPLETE"][:max(butce, len(biten))]
            yontem = f"optuna-tpe (kalıcı; önceki {len(biten)}, yeni {kalan})"
        else:
            optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=tohum)).optimize(obj, n_trials=butce)
            yontem = "optuna-tpe"
    else:
        g = _Rastgele(tohum); yontem = g.ad
        aday = [VARSAYILAN[kod]] + [g.oner(uzay) for _ in range(butce - 1)]
        for p in aday: denemeler.append(dict(p=p, puan=puan(p)))
    gecerli = [d for d in denemeler if d["puan"] is not None]
    if not gecerli: return None, denemeler, yontem
    en = max(gecerli, key=lambda d: d["puan"])
    return en["p"], denemeler, yontem


# ---------------------------------------------------------------------------------------------------------------- hat
def _X(a, secim):
    return np.column_stack([np.nan_to_num(ozellik(a, k, p), nan=0.0) for k, p in secim]) if secim else np.zeros((len(a["c"]), 0))


def _degerlendir(p, y01, ret, yon_esik, prof, maliyet):
    yon = np.where(p - 0.5 > yon_esik, 1, np.where(0.5 - p > yon_esik, -1, 0))
    # HL / BTC / Scalping (perp): yön × ileri getiri − pozisyon değişiminde maliyet (sabit ödeme yok)
    dp = np.abs(np.diff(yon, prepend=0)); r = yon * ret * 100 - dp * maliyet / 2
    return yon, r


def egit(mumlar_1dk, prof, butce=12, tohum=20261205, model="lojistik", dis_oran=0.2, aile_esik=EN_AZ_AILE, arama_yontemi="otomatik",
         optuna_depo=None, calisma=None, kapsam="temel", genis_k=GENIS_K):
    """Bir profilin uçtan uca eğitimi. Dönüş: artefakt dict (model_hash dahil). Ağ yok, dosya yazmaz."""
    bas = time.time()
    b = utc_birlestir(mumlar_1dk, prof.mum_dk)
    if len(b) < 400: return dict(profil=prof.id, durum="DATA_BLOCKED", neden=f"yetersiz tam UTC bar ({len(b)})")
    a = dict(t=b[:, 0].astype(np.int64), o=b[:, 1], h=b[:, 2], l=b[:, 3], c=b[:, 4], v=b[:, 5])
    a["_tf"] = prof.tf                                  # boşluk sıfırlama her zaman açık (gösterge boşluk üzerinden hesaplanmaz)
    y, ret, karar, etiket = etiketle(a, prof)
    gel_m, dis_m = bolumle(karar, etiket, dis_oran)
    valid = koruma(a, prof, getattr(prof, "_dot_warmup", 147)) if "_tf" in a else np.ones(len(y),dtype=bool)
    gel = np.flatnonzero(gel_m & (y != 0) & valid); dis = np.flatnonzero(dis_m & (y != 0) & valid)
    if not len(gel) or not len(dis): return dict(profil=prof.id,durum="DATA_BLOCKED",neden="gap-reset sonrası geliştirme/tanı kararı yok")
    emb = prof.tf * prof.ufuk_bar; maliyet = UCRET_PCT.get(prof.grup, 0.0)
    # 1) parametre araması (iç katlar) — her özellik ailesi
    arama, secim, deneme_say = {}, [], 0
    for kod, aile, *_ in OZELLIKLER:
        try:
            p, den, yontem = ara(a, y, karar, etiket, gel, kod, butce, tohum, emb, maliyet,
                                 None if arama_yontemi == "otomatik" else arama_yontemi, depo=optuna_depo, calisma=calisma or prof.id)
        except Exception as e:                          # AdaptorYok (optuna zorlandı) → açık engel, sessiz geçiş yok
            from nexora.v8.ml_adaptor import AdaptorYok
            if isinstance(e, AdaptorYok):
                return dict(profil=prof.id, durum="ENV_BLOCKED", neden=str(e), kurulum="pip install -r backend/requirements-ml.txt")
            raise
        deneme_say += len(den)
        arama[kod] = dict(aile=aile, secilen=p, deneme=len(den), yontem=yontem,
                          en_iyi=max((d["puan"] for d in den if d["puan"] is not None), default=None))
        arama[kod]["varsayilan"] = VARSAYILAN[kod]; arama[kod]["optimize"] = p is not None and p != VARSAYILAN[kod]
        if p is not None: secim.append((kod, p))
    if kapsam == "genis":                               # AŞAMALI: 1) her geniş aile yalnız varsayılanla (1 deneme) 2) en iyi K'ya bütçe
        on = []
        for kod in _PZ.GENIS:
            p0, den0, _ = ara(a, y, karar, etiket, gel, kod, 1, tohum, emb, maliyet, "rastgele")
            deneme_say += len(den0); pu = den0[0]["puan"] if den0 else None
            arama[kod] = dict(aile=OZ[kod][0], asama=1, secilen=None, deneme=len(den0), yontem="varsayılan (aşama 1)",
                              varsayilan=VARSAYILAN[kod], varsayilan_puan=pu, optimize=False)
            if pu is not None: on.append((pu, kod))
        for pu, kod in sorted(on, reverse=True)[:max(0, int(genis_k))]:
            p, den, yontem = ara(a, y, karar, etiket, gel, kod, butce, tohum, emb, maliyet,
                                 None if arama_yontemi == "otomatik" else arama_yontemi, depo=optuna_depo, calisma=calisma or prof.id)
            deneme_say += len(den)
            arama[kod].update(asama=2, secilen=p, deneme=arama[kod]["deneme"] + len(den), yontem=yontem,
                              en_iyi=max((d["puan"] for d in den if d["puan"] is not None), default=None),
                              optimize=p is not None and p != VARSAYILAN[kod])
            if p is not None: secim.append((kod, p))
    if not secim: return dict(profil=prof.id, durum="DATA_BLOCKED", neden="iç katlarda yeterli sinyal yok")
    # Göstergeye özgü ısınma (master komut §14): satırlar SEÇİLEN parametrelerin ısınmasından sonra başlar (arama uzayının üst
    # sınırına göre ortak ısınma değil). Isınmadaki NaN → 0 (nötr) ile karışmaz: o satırlar model eğitimi/değerlendirmesine girmez.
    from nexora.v8 import isinma as IS
    isn = IS.profil_isinma(secim, prof.mum_dk)["bar"]
    v2 = koruma(a, prof, max(IS.ISINMA_TABAN, isn, getattr(prof, "_dot_warmup", IS.ISINMA_TABAN)))
    gel, dis = gel[v2[gel]], dis[v2[dis]]
    if len(gel) < 30 or not len(dis): return dict(profil=prof.id, durum="DATA_BLOCKED", neden=f"seçilen göstergelerin ısınması ({isn} bar) sonrası karar yok")
    X = _X(a, secim); y01 = (y > 0).astype(float)
    ad_ = adaptorler()
    if model not in ad_ or model in ("river", "optuna"): raise ValueError(f"toplu model adaptörü değil: {model}")
    Sinif = ad_[model][0]
    if Sinif is None:                                   # güvenli hata: kütüphane yoksa sessizce başka modele düşülmez
        return dict(profil=prof.id, durum="ENV_BLOCKED", model=model, neden=f"model kütüphanesi yok: {ad_[model][1]}",
                    kurulum="pip install -r backend/requirements-ml.txt")
    # 2) iç katdışı tahmin → Platt + eşik seçimi (dış blok okunmaz)
    oof_p, oof_y, oof_r = [], [], []
    for tr, va in ic_katlar(karar, etiket, gel, 3, emb):
        mdl = Sinif().fit(X[tr], y01[tr]); oof_p.append(mdl.p(X[va])); oof_y.append(y01[va]); oof_r.append(ret[va])
    op, oy, orr = np.concatenate(oof_p), np.concatenate(oof_y), np.concatenate(oof_r)
    ab = platt(op, oy); opc = platt_uygula(op, ab)
    esikler = (0.0, 0.01, 0.02, 0.05, 0.08)
    esik = max(esikler, key=lambda e: (np.mean(_degerlendir(opc, oy, orr, e, prof, maliyet)[1]), -e))
    mdl = Sinif().fit(X[gel], y01[gel])
    # 3) dış blok — TEK değerlendirme
    pd = platt_uygula(mdl.p(X[dis]), ab); yon, r = _degerlendir(pd, y01[dis], ret[dis], esik, prof, maliyet)
    q = float(y01[gel].mean())
    taban = dict(islemsiz=0.0, hep_uzun=float(np.mean(_degerlendir(np.full(len(dis), 0.99), y01[dis], ret[dis], 0.0, prof, maliyet)[1])),
                 baz_oran_logloss=logloss(np.full(len(dis), q), y01[dis]))
    ci = IST.blok_ci(r.tolist(), B=500); kabul, neden = IST.kabul(ci)
    # 4) ablasyon: her özellik ailesi çıkarılınca dış log-loss farkı (yalnız tanı; seçim yapılmaz)
    ll_tam = logloss(pd, y01[dis]); ablasyon = {}
    for j, (kod, _) in enumerate(secim):
        keep = [i for i in range(len(secim)) if i != j]
        if not keep: continue
        m2 = Sinif().fit(X[gel][:, keep], y01[gel]); ablasyon[kod] = round(logloss(platt_uygula(m2.p(X[dis][:, keep]), ab), y01[dis]) - ll_tam, 6)
    # 5) kombinasyon araştırması: iç katlarda ileri seçim, 2/3/5/7/10/15 göstergeli (mevcut özellik sayısıyla sınırlı)
    komb = kombinasyonlar(X, y01, karar, etiket, gel, emb, [k for k, _ in secim], Sinif)
    aileler = sorted({OZ[k][0] for k, _ in secim})
    durum = "RESEARCH"
    gerekce = ["dış blok yeni holdout değil (geliştirme sonu); yeni tarih penceresi olmadan VALIDATED yok"]
    if len(aileler) < aile_esik: gerekce.append(f"{len(aileler)} bağımsız aile < {aile_esik}: aktivasyon/gölge yok")
    art = dict(surum=EGITIM_SURUM, profil=prof.id, grup=prof.grup, mum_dk=prof.mum_dk, ufuk_bar=prof.ufuk_bar, model=mdl.artefakt(),
               secim=[dict(kod=k, aile=OZ[k][0], dot=OZ[k][3], p=p) for k, p in secim], kalibrasyon=dict(platt=ab), esik=esik,
               arama=arama, deneme_toplam=deneme_say, aileler=aileler, parametre_kapsami=kapsam, pz_surum=_PZ.PZ_SURUM,
               dis=dict(n=int(len(dis)), islem=int((yon != 0).sum()), ort=float(np.mean(r)) if len(r) else None, ci=ci,
                        kabul_bagimli=kabul, kabul_neden=neden, logloss=ll_tam, brier=float(np.mean((pd - y01[dis]) ** 2)),
                        ece=ece(pd, y01[dis]), taban=taban),
               ablasyon=ablasyon, kombinasyon=komb, durum=durum, gerekce=gerekce, adaptorler={k: v[1] for k, v in adaptorler().items()},
               sure_sn=round(time.time() - bas, 2), veri=dict(bar=int(len(b)), gelistirme=int(len(gel)), dis=int(len(dis))),
               # yaşam döngüsü için dış blok tahmin kaydı (nedensel zamanlı; en çok son 2000 satır) — Master tahmin/etiket/çevrimiçi
               dis_kayit=dict(karar=[float(v) for v in karar[dis][-2000:]], etiket_at=[float(v) for v in etiket[dis][-2000:]],
                              p=[round(float(v), 6) for v in pd[-2000:]], y=[int(v) for v in y01[dis][-2000:]],
                              X=[[round(float(v), 6) for v in row] for row in X[dis][-2000:]]))
    art["model_hash"] = hashlib.sha256(json.dumps({k: art[k] for k in ("profil", "model", "secim", "kalibrasyon", "esik")},
                                                  sort_keys=True, default=str).encode()).hexdigest()[:16]
    return art


def kombinasyonlar(X, y01, karar, etiket, gel, emb, kodlar, Sinif):
    """İç katlarda ileri (greedy) seçim; her boyutta katdışı log-loss. Yeterli özellik yoksa o boyut 'yetersiz'."""
    def ll(cols):
        out = []
        for tr, va in ic_katlar(karar, etiket, gel, 3, emb):
            m = Sinif().fit(X[tr][:, cols], y01[tr]); out.append(logloss(m.p(X[va][:, cols]), y01[va]))
        return float(np.mean(out)) if out else None
    secili, kalan, out = [], list(range(len(kodlar))), {}
    for boy in range(1, max(KOMBINASYON) + 1):
        if not kalan: break
        j = min(kalan, key=lambda i: ll(secili + [i]) or 9.0); secili.append(j); kalan.remove(j)
        if boy in KOMBINASYON: out[boy] = dict(gostergeler=[kodlar[i] for i in secili], ic_logloss=ll(secili))
    for boy in KOMBINASYON:
        out.setdefault(boy, dict(gostergeler=None, neden=f"bağımsız özellik sayısı ({len(kodlar)}) yetersiz"))
    return out


def profil_listesi():
    from nexora.v8 import profiller as PR
    out = []
    for grup, kisa, _ in PR.GRUPLAR:
        for bar in PR.BARLAR:
            if grup == "scalping":                 # perp sözleşmesi: tahmin ufku mum periyodundan ayrı (scalp_urun.PROFILLER)
                sp = _SU.PROFILLER[f"SC_{bar:03d}"]; out.append(Profil(sp.id, grup, bar, ufuk_bar=sp.ufuk_bar))
            else:
                out.append(Profil(f"{kisa}_{bar:03d}", grup, bar))
    return out
