"""Kısa vade yön GEÇMİŞ SINAMASI (salt okunur, 04.12.2026). Scalping PAPER grubunu (scalp.py, canlı ve sanal) tamamlar:
canlı grup sonucu haftalar sonra verir; bu araç aynı soruyu geçmiş 1 dakikalık mumlarla bugün yanıtlar:
"Bu stratejiler ya da bir yapay zekâ modeli 1/5/15 dk sonrasının yönünü ikili opsiyon ödemesini yenecek kadar doğru bilir mi?"

İkili opsiyon matematiği: doğru tahmin tutarın ODEME katı kazandırır, yanlış tahmin tutarın tamamını kaybettirir.
Başa baş isabet = 1 / (1 + ODEME): %85 ödemede %54,05, %80'de %55,56. Altında kalan her model uzun vadede kaybettirir.
Martingale (kayıpta tutarı katlamak) beklenen değeri değiştirmez, yalnızca batma riskini büyütür; burada sınanmaz.

Modeller (hepsi yalnızca o ana kadar KAPANMIŞ mumları görür):
- Scalping grubunun canlı stratejileri, birebir: trend (EMA 9/21 + RSI), donus (Bollinger + RSI), kirilim (15 mum);
  canlıdaki gibi son 60 mumla
- hep_yukari (taban çizgisi), momentum, geri_donus, rsi (30/70)
- lojistik: makine öğrenmesi (1–60 dk getiriler, RSI, ortalamalardan uzaklık); yalnızca eğitim bölümünde öğrenir,
  olasılık 0,52'nin üstü yukarı, 0,48'in altı aşağı, arası işlem yok

Yöntem: zamanca ilk %70 eğitim, son %30 görülmemiş sınama; örtüşmeyen tahminler (her 'ufuk' dakikada bir); eşitlik iade.
Çok model × ufuk × varlık sınandığı için anlamlılık Bonferroni düzeltmeli z ile ölçülür. Gerçek emir, aracı kurum YOK.

Sunucuda:  cd /opt/nexora/backend && sudo -u nexora python3 -m nexora.kisa_yon [gün=14] [--odeme 0.85]"""
import math, os, sys, time
from statistics import NormalDist

import requests

KLINE_URL = "https://api.binance.com/api/v3/klines"
VARLIKLAR = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
UFUKLAR = (1, 5, 15)                    # dakika
from nexora import scalp as _scalp

SCALP = _scalp.STRATEJILER          # trend, donus, kirilim (canlı Scalping grubu)
MODELLER = SCALP + ("hep_yukari", "momentum", "geri_donus", "rsi", "lojistik")
ODEME = _scalp.ODEME                 # Scalping grubunun ödemesi (varsayılan %85)
ALFA = 0.05
LOJ_MARJ = 0.02
GECMIS = 61                             # özellikler için gereken en az mum



def basa_bas(odeme=ODEME):
    return 1.0 / (1.0 + odeme)


# ---------- özellikler ve modeller ----------

def rsi(k, i, n=14):
    if i < n: return None
    kaz = kay = 0.0
    for j in range(i - n + 1, i + 1):
        d = k[j] - k[j - 1]
        if d > 0: kaz += d
        else: kay -= d
    if kay == 0: return 100.0
    return 100 - 100 / (1 + kaz / kay)


def ozellik(k, i):
    """i. mumun kapanışında bilinenler (geleceği görmez). En az GECMIS mum gerekir."""
    if i < GECMIS - 1: return None
    g = lambda n: (k[i] / k[i - n] - 1) * 100
    sma = lambda n: sum(k[i - n + 1:i + 1]) / n
    return [g(1), g(3), g(5), g(15), g(30), g(60), (rsi(k, i) or 50) / 100 - 0.5,
            (k[i] / sma(20) - 1) * 100, (k[i] / sma(60) - 1) * 100]


