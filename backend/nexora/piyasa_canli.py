"""Canlı piyasa şeridi (5.38): BTC, ETH, SOL, HYPE fiyatı ve 24 saatlik değişim; BTC'nin son 24 saatlik saatlik kapanışları.
Kaynak: Hyperliquid herkese açık info API (metaAndAssetCtxs: markPx, prevDayPx; candleSnapshot 1h). SALT OKUNUR, anahtar yok.

Sunucu isteği AĞI BEKLEMEZ: arka plan iş parçacığı fiyatları 30 sn'de, BTC mumlarını 5 dk'da bir yeniler; /komuta yalnızca
önbellekteki son değeri okur (5.37.3'te kopmaların nedeni isteğin içinde yapılan ağ sorgusuydu)."""
import threading, time

COINLER = ("BTC", "ETH", "SOL", "HYPE")
YENILE_SN = 30
MUM_SN = 300

_kilit = threading.Lock()
_durum = dict(ts=0.0, fiyatlar=[], btc_mum=[], mum_ts=0.0, hata=None)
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
    try:
        f = cozumle_ctx(ist.info({"type": "metaAndAssetCtxs"}))
        with _kilit:
            if f: _durum.update(fiyatlar=f, ts=now, hata=None)
    except Exception as e:
        with _kilit: _durum["hata"] = f"{type(e).__name__}"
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
        yas = round(now - _durum["ts"]) if _durum["ts"] else None
        mum_yas = round(now - _durum["mum_ts"]) if _durum["mum_ts"] else None
        d = dict(fiyatlar=list(_durum["fiyatlar"]) if yas is not None and 0 <= yas <= 3 * YENILE_SN else [],
                 btc_mum=list(_durum["btc_mum"]) if mum_yas is not None and 0 <= mum_yas <= 3 * MUM_SN else [],
                 yas_sn=yas)
    return d
