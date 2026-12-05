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
import calendar, datetime, io, json, math, os, sys, tempfile, time, zipfile
from multiprocessing import Pool

import numpy as np

from nexora import gosterge_havuzu as H
from nexora.gosterge_havuzu import GOSTERGE_AD
from nexora.scalp_gosterge import Gostergeler
from nexora.scalp_lab import binom_p, holm, wilson
from nexora.scalp_mum import Birlestirici
from nexora.v8 import FORMUL_YENI, istatistik as IST, kalibrasyon as KAL, manifest as MAN, sozlesme as SOZ
from nexora.v8 import dogrulama as DOG, maliyet as MAL
from nexora.v8.zaman import ISINMA_MUM
from nexora.v8 import durum as DUR

K = len(H.YON_SIRA)
EKSIK = 2                                        # oy dizisinde "veri yok" (yükleme sırasında sayılır, sonra 0 yapılır)
ABSTAIN = 9                                      # parite: canlı kapının karar vermediği satır (yön değil)
TF_1DK = (60, 180, 300, 900)
VADE = {60: 60, 180: 180, 300: 300, 900: 3600, 14400: 14400, 86400: 86400}
ODEME = 0.85
BASABAS = 1 / (1 + ODEME)
MALIYET_PCT = dict(hl=MAL.gidis_donus_pct("hl"), btc=MAL.gidis_donus_pct("btc"))   # tek maliyet sözleşmesi (nexora.v8.maliyet)
ESIK_SECENEK = (0.0, 0.0025, 0.005, 0.01, 0.02, 0.03, 0.05, 0.08)
KUME_KOR = 0.6
ELEME_P = 0.01
KOPYA_ORAN = 0.995                               # iki adayın oyu (en az biri yön verdiğinde) bütün hücrelerde ≥ %99,5 aynıysa kopya
from nexora.v8.kartlar import CANLI_YOK                      # canlı Scalping / HL: taker alış hacmi yok (kartlarla tek kaynak)
EN_AZ_TEST = 200
AY_ORAN = 0.6
# ---- 8.0.2 (NEXORA 8 denetim kapıları) ---------------------------------------------------------------------------------------
FORMUL = os.getenv("HAVUZ_FORMUL", FORMUL_YENI)  # yeni karne 8.0.2 formül + v2 kural; 8.0.1 yalnız geçmiş yeniden üretim için
KURAL = "v2" if FORMUL >= "8.0.2" else "v1"
VERI_SURUM = os.getenv("HAVUZ_VERI_SURUM", "binance-public-archive-v1")
TF_GRUP = {60: "scalping", 180: "scalping", 300: "scalping", 900: "hl", 14400: "btc", 86400: "btc"}
IC_KAT = 3                                       # eşik seçimi: iç kronolojik katlar (purge + embargo), dış dönem okunmaz
EN_AZ_ORTAK = 0.05                               # kopya kararı için en az ortak destek (iki adayın da okuduğu satır payı)
TARIH_DEFTERI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "nexora", "veri", "v8_tarih_defteri.json")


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
def _anahtar(yol):
    """Dosya adından (SEMBOL_tf.npz) P0-3 bileşik anahtar: grup, venue, ürün, sembol, veri/formül sürümü, mum/vade/karar."""
    ad = os.path.basename(yol)[:-4] if yol.endswith(".npz") else os.path.basename(yol)
    sembol, tf = ad.rsplit("_", 1); tf = int(tf); grup = TF_GRUP.get(tf)
    if grup is None: raise ValueError(f"Desteklenmeyen mum: {tf}")
    sz = SOZ.LAB_SOZLESMESI[grup]
    return MAN.Anahtar(grup, sz.venue, sz.urun, sembol, VERI_SURUM, FORMUL, tf, VADE[tf], 3600 if grup == "hl" else tf)


