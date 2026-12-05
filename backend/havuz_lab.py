"""8.0 İndikatör Havuzu Laboratuvarı (ÇEVRİMDIŞI; üretim sunucusunda çalıştırılmaz; numpy gerekir).

  python3 havuz_lab.py uret <mum_klasoru> <cikti> [coin ...]   1 dk arşivden 1 / 3 / 5 / 15 dk havuz oyları (Scalping + Hyperliquid)
  python3 havuz_lab.py btc <kline_klasoru> <cikti>               BTCUSDT 4 saatlik ve günlük mumlardan havuz oyları (BTC)
  python3 havuz_lab.py egit <cikti> <karne.json> <rapor.md>      havuz seçimi (ilk 100), eleme, kümeler, ağırlıklar, doğrulama,
                                                                  test → karne

Veri: Binance herkese açık arşivi (data.binance.vision). Scalping / Hyperliquid: 20 coin, USDT-M vadeli, 1 dk, 365 gün.
BTC: BTCUSDT spot 4 saat ve günlük, 2017-08 → 2026-11.

Karar anı T = mumun kapanışı. Giriş = T'de başlayan ilk 1 dk mumun AÇILIŞI (BTC'de bir sonraki mumun açılışı); çıkış = vadenin son
1 dk mumunun KAPANIŞI (BTC'de bir sonraki mumun kapanışı). Göstergeler canlı motorla AYNI sınıftan (scalp_gosterge.Gostergeler) ve
yalnızca kapanmış mumla; oylar canlıyla AYNI fonksiyondan (gosterge_havuzu.oylar). Geleceği görme yoktur.

Havuz seçimi (8.0.1, sahip isteği "Havuzda en iyi 100 indikatör olsun"; YALNIZ EĞİTİM verisi):
  0. 121 aday yön oyunun her biri, her hücrenin eğitim döneminde tek başına sınanır (iki yönlü binom z). Hücre içinde |z| ile
     yüzdelik sıra (0–100) verilir; canlıda verisi olmayan gösterge o grupta 0 alır. Puan = grup ortalamalarının ortalaması
     (Scalping, Hyperliquid, BTC eşit ağırlık). En yüksek puanlı HAVUZ_BOYU = 100 gösterge havuza girer. KOPYA kuralı: eğitim
     verisinde oyu bütün hücrelerde ≥ %99,5 aynı olan iki aday (ör. ROC ile CMO, Keltner ortası ile EMA 20) tek gösterge sayılır;
     yalnız sırası yüksek olan havuza girer. Doğrulama ve test dönemleri seçime GİRMEZ; aşağıdaki adımlar yalnız seçilen 100
     gösterge üzerinden yürür ve örneklem dışında sınanır.

Yöntem (her grup × vade hücresi için; değerler sınamadan ÖNCE sabitlendi):
  1. Eleme (yalnız eğitim): tek başına bilgi taşımayan gösterge (iki yönlü p ≥ 0,01) elenir.
  2. Kümeler (yalnız eğitim): kalan göstergelerin oy korelasyonu ≥ 0,6 ise aynı kümeye girer; küme TEK oy kullanır (ortalama).
  3. Ağırlık (yalnız eğitim): küme oylarıyla lojistik regresyon (L2). Olasılık eşiği eğitimde seçilir.
  4. Doğrulama: tek yönlü test, bütün hücreler üzerinden Holm düzeltmesi.
  5. Test (dokunulmamış dönem): Scalping'de Wilson %95 alt sınırı > başa baş (%54,05); BTC ve Hyperliquid'de havuz kararı
     pozisyon olarak tutulur, maliyet pozisyon değişince kesilir; dönem başı net getirinin %95 alt sınırı > 0; en az 200 işlem
     (pozisyonlu dönem); test aylarının en az %60'ında olumlu.
  Onay: 4 + 5. Gölge: doğrulamada maliyet/ödeme sonrası artı (Scalping'de oran > başa baş) ama onay yok.
  Elendi: doğrulamada artı değil.
"""
import calendar, datetime, io, json, math, os, sys, time, zipfile
from multiprocessing import Pool

import numpy as np

from nexora import gosterge_havuzu as H
from nexora.gosterge_havuzu import GOSTERGE_AD
from nexora.scalp_gosterge import Gostergeler
from nexora.scalp_lab import binom_p, holm, wilson
from nexora.scalp_mum import Birlestirici

K = len(H.YON_SIRA)
EKSIK = 2                                        # oy dizisinde "veri yok" (yükleme sırasında sayılır, sonra 0 yapılır)
TF_1DK = (60, 180, 300, 900)
VADE = {60: 60, 180: 180, 300: 300, 900: 3600, 14400: 14400, 86400: 86400}
ODEME = 0.85
BASABAS = 1 / (1 + ODEME)
MALIYET_PCT = dict(hl=0.13, btc=0.20)            # gidiş-dönüş: HL 2 × %0,065 (hl.UCRET_PCT); BTC %0,2 (btc_trend.MALIYET)
ESIK_SECENEK = (0.0, 0.0025, 0.005, 0.01, 0.02, 0.03, 0.05, 0.08)
KUME_KOR = 0.6
ELEME_P = 0.01
KOPYA_ORAN = 0.995                               # iki adayın oyu (en az biri yön verdiğinde) bütün hücrelerde ≥ %99,5 aynıysa kopya
CANLI_YOK = dict(scalping={"cvd"}, hl={"cvd"})    # canlı Scalping / HL mumları Hyperliquid işlem akışından: taker alış hacmi yok
EN_AZ_TEST = 200
AY_ORAN = 0.6


