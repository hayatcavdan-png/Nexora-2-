"""7.3 Backtest Laboratuvarı — 2. adım: karneler, onay, risk ve Monte Carlo (ÇEVRİMDIŞI; numpy gerekir, üretimde çalışmaz).

  python3 scalp_lab_analiz.py <karar_klasoru> <mum_klasoru> <karne.json> <rapor_klasoru>

Dönemler (kronolojik, UTC): eğitim 03.12.2025–30.06.2026 · doğrulama 01.07–31.08.2026 · DOKUNULMAMIŞ test 01.09–30.11.2026.
Bölüm sınırlarının iki yanında 1 saat ambargo (vade pencereleri ve gösterge geçmişi taşmasın). Gösterge ısınması için ilk 2 gün atılır.

Akış:
  1. AI Master: eğitimin ilk 5 ayında lojistik model, son 2 ayında olasılık eşiği seçimi, sonra tüm eğitimde yeniden uydurma.
  2. Her strateji × vade (ve strateji × vade × coin) hücresi için TEK ayar: en düşük sinyal skoru S ∈ {0, 50, 60, 70}, yalnızca
     eğitimde seçilir.
  3. Doğrulama: tek yönlü kesin binom testi (H0: kazanma ≤ başa baş), Holm düzeltmesi (hücre ailesi başına).
  4. Test (dokunulmamış): doğrulamayı geçen hücrede Wilson %95 alt sınırı > başa baş ve n ≥ 200.
  5. Walk-forward: her ay için önceki 3 ayda S seçilir, o ay ölçülür (AI Master için yalnızca model dışı aylar).
  Onay = 3 + 4 + walk-forward oranı başa başın üstünde. Onaylı hücre canlıda yine de önce gölgede teyit edilir.
  6. Rejim, coin ve skor kalibrasyonu karneleri; mikro yapı (alış-satış sıçraması) kontrolü: likit coinlerde ayrı oran.
  7. Portföy simülasyonu (Risk Koruyucu ile, test dönemi) ve gün blokları ile Monte Carlo."""
import calendar, json, math, os, re, sys, time

import numpy as np

from nexora import scalp_lab as L
from nexora.scalp_gosterge import REJIM_AD, REJIMLER
from nexora.scalp_master import ODEME, RISK, RiskKoruyucu, basabas
from nexora.scalp_strateji import OZELLIKLER, STRATEJI_AD, STRATEJILER, TERS, TF_SN, UZMANLAR

