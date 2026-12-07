"""1 dk mum arşivindeki eksik dakikaların kanıta dayalı onarımı (Hydromancer Reservoir, CC BY 4.0).

Reservoir `candles_1m` işlemlerden üretilir ve işlem olmayan dakikaları HİÇ yazmaz. Her eksik dakika üç sınıftan birine girer:
  1  fills_perp  — o dakikada işlem VAR (crossed = true) → mum işlemlerden yeniden kurulur (OHLC = ilk/en yüksek/en düşük/son fiyat,
                   V = toplam miktar). Kaybolmuş gerçek veri.
  2  islemsiz    — işlem YOK ama `orderbooks_perps` o dakikada defter anlık görüntüsü kaydetmiş (piyasa açık) VE bir önceki dakika
                   mevcut → O = H = L = C = önceki kapanış, V = 0 (borsaların boş aralık kuralı). Fiyat hareketi uydurulmaz.
 -1  kesinti     — ne işlem ne defter kanıtı var (ya da önceki dakika da eksik) → DOLDURULMAZ; boşluk sıfırlama orada ısınmayı yeniden başlatır.
Defter görüntüleri 2025-12-15'te başlar: daha önceki işlemsiz boşluklar doğrulanamaz → kesinti.
Onarım dış test pencereleri çıkarılmadan ÖNCE uygulanır; dış pencere boşlukları (kasıtlı) hiçbir zaman doldurulmaz.
"""
import datetime as dt
import os

import numpy as np

ONARIM_SURUM = "v8-bosluk-onarim-1"
ARSIV, FILLS, ISLEMSIZ, KESINTI = 0, 1, 2, -1
FILLS_DESEN = "fills_perp/{dex}/fills_perp_{dex}_{gun}.parquet"
DEFTER_DESEN = "orderbooks_perps/*{gun}*.parquet"


def eksik_dakikalar(t):
    """Sıralı dakika zaman damgaları (sn) arasındaki eksik dakikalar."""
    t = np.asarray(t, np.int64)
    if len(t) < 2: return np.zeros(0, np.int64)
    i = np.flatnonzero(np.diff(t) > 60)
    if not len(i): return np.zeros(0, np.int64)
    return np.concatenate([np.arange(t[k] + 60, t[k + 1], 60, dtype=np.int64) for k in i])


def gunler(ts):
    """Zaman damgalarının UTC günleri ('YYYY-MM-DD'), sıralı ve tekil."""
    return sorted({dt.datetime.fromtimestamp(int(x), dt.timezone.utc).strftime("%Y-%m-%d") for x in ts})