def _kaydet(yol, t, v, ok, tam, y, ret, anahtar=None, n=None, sn=None):
    yol = yol if yol.endswith(".npz") else yol + ".npz"
    klasor, dosya = os.path.split(os.path.abspath(yol))
    anahtar = anahtar or _anahtar(yol)
    t = np.asarray(t, np.int64)
    with tempfile.NamedTemporaryFile(dir=klasor) as gecici:
        np.savez(gecici, t=t, v=np.asarray(v, np.int8).reshape(-1, K), ok=np.asarray(ok, np.int8),
                 tam=np.asarray(tam, np.bool_), y=np.asarray(y, np.int8), ret=np.asarray(ret, np.float32),
                 **({} if n is None else dict(n=np.asarray(n, np.int32))),    # n: son sıfırlamadan bu yana mum (yakınsama kapısı)
                 **({} if sn is None else dict(sn=np.asarray(sn, np.int64))))  # sn: son sıfırlamadan bu yana saniye (oturum)
        gecici.flush()
        try:
            os.link(gecici.name, yol)
        except FileExistsError as e:
            raise ValueError(f"{dosya} zaten var: üstüne yazılmaz (yeni klasör / sürüm kullanın)") from e
        try:
            MAN.kaydet(klasor, dosya, anahtar, len(t), int(t.min()) if len(t) else None, int(t.max()) if len(t) else None)
        except Exception:
            os.unlink(yol)
            raise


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
    gos = {tf: Gostergeler(FORMUL) for tf in TF_1DK}
    v2 = FORMUL >= "8.0.2"; son_tf = dict.fromkeys(TF_1DK); ardisik = dict.fromkeys(TF_1DK, 0)
    A = {tf: dict(t=[], v=[], ok=[], tam=[], y=[], ret=[], **({"n": [], "sn": []} if v2 else {})) for tf in TF_1DK}
    bas = time.time(); son_t = None
    for i in range(n):
        m = (sut["t"][i], sut["o"][i], sut["h"][i], sut["l"][i], sut["c"][i], sut["v"][i], sut["vb"][i])
        bosluk = son_t is not None and m[0] != son_t + 60; son_t = m[0]
        for tf in TF_1DK:
            r = bir[tf].ekle(m)
            if r is None: continue
            mum, tam = r
            if v2:                                       # P0-1: boşluk / eksik mumda durum sıfırlanır, ISINMA_MUM tam mum beklenir
                if not tam or (son_tf[tf] is not None and mum[0] != son_tf[tf] + tf):
                    gos[tf] = Gostergeler(FORMUL); ardisik[tf] = 0
                son_tf[tf] = mum[0]
                if not tam: continue
                ardisik[tf] += 1; tam = ardisik[tf] > ISINMA_MUM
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
            if v2: a["n"].append(g["n"]); a["sn"].append(g["sn"])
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
        g = Gostergeler(FORMUL); a = dict(t=[], v=[], ok=[], tam=[], y=[], ret=[], **({"n": [], "sn": []} if FORMUL >= "8.0.2" else {})); ardisik = 0
        for i in range(len(m) - 1):
            if FORMUL >= "8.0.2":                        # P0-1: geçmiş boşlukta durum sıfırlanır + ısınma
                if i and m[i][0] != m[i - 1][0] + tf: g = Gostergeler(FORMUL); ardisik = 0
                ardisik += 1
            s = g.ekle(m[i])
            if m[i + 1][0] != m[i][0] + tf: continue                        # eksik mum: bu karar ölçülemez
            ov = H.oylar(s); giris, vade = m[i + 1][1], m[i + 1][4]
            a["t"].append(m[i][0] + tf); a["v"].extend(EKSIK if ov[k] is None else ov[k] for k in H.YON_SIRA)
            a["ok"].append(sum(1 for x in ov.values() if x is not None))
            a["tam"].append(ardisik > ISINMA_MUM if FORMUL >= "8.0.2" else (i == 0 or m[i][0] == m[i - 1][0] + tf))
            a["y"].append((vade > giris) - (vade < giris)); a["ret"].append(vade / giris - 1)
            if "n" in a: a["n"].append(s["n"]); a["sn"].append(s["sn"])
        _kaydet(os.path.join(cikti, f"BTC_{tf}.npz"), **a)
        out.append(f"BTC {ad}: {len(m)} mum, {len(a['t'])} karar, {time.strftime('%Y-%m-%d', time.gmtime(m[0][0]))} → "
                   f"{time.strftime('%Y-%m-%d', time.gmtime(m[-1][0]))}")
    return out


# ====================================================================== 2. eğitim, doğrulama, test
def yukle(klasor, grup, tf, havuz=None, eksik_koru=False, manifest=True):
    """Hücrenin oy dizileri. ok = okunan gösterge sayısı: havuz verilirse YALNIZ havuzdaki göstergeler sayılır (canlı
    HavuzModeli.karar ile aynı kural); en az EN_AZ_GOSTERGE okunmayan karar dışarıda kalır. Eksik oy sayıldıktan sonra 0 olur."""
    if grup not in GRUPLAR or tf not in GRUPLAR[grup]["tfler"]:
        raise ValueError(f"Desteklenmeyen laboratuvar hücresi: {grup}/{tf}")
    dosyalar = sorted(f for f in os.listdir(klasor) if f.endswith(f"_{tf}.npz"))
    if grup == "btc" and dosyalar != [f"BTC_{tf}.npz"]:
        raise ValueError(f"BTC hücresi yalnız BTC_{tf}.npz kabul eder: dosya eksik veya karışık")
    if not dosyalar:
        raise ValueError(f"Veri dosyası yok: {grup}/{tf}")
    if manifest: MAN.dogrula(klasor, dosyalar, grup, tf)          # P0-3: manifestsiz / karışık / hash'i tutmayan dosya reddedilir
    sut = None if havuz is None else np.array([H.YON_I[k] for k in havuz])
    parca = []
    for i, f in enumerate(dosyalar):
        d = np.load(os.path.join(klasor, f)); p = {k: d[k] for k in ("t", "v", "tam", "y", "ret")}
        p["n"] = d["n"] if "n" in d.files else np.full(len(p["t"]), -1, np.int32)   # -1: eski NPZ, mum sayısı bilinmiyor
        p["sn"] = d["sn"] if "sn" in d.files else np.full(len(p["t"]), -1, np.int64)
        V = p["v"]; ok = ((V if sut is None else V[:, sut]) != EKSIK).sum(axis=1, dtype=np.int16)
        if not eksik_koru: V[V == EKSIK] = 0                          # eksik_koru: kopya/kapsam için EKSIK (2) ayrı kalır
        m = p["tam"] & (ok >= H.EN_AZ_GOSTERGE)
        if grup == "hl": m &= (p["t"] % 3600 == 0)                           # vadeler çakışmasın: saat başı kararlar
        p["ok"] = ok
        p = {k: v[m] for k, v in p.items()}
        p["coin"] = np.full(len(p["t"]), i, np.int16); parca.append(p)
    a = {k: np.concatenate([p[k] for p in parca]) for k in parca[0]}
    del parca
    sira = np.lexsort((a["coin"], a["t"]))
    return {k: v[sira] for k, v in a.items()}


