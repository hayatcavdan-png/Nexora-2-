"""Scalping gerçekçi maliyet kanıtı — Hydromancer Reservoir `orderbooks_perps` (CC BY 4.0), dakikalık en iyi 20 kademe.

Ölçülen:
  bbo   : her anlık görüntüde göreli spread = (ask1 − bid1) / orta, baz puan (bp). Dağılım (medyan, p90, p99) ve UTC saatine göre medyan.
  kayma : verilen nominal (USD) için defteri yürüterek ortalama dolum fiyatının ORTA fiyattan sapması (bp), alış ve satış ayrı.
          20 kademe yetmezse ölçüm "derinlik_yetersiz" sayılır (uydurulmaz).
Ölçülmeyen:
  fonlama: Reservoir'da fonlama ORANI geçmişi yok (yalnız aylık pozisyon görüntülerinde biriken `funding_pnl`); oran türetilmez.
           Bu kalem eksik kaldıkça `veri_hakki.scalping_asamalari` maliyet aşamasını geçirmez → PAPER onayı yok (tasarım gereği).
Gidiş-dönüş gerçekçi maliyet (%) = 2 × taker + 2 × kayma(nominal) [orta fiyattan, yarım spread dahil].
Ölçüm yalnız geliştirme pencerelerindeki günlerden yapılır (dış test pencereleri kullanılmaz).
"""
import json
import os

import numpy as np

MALIYET_SURUM = "v8-maliyet-kaniti-1"
NOMINALLER = (1_000, 10_000, 50_000)
DEFTER_DESEN = "orderbooks_perps/*{gun}*.parquet"
KAYNAK = "Hydromancer Reservoir orderbooks_perps (CC BY 4.0) — https://hydromancer.xyz"


def _yuru(px, sz, nominal):
    """Kademeleri sırayla tüket; nominal USD için ortalama dolum fiyatı (yetmezse NaN)."""
    kalan = float(nominal); deger = 0.0; adet = 0.0
    for p, q in zip(px, sz):
        if not (np.isfinite(p) and np.isfinite(q)) or p <= 0 or q <= 0: continue
        al = min(q, kalan / p); deger += al * p; adet += al; kalan -= al * p
        if kalan <= 1e-9: return deger / adet
    return float("nan")


def kitap_olcumu(bid_px, bid_sz, ask_px, ask_sz, nominaller=NOMINALLER):
    """Tek anlık görüntü → dict(spread_bp, kayma_al_bp{n}, kayma_sat_bp{n}). Ters/boş defter → None."""
    if not len(bid_px) or not len(ask_px): return None
    b1, a1 = float(bid_px[0]), float(ask_px[0])
    if not (b1 > 0 and a1 > b1): return None
    orta = (a1 + b1) / 2
    al = {n: (_yuru(ask_px, ask_sz, n) / orta - 1) * 1e4 for n in nominaller}
    sat = {n: (1 - _yuru(bid_px, bid_sz, n) / orta) * 1e4 for n in nominaller}
    return dict(spread_bp=(a1 - b1) / orta * 1e4, kayma_al_bp=al, kayma_sat_bp=sat)


def _dagilim(x):
    x = np.asarray([v for v in x if np.isfinite(v)], float)
    if not len(x): return dict(n=0)
    return dict(n=int(len(x)), medyan=round(float(np.median(x)), 4), p90=round(float(np.percentile(x, 90)), 4),
                p99=round(float(np.percentile(x, 99)), 4), ort=round(float(x.mean()), 4))


def ozetle(olcumler, saatler=None, nominaller=NOMINALLER):
    """olcumler: kitap_olcumu sonuçları (None'lar atlanır); saatler: aynı sıradaki UTC saatleri (0–23)."""
    ok = [(o, s) for o, s in zip(olcumler, saatler if saatler is not None else [None] * len(olcumler)) if o]
    sp = [o["spread_bp"] for o, _ in ok]
    saat = {}
    for o, s in ok:
        if s is not None: saat.setdefault(int(s), []).append(o["spread_bp"])
    kay = {}
    for n in nominaller:
        tum = [(o["kayma_al_bp"][n] + o["kayma_sat_bp"][n]) / 2 for o, _ in ok]
        kay[str(n)] = dict(taraf_ort=_dagilim(tum), derinlik_yetersiz=int(sum(not np.isfinite(v) for v in tum)))
    return dict(surum=MALIYET_SURUM, goruntu=len(olcumler), gecerli=len(ok), spread_bp=_dagilim(sp),
                spread_bp_saat_medyan={h: round(float(np.median(v)), 4) for h, v in sorted(saat.items())}, kayma_bp=kay, kaynak=KAYNAK)