def sigmoid(z):
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def lojistik_egit(X, y, tur=200, ogrenme=0.1, l2=1e-3):
    """Saf Python lojistik regresyon (standartlaştırılmış özellikler, toplu gradyan inişi). Dönüş: dict(w, b, mu, sd)."""
    m = len(X[0]); n = len(X)
    mu = [sum(x[j] for x in X) / n for j in range(m)]
    sd = [math.sqrt(sum((x[j] - mu[j]) ** 2 for x in X) / n) or 1.0 for j in range(m)]
    Z = [[(x[j] - mu[j]) / sd[j] for j in range(m)] for x in X]
    w = [0.0] * m; b = 0.0
    for _ in range(tur):
        gw = [0.0] * m; gb = 0.0
        for z, t in zip(Z, y):
            e = sigmoid(sum(a * c for a, c in zip(w, z)) + b) - t
            for j in range(m): gw[j] += e * z[j]
            gb += e
        w = [w[j] - ogrenme * (gw[j] / n + l2 * w[j]) for j in range(m)]
        b -= ogrenme * gb / n
    return dict(w=w, b=b, mu=mu, sd=sd)


def lojistik_olasilik(p, x):
    return sigmoid(sum(wj * (xj - m) / s for wj, xj, m, s in zip(p["w"], x, p["mu"], p["sd"])) + p["b"])


def tahmin(model, k, i, ufuk, param=None):
    """(yön: +1 / −1 / None, olasılık ya da None). None = bu anda işlem yok."""
    if i < GECMIS - 1: return None, None
    if model in SCALP:
        y = _scalp.sinyaller(k[i - 59:i + 1]).get(model, 0)        # canlıdaki gibi son 60 kapanmış mum
        return (y or None), None
    if model == "hep_yukari": return 1, None
    if model in ("momentum", "geri_donus"):
        d = k[i] - k[i - ufuk]
        if d == 0: return None, None
        s = 1 if d > 0 else -1
        return (s if model == "momentum" else -s), None
    if model == "rsi":
        r = rsi(k, i)
        return (1 if r < 30 else -1 if r > 70 else None), None
    if model == "lojistik":
        if not param: return None, None
        p = lojistik_olasilik(param, ozellik(k, i))
        return (1 if p > 0.5 + LOJ_MARJ else -1 if p < 0.5 - LOJ_MARJ else None), round(p, 4)
    raise ValueError(model)


def egitim_verisi(k, ufuk, bas, son):
    X, y = [], []
    for i in range(max(bas, GECMIS - 1), min(son, len(k) - ufuk)):
        if k[i + ufuk] == k[i]: continue
        X.append(ozellik(k, i)); y.append(1 if k[i + ufuk] > k[i] else 0)
    return X, y


# ---------- istatistik ----------

def wilson_alt(kaz, n, z=1.96):
    if n == 0: return None
    p = kaz / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def degerlendir(kaz, n, testler=1, odeme=ODEME):
    """İsabet, Wilson alt sınırı, işlem başına beklenen $ ve başa başa göre Bonferroni düzeltmeli anlamlılık."""
    if n == 0: return dict(n=0, kazanan=0, isabet=None, wilson_alt=None, ev=None, z=None, anlamli=False)
    p = kaz / n; bb = basa_bas(odeme)
    z = (p - bb) / math.sqrt(bb * (1 - bb) / n)
    esik = NormalDist().inv_cdf(1 - ALFA / max(1, testler))
    return dict(n=n, kazanan=kaz, isabet=round(p * 100, 2), wilson_alt=round(wilson_alt(kaz, n) * 100, 2),
                ev=round(p * odeme - (1 - p), 4), z=round(z, 2), anlamli=z > esik)


# ---------- geçmiş sınaması ----------

def sina_seri(k, ufuk, egitim_oran=0.7):
    """Tek varlık, tek ufuk. Dönüş: {model: (kazanan, n)} — yalnızca görülmemiş sınama bölümü."""
    bol = int(len(k) * egitim_oran)
    X, y = egitim_verisi(k, ufuk, GECMIS - 1, bol - ufuk)        # eğitim etiketi sınamaya taşmaz
    param = lojistik_egit(X, y) if len(set(y)) == 2 and len(y) >= 200 else None
    out = {m: [0, 0] for m in MODELLER}
    for i in range(bol, len(k) - ufuk, ufuk):                     # örtüşmeyen tahminler
        if k[i + ufuk] == k[i]: continue                          # eşitlik: para iadesi, sayılmaz
        gercek = 1 if k[i + ufuk] > k[i] else -1
        for m in MODELLER:
            yon, _ = tahmin(m, k, i, ufuk, param)
            if yon is None: continue
            out[m][1] += 1; out[m][0] += int(yon == gercek)
    return {m: tuple(v) for m, v in out.items()}


