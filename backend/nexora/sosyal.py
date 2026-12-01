"""Sosyal nabız (5.37 · 01.12.2026, sahip onayı). SALT OKUNUR; ÖLÇÜLÜR, OY HAKKI YOK.

İki parça:
  1) Haber + sosyal medya özeti: coin başına Gemini + Google Arama (btc_haber ile aynı yöntem): son 24 saatin haberleri ve
     X/Reddit/topluluk duyarlılığı -> duygu -2..+2, kısa özet, kaynaklar. X/Twitter'a doğrudan erişim YOK (ücretli API);
     arama sonuçlarında görünen içerik özetlenir. Coin başına ONBELLEK_SN önbellek, günde en fazla GUNLUK çağrı, 429
     (kota) sonrası GERI_CEKIL_SN ara. GEMINI_API_KEY yoksa ya da HL_SOSYAL=0 ise kapalı.
  2) Kalabalık konumu (ücretsiz): Hyperliquid metaAndAssetCtxs -> coin başına fonlama oranı, açık pozisyon ($), prim.

Her Hyperliquid ölçümü açılırken o coin'in son sosyal okuması (en fazla TAZE_SN eski) ve kalabalık konumu kaydedilir.
Katkı raporu: kapanan ölçümlerde 'sosyal duygu trader yönüyle uyumlu / ters / nötr' ve 'trader kalabalıkla aynı / ters
tarafta' gruplarının NET getirisi. 30+ ölçüm olmadan sonuç söylenmez; kanıtlanana kadar hiçbir karara girmez."""
import json, os, sqlite3, time, urllib.request

from nexora import btc_haber, yz_xai

ONBELLEK_SN = 3 * 3600
TAZE_SN = 6 * 3600
GERI_CEKIL_SN = 6 * 3600
GUNLUK = int(os.getenv("HL_SOSYAL_GUNLUK", "24"))
EN_AZ_KATKI = 30

SEMA = """CREATE TABLE IF NOT EXISTS hl_sosyal(id INTEGER PRIMARY KEY AUTOINCREMENT, coin TEXT, ts REAL, duygu INTEGER, ozet TEXT,
  olaylar TEXT, kaynaklar TEXT, hata TEXT);
CREATE INDEX IF NOT EXISTS hl_sosyal_coin ON hl_sosyal(coin, ts);
CREATE TABLE IF NOT EXISTS hl_sosyal_durum(k TEXT PRIMARY KEY, v TEXT);"""


def kur(db):
    db.executescript(SEMA)


def acik():
    return os.getenv("HL_SOSYAL", "1") != "0" and bool(os.getenv("GEMINI_API_KEY"))


def varlik_adi(coin):
    """Hyperliquid adı -> aranacak varlık: 'kPEPE' (1000 PEPE) -> 'PEPE'."""
    return coin[1:] if len(coin) > 3 and coin[0] == "k" and coin[1:].isupper() else coin


def istem(coin):
    a = varlik_adi(coin)
    return (f"Google aramasını kullanarak SON 24 SAATTE {a} kripto varlığıyla ilgili haberleri (borsa listelemeleri, token kilidi "
            f"açılımları, hack/istismar, ortaklıklar, düzenleme) ve sosyal medyadaki (X/Twitter, Reddit, kripto toplulukları, "
            f"tanınmış trader ve analistlerin) genel duyarlılığı incele. Eski haberleri dikkate alma. Önümüzdeki saatler için "
            f"{a} fiyatına etkisi açısından genel duygu puanı ver: -2 çok olumsuz, -1 olumsuz, 0 nötr/karışık, +1 olumlu, "
            f"+2 çok olumlu. Emin değilsen ya da bilgi azsa 0 ver. YALNIZCA şu JSON'u döndür: "
            '{"duygu": -2..2 tam sayı, "ozet": "en fazla 25 kelime Türkçe", "olaylar": ["en fazla 3 kısa madde"]}')