def gercekci_maliyet_pct(ozet, nominal, taker_pct, istatistik="p90"):
    """Gidiş-dönüş % = 2 × taker + 2 × taraf kayması (orta fiyattan; yarım spread dahil). Varsayılan p90 (muhafazakâr)."""
    k = ozet["kayma_bp"][str(nominal)]["taraf_ort"]
    if not k.get("n"): return None
    return round(2 * taker_pct + 2 * k[istatistik] / 100, 6)


def varsayim_karsilastir(ozet, coin, nominal=10_000):
    """Eğitimdeki scalping varsayımı (scalp_urun) ölçüme göre muhafazakâr mı?"""
    from nexora.v8 import scalp_urun as SU
    varsayim = 2 * (SU.TAKER_PCT + SU.KAYMA_VARSAYIM_PCT) + SU.SPREAD_VARSAYIM_PCT.get(coin, max(SU.SPREAD_VARSAYIM_PCT.values()))
    olc = {s: gercekci_maliyet_pct(ozet, nominal, SU.TAKER_PCT, s) for s in ("medyan", "p90", "p99")}
    return dict(coin=coin, nominal=nominal, varsayim_pct=round(varsayim, 6), olculen_pct=olc,
                muhafazakar=None if olc["p90"] is None else bool(varsayim >= olc["p90"]))


def _kademe(liste):
    """[{px, sz, n}, …] (sayı ya da metin) → (fiyatlar, miktarlar) float."""
    px, sz = [], []
    for x in liste or []:
        try: px.append(float(x["px"])); sz.append(float(x["sz"]))
        except (KeyError, TypeError, ValueError): px.append(float("nan")); sz.append(float("nan"))
    return px, sz


def reservoir_defter(kok, coin, gun_listesi, desen=DEFTER_DESEN, en_cok_goruntu=None):
    """DuckDB ile yalnız istenen günler. Dönüş: (olcumler, saatler, bulunamayan desenler)."""
    import glob
    import duckdb
    con = duckdb.connect(); olc, saat, yok = [], [], []
    try:
        for g in gun_listesi:
            dd = sorted(glob.glob(os.path.join(kok, desen.format(gun=g))))
            if not dd: yok.append(desen.format(gun=g)); continue
            # lambda yok: DuckDB 1.x ve 2.x'te aynı çalışır; struct alanları Python'da çıkarılır
            r = con.execute("SELECT hour(time) AS s, bids, asks FROM read_parquet(?) WHERE coin = ? ORDER BY time", [dd, coin]).fetchall()
            for s, bids, asks in r:
                bp, bs = _kademe(bids); ap, as_ = _kademe(asks)
                olc.append(kitap_olcumu(bp, bs, ap, as_)); saat.append(s)
            if en_cok_goruntu and len(olc) >= en_cok_goruntu: break
    finally:
        con.close()
    return olc, saat, yok


def kanit_yaz(klasor, ozet, coin, gunler):
    """bbo.json + kayma.json yazar, manifest `maliyet_kaniti`'ne dosya + SHA-256 ekler. fonlama yazılmaz (ölçülmedi)."""
    from nexora.v8 import manifest as MAN
    os.makedirs(klasor, exist_ok=True); meta = dict(coin=coin, gunler=gunler, surum=MALIYET_SURUM, kaynak=KAYNAK)
    parcalar = dict(bbo=dict(meta, spread_bp=ozet["spread_bp"], spread_bp_saat_medyan=ozet["spread_bp_saat_medyan"],
                             goruntu=ozet["goruntu"], gecerli=ozet["gecerli"]),
                    kayma=dict(meta, kayma_bp=ozet["kayma_bp"], gecerli=ozet["gecerli"]))
    kanit = {}
    for ad, icerik in parcalar.items():
        yol = os.path.join(klasor, f"{ad}.json")
        with open(yol, "w", encoding="utf-8") as f: json.dump(icerik, f, ensure_ascii=False, indent=1, sort_keys=True)
        kanit[ad] = dict(dosya=f"{ad}.json", sha256=MAN.sha256_dosya(yol))
    m = MAN.oku(klasor)
    if m is not None:
        mk = dict(m.get("maliyet_kaniti") or {}); mk.update(kanit)
        mk["fonlama_neden"] = "Reservoir fonlama oranı geçmişi içermiyor; ölçülmedi (PAPER kapısı kapalı kalır)"
        m["maliyet_kaniti"] = mk
        with open(os.path.join(klasor, MAN.MANIFEST_AD), "w", encoding="utf-8") as f: json.dump(m, f, ensure_ascii=False, indent=1)
    return kanit