def sina(seriler, ufuklar=UFUKLAR, egitim_oran=0.7):
    """seriler: {varlık: [kapanış]}. Dönüş: [dict(varlik, ufuk, model, ...degerlendir)] isabete göre azalan."""
    ham = []
    for v, k in seriler.items():
        for u in ufuklar:
            for m, (kaz, n) in sina_seri(k, u, egitim_oran).items():
                ham.append((v, u, m, kaz, n))
    testler = sum(1 for *_, n in ham if n > 0)
    out = [dict(varlik=v, ufuk=u, model=m, **degerlendir(kaz, n, testler)) for v, u, m, kaz, n in ham]
    return sorted(out, key=lambda d: -(d["isabet"] or 0))


def mumlar(sembol, gun=None, limit=400, s=None, now=None):
    """Binance 1 dk KAPANMIŞ mumlar [(kapanis_ts_sn, kapanis)]. gun verilirse sayfalayarak o kadar gün."""
    s = s or requests.Session(); now = now or time.time()
    if gun is None:
        r = s.get(KLINE_URL, params=dict(symbol=sembol, interval="1m", limit=limit), timeout=20); r.raise_for_status()
        return [(m[6] / 1000 + 0.001, float(m[4])) for m in r.json() if m[6] / 1000 <= now]
    out, bas = [], int((now - gun * 86400) * 1000)
    while True:
        r = s.get(KLINE_URL, params=dict(symbol=sembol, interval="1m", limit=1000, startTime=bas), timeout=20); r.raise_for_status()
        p = r.json()
        if not p: break
        out += [(m[6] / 1000 + 0.001, float(m[4])) for m in p if m[6] / 1000 <= now]
        bas = p[-1][0] + 60_000
        if len(p) < 1000 or bas / 1000 > now: break
        time.sleep(0.2)
    return out


def _tablo(satirlar, baslik):
    print(baslik)
    print(f"{'varlık':<9}{'dk':>4} {'model':<12}{'n':>7}{'isabet%':>9}{'alt%':>7}{'$/işlem':>9}{'z':>7}  anlamlı")
    for d in satirlar:
        f = lambda x: "-" if x is None else x
        print(f"{d['varlik']:<9}{d['ufuk']:>4} {d['model']:<12}{d['n']:>7}{f(d['isabet']):>9}{f(d['wilson_alt']):>7}"
              f"{f(d['ev']):>9}{f(d['z']):>7}  {'EVET' if d['anlamli'] else '-'}")


def main(argv):
    global ODEME
    a = argv[1:]
    if "--odeme" in a:
        k = a.index("--odeme"); ODEME = float(a[k + 1]); del a[k:k + 2]
    gun = float(a[0]) if a else 14.0
    s = requests.Session()
    seriler = {v: [c for _, c in mumlar(v, gun=gun, s=s)] for v in VARLIKLAR}
    print(f"Geçmiş sınaması: son {gun:g} gün, 1 dk mumlar ({', '.join(f'{v} {len(k)}' for v, k in seriler.items())}); "
          f"ödeme %{ODEME * 100:.0f} → başa baş isabet %{basa_bas() * 100:.2f}; ilk %70 eğitim, son %30 görülmemiş\n")
    r = sina(seriler)
    _tablo(r, "GÖRÜLMEMİŞ BÖLÜM (isabete göre)")
    an = [d for d in r if d["anlamli"]]
    print(f"\n{len(r)} sınama, Bonferroni düzeltmeli %95. Başa başı anlamlı şekilde geçen: "
          + (", ".join(f"{d['varlik']} {d['ufuk']}dk {d['model']}" for d in an) if an else "YOK"))
    print("Not: başa başın altındaki her satır uzun vadede para kaybettirir; 'anlamlı' olmayan yüksek isabet şans olabilir. "
          "trend/donus/kirilim canlı Scalping grubunun kurallarıdır; onların canlı karnesi uygulamada Scalping sekmesindedir.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