def _ts(y, m, d): return calendar.timegm((y, m, d, 0, 0, 0))


AMBARGO = 3600
BOLME = dict(   # (eğitim başı, doğrulama başı, test başı, son)
    kisa=(_ts(2025, 12, 3), _ts(2026, 7, 1), _ts(2026, 9, 1), _ts(2026, 12, 1)),
    btc=(_ts(2017, 8, 1), _ts(2023, 1, 1), _ts(2024, 7, 1), _ts(2026, 12, 1)))
GRUPLAR = dict(
    scalping=dict(ad="Scalping", tfler=(60, 180, 300), olcut="ikili", bolme="kisa",
                  aciklama="Sabit vadeli ikili işlem (ödeme 0,85, başa baş %54,05); 20 coin, 1 / 3 / 5 dk"),
    hl=dict(ad="Hyperliquid", tfler=(900,), olcut="getiri", bolme="kisa",
            aciklama="15 dk mum, saat başı karar, 1 saat tutulan pozisyon (uzun / kısa / nakit); pozisyon değişiminde %0,13 gidiş-dönüş "
                     "maliyet; 20 coin"),
    btc=dict(ad="BTC", tfler=(14400, 86400), olcut="getiri", bolme="btc",
             aciklama="BTCUSDT 4 saat ve günlük mum; bir sonraki mum boyunca tutulan pozisyon (uzun / kısa / nakit); pozisyon "
                       "değişiminde %0,2 gidiş-dönüş maliyet"))


# ====================================================================== 1. oy dizileri
def _kaydet(yol, t, v, ok, tam, y, ret):
    np.savez(yol, t=np.asarray(t, np.int64), v=np.asarray(v, np.int8).reshape(-1, K), ok=np.asarray(ok, np.int8),
             tam=np.asarray(tam, np.bool_), y=np.asarray(y, np.int8), ret=np.asarray(ret, np.float32))


def _etiket_indeksleri(t_arr, karar, vade):
    """Find real UTC rows, never assume day-array index equals elapsed minutes.
    Caller validates the strictly ordered, minute-aligned timeline once.
    """
    dakika = vade // 60
    ei = int(np.searchsorted(t_arr, karar))
    xi = ei + dakika - 1
    if xi >= len(t_arr) or int(t_arr[ei]) != karar:
        return None
    if int(t_arr[xi]) != karar + (dakika - 1) * 60:
        return None
    return ei, xi