ETIKET_GEC_SN = 60                                 # etiket kaynağı mumunun yayın gecikmesi payı (1 dk arşiv mumu)


def maskeler(t, bolme, vade_sn=0, etiket_gec_sn=0):
    """Eğitim / doğrulama / test. Zaman maskesi label_available_at = karar_t + vade + etiket gecikmesi üzerinden kurulur:
    bir satır yalnız etiketi bir sonraki bölüm başlamadan (ambargo dahil) KULLANILABİLİR olduysa önceki bölüme girer (purge);
    sonraki bölüm sınırdan ambargo kadar sonra başlar. vade_sn = 0 → 8.0.1 davranışı (yalnız ambargo)."""
    e0, d0, s0, son = BOLME[bolme]
    amb = AMBARGO if bolme == "kisa" else 0
    hazir = t + int(vade_sn) + (int(etiket_gec_sn) if vade_sn else 0)        # label_available_at
    if not vade_sn:
        return (t >= e0) & (t < d0 - amb), (t >= d0 + amb) & (t < s0 - amb), (t >= s0 + amb) & (t < son)
    return ((t >= e0) & (hazir < d0 - amb), (t >= d0 + amb) & (hazir < s0 - amb),
            (t >= s0 + amb) & (hazir <= son))


def _getiri_ist(r):
    n = len(r)
    if n < 2: return dict(n=n, ort=None, alt=None, p=1.0)
    m, s = float(r.mean()), float(r.std(ddof=1)); se = s / math.sqrt(n) if s > 0 else 1e-12
    return dict(n=n, ort=m, alt=m - 1.959964 * se, p=0.5 * math.erfc((m / se) / math.sqrt(2)))