UZ = tuple(UZMANLAR)
COINLER = ("BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "AVAX", "LINK", "SUI", "TRX", "DOT", "LTC", "BCH", "APT", "NEAR", "ARB", "OP", "INJ")
def _ts(y, m, d): return calendar.timegm((y, m, d, 0, 0, 0))
BAS, IC, DOG, TEST, SON = _ts(2025, 12, 3), _ts(2026, 5, 1), _ts(2026, 7, 1), _ts(2026, 9, 1), _ts(2026, 12, 1)
AMBARGO = 3600
SKOR_SECENEK = (0, 50, 60, 70)
EN_AZ_GLOBAL, EN_AZ_COIN, EN_AZ_TEST = 500, 200, 200
ESIK_SECENEK = (0.505, 0.51, 0.515, 0.52, 0.53, 0.54, 0.55, 0.56, 0.58, 0.60)
AYLAR = [(2026, m) for m in range(3, 12)]


def bolum_maskeleri(t):
    e = (t >= BAS) & (t < DOG - AMBARGO)
    d = (t >= DOG + AMBARGO) & (t < TEST - AMBARGO)
    s = (t >= TEST + AMBARGO) & (t < SON)
    return e, d, s


def yukle(klasor, tf):
    parca = []
    for i, c in enumerate(COINLER):
        d = np.load(os.path.join(klasor, f"{c}_{tf}.npz"))
        p = {k: d[k] for k in ("t", "y", "rj", "tam", "x", "yon", "skor", "skor_y", "skor_a")}
        p["coin"] = np.full(len(p["t"]), i, np.int16); parca.append(p)
    a = {k: np.concatenate([p[k] for p in parca]) for k in parca[0]}
    sira = np.lexsort((a["coin"], a["t"]))
    return {k: v[sira] for k, v in a.items()}


def lojistik_egit(X, y, l2=10.0, tekrar=10):
    Xb = np.hstack([np.ones((len(X), 1)), X.astype(np.float64)]); w = np.zeros(Xb.shape[1])
    R = l2 * np.eye(Xb.shape[1]); R[0, 0] = 0
    for _ in range(tekrar):
        p = 1 / (1 + np.exp(-np.clip(Xb @ w, -30, 30)))
        g = Xb.T @ (p - y) + R @ w
        H = (Xb * (p * (1 - p))[:, None]).T @ Xb + R
        w -= np.linalg.solve(H, g)
    return w


def olasilik(w, X):
    return 1 / (1 + np.exp(-np.clip(w[0] + X.astype(np.float64) @ w[1:], -30, 30)))


def nkarne(sonuc, odeme):
    """Numpy karne (L.karne ile aynı tanım). sonuc: int8 dizi (+1/−1/0), zaman sıralı."""
    sonuc = np.asarray(sonuc)
    kaz = int((sonuc > 0).sum()); kay = int((sonuc < 0).sum()); n = kaz + kay
    adim = np.where(sonuc > 0, odeme, np.where(sonuc < 0, -1.0, 0.0))
    eq = np.concatenate([[0.0], np.cumsum(adim)]); dus = float((np.maximum.accumulate(eq) - eq).max())
    k = (sonuc[sonuc != 0] < 0).astype(np.int8)
    if k.any():
        sinir = np.flatnonzero(np.diff(np.concatenate([[0], k, [0]])))
        seri = int((sinir[1::2] - sinir[::2]).max())
    else:
        seri = 0
    a, u = L.wilson(kaz, n)
    return dict(n=n, kazanan=kaz, berabere=int(len(sonuc) - n), oran_pct=round(100 * kaz / n, 2) if n else None,
                ci_alt=round(100 * a, 2), ci_ust=round(100 * u, 2), net=round(kaz * odeme - kay, 2),
                pf=round(kaz * odeme / kay, 3) if kay else None, ev=round((kaz * odeme - kay) / n, 4) if n else None,
                maks_dusus=round(dus, 2), en_uzun_seri=seri)


def oran(sonuc):
    kaz = int((sonuc > 0).sum()); n = kaz + int((sonuc < 0).sum())
    return (kaz / n if n else None), n, kaz


def skor_sec(sonuc, skor, maske, en_az):
    """Eğitim maskesinde en yüksek kazanma oranını veren en düşük skor eşiği (n ≥ en_az)."""
    en = None
    for S in SKOR_SECENEK:
        m = maske & ((skor >= S) if S > 0 else True)
        o, n, _ = oran(sonuc[m])
        if n >= en_az and o is not None and (en is None or o > en[1] + 1e-12): en = (S, o, n)
    return en


def calistir(karar_klasoru, mum_klasoru, karne_yol, rapor_klasoru):
    bas = time.time()
    out = dict(surum="7.3.0", uretim_ts=round(time.time()), kaynak="Binance USDT-M vadeli 1 dk mum arşivi (data.binance.vision), 365 gün",
               donem=dict(baslangic="2025-12-01", bitis="2026-11-30", egitim="2025-12-03 → 2026-06-30", dogrulama="2026-07-01 → 2026-08-31",
                          test="2026-09-01 → 2026-11-30", ambargo_sn=AMBARGO),
               odeme={str(tf): ODEME[tf] for tf in TF_SN}, basabas_pct={str(tf): round(100 * basabas(tf), 2) for tf in TF_SN},
               coinler=list(COINLER), kurallar=dict(skor_secenek=SKOR_SECENEK, en_az_global=EN_AZ_GLOBAL, en_az_coin=EN_AZ_COIN,
                                                    en_az_test=EN_AZ_TEST, test="kesin binom (tek yönlü) + Holm", guven="Wilson %95"),
               hucreler=[], coin_hucreleri=[], rejim=[], kalibrasyon={}, modeller={}, coin_karne=[], toplam_simule=0, ters_hipotez=[])
    likit_coin = []
    for c in COINLER:                      # mikro yapı: 1 dk berabere oranı < %5 olan coinler (fiyat adımı hareketin yanında küçük)
        d = np.load(os.path.join(mum_klasoru, f"{c}USDT.npz")); o_, c_ = d["o"], d["c"]
        ber = float((o_ == c_).mean())
        out["coin_karne"].append(dict(coin=c, berabere_1dk_pct=round(100 * ber, 1), medyan_hacim_usd_dk=int(np.median(d["qv"]))))
        if ber < 0.05: likit_coin.append(COINLER.index(c))
    likit_coin = np.array(likit_coin)
    kor = korelasyon_matrisi(mum_klasoru)
    sinyal_kayit = {}
    for tf in TF_SN:
        A = yukle(karar_klasoru, tf); odeme = ODEME[tf]; be = basabas(tf)
        t, y = A["t"], A["y"].astype(np.int8)
        gecerli = A["tam"] & (A["rj"] >= 0)
        E, D, T = bolum_maskeleri(t); E &= gecerli; D &= gecerli; T &= gecerli
        # 1. AI Master
        X = A["x"]
        E1 = E & (t < IC - AMBARGO); E2 = E & (t >= IC + AMBARGO)
        kesin = y != 0
        rng = np.random.default_rng(7)
        def ornek(m, en_cok=2_500_000):
            i = np.flatnonzero(m & kesin)
            return np.sort(rng.choice(i, en_cok, replace=False)) if len(i) > en_cok else i
        i1 = ornek(E1); w1 = lojistik_egit(X[i1], (y[i1] > 0).astype(np.float64))
        p2 = olasilik(w1, X[E2 & kesin]); y2 = y[E2 & kesin]
        esik_tablo = []
        for es in ESIK_SECENEK:
            yon = np.where(p2 >= es, 1, np.where(p2 <= 1 - es, -1, 0)); m = yon != 0
            n = int(m.sum()); k = int((yon[m] == y2[m]).sum())
            esik_tablo.append(dict(esik=es, n=n, oran_pct=round(100 * k / n, 2) if n else None))
        uygun = [e for e in esik_tablo if e["n"] >= 2000]
        esik = max(uygun, key=lambda e: e["oran_pct"])["esik"] if uygun else 0.55
        iE = ornek(E); w = lojistik_egit(X[iE], (y[iE] > 0).astype(np.float64))
        p_all = olasilik(w, X)
        yon_yz = np.where(p_all >= esik, 1, np.where(p_all <= 1 - esik, -1, 0)).astype(np.int8)
        skor_yz = np.where(yon_yz > 0, A["skor_y"], np.where(yon_yz < 0, A["skor_a"], np.nan)).astype(np.float32)
        out["modeller"][str(tf)] = dict(w=[round(float(v), 6) for v in w], esik=esik, ozellikler=list(OZELLIKLER),
                                        egitim_n=int(len(iE)), esik_secimi=esik_tablo,
                                        not_="eğitim döneminde uyduruldu; eşik eğitimin son 2 ayında seçildi")
        YON = {s: (A["yon"][:, UZ.index(s)] if s in UZ else yon_yz) for s in STRATEJILER}
        SKOR = {s: (A["skor"][:, UZ.index(s)] if s in UZ else skor_yz) for s in STRATEJILER}
        # 2–5. hücreler
        global_satir = []
        for s in STRATEJILER:
            yon, skor = YON[s], SKOR[s]; sinyal = yon != 0
            sonuc = (yon * y).astype(np.int8)
            out["toplam_simule"] += int((sinyal & gecerli & (t >= BAS)).sum())
            sec = skor_sec(sonuc, skor, sinyal & E, EN_AZ_GLOBAL)
            h = dict(strateji=s, ad=STRATEJI_AD[s], tf=tf, coin=None)
            if sec is None:
                h.update(skor_min=None, onay=False, neden="eğitimde yeterli sinyal yok"); global_satir.append((h, None)); continue
            S = sec[0]; m = sinyal & ((skor >= S) if S > 0 else True)
            h["skor_min"] = S
            h["egitim"] = nkarne(sonuc[m & E], odeme)
            dk = h["dogrulama"] = nkarne(sonuc[m & D], odeme)
            h["dogrulama"]["p"] = L.binom_p(dk["kazanan"], dk["n"], be)
            h["test"] = nkarne(sonuc[m & T], odeme)
            h["test_likit"] = nkarne(sonuc[m & T & np.isin(A["coin"], likit_coin)], odeme)
            h["wf"] = walk_forward(sonuc, skor, sinyal & gecerli, t, odeme, s == "yz")
            h["rejim_test"] = {REJIMLER[r]: nkarne(sonuc[m & T & (A["rj"] == r)], odeme)["oran_pct"] for r in range(len(REJIMLER))}
            global_satir.append((h, m))
            sinyal_kayit[(s, tf)] = (m, sonuc, A["coin"], t, yon)
            if s in TERS:                # test verisi GÖRÜLDÜKTEN sonra tanımlanan ters yön hipotezi: yalnızca betimleyici
                out["ters_hipotez"].append(dict(strateji=s + "_ters", ad=STRATEJI_AD[s + "_ters"], tf=tf, skor_min=S,
                                                dogrulama=nkarne(-sonuc[m & D], odeme), test=nkarne(-sonuc[m & T], odeme),
                                                test_likit=nkarne(-sonuc[m & T & np.isin(A["coin"], likit_coin)], odeme)))
        pler = [h["dogrulama"]["p"] if "dogrulama" in h else 1.0 for h, _ in global_satir]
        for (h, m), ph, pb in zip(global_satir, L.holm(pler), L.bh(pler)):
            if "dogrulama" not in h: out["hucreler"].append(h); continue
            h["dogrulama"]["p_holm"], h["dogrulama"]["q_bh"] = ph, pb
            h["dogrulama"]["gecti"] = ph < 0.05
            ts = h["test"]; wf = h["wf"]
            nedenler = []
            if not h["dogrulama"]["gecti"]: nedenler.append(f"doğrulamada başa baş üstü kanıtlanamadı (Holm p={ph:.3g})")
            if ts["n"] < EN_AZ_TEST: nedenler.append(f"testte yetersiz örnek ({ts['n']})")
            elif ts["ci_alt"] <= 100 * be: nedenler.append(f"test Wilson alt sınırı %{ts['ci_alt']} ≤ başa baş %{100 * be:.2f}")
            if wf.get("oran_pct") is None or wf["oran_pct"] <= 100 * be: nedenler.append("walk-forward oranı başa başın üstünde değil")
            h["onay"] = not nedenler
            h["neden"] = "; ".join(nedenler) if nedenler else "onaylı: doğrulama (Holm) + test Wilson alt sınırı + walk-forward"
            out["hucreler"].append(h)
        # coin hücreleri
        coin_satir = []
        for s in STRATEJILER:
            yon, skor = YON[s], SKOR[s]; sonuc = (yon * y).astype(np.int8); sinyal = yon != 0
            for ci, c in enumerate(COINLER):
                mc = sinyal & (A["coin"] == ci)
                sec = skor_sec(sonuc, skor, mc & E, EN_AZ_COIN)
                if sec is None: continue
                S = sec[0]; m = mc & ((skor >= S) if S > 0 else True)
                dk = nkarne(sonuc[m & D], odeme); dk["p"] = L.binom_p(dk["kazanan"], dk["n"], be)
                coin_satir.append(dict(strateji=s, ad=STRATEJI_AD[s], tf=tf, coin=c, skor_min=S, egitim=nkarne(sonuc[m & E], odeme),
                                       dogrulama=dk, test=nkarne(sonuc[m & T], odeme)))
        pler = [h["dogrulama"]["p"] for h in coin_satir]
        for h, ph in zip(coin_satir, L.holm(pler)):
            h["dogrulama"]["p_holm"] = ph; h["dogrulama"]["gecti"] = ph < 0.05
            ts = h["test"]
            h["onay"] = bool(h["dogrulama"]["gecti"] and ts["n"] >= EN_AZ_TEST and ts["ci_alt"] > 100 * be)
            h["neden"] = "onaylı" if h["onay"] else ("doğrulamada kanıt yok (Holm)" if not h["dogrulama"]["gecti"] else "test kanıtı yetersiz")
            out["coin_hucreleri"].append(h)
        # rejim karnesi (doğrulama + test, model dışı)
        OOS = D | T
        for s in STRATEJILER:
            h = next((x for x in out["hucreler"] if x["strateji"] == s and x["tf"] == tf), None)
            if not h or h.get("skor_min") is None: continue
            S = h["skor_min"]; yon, skor = YON[s], SKOR[s]; sonuc = (yon * y).astype(np.int8)
            m = (yon != 0) & ((skor >= S) if S > 0 else True) & OOS
            for r in range(len(REJIMLER)):
                k = nkarne(sonuc[m & (A["rj"] == r)], odeme)
                out["rejim"].append(dict(strateji=s, tf=tf, rejim=REJIMLER[r], ad=REJIM_AD[REJIMLER[r]], **k))
        # kalibrasyon: sinyal skoru dilimleri (bütün uzman sinyalleri, model dışı)
        dilim = [(0, 40), (40, 50), (50, 60), (60, 70), (70, 101)]
        kal = []
        for a, b in dilim:
            sonuc_hep = []
            for s in STRATEJILER:
                yon, skor = YON[s], SKOR[s]
                m = (yon != 0) & (skor >= a) & (skor < b) & OOS
                sonuc_hep.append((yon[m] * y[m]).astype(np.int8))
            sh = np.concatenate(sonuc_hep); k = nkarne(sh, odeme)
            kal.append(dict(dilim=f"{a}–{min(b, 100)}", n=k["n"], oran_pct=k["oran_pct"], ci_alt=k["ci_alt"], ci_ust=k["ci_ust"]))
        pd = []
        kesin_oos = OOS & kesin
        for a, b in ((0.5, 0.51), (0.51, 0.52), (0.52, 0.53), (0.53, 0.55), (0.55, 1.01)):
            pyon = np.maximum(p_all, 1 - p_all)
            m = kesin_oos & (pyon >= a) & (pyon < b)
            k = int(((p_all[m] >= 0.5) == (y[m] > 0)).sum()); n = int(m.sum())
            pd.append(dict(dilim=f"{a:.2f}–{min(b, 1):.2f}", n=n, oran_pct=round(100 * k / n, 2) if n else None))
        out["kalibrasyon"][str(tf)] = dict(skor=kal, yz=pd, not_="model dışı dönem (doğrulama + test)")
        print(f"{tf} sn bitti · {time.time() - bas:.0f} sn", flush=True)
        del A
    out["portfoy"] = portfoy(out, sinyal_kayit, kor)
    out["sure_sn"] = round(time.time() - bas)
    os.makedirs(os.path.dirname(karne_yol), exist_ok=True)
    with open(karne_yol, "w", encoding="utf-8") as f: json.dump(_temiz(out), f, ensure_ascii=False, separators=(",", ":"))
    raporlar(out, rapor_klasoru)
    return out


def walk_forward(sonuc, skor, sinyal, t, odeme, yz):
    parca = []; aylik = []
    for (yy, mm) in AYLAR:
        a = _ts(yy, mm, 1); b = _ts(yy + (mm == 12), mm % 12 + 1, 1)
        if yz and a < DOG: continue
        onceki = _ts(yy, mm - 3, 1) if mm > 3 else _ts(yy - 1, mm + 9, 1)
        egit = sinyal & (t >= onceki) & (t < a - AMBARGO)
        sec = skor_sec(sonuc, skor, egit, EN_AZ_COIN)
        if sec is None: continue
        S = sec[0]; m = sinyal & (t >= a) & (t < b) & ((skor >= S) if S > 0 else True)
        parca.append(sonuc[m]); o, n, _ = oran(sonuc[m]); aylik.append(dict(ay=f"{yy}-{mm:02d}", skor_min=S, n=n, oran_pct=round(100 * o, 2) if n else None))
    if not parca: return dict(n=0, oran_pct=None, aylik=[])
    k = nkarne(np.concatenate(parca), odeme); k["aylik"] = aylik
    return k


def korelasyon_matrisi(mum_klasoru):
    """Eğitim dönemi 1 dk getirileri (o→c) arasındaki korelasyon (portföy simülasyonu için; canlıda 4 saatlik kayan pencere)."""
    R = []
    for c in COINLER:
        d = np.load(os.path.join(mum_klasoru, f"{c}USDT.npz")); m = (d["t"] >= BAS) & (d["t"] < DOG)
        R.append((d["c"][m] / d["o"][m] - 1).astype(np.float64))
    return np.corrcoef(np.vstack(R))


def portfoy(out, kayit, kor):
    """Test döneminde canlı seçim kuralı + Risk Koruyucu ile portföy simülasyonu ve Monte Carlo.
    Onaylı hücre yoksa: doğrulamada en iyi 5 hücre ile ONAYSIZ ÖRNEK senaryo (yalnızca risk mekanizmasını göstermek için)."""
    onayli = [h for h in out["hucreler"] if h.get("onay")]
    if onayli:
        secim, tur = onayli, "onaylı hücreler"
    else:
        aday = [h for h in out["hucreler"] if h.get("dogrulama", {}).get("n", 0) >= 1000]
        secim = sorted(aday, key=lambda h: -(h["dogrulama"]["oran_pct"] or 0))[:5]
        tur = "ONAYSIZ ÖRNEK (doğrulamada en iyi 5 hücre; gerçek işlemde kullanılmaz)"
    olay = []
    for h in secim:
        m, sonuc, coin, t, yon = kayit[(h["strateji"], h["tf"])]
        p = h["dogrulama"]["oran_pct"] / 100
        mT = m & (t >= TEST + AMBARGO) & (t < SON)
        for i in np.flatnonzero(mT):
            olay.append((int(t[i]), -p, h["tf"], int(coin[i]), int(sonuc[i]), h["strateji"], int(yon[i])))
    if not olay: return dict(tur=tur, hucreler=[], islem=0)
    olay.sort()
    rk = RiskKoruyucu(); nakit = 1000.0; acik = []; islemler = []; red = {}
    gun_kz = {}; seri = 0; son_kayip = None
    def gun(ts): return (ts + 3 * 3600) // 86400
    i = 0
    while i < len(olay):
        ts = olay[i][0]
        kapanan = [a for a in acik if a["vade"] <= ts]
        for a in sorted(kapanan, key=lambda a: a["vade"]):
            acik.remove(a)
            kz = a["tutar"] * ODEME[a["tf"]] if a["s"] > 0 else -a["tutar"] if a["s"] < 0 else 0.0
            nakit += a["tutar"] + kz; gun_kz[gun(a["vade"])] = gun_kz.get(gun(a["vade"]), 0.0) + kz
            if a["s"] < 0: seri += 1; son_kayip = a["vade"]
            elif a["s"] > 0: seri = 0
            islemler.append(dict(ts=a["vade"], kz=kz, s=a["s"], tutar=a["tutar"]))
        j = i
        while j < len(olay) and olay[j][0] == ts: j += 1
        for _, negp, tf, ci, s, st, yn in olay[i:j]:
            deger = nakit + sum(a["tutar"] for a in acik); gk = gun_kz.get(gun(ts), 0.0)
            d = dict(nakit=nakit, deger=deger, gun_kz=gk, gun_bas_deger=deger - gk, acik=[(a["coin"], a["yon"], a["tutar"]) for a in acik],
                     seri=seri, son_kayip_ts=son_kayip, veri_ok=True, saat_ok=True,
                     korelasyon=lambda a, b: float(kor[a, b]))
            ok, tutar, neden = rk.kontrol(ci, yn, d, ts)
            if not ok:
                anahtar = re.sub(r"\d+ kayıp", "N kayıp", neden.split(" (")[0]); red[anahtar] = red.get(anahtar, 0) + 1; continue
            nakit -= tutar; acik.append(dict(coin=ci, tf=tf, vade=ts + tf, tutar=tutar, s=s, yon=yn))
        i = j
    for a in sorted(acik, key=lambda a: a["vade"]):
        kz = a["tutar"] * ODEME[a["tf"]] if a["s"] > 0 else -a["tutar"] if a["s"] < 0 else 0.0
        nakit += a["tutar"] + kz; islemler.append(dict(ts=a["vade"], kz=kz, s=a["s"], tutar=a["tutar"]))
    eq = 1000.0 + np.cumsum([x["kz"] for x in islemler]); tepe = np.maximum.accumulate(np.concatenate([[1000.0], eq]))
    dd = float(((tepe[1:] - eq) / tepe[1:]).max()) if len(eq) else 0.0
    sonuclar = [x["s"] for x in islemler]
    k = L.karne(sonuclar, ODEME[60])
    gunluk = {}
    for x in islemler: gunluk[gun(x["ts"])] = gunluk.get(gun(x["ts"]), 0.0) + x["kz"]
    gunler = sorted(gunluk); gr = np.array([gunluk[g] / 1000.0 for g in gunler])
    mc = monte_carlo(gr, [[x["s"] for x in islemler if gun(x["ts"]) == g] for g in gunler])
    return dict(tur=tur, hucreler=[f"{h['ad']} {h['tf'] // 60} dk" for h in secim], islem=len(islemler), son_deger=round(nakit, 2),
                getiri_pct=round(100 * (nakit / 1000 - 1), 2), maks_dusus_pct=round(100 * dd, 2), kazanma_pct=k["oran_pct"],
                en_uzun_seri=k["en_uzun_seri"], gun=len(gunler), zarar_gunu=int((gr < 0).sum()),
                gunluk_sinira_yaklasan=int((gr <= -0.025).sum()), risk_reddi=red, monte_carlo=mc,
                not_="Korelasyon eğitim dönemi 1 dk getiri matrisinden (canlıda 4 saatlik kayan pencere).")


def monte_carlo(gunluk_getiri, gun_sonuclari, tekrar=5000):
    """Gün blokları ile yeniden örnekleme: getiri, en büyük düşüş ve en uzun kayıp serisi dağılımı."""
    if len(gunluk_getiri) == 0: return None
    rng = np.random.default_rng(11); n = len(gunluk_getiri)
    son, dd, seri = [], [], []
    for _ in range(tekrar):
        idx = rng.integers(0, n, n)
        eq = np.cumprod(1 + gunluk_getiri[idx]); tepe = np.maximum.accumulate(np.concatenate([[1.0], eq]))
        son.append(eq[-1] - 1); dd.append(float(((tepe[1:] - eq) / tepe[1:]).max()))
        en = cur = 0
        for g in idx:
            for s in gun_sonuclari[g]:
                if s < 0: cur += 1; en = max(en, cur)
                elif s > 0: cur = 0
        seri.append(en)
    q = lambda a, p: round(float(np.percentile(a, p)), 4)
    return dict(tekrar=tekrar, gun=n, getiri_p5=q(son, 5), getiri_p50=q(son, 50), getiri_p95=q(son, 95),
                kayip_olasiligi=round(float(np.mean(np.array(son) < 0)), 3), dusus_p50=q(dd, 50), dusus_p95=q(dd, 95),
                seri_p50=q(seri, 50), seri_p95=q(seri, 95))


def _temiz(x):
    if isinstance(x, dict): return {k: _temiz(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [_temiz(v) for v in x]
    if isinstance(x, (np.floating,)): return None if not np.isfinite(x) else float(x)
    if isinstance(x, (np.integer,)): return int(x)
    if isinstance(x, float) and not math.isfinite(x): return None
    return x


def raporlar(out, klasor):
    from scalp_lab_rapor import yaz
    yaz(_temiz(out), klasor)


if __name__ == "__main__":
    calistir(*sys.argv[1:5])