def uret(yol, cikti):
    coin = os.path.basename(yol).split("USDT")[0]
    d = np.load(yol)
    sut = {k: d[k].tolist() for k in ("t", "o", "h", "l", "c", "v", "vb")}
    o_arr, c_arr, t_arr = d["o"], d["c"], d["t"]
    n = len(t_arr)
    if n == 0 or np.any(t_arr % 60) or np.any(np.diff(t_arr) <= 0):
        raise ValueError("1 dk arşiv zamanları boş, plansız, tekrarlı veya sırasız")
    bir = {tf: Birlestirici(tf // 60) for tf in TF_1DK}
    gos = {tf: Gostergeler() for tf in TF_1DK}
    A = {tf: dict(t=[], v=[], ok=[], tam=[], y=[], ret=[]) for tf in TF_1DK}
    bas = time.time(); son_t = None
    for i in range(n):
        m = (sut["t"][i], sut["o"][i], sut["h"][i], sut["l"][i], sut["c"][i], sut["v"][i], sut["vb"][i])
        bosluk = son_t is not None and m[0] != son_t + 60; son_t = m[0]
        for tf in TF_1DK:
            r = bir[tf].ekle(m)
            if r is None: continue
            mum, tam = r
            g = gos[tf].ekle(mum)
            T = mum[0] + tf
            ind = _etiket_indeksleri(t_arr, T, VADE[tf])
            if ind is None: continue
            ei, xi = ind
            ov = H.oylar(g)
            a = A[tf]; giris, vade = float(o_arr[ei]), float(c_arr[xi])
            a["t"].append(T); a["v"].extend(EKSIK if ov[k] is None else ov[k] for k in H.YON_SIRA)
            a["ok"].append(sum(1 for x in ov.values() if x is not None)); a["tam"].append(tam and not (tf == 60 and bosluk))
            a["y"].append((vade > giris) - (vade < giris)); a["ret"].append(vade / giris - 1)
    for tf in TF_1DK:
        _kaydet(os.path.join(cikti, f"{coin}_{tf}.npz"), **A[tf])
    return f"{coin}: {n} mum, karar " + ", ".join(f"{tf // 60} dk {len(A[tf]['t'])}" for tf in TF_1DK) + f" · {time.time() - bas:.0f} sn"


def _is(arg):
    try: return uret(*arg)
    except Exception as e: return f"HATA {arg[0]}: {type(e).__name__}: {e}"


def btc_mumlari(klasor, ad):
    satir = {}
    for f in sorted(x for x in os.listdir(klasor) if x.startswith(f"BTCUSDT-{ad}-") and x.endswith(".zip")):
        with zipfile.ZipFile(os.path.join(klasor, f)) as z:
            for ln in io.TextIOWrapper(z.open(z.namelist()[0]), encoding="utf-8"):
                p = ln.strip().split(",")
                if not p[0].isdigit(): continue
                t = int(p[0]); t = t // 1000 if t > 10 ** 14 else t          # 2025'ten sonra spot arşivi mikrosaniye
                satir[t // 1000] = (t // 1000, float(p[1]), float(p[2]), float(p[3]), float(p[4]), float(p[5]), float(p[9]))
    return [satir[t] for t in sorted(satir)]


def btc(klasor, cikti):
    out = []
    for tf, ad in ((14400, "4h"), (86400, "1d")):
        m = btc_mumlari(klasor, ad)
        g = Gostergeler(); a = dict(t=[], v=[], ok=[], tam=[], y=[], ret=[])
        for i in range(len(m) - 1):
            s = g.ekle(m[i])
            if m[i + 1][0] != m[i][0] + tf: continue                        # eksik mum: bu karar ölçülemez
            ov = H.oylar(s); giris, vade = m[i + 1][1], m[i + 1][4]
            a["t"].append(m[i][0] + tf); a["v"].extend(EKSIK if ov[k] is None else ov[k] for k in H.YON_SIRA)
            a["ok"].append(sum(1 for x in ov.values() if x is not None)); a["tam"].append(i == 0 or m[i][0] == m[i - 1][0] + tf)
            a["y"].append((vade > giris) - (vade < giris)); a["ret"].append(vade / giris - 1)
        _kaydet(os.path.join(cikti, f"BTC_{tf}.npz"), **a)
        out.append(f"BTC {ad}: {len(m)} mum, {len(a['t'])} karar, {time.strftime('%Y-%m-%d', time.gmtime(m[0][0]))} → "
                   f"{time.strftime('%Y-%m-%d', time.gmtime(m[-1][0]))}")
    return out


# ====================================================================== 2. eğitim, doğrulama, test
def yukle(klasor, grup, tf, havuz=None):
    """Hücrenin oy dizileri. ok = okunan gösterge sayısı: havuz verilirse YALNIZ havuzdaki göstergeler sayılır (canlı
    HavuzModeli.karar ile aynı kural); en az EN_AZ_GOSTERGE okunmayan karar dışarıda kalır. Eksik oy sayıldıktan sonra 0 olur."""
    if grup not in GRUPLAR or tf not in GRUPLAR[grup]["tfler"]:
        raise ValueError(f"Desteklenmeyen laboratuvar hücresi: {grup}/{tf}")
    dosyalar = sorted(f for f in os.listdir(klasor) if f.endswith(f"_{tf}.npz"))
    if grup == "btc" and dosyalar != [f"BTC_{tf}.npz"]:
        raise ValueError(f"BTC hücresi yalnız BTC_{tf}.npz kabul eder: dosya eksik veya karışık")
    if not dosyalar:
        raise ValueError(f"Veri dosyası yok: {grup}/{tf}")
    sut = None if havuz is None else np.array([H.YON_I[k] for k in havuz])
    parca = []
    for i, f in enumerate(dosyalar):
        d = np.load(os.path.join(klasor, f)); p = {k: d[k] for k in ("t", "v", "tam", "y", "ret")}
        V = p["v"]; ok = ((V if sut is None else V[:, sut]) != EKSIK).sum(axis=1, dtype=np.int16)
        V[V == EKSIK] = 0
        m = p["tam"] & (ok >= H.EN_AZ_GOSTERGE)
        if grup == "hl": m &= (p["t"] % 3600 == 0)                           # vadeler çakışmasın: saat başı kararlar
        p["ok"] = ok
        p = {k: v[m] for k, v in p.items()}
        p["coin"] = np.full(len(p["t"]), i, np.int16); parca.append(p)
    a = {k: np.concatenate([p[k] for p in parca]) for k in parca[0]}
    del parca
    sira = np.lexsort((a["coin"], a["t"]))
    return {k: v[sira] for k, v in a.items()}


def maskeler(t, bolme):
    e0, d0, s0, son = BOLME[bolme]
    amb = AMBARGO if bolme == "kisa" else 0
    return (t >= e0) & (t < d0 - amb), (t >= d0 + amb) & (t < s0 - amb), (t >= s0 + amb) & (t < son)


def _getiri_ist(r):
    n = len(r)
    if n < 2: return dict(n=n, ort=None, alt=None, p=1.0)
    m, s = float(r.mean()), float(r.std(ddof=1)); se = s / math.sqrt(n) if s > 0 else 1e-12
    return dict(n=n, ort=m, alt=m - 1.959964 * se, p=0.5 * math.erfc((m / se) / math.sqrt(2)))


def olc(olcut, yon, y, ret, maliyet, coin=None):
    """Ölçüm. İkili (Scalping): her karar ayrı sabit vadeli işlem; yon 0 olanlar işlem değil.
    Getiri (BTC, Hyperliquid): havuz kararı bir POZİSYON durumudur (+1 uzun, −1 kısa, 0 nakit) ve bir sonraki vade boyunca tutulur;
    maliyet yalnız pozisyon değişince kesilir (taraf başı maliyet / 2). Dönem getirisi = poz × getiri − |Δpoz| × maliyet / 2.
    Dönemler coin başına zaman sırasıyla; istatistik bütün dönemler (nakit dönemleri dahil) üzerinden."""
    s = yon != 0
    if olcut == "ikili":
        kz = (yon[s] == y[s]); ber = (y[s] == 0)
        k, n = int((kz & ~ber).sum()), int((~ber).sum())
        a, u = wilson(k, n)
        return dict(n=n, berabere=int(ber.sum()), oran=round(100 * k / n, 2) if n else None, ci_alt=round(100 * a, 2), ci_ust=round(100 * u, 2),
                    ev=round((k * ODEME - (n - k)) / n, 4) if n else None, p=binom_p(k, n, 0.5), p_basabas=binom_p(k, n, BASABAS), _k=k)
    coin = np.zeros(len(yon), np.int16) if coin is None else coin
    r = np.empty(len(yon)); degisim = 0
    for c in np.unique(coin):
        ix = np.flatnonzero(coin == c); p = yon[ix].astype(np.float64); dp = np.abs(np.diff(p, prepend=0.0))
        r[ix] = p * ret[ix] * 100 - dp * maliyet / 2; degisim += int((dp > 0).sum())
    st = _getiri_ist(r); n = int(s.sum())
    return dict(n=n, donem=len(r), degisim=degisim, ort=None if st["ort"] is None else round(st["ort"], 5),
                alt=None if st["alt"] is None else round(st["alt"], 5), p=st["p"],
                isabet=round(100 * float((np.sign(ret[s]) == yon[s]).mean()), 2) if n else None, toplam=round(float(r.sum()), 2))


def _olumlu(olcut, o):
    """Örneklem dışında olumlu = maliyet/ödeme sonrası beklenen değer artı. İkili işlemde %50 yetmez: başa baş %54,05."""
    return bool(o["n"]) and (o["oran"] > 100 * BASABAS if olcut == "ikili" else o["ort"] > 0)


def _gecti(olcut, o):
    return o["n"] >= EN_AZ_TEST and (o["ci_alt"] > 100 * BASABAS if olcut == "ikili" else o["alt"] > 0)


def tek_gosterge(V, y, kodlar=None):
    """Her gösterge tek başına (yalnız eğitim): oy yönünün vadedeki gerçek yönü tutturma oranı; iki yönlü binom (normal
    yaklaşım). Bütün gruplarda aynı test: %50'den anlamlı (p < ELEME_P) farklı değilse bilgi taşımıyor sayılır ve elenir.
    Oran %50'nin altındaysa gösterge TERS bilgi taşır (ağırlığı eksi çıkar)."""
    out = []
    VT = np.ascontiguousarray(V.T)                   # sütun erişimi hızlı olsun (satır başına 121 bayt)
    for k in (kodlar or H.YON_SIRA):
        yon = VT[H.YON_I[k]]
        if not (yon != 0).any():
            out.append(dict(kod=k, n=0, deger=None, p=1.0, elendi=True, neden="verisi yok (ör. emir defteri yalnız canlı)")); continue
        s = (yon != 0) & (y != 0); n = int(s.sum()); kk = int((yon[s] == y[s]).sum()); oran = kk / n if n else 0.5
        z = (kk - n / 2) / math.sqrt(n / 4) if n else 0.0; p = math.erfc(abs(z) / math.sqrt(2)); deger = round(100 * oran, 3)
        el = p >= ELEME_P
        out.append(dict(kod=k, n=n, deger=deger, p=p, _z=z, elendi=el, neden="bilgi taşımıyor (eğitimde anlamsız)" if el else None))
    return out


def kumele(V, kalan, bilgi):
    """Greedy: bilgisi en yüksek gösterge küme lideri; korelasyonu ≥ KUME_KOR olan sonrakiler aynı kümeye."""
    idx = [H.YON_I[k] for k in kalan]
    if not idx: return []
    orn = V[np.linspace(0, len(V) - 1, min(len(V), 300_000)).astype(np.int64)][:, idx].astype(np.float32)
    with np.errstate(invalid="ignore", divide="ignore"):
        C = np.nan_to_num(np.corrcoef(orn.T))
    sira = sorted(range(len(idx)), key=lambda i: -bilgi[kalan[i]])
    kumeler = []
    for i in sira:
        for km in kumeler:
            if C[i, km[0]] >= KUME_KOR: km.append(i); break
        else: kumeler.append([i])
    return [[kalan[i] for i in km] for km in kumeler]


def kume_matrisi(V, kumeler):
    X = np.zeros((len(V), len(kumeler)), np.float32)
    for j, uy in enumerate(kumeler):
        X[:, j] = V[:, [H.YON_I[k] for k in uy]].astype(np.float32).mean(axis=1)
    return X


def lojistik(X, y, l2=10.0, tekrar=12):
    Xb = np.hstack([np.ones((len(X), 1)), X.astype(np.float64)]); w = np.zeros(Xb.shape[1])
    R = l2 * np.eye(Xb.shape[1]); R[0, 0] = 0
    for _ in range(tekrar):
        p = 1 / (1 + np.exp(-np.clip(Xb @ w, -30, 30)))
        H_ = (Xb * (p * (1 - p))[:, None]).T @ Xb + R
        w -= np.linalg.solve(H_, Xb.T @ (p - y) + R @ w)
    return w


def yonler(w, X, esik):
    p = 1 / (1 + np.exp(-np.clip(w[0] + X.astype(np.float64) @ w[1:], -30, 30)))
    d = p - 0.5                                      # canlı HavuzModeli.karar ile aynı kural
    return np.where((d > 0) & (d >= esik), 1, np.where((d < 0) & (-d >= esik), -1, 0)).astype(np.int8), p


def _ay(t):
    g = time.gmtime(int(t)); return f"{g.tm_year}-{g.tm_mon:02d}"


def _yuzdelik(x):
    """0–100 yüzdelik sıra (eşitlerde ortalama sıra); en büyük değer 100."""
    x = np.asarray(x, np.float64); sira = np.argsort(np.argsort(x, kind="stable"), kind="stable").astype(np.float64)
    for v in np.unique(x):
        m = x == v; sira[m] = sira[m].mean()
    return 100 * sira / max(1, len(x) - 1)


def kopya_ciftleri(V, onceki=None, n=200_000):
    """{(i, j): oran} — i < j sütunları için, en az birinin yön verdiği satırlarda oyların aynı olma oranı (eğitim örneklemi).
    onceki verilirse her çift için en KÜÇÜK oran tutulur (kopya sayılmak için bütün hücrelerde aynı olmalı)."""
    X = V[np.linspace(0, len(V) - 1, min(len(V), n)).astype(np.int64)]
    XT = np.ascontiguousarray(X.T); nz = XT != 0
    out = {} if onceki is None else dict(onceki)
    for i in range(K):
        es = (XT == XT[i]) & (nz | nz[i]); pay = (nz | nz[i]).sum(axis=1)
        oran = np.where(pay > 0, es.sum(axis=1) / np.maximum(pay, 1), 1.0)
        for j in range(i + 1, K):
            out[(i, j)] = min(out.get((i, j), 1.0), float(oran[j]))
    return out


def havuz_secimi(hucre_z, boyut=None, kopya=None):
    """İlk 100 (YALNIZ EĞİTİM). hucre_z: {grup: {tf: {kod: z}}} (eğitim döneminde tek başına sınama). Hücre içinde |z| yüzdelik
    sırası; canlıda verisi olmayan gösterge o grupta 0. Puan = grup ortalamalarının ortalaması. kopya: {(kod_a, kod_b)} — oyu
    aynı iki adaydan yalnız sırası yüksek olan alınır. Dönüş: (seçilen kodlar sıralı, sıralama satırları). Eşitlikte YON_SIRA
    sırası (önce mevcut göstergeler) — sonuç belirlenimci."""
    boyut = boyut or H.HAVUZ_BOYU
    kod = list(H.YON_SIRA); gp = {}
    for grup, tfler in hucre_z.items():
        ps = []
        for tf, z in tfler.items():
            ab = [0.0 if k in CANLI_YOK.get(grup, ()) else abs(z.get(k) or 0.0) for k in kod]
            ps.append(_yuzdelik(ab))
        gp[grup] = np.mean(ps, axis=0)
    puan = np.mean([gp[g] for g in gp], axis=0)
    sira = sorted(range(len(kod)), key=lambda i: (-puan[i], i))
    es = {}
    for a, b in (kopya or ()): es.setdefault(a, set()).add(b); es.setdefault(b, set()).add(a)
    secilen, satir = [], []
    for r, i in enumerate(sira):
        k = kod[i]; ayni = next((x for x in secilen if x in es.get(k, ())), None)
        al = ayni is None and len(secilen) < boyut
        if al: secilen.append(k)
        satir.append(dict(kod=k, sira=r + 1, puan=round(float(puan[i]), 2), havuzda=al, kopya=ayni,
                          grup={g: round(float(gp[g][i]), 1) for g in gp}))
    return secilen, satir


def secim_yap(klasor):
    """Bütün hücrelerde eğitim döneminde 121 adayın tek başına z değeri → havuz_secimi. Doğrulama / test satırı OKUNMAZ."""
    hz, donem, ayni = {}, {}, None
    for grup, G in GRUPLAR.items():
        for tf in G["tfler"]:
            bas = time.time(); a = yukle(klasor, grup, tf)
            e, _, _ = maskeler(a["t"], G["bolme"])
            tek = tek_gosterge(a["v"][e], a["y"][e])
            ayni = kopya_ciftleri(a["v"][e], ayni)
            hz.setdefault(grup, {})[tf] = {r["kod"]: r.get("_z", 0.0) for r in tek}
            donem.setdefault(grup, [_gun(a["t"][e].min()), _gun(a["t"][e].max())])
            print(f"seçim {grup} {tf}: eğitim {int(e.sum())} satır · {time.time() - bas:.0f} sn", flush=True)
            del a
    kopya = [(H.YON_SIRA[i], H.YON_SIRA[j]) for (i, j), o in sorted((ayni or {}).items()) if o >= KOPYA_ORAN]
    secilen, satir = havuz_secimi(hz, kopya=kopya)
    oran = {(H.YON_SIRA[i], H.YON_SIRA[j]): o for (i, j), o in (ayni or {}).items()}
    return dict(yontem=f"{len(H.YON_SIRA)} aday; her hücrenin YALNIZ EĞİTİM döneminde tek başına iki yönlü binom |z| → hücre içi "
                       f"yüzdelik sıra; grup ortalamalarının ortalaması; oyu bütün hücrelerde ≥ %{100 * KOPYA_ORAN:g} aynı olan "
                       f"adaylardan yalnız sırası yüksek olan; en yüksek {H.HAVUZ_BOYU} havuzda. Doğrulama ve test seçime girmez.",
                aday_sayisi=len(H.YON_SIRA), havuz_boyu=H.HAVUZ_BOYU, kopya_oran=KOPYA_ORAN, donem=donem,
                kopyalar=[dict(a=a, b=b, ayni_pct=round(100 * oran[(a, b)], 2)) for a, b in kopya],
                secilen=secilen, siralama=satir)


def hucre(klasor, grup, tf, havuz=None):
    G = GRUPLAR[grup]; olcut = G["olcut"]; mal = MALIYET_PCT.get(grup, 0.0)
    a = yukle(klasor, grup, tf, havuz)
    e, d, s = maskeler(a["t"], G["bolme"])
    V, y, ret = a["v"], a["y"], a["ret"]
    tek = tek_gosterge(V[e], y[e], havuz)
    for r in tek:                                    # canlıda verisi olmayan gösterge modele girmez (laboratuvar–canlı eşitliği)
        if r["kod"] in CANLI_YOK.get(grup, ()):
            r["elendi"], r["neden"] = True, "canlı veride yok (Hyperliquid mumunda alıcı / satıcı taker hacmi yok)"
    bilgi = {r["kod"]: abs(r["deger"] - 50) if r["deger"] is not None else 0 for r in tek}
    kalan = [r["kod"] for r in tek if not r["elendi"]]
    kumeler = kumele(V[e], kalan, bilgi)
    if not kumeler:
        return dict(tf=tf, vade_sn=VADE[tf], durum="elendi", neden="eğitimde bilgi taşıyan gösterge yok", gostergeler=tek, okunan_ort=None)
    X = kume_matrisi(V, kumeler)
    ey = e & (y != 0)
    orn = np.flatnonzero(ey)
    if len(orn) > 2_000_000: orn = orn[np.linspace(0, len(orn) - 1, 2_000_000).astype(np.int64)]
    w = lojistik(X[orn], (y[orn] > 0).astype(np.float64))
    # olasılık eşiği: eğitimde en iyi alt sınır (en az 500 işlem)
    en_iyi = None
    for es in ESIK_SECENEK:
        yon, _ = yonler(w, X[e], es)
        o = olc(olcut, yon, y[e], ret[e], mal, a["coin"][e])
        if o["n"] < (500 if olcut == "ikili" else 200): continue
        puan = o["ci_alt"] if olcut == "ikili" else o["alt"]
        if en_iyi is None or puan > en_iyi[0]: en_iyi = (puan, es, o)
    if en_iyi is None:
        return dict(tf=tf, vade_sn=VADE[tf], durum="elendi", neden="eğitimde yeterli sinyal yok", gostergeler=tek, okunan_ort=None)
    esik = en_iyi[1]
    yon_t, _ = yonler(w, X, esik)
    egitim, dogrulama, test = (olc(olcut, yon_t[m], y[m], ret[m], mal, a["coin"][m]) for m in (e, d, s))
    aylik = []
    ts = a["t"][s]; yt, yy, rr, cc = yon_t[s], y[s], ret[s], a["coin"][s]
    aylar = np.array([_ay(x) for x in ts])
    for ay in sorted(set(aylar.tolist())):
        m = aylar == ay
        o = olc(olcut, yt[m], yy[m], rr[m], mal, cc[m])
        if o["n"]: aylik.append(dict(ay=ay, n=o["n"], deger=o["oran"] if olcut == "ikili" else o["ort"],
                                     olumlu=(o["oran"] > 100 * BASABAS) if olcut == "ikili" else (o["ort"] > 0)))
    agirlik = [round(float(x), 5) for x in w[1:]]
    kume_satir = [dict(ad=GOSTERGE_AD[uy[0]] + (f" + {len(uy) - 1}" if len(uy) > 1 else ""), uyeler=uy, agirlik=agirlik[j])
                  for j, uy in enumerate(kumeler)]
    kume_of = {k: j for j, uy in enumerate(kumeler) for k in uy}
    for r in tek:
        j = kume_of.get(r["kod"])
        r["kume"] = None if j is None else kume_satir[j]["ad"]; r["agirlik"] = None if j is None else agirlik[j]
        r["p"] = float(f"{r['p']:.3g}")
    return dict(tf=tf, vade_sn=VADE[tf], olcut=olcut, maliyet_pct=mal,
                model=dict(kumeler=[dict(ad=k["ad"], uyeler=k["uyeler"]) for k in kume_satir], agirlik=agirlik,
                           sabit=round(float(w[0]), 5), esik=esik, **({"havuz": list(havuz)} if havuz else {})),
                kumeler=kume_satir, gostergeler=tek, egitim=egitim, dogrulama=dogrulama, test=test, aylik=aylik,
                okunan_ort=round(float(a["ok"][s].mean()), 1) if s.any() else None, okunan_min=int(a["ok"][s].min()) if s.any() else None,
                donem=dict(egitim=[_gun(a["t"][e].min()), _gun(a["t"][e].max())], dogrulama=[_gun(a["t"][d].min()), _gun(a["t"][d].max())],
                           test=[_gun(a["t"][s].min()), _gun(a["t"][s].max())]),
                satir=dict(toplam=int(len(a["t"])), egitim=int(e.sum()), dogrulama=int(d.sum()), test=int(s.sum())))


def _gun(t): return time.strftime("%Y-%m-%d", time.gmtime(int(t)))


def _temiz(x):
    if isinstance(x, dict): return {k: _temiz(v) for k, v in x.items() if not k.startswith("_")}
    if isinstance(x, list): return [_temiz(v) for v in x]
    if isinstance(x, float): return None if math.isnan(x) else float(f"{x:.6g}")
    return x


def egit(klasor, karne_yolu, rapor_yolu):
    secim = secim_yap(klasor)                        # 0. havuz: ilk 100 (yalnız eğitim)
    havuz = secim["secilen"]
    hucreler = []
    for grup, G in GRUPLAR.items():
        for tf in G["tfler"]:
            bas = time.time(); h = hucre(klasor, grup, tf, havuz); h["grup"] = grup; hucreler.append(h)
            print(f"{grup} {tf}: {h.get('durum') or ''} {time.time() - bas:.0f} sn", flush=True)
    # doğrulama: tek yönlü p, bütün hücreler üzerinden Holm
    aday = [h for h in hucreler if "dogrulama" in h]
    ph = holm([h["dogrulama"]["p_basabas" if h["olcut"] == "ikili" else "p"] for h in aday]) if aday else []
    for h, p in zip(aday, ph):
        h["dogrulama"]["p_holm"] = p
        ol = sum(1 for x in h["aylik"] if x["olumlu"]); ay_ok = len(h["aylik"]) >= 3 and ol / len(h["aylik"]) >= AY_ORAN
        h["aylik_olumlu"] = f"{ol} / {len(h['aylik'])}"
        if p < 0.05 and _gecti(h["olcut"], h["test"]) and ay_ok:
            h["durum"], h["neden"] = "onay", "doğrulama (Holm) + dokunulmamış test + aylık kararlılık geçti"
        elif _olumlu(h["olcut"], h["dogrulama"]):
            h["durum"] = "golge"
            h["neden"] = ("doğrulamada maliyet sonrası artı ama " + ("Holm düzeltmeli anlamlılık yok" if p >= 0.05 else
                          "testte alt sınır eşiği geçmedi" if not _gecti(h["olcut"], h["test"]) else "aylık kararlılık yetersiz") +
                          "; canlıda gölgede ölçülür, aktif işlem açmaz")
        else:
            h["durum"], h["neden"] = "elendi", ("doğrulamada başa baş altında (örneklem dışında kâr etmedi)" if h["olcut"] == "ikili"
                                               else "doğrulamada maliyet sonrası eksi (örneklem dışında tutmadı)")
    karne = dict(surum="8.0.1", uretim=time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), en_az_gosterge=H.EN_AZ_GOSTERGE,
                 secim=secim,
                 yontem=dict(eleme_p=ELEME_P, kume_korelasyon=KUME_KOR, esik_secenek=list(ESIK_SECENEK), en_az_test=EN_AZ_TEST,
                             aylik_oran=AY_ORAN, basabas_pct=round(100 * BASABAS, 2), maliyet_pct=MALIYET_PCT),
                 gruplar={g: dict(ad=G["ad"], olcut=G["olcut"], aciklama=G["aciklama"],
                                  hucreler=[_temiz(h) for h in hucreler if h["grup"] == g]) for g, G in GRUPLAR.items()})
    with open(karne_yolu, "w", encoding="utf-8") as f: json.dump(karne, f, ensure_ascii=False, separators=(",", ":"))
    with open(rapor_yolu, "w", encoding="utf-8") as f: f.write(rapor(karne))
    return karne


def _vade_ad(sn):
    return f"{sn // 60} dk" if sn < 3600 else f"{sn // 3600} saat" if sn < 86400 else f"{sn // 86400} gün"


def rapor(k):
    durum_ad = dict(onay="ONAY", golge="gölge", elendi="elendi")
    sec = k.get("secim") or {}
    L = [f"# {k.get('surum', '8.0')} İndikatör Havuzu laboratuvar raporu", "",
         f"Üretim: {k['uretim']} · {sec.get('aday_sayisi', len(H.YON_SIRA))} aday yön oyundan en iyi {sec.get('havuz_boyu', H.HAVUZ_BOYU)} "
         f"gösterge havuzda (ADX ve ATR kalite, emir defteri yalnız canlı; bunlar yön oyu vermez) · karar için havuzdaki göstergelerden "
         f"en az {k['en_az_gosterge']} tanesi okunur · aynı bilgiyi veren göstergeler tek küme oyu kullanır.", "",
         "Değerler `havuz_lab.py` çıktısıdır (Binance herkese açık arşivi). Kâr garantisi değildir; geçmiş sonuç geleceği göstermez.", ""]
    if sec.get("siralama"):
        L += ["## Havuz seçimi: en iyi 100 (yalnız eğitim verisi)", "", sec["yontem"], "",
              "Eğitim dönemleri: " + " · ".join(f"{k['gruplar'][g]['ad']} {d[0]} → {d[1]}" for g, d in sec["donem"].items()), "",
              "Puan 0–100: hücre içi bilgi sırası (yüzdelik); 100 = o hücrede tek başına en güçlü (doğru ya da ters yönde) bilgi. "
              "Seçim yalnız sıralamadır; havuza giren bir göstergenin bütün hücrelerde modele girdiği anlamına gelmez (hücre içi eleme "
              "ve kümeler aşağıda).", "",
              "| Sıra | Gösterge | Aile | Puan | Scalping | Hyperliquid | BTC | Havuzda |", "|---|---|---|---|---|---|---|---|"]
        if sec.get("kopyalar"):
            L[-2:-2] = ["Kopya çiftleri (eğitimde oyu bütün hücrelerde aynı; yalnız sırası yüksek olan havuzda): " +
                        "; ".join(f"{GOSTERGE_AD[x['a']]} = {GOSTERGE_AD[x['b']]} (%{x['ayni_pct']})" for x in sec["kopyalar"]), ""]
        aile = {kd: a_ for kd, _, a_, *_ in H.ADAYLAR}
        for r in sec["siralama"]:
            g = r.get("grup") or {}
            L.append(f"| {r['sira']} | {GOSTERGE_AD[r['kod']]} | {H.AILELER[aile[r['kod']]]} | {r['puan']:.1f} | {g.get('scalping', '—')} | "
                     f"{g.get('hl', '—')} | {g.get('btc', '—')} | {'evet' if r['havuzda'] else ('hayır (kopya: ' + GOSTERGE_AD[r['kopya']] + ')') if r.get('kopya') else 'hayır'} |")
        L.append("")
    for g, G in k["gruplar"].items():
        L += [f"## {G['ad']}", "", G["aciklama"], "",
              "| Mum → vade | Durum | Küme | Eşik | Eğitim | Doğrulama (Holm p) | Test | Test alt sınır | Aylar | Okunan gösterge (ort / en az) |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for h in G["hucreler"]:
            if "test" not in h:
                L.append(f"| {_vade_ad(h['tf'])} → {_vade_ad(h['vade_sn'])} | {durum_ad[h['durum']]} | — | — | — | — | — | — | — | — |"); continue
            f = (lambda o: f"%{o['oran']} (n={o['n']})") if h["olcut"] == "ikili" else \
                (lambda o: f"{o['ort']:+.4f}% / dönem (pozisyonlu {o['n']} / {o['donem']}, isabet %{o['isabet']})")
            alt = f"%{h['test']['ci_alt']}" if h["olcut"] == "ikili" else f"{h['test']['alt']:+.4f}%"
            L.append(f"| {_vade_ad(h['tf'])} → {_vade_ad(h['vade_sn'])} | {durum_ad[h['durum']]} | {len(h['kumeler'])} | {h['model']['esik']} | "
                     f"{f(h['egitim'])} | {f(h['dogrulama'])} ({h['dogrulama']['p_holm']:.3g}) | {f(h['test'])} | {alt} | {h['aylik_olumlu']} | "
                     f"{h['okunan_ort']} / {h['okunan_min']} |")
        L.append("")
        for h in G["hucreler"]:
            if "kumeler" not in h: continue
            L += [f"### {G['ad']} · {_vade_ad(h['tf'])} — kümeler ve ağırlıklar", "", h["neden"], "",
                  "| Küme (tek oy) | Üyeler | Ağırlık |", "|---|---|---|"]
            for km in sorted(h["kumeler"], key=lambda x: -abs(x["agirlik"])):
                L.append(f"| {km['ad']} | {', '.join(GOSTERGE_AD[u] for u in km['uyeler'])} | {km['agirlik']:+.4f} |")
            el = [GOSTERGE_AD[r["kod"]] for r in h["gostergeler"] if r["elendi"]]
            L += ["", f"Elenen ({len(el)}): " + (", ".join(el) if el else "yok"), ""]
    L += ["## Notlar", "",
          "- Ağırlığı eksi olan küme TERS yönde kullanılır (ör. kısa vadede trend göstergesi yukarı derken aşağı). Bu da aynı ölçütlerle "
          "örneklem dışında sınanır.",
          "- Scalping ve Hyperliquid'de 20 coin aynı anda ölçülür; coinler birlikte hareket ettiği için işlemler tam bağımsız değildir. "
          "Bu yüzden onay için ayrıca test aylarının en az %60'ında olumlu sonuç aranır.",
          "- Hyperliquid kopya süzgeci (havuz kopyalanan işlemle aynı yöndeyken / ters yöndeyken sonuç) laboratuvarda sınanamaz: kopya "
          "geçmişi sunucudadır. `havuz_takip.py` sunucuda bunu gölgede ölçer.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    k = sys.argv[1] if len(sys.argv) > 1 else ""
    if k == "uret":
        kaynak, cikti = sys.argv[2], sys.argv[3]; os.makedirs(cikti, exist_ok=True)
        coinler = sys.argv[4:] or sorted(f[:-4].replace("USDT", "") for f in os.listdir(kaynak) if f.endswith(".npz"))
        with Pool(min(4, len(coinler))) as p:
            for r in p.imap_unordered(_is, [(os.path.join(kaynak, f"{c}USDT.npz"), cikti) for c in coinler]): print(r, flush=True)
    elif k == "btc":
        os.makedirs(sys.argv[3], exist_ok=True)
        for r in btc(sys.argv[2], sys.argv[3]): print(r)
    elif k == "egit":
        egit(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        print(__doc__)