def olc(olcut, yon, y, ret, maliyet, coin=None, t=None, adim=None):
    """Ölçüm. İkili (Scalping): her karar ayrı sabit vadeli işlem; yon 0 olanlar işlem değil.
    Getiri (BTC, Hyperliquid): havuz kararı bir POZİSYON durumudur (+1 uzun, −1 kısa, 0 nakit) ve bir sonraki vade boyunca tutulur;
    maliyet yalnız pozisyon değişince kesilir (taraf başı maliyet / 2). Dönem getirisi = poz × getiri − |Δpoz| × maliyet / 2.
    Dönemler coin başına zaman sırasıyla; istatistik bütün dönemler (nakit dönemleri dahil) üzerinden."""
    s = yon != 0
    if olcut == "ikili":
        kz = (yon[s] == y[s]); ber = (y[s] == 0)
        k, n = int((kz & ~ber).sum()), int((~ber).sum())
        a, u = wilson(k, n)
        rr = np.where(s & (y != 0), np.where(yon == y, ODEME, -1.0), 0.0)   # satır başı ikili sonuç (işlemsiz/iade 0)
        return dict(_r=rr, n=n, berabere=int(ber.sum()), oran=round(100 * k / n, 2) if n else None, ci_alt=round(100 * a, 2), ci_ust=round(100 * u, 2),
                    ev=round((k * ODEME - (n - k)) / n, 4) if n else None, p=binom_p(k, n, 0.5), p_basabas=binom_p(k, n, BASABAS), _k=k)
    coin = np.zeros(len(yon), np.int16) if coin is None else coin
    r = np.empty(len(yon)); degisim = 0
    for c in np.unique(coin):
        ix = np.flatnonzero(coin == c); p = yon[ix].astype(np.float64); dp = np.abs(np.diff(p, prepend=0.0))
        if t is not None and adim:                   # P1-COST: zaman boşluğunda pozisyon kapanır (çıkış) ve yeniden açılır (giriş)
            kopuk = np.flatnonzero(np.diff(t[ix]) != adim) + 1
            dp[kopuk] = np.abs(p[kopuk - 1]) + np.abs(p[kopuk])
        if len(ix): dp[-1] += abs(p[-1])             # P1-COST: dönem sonunda açık pozisyonun çıkış maliyeti
        r[ix] = p * ret[ix] * 100 - dp * maliyet / 2; degisim += int((dp > 0).sum())
    st = _getiri_ist(r); n = int(s.sum())
    return dict(_r=r, n=n, donem=len(r), degisim=degisim, ort=None if st["ort"] is None else round(st["ort"], 5),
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
    yz = y[y != 0]; q = float((yz > 0).mean()) if len(yz) else 0.5        # P1-CLASS: dönemin yukarı baz oranı
    for k in (kodlar or H.YON_SIRA):
        yon = VT[H.YON_I[k]]
        if not ((yon != 0) & (yon != EKSIK)).any():
            out.append(dict(kod=k, n=0, deger=None, p=1.0, elendi=True, neden="verisi yok (ör. emir defteri yalnız canlı)")); continue
        s = (yon != 0) & (yon != EKSIK) & (y != 0); n = int(s.sum()); kk = int((yon[s] == y[s]).sum()); oran = kk / n if n else 0.5
        if KURAL == "v2":                            # beklenen isabet koşullu baz orandan: sabit "hep yukarı" oyu z ≈ 0
            yukari = int((yon[s] > 0).sum()); E = yukari * q + (n - yukari) * (1 - q); Var = n * q * (1 - q)
            z = (kk - E) / math.sqrt(Var) if n and Var > 0 else 0.0
        else:
            z = (kk - n / 2) / math.sqrt(n / 4) if n else 0.0
        p = math.erfc(abs(z) / math.sqrt(2)); deger = round(100 * oran, 3)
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
    """v1: eksik oy 0 sayılır. v2 (P1-COVERAGE): küme oyu yalnız verisi olan üyelerin ortalaması; hiçbiri yoksa 0 katkı
    (canlı HavuzModeli v2 ile aynı: eksik küme toplamdan düşer)."""
    X = np.zeros((len(V), len(kumeler)), np.float32)
    for j, uy in enumerate(kumeler):
        U = V[:, [H.YON_I[k] for k in uy]]
        if KURAL == "v2":
            var = U != EKSIK; top = np.where(var, U, 0).astype(np.float32).sum(axis=1); say = var.sum(axis=1)
            X[:, j] = np.where(say > 0, top / np.maximum(say, 1), 0.0)
        else:
            X[:, j] = np.where(U == EKSIK, 0, U).astype(np.float32).mean(axis=1)
    return X


def canli_kapi(V, n, kumeler, aile_kapisi=True, sn=None):
    """HavuzModeli.v2_kapi'nin NumPy karşılığı (satır başına True = karar verilebilir). V: EKSIK (2) korunmuş oy matrisi,
    n: son sıfırlamadan bu yana mum (−1 = bilinmiyor → yakınsama kapısı uygulanamaz, ayrıca raporlanır)."""
    uy = sorted({k for u in kumeler for k in u}); I = [H.YON_I[k] for k in uy]
    var = V[:, I] != EKSIK
    ok = var.sum(axis=1) >= H.EN_AZ_GOSTERGE
    dolu = np.stack([(V[:, [H.YON_I[k] for k in u]] != EKSIK).any(axis=1) for u in kumeler], axis=1).sum(axis=1)
    ok &= dolu >= min(len(kumeler), H.EN_AZ_KUME)
    if aile_kapisi:
        aileler = sorted({H.AILE[k] for k in uy})
        say = np.zeros(len(V), np.int16)
        for a in aileler: say += var[:, [j for j, k in enumerate(uy) if H.AILE[k] == a]].any(axis=1)
        ok &= say >= H.EN_AZ_AILE
    gerek = max((DUR.gerek(k) or 0) for k in uy) if DUR.YAKINSAMA is not None else None
    if gerek is None: return np.zeros(len(V), bool)
    ok &= (n < 0) | (n >= gerek)
    gs = DUR.gerek_sn(uy)
    if gs: ok &= (n < 0) | ((sn if sn is not None else np.full(len(V), -1)) >= gs)   # oturum: sn bilinmiyorsa hazır değil
    return ok


def parite(model, V, n, yon_lab, p_lab, ornek=2000, aile_kapisi=True, sn=None):
    """Aynı serileştirilmiş artefakt (JSON geri yükleme) ile canlı HavuzModeli.karar_oylar ↔ laboratuvar: ABSTAIN, yön ve skor.
    Dönüş: dict(n, abstain_farki, yon_farki, skor_farki_maks)."""
    M = H.HavuzModeli(json.loads(json.dumps(model)))
    ix = np.linspace(0, len(V) - 1, min(ornek, len(V))).astype(np.int64) if len(V) else np.array([], np.int64)
    ab = yf = 0; sf = 0.0
    for i in ix:
        v = {k: (None if V[i, j] == EKSIK else int(V[i, j])) for j, k in enumerate(H.YON_SIRA)}
        bilinmez = n[i] < 0                                          # −1: eski NPZ, lab yakınsama kapısını uygulamadı
        ni = max([DUR.gerek(k) or 0 for k in M.uyeler] + [0]) if bilinmez else int(n[i])
        si = DUR.gerek_sn(M.uyeler) if bilinmez else (None if sn is None or sn[i] < 0 else int(sn[i]))
        r = M.karar_oylar(v, ni, si, aile_kapisi=aile_kapisi)
        if (r is None) != (yon_lab[i] == ABSTAIN):
            ab += 1; continue
        if r is None: continue
        yf += int(r["yon"] != yon_lab[i]); sf = max(sf, abs(r["p"] - round(float(p_lab[i]), 4)))
    return dict(n=int(len(ix)), abstain_farki=ab, yon_farki=yf, skor_farki_maks=round(sf, 6))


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
    onceki verilirse her çift için en KÜÇÜK oran tutulur (kopya sayılmak için bütün hücrelerde aynı olmalı).
    P1-COPY (v2): EKSIK (2) nötr değildir — yalnız İKİSİNİN DE okunduğu satırlar; ortak destek < EN_AZ_ORTAK ise kopya kararı
    verilmez (oran 0). Ters eşdeğer (oylar tam ters) aynı bilgi sayılır: oran = max(aynı, ters)."""
    X = V[np.linspace(0, len(V) - 1, min(len(V), n)).astype(np.int64)]
    XT = np.ascontiguousarray(X.T); var = XT != EKSIK; nz = (XT != 0) & var
    out = {} if onceki is None else dict(onceki)
    for i in range(K):
        ortak = var & var[i]; pay_m = (nz | nz[i]) & ortak; pay = pay_m.sum(axis=1)
        es = ((XT == XT[i]) & pay_m).sum(axis=1); ters = ((XT == -XT[i]) & pay_m).sum(axis=1)
        if KURAL == "v2":
            destek = ortak.sum(axis=1) / max(1, X.shape[0])
            oran = np.where((pay > 0) & (destek >= EN_AZ_ORTAK), np.maximum(es, ters) / np.maximum(pay, 1), 0.0)
        else:
            oran = np.where(pay > 0, es / np.maximum(pay, 1), 1.0)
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
    kapali = _kapali_donemler() if KURAL == "v2" else []
    for grup, G in GRUPLAR.items():
        for tf in G["tfler"]:
            bas = time.time(); a = yukle(klasor, grup, tf, eksik_koru=(KURAL == "v2"))
            e, _, _ = maskeler(a["t"], G["bolme"], VADE[tf] if KURAL == "v2" else 0, ETIKET_GEC_SN if KURAL == "v2" else 0)
            if kapali: e &= _acik_maske(a["t"], kapali, grup)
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


def _kapali_donemler():
    """Optimizasyona KAPALI dış dönemler: Dot V04/V05/V06 dış dönemleri (bütün varlıklarda fiziksel karartma) + 8.0.1 karnesinin
    doğrulama/test dönemleri (bir kez kullanıldı; yeniden 'dokunulmamış' sayılamaz)."""
    with open(TARIH_DEFTERI, encoding="utf-8") as f:
        out = DOG.kullanilmis_dis_donemler(json.load(f))
    if not out:
        raise ValueError("Dış test tarih defterinde kullanılabilir dönem yok")
    for g, G in ((H.karne_yukle() or {}).get("gruplar") or {}).items():
        for h in G.get("hucreler") or []:
            for ad in ("dogrulama", "test"):
                iv = (h.get("donem") or {}).get(ad)
                if iv: out.append((f"8.0.1 {g}", DOG._ts(iv[0]), DOG._ts(iv[1]) + 86400, f"{ad} {h.get('tf')}"))
    return out


def _acik_maske(t, kapali, grup=None):
    """Kapalı dönemlerin dışındaki satırlar. Dot dış dönemleri bütün gruplarda; 8.0.1 karne dönemleri yalnız KENDİ grubunda
    (ör. 8.0.1 BTC 4 saat testi 2024-07 → 2026-12 Scalping eğitimini kapatmaz; Scalping 8.0.1 doğrulama/testi kapatır)."""
    m = np.ones(len(t), bool)
    for varlik, a, b, _ in kapali:
        if grup is not None and varlik.startswith("8.0.1 ") and varlik != f"8.0.1 {grup}": continue
        m &= ~((t >= a) & (t < b))
    return m


def _ic_katlar(tt, n_kat, vade_sn, embargo_sn=0):
    """dogrulama.kronolojik_katlar ile AYNI kural (numpy): ileri yürüyen katlar; eğitim etiketi doğrulama başlamadan biter."""
    n = len(tt)
    if n < 2 * n_kat: return
    sinir = [int(round(i * n / (n_kat + 1))) for i in range(n_kat + 2)]
    for k in range(1, n_kat + 1):
        vb, ve = sinir[k], sinir[k + 1]
        tr = np.flatnonzero(tt[:vb] + vade_sn <= tt[vb] - embargo_sn)
        if len(tr): yield tr, np.arange(vb, ve)


def _bagimli(olcut, o, t):
    """P0-4: satırları zaman damgasında kesit ortalamasına indirger (coinler bağımsız sayılmaz; işlemsiz dönem 0) ve dairesel blok
    bootstrap CI + etkin örneklem döndürür."""
    r = o.get("_r")
    if r is None or not len(r): return dict(n=0, alt=None, n_etkin=0.0)
    u, inv = np.unique(t, return_inverse=True)
    seri = np.bincount(inv, weights=r) / np.bincount(inv)
    ci = IST.blok_ci(seri.tolist(), B=1000)
    ok, neden = IST.kabul(ci)
    return dict({k: (round(v, 6) if isinstance(v, float) else v) for k, v in ci.items()}, gecti=ok, neden=neden, zaman=len(u))


def hucre(klasor, grup, tf, havuz=None):
    G = GRUPLAR[grup]; olcut = G["olcut"]; mal = MALIYET_PCT.get(grup, 0.0)
    a = yukle(klasor, grup, tf, havuz, eksik_koru=(KURAL == "v2"))
    e, d, s = maskeler(a["t"], G["bolme"], VADE[tf], ETIKET_GEC_SN if KURAL == "v2" else 0)
    kapali = _kapali_donemler() if KURAL == "v2" else []
    if kapali: e &= _acik_maske(a["t"], kapali, grup)   # kullanılmış dış dönemler eğitime/optimizasyona GİRMEZ
    dis_kullanildi = bool(kapali) and not (_acik_maske(a["t"][d | s], kapali, grup)).all()
    adim = 3600 if grup == "hl" else tf
    V, y, ret, T = a["v"], a["y"], a["ret"], a["t"]
    V0 = np.where(V == EKSIK, 0, V) if KURAL == "v2" else V
    NM = a["n"]; SN = a["sn"]

    def _secim(m):
        """Eleme + kümeleme YALNIZ verilen satırlardan (dış katta eğitim; v2 iç katta kat-eğitimi)."""
        tek_ = tek_gosterge(V[m], y[m], havuz)
        for r in tek_:                               # canlıda verisi olmayan gösterge modele girmez (laboratuvar–canlı eşitliği)
            if r["kod"] in CANLI_YOK.get(grup, ()):
                r["elendi"], r["neden"] = True, "canlı veride yok (Hyperliquid mumunda alıcı / satıcı taker hacmi yok)"
        bilgi_ = {r["kod"]: abs(r["deger"] - 50) if r["deger"] is not None else 0 for r in tek_}
        return tek_, kumele(V0[m], [r["kod"] for r in tek_ if not r["elendi"]], bilgi_)

    tek, kumeler = _secim(e)
    if not kumeler:
        return dict(tf=tf, vade_sn=VADE[tf], durum="elendi", neden="eğitimde bilgi taşıyan gösterge yok", gostergeler=tek, okunan_ort=None)
    X = kume_matrisi(V, kumeler)
    en_az = 500 if olcut == "ikili" else 200

    def _w(ix):
        ix = ix[y[ix] != 0]
        if len(ix) > 2_000_000: ix = ix[np.linspace(0, len(ix) - 1, 2_000_000).astype(np.int64)]
        w = lojistik(X[ix], (y[ix] > 0).astype(np.float64))
        return np.array([KAL.nicemle(x) for x in w]) if KURAL == "v2" else w   # P1-ARTIFACT: değerlendirilen = serileştirilen

    egi = np.flatnonzero(e)
    if KURAL == "v2":                                # P1-OVERFIT: eşik iç kronolojik katların katdışı ortancasıyla seçilir
        puan = {es: [] for es in ESIK_SECENEK}; kat = 0
        for tr, va in _ic_katlar(T[egi], IC_KAT, VADE[tf] + ETIKET_GEC_SN, AMBARGO if G["bolme"] == "kisa" else 0):
            kat += 1; ti, vi = egi[tr], egi[va]
            _, kk = _secim(ti)                       # AUDIT/P1-OVERFIT: eleme + kümeleme her iç katta yeniden (sızıntı yok)
            if not kk: continue
            Xk = kume_matrisi(V, kk); iz = ti[y[ti] != 0]
            wk = lojistik(Xk[iz], (y[iz] > 0).astype(np.float64)); wk = np.array([KAL.nicemle(x) for x in wk])
            Kk = canli_kapi(V[vi], NM[vi], kk, aile_kapisi=False, sn=SN[vi])
            for es in ESIK_SECENEK:
                yon, _ = yonler(wk, Xk[vi], es); yon = np.where(Kk, yon, 0).astype(np.int8)
                o = olc(olcut, yon, y[vi], ret[vi], mal, a["coin"][vi], T[vi], adim)
                if o["n"] >= max(50, en_az // (IC_KAT + 1)): puan[es].append(o["ci_alt"] if olcut == "ikili" else o["alt"])
        aday = {es: sorted(p)[len(p) // 2] for es, p in puan.items() if kat and len(p) == kat}
        if not aday:
            return dict(tf=tf, vade_sn=VADE[tf], durum="elendi", neden="iç katlarda yeterli sinyal yok", gostergeler=tek, okunan_ort=None)
        esik = max(aday, key=lambda es: (aday[es], -ESIK_SECENEK.index(es)))
        w = _w(egi)
    else:
        w = _w(egi)
        en_iyi = None
        for es in ESIK_SECENEK:
            yon, _ = yonler(w, X[e], es)
            o = olc(olcut, yon, y[e], ret[e], mal, a["coin"][e])
            if o["n"] < en_az: continue
            pu = o["ci_alt"] if olcut == "ikili" else o["alt"]
            if en_iyi is None or pu > en_iyi[0]: en_iyi = (pu, es, o)
        if en_iyi is None:
            return dict(tf=tf, vade_sn=VADE[tf], durum="elendi", neden="eğitimde yeterli sinyal yok", gostergeler=tek, okunan_ort=None)
        esik = en_iyi[1]
    yon_t, p_t = yonler(w, X, esik)
    v2 = KURAL == "v2"
    kapi = None
    if v2:                                           # canlı ABSTAIN kuralı lab kararlarına da uygulanır (aile kapısı ayrı raporlanır)
        K_ars = canli_kapi(V, NM, kumeler, aile_kapisi=False, sn=SN); K_tam = canli_kapi(V, NM, kumeler, aile_kapisi=True, sn=SN)
        yon_t = np.where(K_ars, yon_t, 0).astype(np.int8)
        uy_ = {k for u in kumeler for k in u}
        kapi = dict(arastirma_karar_satiri=int((K_ars & s).sum()), aile_kapisi_gecen_satir=int((K_tam & s).sum()),
                    temsil_edilen_aile=len({H.AILE[k] for k in uy_}), en_az_aile=H.EN_AZ_AILE,
                    yakinsama_gerek=max([DUR.gerek(k) or 0 for k in uy_] + [0]), oturum_gerek_sn=DUR.gerek_sn(uy_),
                    yakinsama_kaniti=bool(len(NM) and (NM >= 0).all()))
    egitim, dogrulama, test = (olc(olcut, yon_t[m], y[m], ret[m], mal, a["coin"][m], *((T[m], adim) if v2 else (None, None)))
                               for m in (e, d, s))
    aylik = []
    ts = T[s]; yt, yy, rr, cc = yon_t[s], y[s], ret[s], a["coin"][s]
    aylar = np.array([_ay(x) for x in ts])
    for ay in sorted(set(aylar.tolist())):
        m = aylar == ay
        o = olc(olcut, yt[m], yy[m], rr[m], mal, cc[m], *((ts[m], adim) if v2 else (None, None)))
        if o["n"]: aylik.append(dict(ay=ay, n=o["n"], deger=o["oran"] if olcut == "ikili" else o["ort"],
                                     olumlu=(o["oran"] > 100 * BASABAS) if olcut == "ikili" else (o["ort"] > 0)))
    agirlik = [round(float(x), 5) if not v2 else float(x) for x in w[1:]]
    kume_satir = [dict(ad=GOSTERGE_AD[uy[0]] + (f" + {len(uy) - 1}" if len(uy) > 1 else ""), uyeler=uy, agirlik=agirlik[j])
                  for j, uy in enumerate(kumeler)]
    kume_of = {k: j for j, uy in enumerate(kumeler) for k in uy}
    for r in tek:
        j = kume_of.get(r["kod"])
        r["kume"] = None if j is None else kume_satir[j]["ad"]; r["agirlik"] = None if j is None else agirlik[j]
        r["p"] = float(f"{r['p']:.3g}")
    model = dict(kumeler=[dict(ad=k["ad"], uyeler=k["uyeler"]) for k in kume_satir], agirlik=agirlik,
                 sabit=round(float(w[0]), 5) if not v2 else float(w[0]), esik=esik, **({"havuz": list(havuz)} if havuz else {}))
    v8 = None
    if v2:
        model.update(kural=KURAL, formul_surum=FORMUL, sozlesme=SOZ.LAB_SOZLESMESI[grup].hash())
        geri = json.loads(json.dumps(model))                         # P1-ARTIFACT: serileştir → geri yükle → aynı kararlar
        wg = np.array([geri["sabit"]] + geri["agirlik"]); yg, _ = yonler(wg, X[s], geri["esik"])
        pm = d & (y != 0)                                            # P1-EV: skor ≠ olasılık; doğrulamada kalibrasyon
        pp, yv = p_t[pm].astype(float).tolist(), (y[pm] > 0).astype(int).tolist()
        q = float(np.mean(yv)) if yv else 0.5
        rows, ece = KAL.guvenilirlik(pp, yv)
        yl = np.where(K_ars, yon_t, ABSTAIN)
        par = parite(model, V[s], NM[s], yl[s], p_t[s], aile_kapisi=False, sn=SN[s])
        par_tam = parite(model, V[s], NM[s], np.where(K_tam, yon_t, ABSTAIN)[s], p_t[s], ornek=300, sn=SN[s])
        taban = {}
        for ad, m_ in (("dogrulama", d), ("test", s)):          # taban modeller AYNI uygun satırlarda (canlı kapı geçen)
            mm = m_ & K_ars; one = np.ones(int(mm.sum()), np.int8)
            uzun = olc(olcut, one, y[mm], ret[mm], mal, a["coin"][mm], T[mm], adim)
            kisa = olc(olcut, -one, y[mm], ret[mm], mal, a["coin"][mm], T[mm], adim)
            model_o = dogrulama if ad == "dogrulama" else test
            if olcut == "ikili":
                en_iyi = max(uzun["oran"] or 0, kisa["oran"] or 0)
                taban[ad] = dict(her_zaman_yukari=uzun["oran"], her_zaman_asagi=kisa["oran"], sinif_taban=en_iyi,
                                 model=model_o["oran"], gecti=bool(model_o["n"]) and (model_o["oran"] or 0) > en_iyi)
            else:
                en_iyi = max(uzun["ort"] or 0, 0.0)              # nakit = 0
                taban[ad] = dict(al_tut=uzun["ort"], nakit=0.0, model=model_o["ort"],
                                 gecti=bool(model_o["n"]) and (model_o["ort"] or 0) > en_iyi)
        v8 = dict(model_hash=KAL.model_hash(model), sozlesme=SOZ.LAB_SOZLESMESI[grup].kod, kapi=kapi, taban=taban,
                  canli_parite=dict(arastirma=par, aile_kapili=par_tam),
                  artefakt=dict(n=int(s.sum()), farkli=int((yg != yon_t[s]).sum())),
                  kalibrasyon=dict(brier=KAL.brier(pp, yv), log_loss=KAL.log_loss(pp, yv), ece=ece,
                                   brier_taban=KAL.brier([q] * len(yv), yv), olasilik_iddiasi=False),
                  bagimli=dict(dogrulama=_bagimli(olcut, dogrulama, T[d]), test=_bagimli(olcut, test, T[s])),
                  dis_donem_kullanildi=dis_kullanildi, ic_kat=IC_KAT, kapali_donem=len(kapali))
    return dict(tf=tf, vade_sn=VADE[tf], olcut=olcut, maliyet_pct=mal, model=model, v8=v8,
                kumeler=kume_satir, gostergeler=tek, egitim=egitim, dogrulama=dogrulama, test=test, aylik=aylik,
                okunan_ort=round(float(a["ok"][s].mean()), 1) if s.any() else None, okunan_min=int(a["ok"][s].min()) if s.any() else None,
                donem=dict(egitim=[_gun(T[e].min()), _gun(T[e].max())], dogrulama=[_gun(T[d].min()), _gun(T[d].max())] if d.any() else None,
                           test=[_gun(T[s].min()), _gun(T[s].max())] if s.any() else None),
                satir=dict(toplam=int(len(T)), egitim=int(e.sum()), dogrulama=int(d.sum()), test=int(s.sum())))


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
    aile_m = sum(len(G["tfler"]) for G in GRUPLAR.values())          # önceden kayıtlı aile boyu (hücre sayısı)
    if KURAL == "v2":                                # P0-4: Holm'a bağımlılık düzeltmeli (dairesel blok bootstrap) maliyet sonrası p girer
        pler = [(((h.get("v8") or {}).get("bagimli") or {}).get("dogrulama") or {}).get("p_tek") for h in aday]
        pler = [1.0 if p is None else float(p) for p in pler]
    else:
        pler = [h["dogrulama"]["p_basabas" if h["olcut"] == "ikili" else "p"] for h in aday]
    ph = (IST.holm(pler, m=aile_m) if KURAL == "v2" else holm(pler)) if aday else []
    for h, p in zip(aday, ph):
        h["dogrulama"]["p_holm"] = p
        ol = sum(1 for x in h["aylik"] if x["olumlu"]); ay_ok = len(h["aylik"]) >= 3 and ol / len(h["aylik"]) >= AY_ORAN
        h["aylik_olumlu"] = f"{ol} / {len(h['aylik'])}"
        v8 = h.get("v8")
        if v8 and v8.get("dis_donem_kullanildi"):                     # P1-OVERFIT: daha önce kullanılmış dış dönem → kabul yok
            h["durum"], h["neden"] = "karantina", "doğrulama/test dönemi daha önce kullanılmış (tarih defteri); yeni temiz dış dönem gerekir"
            continue
        par = (v8 or {}).get("canli_parite") or {}
        if v8 and any((par.get(k) or {}).get(a) for k in ("arastirma", "aile_kapili") for a in ("abstain_farki", "yon_farki")):
            h["durum"], h["neden"] = "karantina", f"lab ↔ canlı karar paritesi bozuk: {par}"
            continue
        kp = (v8 or {}).get("kapi") or {}
        if v8 and kp.get("temsil_edilen_aile", 0) < kp.get("en_az_aile", H.EN_AZ_AILE):
            h["durum"] = "arastirma"
            h["neden"] = (f"bağımsız aile {kp.get('temsil_edilen_aile')} < {kp.get('en_az_aile')}: model araştırma statüsünde, "
                          "gölge/PAPER aktivasyonu yok (canlı kapı ABSTAIN eder)")
            continue
        if v8 and not kp.get("yakinsama_kaniti"):
            h["durum"], h["neden"] = "arastirma", "NPZ'de mum sayısı (n) yok: restart yakınsama kapısı sınanamadı; yeniden üretin"
            continue
        if v8 and v8["artefakt"]["farkli"]:
            h["durum"], h["neden"] = "karantina", "serileştirilmiş model aynı kararları üretmiyor (artefakt paritesi)"
            continue
        bag_ok = v8 is None or (v8["bagimli"]["test"].get("gecti") and v8["bagimli"]["dogrulama"].get("gecti"))
        taban_ok = v8 is None or all((v8.get("taban") or {}).get(b, {}).get("gecti") for b in ("dogrulama", "test"))
        if p < 0.05 and _gecti(h["olcut"], h["test"]) and ay_ok and bag_ok and taban_ok:
            h["durum"], h["neden"] = "onay", "doğrulama (Holm) + dokunulmamış test + aylık kararlılık geçti"
        elif _olumlu(h["olcut"], h["dogrulama"]):
            h["durum"] = "golge"
            h["neden"] = ("doğrulamada maliyet sonrası artı ama " + ("Holm düzeltmeli anlamlılık yok" if p >= 0.05 else
                          "testte alt sınır eşiği geçmedi" if not _gecti(h["olcut"], h["test"]) else
                          "aylık kararlılık yetersiz" if not ay_ok else "taban modeli (her zaman yukarı/aşağı, al-tut/nakit) geçemedi"
                          if not taban_ok else "bağımlılık düzeltmeli (blok bootstrap / etkin örneklem) kabul yok") +
                          "; canlıda gölgede ölçülür, aktif işlem açmaz")
        else:
            h["durum"], h["neden"] = "elendi", ("doğrulamada başa baş altında (örneklem dışında kâr etmedi)" if h["olcut"] == "ikili"
                                               else "doğrulamada maliyet sonrası eksi (örneklem dışında tutmadı)")
    karne = dict(surum="8.0.2" if KURAL == "v2" else "8.0.1", formul_surum=FORMUL, kural=KURAL,
                 uretim=time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), en_az_gosterge=H.EN_AZ_GOSTERGE,
                 v8=dict(manifest=MAN.oku(klasor), lab_sozlesme={g: SOZ.LAB_SOZLESMESI[g].sozluk() for g in GRUPLAR},
                         golge_sozlesme={g: SOZ.GOLGE_SOZLESMESI[g].sozluk() for g in GRUPLAR}, aile_m=aile_m,
                         not_="Lab ve gölge sözleşme hash'leri farklıysa gölge sonucu teyit sayılmaz; aktif PAPER için manuel onay"),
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
    durum_ad = dict(onay="ONAY", golge="gölge", elendi="elendi", karantina="KARANTİNA", arastirma="araştırma")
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