def cagir(api_key, coin, post=None, model=None):
    govde = json.dumps({"contents": [{"role": "user", "parts": [{"text": istem(coin)}]}],
                        "tools": [{"google_search": {}}]}).encode("utf-8")
    if post is not None: return post(govde)
    req = urllib.request.Request(btc_haber.URL.format(model=model or yz_xai.MODEL), data=govde, method="POST",
                                 headers={"x-goog-api-key": api_key, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8"))


def _durum(db, k, var=None):
    r = db.execute("SELECT v FROM hl_sosyal_durum WHERE k=?", (k,)).fetchone()
    return var if r is None else r[0]


def _yaz(db, k, v):
    db.execute("INSERT OR REPLACE INTO hl_sosyal_durum VALUES(?,?)", (k, str(v)))


def son(db, coin, now=None, en_eski=TAZE_SN):
    """coin'in en fazla `en_eski` saniyelik başarılı son okuması (dict) ya da None."""
    now = now or time.time()
    try:
        r = db.execute("SELECT coin, ts, duygu, ozet, olaylar, kaynaklar FROM hl_sosyal WHERE coin=? AND hata IS NULL AND ts >= ? "
                       "ORDER BY ts DESC LIMIT 1", (coin, now - en_eski)).fetchone()
    except sqlite3.OperationalError:
        return None
    if not r: return None
    return dict(coin=r[0], ts=r[1], duygu=r[2], ozet=r[3], olaylar=json.loads(r[4] or "[]"), kaynaklar=json.loads(r[5] or "[]"))


def yenile(db, coinler, now=None, post=None):
    """Bayatlamış coin'lerin sosyal özetini (bütçe ve geri çekilme sınırında) yeniler. Dönüş: dict(cagri, atlanan, hata)."""
    now = now or time.time(); kur(db)
    out = dict(cagri=0, atlanan=0, hata=None)
    if post is None and not acik(): out["hata"] = "kapalı"; return out
    gun = time.strftime("%Y-%m-%d", time.gmtime(now))
    for coin in dict.fromkeys(c for c in coinler if c):
        if son(db, coin, now, ONBELLEK_SN): out["atlanan"] += 1; continue
        if now < float(_durum(db, "bekle_ts", 0) or 0): out["hata"] = "kota geri çekilmesi"; break
        harcanan = int(_durum(db, f"gun:{gun}", 0) or 0)
        if harcanan >= GUNLUK: out["hata"] = f"günlük sınır ({GUNLUK})"; break
        _yaz(db, f"gun:{gun}", harcanan + 1); db.commit()
        try:
            h = btc_haber.cozumle(cagir(os.getenv("GEMINI_API_KEY", ""), coin, post=post))
            hata = None if h else "yanıt okunamadı"
        except Exception as e:
            h, hata = None, f"{type(e).__name__}: {str(e)[:100]}"
            if "429" in str(e): _yaz(db, "bekle_ts", now + GERI_CEKIL_SN)
        db.execute("INSERT INTO hl_sosyal(coin, ts, duygu, ozet, olaylar, kaynaklar, hata) VALUES(?,?,?,?,?,?,?)",
                   (coin, now, h and h["duygu"], h and h["ozet"], json.dumps((h or {}).get("olaylar") or [], ensure_ascii=False),
                    json.dumps((h or {}).get("kaynaklar") or [], ensure_ascii=False), hata))
        db.commit(); out["cagri"] += 1
        if hata and "429" in hata: out["hata"] = "kota doldu (429), 6 saat ara"; break
    return out


def kalabalik(ist):
    """{coin: dict(fonlama_pct, oi_usd, prim_pct, fiyat)} — Hyperliquid metaAndAssetCtxs (ücretsiz)."""
    r = ist.info({"type": "metaAndAssetCtxs"})
    meta, ctx = (r or [None, None])[:2]
    out = {}
    for u, c in zip((meta or {}).get("universe") or [], ctx or []):
        try:
            px = float(c.get("markPx") or 0)
            out[u["name"]] = dict(fonlama_pct=round(float(c.get("funding") or 0) * 100, 5), oi_usd=round(float(c.get("openInterest") or 0) * px),
                                  prim_pct=round(float(c.get("premium") or 0) * 100, 4), fiyat=px)
        except (TypeError, ValueError, KeyError):
            continue
    return out


def _ozet(g):
    return dict(n=len(g), ort=round(sum(g) / len(g), 3) if g else None, pozitif=round(100 * sum(x > 0 for x in g) / len(g)) if g else None)


def katki(db, gun=30, now=None):
    """Kapanan ölçümlerde sosyal duygu ve kalabalık konumunun trader yönüyle ilişkisi (NET getiri)."""
    now = now or time.time()
    try:
        rows = db.execute("""SELECT yon, sosyal_duygu, fonlama_acilis, getiri_pct, getiri_net_pct FROM hl_sinyal
                             WHERE durum='kapandi' AND getiri_pct IS NOT NULL AND giris_ts >= ?""", (now - gun * 86400,)).fetchall()
    except sqlite3.OperationalError:
        return None
    g = lambda r: r[4] if r[4] is not None else r[3]
    sos = [r for r in rows if r[1] is not None]
    kal = [r for r in rows if r[2] is not None]
    d = dict(uyumlu=_ozet([g(r) for r in sos if r[1] * r[0] > 0]), ters=_ozet([g(r) for r in sos if r[1] * r[0] < 0]),
             notr=_ozet([g(r) for r in sos if r[1] == 0]),
             kalabalikla=_ozet([g(r) for r in kal if r[2] * r[0] > 0]), kalabaliga_karsi=_ozet([g(r) for r in kal if r[2] * r[0] < 0]))
    d["olculen"] = len(sos); d["olculdu"] = len(sos) >= EN_AZ_KATKI
    return d


def ekran(db, now=None, n=10):
    """Son 24 saatte okunan coin'lerin en güncel sosyal özeti + katkı raporu."""
    now = now or time.time()
    try:
        rows = db.execute("""SELECT coin, MAX(ts) FROM hl_sosyal WHERE hata IS NULL AND ts >= ? GROUP BY coin ORDER BY MAX(ts) DESC
                             LIMIT ?""", (now - 86400, n)).fetchall()
    except sqlite3.OperationalError:
        rows = []
    coinler = [x for x in (son(db, r[0], now, 86400) for r in rows) if x]
    try:
        harcanan = int(_durum(db, f"gun:{time.strftime('%Y-%m-%d', time.gmtime(now))}", 0) or 0)
    except sqlite3.OperationalError:
        harcanan = 0
    return dict(acik=acik(), coinler=coinler, katki=katki(db, now=now), gunluk_sinir=GUNLUK, bugun=harcanan)
