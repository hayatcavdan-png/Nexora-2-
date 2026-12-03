"""Canlı piyasa şeridi (5.38): BTC, ETH, SOL, HYPE fiyatı ve 24 saatlik değişim; BTC'nin son 24 saatlik saatlik kapanışları.
Kaynak: Hyperliquid herkese açık info API (metaAndAssetCtxs: markPx, prevDayPx; candleSnapshot 1h). SALT OKUNUR, anahtar yok.

Sunucu isteği AĞI BEKLEMEZ: arka plan iş parçacığı fiyatları 30 sn'de, BTC mumlarını 5 dk'da bir yeniler; /komuta yalnızca
önbellekteki son değeri okur (5.37.3'te kopmaların nedeni isteğin içinde yapılan ağ sorgusuydu)."""
import threading, time

COINLER = ("BTC", "ETH", "SOL", "HYPE")
YENILE_SN = 30
MUM_SN = 300

_kilit = threading.Lock()
_durum = dict(ts=0.0, fiyatlar=[], btc_mum=[], mum_ts=0.0, hata=None, gecikme_ms=None, deneme_ts=0.0)
_is = {"t": None}


def cozumle_ctx(r, coinler=COINLER):
    """metaAndAssetCtxs yanıtı -> [dict(coin, fiyat, degisim_pct)] (coinler sırasıyla; bulunamayan atlanır)."""
    meta, ctx = (r or [None, None])[:2]
    bul = {}
    for u, c in zip((meta or {}).get("universe") or [], ctx or []):
        try:
            px, once = float(c.get("markPx") or 0), float(c.get("prevDayPx") or 0)
        except (TypeError, ValueError, AttributeError):
            continue
        if px > 0: bul[u.get("name")] = dict(coin=u.get("name"), fiyat=px, degisim_pct=round((px / once - 1) * 100, 2) if once > 0 else None)
    return [bul[k] for k in coinler if k in bul]


def cozumle_mum(r):
    """candleSnapshot yanıtı -> [(ts_sn, kapanış)] zamana göre."""
    out = []
    for m in r or []:
        try: out.append((float(m["t"]) / 1000, float(m["c"])))
        except (KeyError, TypeError, ValueError): continue
    return sorted(out)


def yenile(ist, now=None):
    """Bir yenileme turu (ağ). Hata önceki değeri korur."""
    now = now or time.time()
    t0 = time.monotonic()
    try:
        f = cozumle_ctx(ist.info({"type": "metaAndAssetCtxs"}))
        with _kilit:
            _durum.update(gecikme_ms=round((time.monotonic() - t0) * 1000), deneme_ts=now)
            if f: _durum.update(fiyatlar=f, ts=now, hata=None)
    except Exception as e:
        with _kilit: _durum.update(hata=f"{type(e).__name__}", deneme_ts=now, gecikme_ms=None)
    if now - _durum["mum_ts"] >= MUM_SN:
        try:
            m = cozumle_mum(ist.info({"type": "candleSnapshot", "req": {"coin": "BTC", "interval": "1h",
                                                                     "startTime": int((now - 25 * 3600) * 1000), "endTime": int(now * 1000)}}))
            with _kilit:
                if m: _durum.update(btc_mum=[round(c, 2) for _, c in m[-25:]], mum_ts=now)
        except Exception:
            pass


def baslat(ist=None):
    """Arka plan yenileyiciyi bir kez başlatır (sunucu açılışında)."""
    if _is["t"] is not None and _is["t"].is_alive(): return False
    def dongu():
        from nexora import hl
        i = ist or hl.Istemci(zaman_asimi=10)
        while True:
            yenile(i)
            time.sleep(YENILE_SN)
    _is["t"] = threading.Thread(target=dongu, daemon=True, name="piyasa-canli"); _is["t"].start()
    return True


def oku(now=None):
    """Son değerler: dict(fiyatlar, btc_mum, yas_sn) — hiç veri yoksa boş listeler."""
    now = now or time.time()
    with _kilit:
        d = dict(fiyatlar=list(_durum["fiyatlar"]), btc_mum=list(_durum["btc_mum"]))
        d["yas_sn"] = round(now - _durum["ts"]) if _durum["ts"] else None
    return d


def saglik(now=None):
    """6.0 sistem kartı: Hyperliquid veri bağlantısının GERÇEK ölçümü (son başarılı yanıt, istek süresi, son hata)."""
    now = now or time.time()
    with _kilit:
        return dict(son_basari_ts=_durum["ts"] or None, gecikme_ms=_durum["gecikme_ms"], hata=_durum["hata"],
                    yas_sn=round(now - _durum["ts"]) if _durum["ts"] else None, deneme_ts=_durum["deneme_ts"] or None)