def fills_dakika(ts_sn, fiyat, miktar):
    """İşlemler → {dakika: (o, h, l, c, v)}. Zamana göre kararlı sıralanır (aynı damgada girdi sırası korunur)."""
    ts = np.asarray(ts_sn, float); px = np.asarray(fiyat, float); sz = np.asarray(miktar, float)
    ok = np.isfinite(ts) & np.isfinite(px) & (px > 0) & np.isfinite(sz)
    ts, px, sz = ts[ok], px[ok], sz[ok]
    sira = np.argsort(ts, kind="stable"); ts, px, sz = ts[sira], px[sira], sz[sira]
    out = {}
    if not len(ts): return out
    dk = (ts // 60).astype(np.int64) * 60
    for parca in np.split(np.arange(len(dk)), np.flatnonzero(np.diff(dk)) + 1):
        p = px[parca]
        out[int(dk[parca[0]])] = (float(p[0]), float(p.max()), float(p.min()), float(p[-1]), float(np.abs(sz[parca]).sum()))
    return out


def _parca(t):
    return int(len(t) > 0) + int((np.diff(t) > 60).sum())


def _en_uzun(eksik):
    if not len(eksik): return 0
    kopuk = np.flatnonzero(np.diff(eksik) != 60)
    return int(np.diff(np.r_[-1, kopuk, len(eksik) - 1]).max())


def onar(mumlar, fills=None, defter_dk=None):
    """mumlar: (n, 6) [t, o, h, l, c, v] sıralı. fills: {dakika: ohlcv}. defter_dk: defter görüntüsü olan dakikalar.
    Dönüş: (onarılmış (m, 6), kaynak (m,) int8 [0 arşiv, 1 fills_perp, 2 işlemsiz], rapor dict)."""
    a = np.asarray(mumlar, float); fills = fills or {}; defter_dk = defter_dk or set()
    t = a[:, 0].astype(np.int64); eksik = eksik_dakikalar(t)
    kapanis = dict(zip(t.tolist(), a[:, 4].tolist()))
    yeni, kay = [], []; sinif = {FILLS: 0, ISLEMSIZ: 0, KESINTI: 0}
    for m in eksik.tolist():                                # artan sırada: ardışık işlemsiz dakikalar zincirlenir
        if m in fills:
            o, h, l, c, v = fills[m]; yeni.append((m, o, h, l, c, v)); kay.append(FILLS); sinif[FILLS] += 1; kapanis[m] = c
        elif m in defter_dk and (m - 60) in kapanis:
            pc = kapanis[m - 60]; yeni.append((m, pc, pc, pc, pc, 0.0)); kay.append(ISLEMSIZ); sinif[ISLEMSIZ] += 1; kapanis[m] = pc
        else:
            sinif[KESINTI] += 1
    if yeni:
        b = np.vstack([a, np.array(yeni, float)]); k = np.concatenate([np.zeros(len(a), np.int8), np.array(kay, np.int8)])
        s = np.argsort(b[:, 0], kind="stable"); b, k = b[s], k[s]
    else:
        b, k = a.copy(), np.zeros(len(a), np.int8)
    tb = b[:, 0].astype(np.int64); kalan = eksik_dakikalar(tb)
    rapor = dict(surum=ONARIM_SURUM, eksik_dk=int(len(eksik)), fills_perp=sinif[FILLS], islemsiz=sinif[ISLEMSIZ], kesinti=sinif[KESINTI],
                 parca_once=_parca(t), parca_sonra=_parca(tb), en_uzun_kesinti_dk=_en_uzun(kalan),
                 kesinti_gunleri=gunler(kalan)[:50], kaynak="Hydromancer Reservoir (CC BY 4.0) — https://hydromancer.xyz")
    return b, k, rapor


def reservoir_oku(kok, coin, gun_listesi, dex="hyperliquid", fills_desen=FILLS_DESEN, defter_desen=DEFTER_DESEN):
    """Reservoir parquet'lerinden yalnız istenen günler (DuckDB; pyarrow gerekmez).
    Dönüş: (fills dict, defter dakikaları kümesi, bulunamayan dosya desenleri)."""
    import glob
    import duckdb
    con = duckdb.connect(); fills, defter, yok = {}, set(), []
    try:
        for g in gun_listesi:
            f = os.path.join(kok, fills_desen.format(dex=dex, gun=g))
            if os.path.exists(f):
                r = con.execute("SELECT epoch_ms(timestamp) / 1000.0 AS ts, price, size FROM read_parquet(?) "
                                "WHERE coin = ? AND crossed ORDER BY timestamp", [f, coin]).fetchnumpy()
                fills.update(fills_dakika(r["ts"], r["price"], r["size"]))
            else:
                yok.append(os.path.relpath(f, kok))
            dd = sorted(glob.glob(os.path.join(kok, defter_desen.format(gun=g))))
            if dd:
                r = con.execute("SELECT DISTINCT CAST(epoch(date_trunc('minute', time)) AS BIGINT) FROM read_parquet(?) WHERE coin = ?",
                                [dd, coin]).fetchall()
                defter.update(int(x[0]) for x in r)
            else:
                yok.append(defter_desen.format(gun=g))
    finally:
        con.close()
    return fills, defter, yok
