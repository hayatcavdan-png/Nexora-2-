"""8.0 İndikatör Havuzu gölge ölçümü: BTC ve Hyperliquid. SALT ÖLÇÜM — işlem yok, anahtar yok, imza yok.

BTC: Binance'in herkese açık BTCUSDT 4 saatlik ve günlük mumları (btc_trend ile aynı kaynak). Her kapanan mumda havuz okunur
     (en az 10 gösterge); karnede modeli olan vadede havuz kararı (uzun / kısa / yön yok) yazılır ve bir sonraki mumun
     kapanışında sonuçlanır. BTC motorlarının (btc_v2, btc_trend_motor, btc_ongoru) kararlarına ve veritabanlarına dokunulmaz.
Hyperliquid: kopya ölçüm veritabanı (nexora_hl.db) SALT OKUNUR açılır (mode=ro). Her kopya sinyali için havuz, sinyalin giriş
     anından ÖNCE kapanmış 15 dakikalık mumlarla (Hyperliquid candleSnapshot) hesaplanır: geleceği görmez. Sinyal kapanınca
     sonucu buraya kopyalanır. Soru: "havuz kopyalanan işlemle aynı yöndeyken sonuç daha iyi mi?" Kopya kararları DEĞİŞMEZ.
     Servis ilk açıldığında son HL_GECMIS_GUN gündeki sinyaller de (giriş öncesi mumlarla) hesaplanır ve "geriye dönük" işaretlenir.
"""
import json, math, os, sqlite3, time

from nexora import gosterge_havuzu as GH
from nexora.scalp_gosterge import Gostergeler
from nexora.v8 import zaman as Z

DB = os.getenv("HAVUZ_DB", "nexora_havuz.db")
HL_DB = os.getenv("HL_DB", "nexora_hl.db")
KLINE_URL = "https://api.binance.com/api/v3/klines"
BTC_TF = {14400: "4h", 86400: "1d"}
BTC_MALIYET_PCT = 0.20               # gidiş-dönüş (btc_trend.MALIYET); pozisyon değişince yarısı
HL_TF, HL_ARALIK = 900, "15m"
HL_GECMIS_GUN = int(os.getenv("HAVUZ_HL_GUN", "45"))       # candleSnapshot en çok 5000 mum: 15 dk'da ~52 gün
HL_TUR_LIMIT = int(os.getenv("HAVUZ_HL_LIMIT", "40"))      # bir turda en çok bu kadar yeni sinyal (istek sınırı)
ISINMA = 1000                        # karar için istenen geçmiş mum (EMA 200, ATR yüzdeliği 500, NVI/PVI 255; 15 dk'da ≥ 1 tam hafta)
EN_AZ_MUM = 250
SON_BTC = 3                          # her turda son 3 kapanmış mum (servis kesintisinde kaçan karar telafisi)
SURUKLENME_SN = 1800

SEMA = """
CREATE TABLE IF NOT EXISTS hv_btc(tf INTEGER, t INTEGER, yon INTEGER, p REAL, okunan INTEGER, oylar TEXT, giris_px REAL,
  cikis_px REAL, getiri_pct REAL, durum TEXT DEFAULT 'acik', ts REAL, PRIMARY KEY(tf, t));
CREATE TABLE IF NOT EXISTS hv_hl(sinyal_id INTEGER PRIMARY KEY, wallet TEXT, coin TEXT, yon INTEGER, giris_ts REAL, havuz_yon INTEGER,
  p REAL, okunan INTEGER, oylar TEXT, uyum INTEGER, durum TEXT, getiri_pct REAL, getiri_net_pct REAL, geriye INTEGER, hata TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS hv_durum(k TEXT PRIMARY KEY, v TEXT);
"""
# 8.0.2 (P0-1 / P1-VERSION): karar satırına nedensellik ve model kimliği. Eski satırlar NULL kalır (geçmiş silinmez, doldurulmaz).
EK_SUTUN = {"hv_btc": ("geriye INTEGER", "model_hash TEXT", "formul TEXT", "sozlesme TEXT"),
            "hv_hl": ("model_hash TEXT", "formul TEXT", "sozlesme TEXT", "notr_neden TEXT")}
# Master komut §9: nötr (yön yok) kararın KÖK NEDENİ yeni satırlara yazılır; eski satırlar NULL kalır (geçmiş doldurulmaz).
NOTR_NEDEN = dict(isinma="çapalı kafes / gösterge ısınması yetmedi", model_yok="bu vade için karnede model yok",
                  eksik_veri=f"okunan gösterge < {GH.EN_AZ_GOSTERGE} (veri yok ya da ısınmada)",
                  aile_yetersiz="ortak kapı: model girdisi / dolu küme / ≥ 10 bağımsız aile sağlanmadı",
                  celiskili="olasılık eşiği geçilmedi ve yukarı/aşağı oylar dengeli (her biri ≥ %30)",
                  dusuk_guven="olasılık eşiği geçilmedi (modelin bilinçli işlem yapmama kararı)",
                  risk_engeli="gölge süzgecinde risk kapısı ÇALIŞMAZ (v8 işlem yolunda ayrı ölçülür) — her zaman 0",
                  urun_sozlesmesi="gölge süzgecinde ürün sözleşmesi denetlenmez (v8 işlem yolunda) — her zaman 0")


def acik():
    return os.getenv("HAVUZ", "1") != "0"


def db_ac(yol=DB):
    db = sqlite3.connect(yol, timeout=30); db.row_factory = sqlite3.Row
    db.executescript(SEMA)
    for tablo, sutunlar in EK_SUTUN.items():
        var = {r[1] for r in db.execute(f"PRAGMA table_info({tablo})")}
        for s in sutunlar:
            if s.split()[0] not in var: db.execute(f"ALTER TABLE {tablo} ADD COLUMN {s}")
    db.commit(); return db


def _yaz(db, k, v):
    db.execute("INSERT OR REPLACE INTO hv_durum VALUES(?,?)", (k, json.dumps(v, separators=(",", ":"))))


def _al(db, k):
    r = db.execute("SELECT v FROM hv_durum WHERE k=?", (k,)).fetchone()
    return json.loads(r[0]) if r else None


def okumalar(mumlar, son=1, surum="8.0.1"):
    """Kapanmış mumlardan son `son` mumun havuz okuması: [(mumun başlangıcı, gösterge anlık görüntüsü)].
    surum: modelin formül sürümü (karne 8.0.2 modeli 8.0.2 göstergelerle okunur; sürüm karışmaz)."""
    out = []; bas = len(mumlar) - son
    if surum >= "8.0.2" and len(mumlar) > 1:                     # AUDIT-07: lab ile aynı çapalı kafes → yeniden başlatma paritesi
        tf = min(b[0] - a[0] for a, b in zip(mumlar, mumlar[1:]))
        c = Z.CapaliOzellik(tf, lambda: Gostergeler(surum=surum))
        for i, m in enumerate(mumlar):
            try: g, _ = c.ekle(m)
            except ValueError: g = None
            if i >= bas: out.append((m[0], g))                    # g None: çapa sonrası ısınma yetmedi → karar yok (ABSTAIN)
        return out
    gs = Gostergeler(surum=surum)
    for i, m in enumerate(mumlar):
        g = gs.ekle(m)
        if i >= bas: out.append((m[0], g))
    return out


def karar_kaydi(g, model):
    if g is None:                                                # çapalı kafes hazır değil: oy yok, karar yok
        return dict(oylar={}, okunan=0, yon=None, p=None, model_hash=getattr(model, "hash", None),
                    formul=getattr(model, "formul_surum", None), sozlesme=getattr(model, "sozlesme", None), neden="isinma")
    v = GH.oylar(g); okunan = sum(1 for x in v.values() if x is not None)
    k = model.karar(g) if model is not None and okunan >= GH.EN_AZ_GOSTERGE else None
    return dict(oylar={a: b for a, b in v.items() if b is not None}, okunan=okunan, yon=None if k is None else k["yon"],
                p=None if k is None else k["p"], model_hash=getattr(model, "hash", None),
                formul=getattr(model, "formul_surum", None), sozlesme=getattr(model, "sozlesme", None),
                neden=notr_nedeni(model, okunan, k, v))


def notr_nedeni(model, okunan, k, v):
    """Yön yoksa kök neden (NOTR_NEDEN anahtarı), yön varsa None. Sıra: model → veri → kapı → eşik (çelişki / düşük güven)."""
    if model is None: return "model_yok"
    if okunan < GH.EN_AZ_GOSTERGE: return "eksik_veri"
    if k is None: return "aile_yetersiz"
    if k["yon"]: return None
    up = sum(1 for x in v.values() if x and x > 0); dn = sum(1 for x in v.values() if x and x < 0)
    return "celiskili" if up + dn and min(up, dn) >= 0.3 * (up + dn) else "dusuk_guven"


def _surum(model):
    return getattr(model, "formul_surum", None) or "8.0.1"


def _bitisik(mumlar, tf):
    """P0-1: yalnız son kesintisiz parça (boşluğun ötesine gösterge taşınmaz); sırasız/tekrarlı liste → boş (karar yok)."""
    try: return Z.bitisik_kuyruk(mumlar, tf)
    except ValueError: return []


# ---------------------------------------------------------------------- BTC
def btc_mumlar(tf, s=None, limit=1000):
    import requests
    r = (s or requests).get(KLINE_URL, params=dict(symbol="BTCUSDT", interval=BTC_TF[tf], limit=limit), timeout=20)
    r.raise_for_status()
    return [(int(x[0]) // 1000, float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[5]), float(x[9])) for x in r.json()]


def _portfoy():
    """V8_PORTFOY_DB verilirse ortak atomik portföy kapısı (Scalping v8 ile aynı dosya); yoksa None → v8 girişi yapılmaz."""
    if not os.getenv("V8_PORTFOY_DB"): return None
    from nexora.v8.portfoy import PortfoyKapisi
    return PortfoyKapisi(os.getenv("V8_PORTFOY_DB"), deger=float(os.getenv("V8_PORTFOY_DEGER", "1000")))


def _tutar(portfoy):
    return 0.0 if portfoy is None else round(portfoy.sinir.islem_pct * portfoy.deger, 6)


def _hucre(karne, grup, tf):
    for h in ((karne or {}).get("gruplar", {}).get(grup) or {}).get("hucreler", []):
        if int(h.get("tf", -1)) == tf: return h
    return None


def btc_turu(db, karne, now, getir=btc_mumlar, portfoy=None):
    from nexora.v8 import islem_yolu as IY
    portfoy = portfoy if portfoy is not None else _portfoy()
    modeller = GH.modeller(karne, "btc"); yeni = kapanan = 0
    for tf in BTC_TF:
        m = [x for x in getir(tf) if x[0] + tf <= now]                 # yalnız kapanmış mumlar
        if not m: continue
        idx = {x[0]: x for x in m}
        for r in db.execute("SELECT t FROM hv_btc WHERE tf=? AND durum='acik'", (tf,)).fetchall():
            b = idx.get(r["t"])                                        # karar anı = bir sonraki mumun başlangıcı
            if b is None: continue
            db.execute("UPDATE hv_btc SET giris_px=?, cikis_px=?, getiri_pct=?, durum='kapandi' WHERE tf=? AND t=?",
                       (b[1], b[4], round((b[4] / b[1] - 1) * 100, 5), tf, r["t"])); kapanan += 1
            IY.kapat(db, portfoy, f"btc:{tf}:{r['t']}", (b[4] / b[1] - 1) * 100 - BTC_MALIYET_PCT)   # v8 sanal pozisyon (varsa)
        m = _bitisik(m, tf)
        if len(m) < EN_AZ_MUM: continue
        model = modeller.get(tf)
        for t0, g in okumalar(m, SON_BTC, _surum(model)):
            T = t0 + tf
            if db.execute("SELECT 1 FROM hv_btc WHERE tf=? AND t=?", (tf, T)).fetchone(): continue
            k = karar_kaydi(g, model)
            geriye = 1 if now - T > SURUKLENME_SN else 0           # karar anından geç yazılan telafi kararı: canlı ölçüme girmez
            db.execute("INSERT INTO hv_btc(tf, t, yon, p, okunan, oylar, durum, ts, geriye, model_hash, formul, sozlesme) "
                       "VALUES(?,?,?,?,?,?,'acik',?,?,?,?,?)",
                       (tf, T, k["yon"], k["p"], k["okunan"], json.dumps(k["oylar"], separators=(",", ":")), now, geriye,
                        k["model_hash"], k["formul"], k["sozlesme"])); yeni += 1
            if k["yon"] and not geriye:                                # v8 işlem yolu: kapılar + ortak portföy kapısı (emir yok)
                IY.giris(db, portfoy, "btc", tf, "BTC", k["yon"], _tutar(portfoy), f"btc:{tf}:{T}", model, _hucre(karne, "btc", tf), now)
    db.commit()
    return dict(yeni=yeni, kapanan=kapanan)


# ---------------------------------------------------------------------- Hyperliquid kopya süzgeci (gölge)
def hl_mumlar(ist, coin, bas, bit):
    r = ist.info({"type": "candleSnapshot", "req": {"coin": coin, "interval": HL_ARALIK, "startTime": int(bas * 1000),
                                                    "endTime": int(bit * 1000)}}) or []
    return [(int(x["t"]) // 1000, float(x["o"]), float(x["h"]), float(x["l"]), float(x["c"]), float(x["v"]), None) for x in r]


def _kaynak(hl_yol):
    k = sqlite3.connect(f"file:{hl_yol}?mode=ro", uri=True, timeout=30); k.row_factory = sqlite3.Row
    return k


def hl_turu(db, karne, now, ist=None, hl_yol=None, limit=HL_TUR_LIMIT, portfoy=None):
    from nexora.v8 import islem_yolu as IY
    portfoy = portfoy if portfoy is not None else _portfoy()
    hl_yol = hl_yol or HL_DB
    if not os.path.exists(hl_yol): return dict(yeni=0, kapanan=0, hata=0, mesaj="Hyperliquid ölçüm veritabanı yok")
    model = GH.modeller(karne, "hl", hepsi=True).get(HL_TF)
    kay = _kaynak(hl_yol); yeni = kapanan = hata = 0
    try:
        acik_ids = [r[0] for r in db.execute("SELECT sinyal_id FROM hv_hl WHERE durum='acik'")]
        for i in range(0, len(acik_ids), 500):
            parca = acik_ids[i:i + 500]
            for s in kay.execute(f"SELECT id, durum, getiri_pct, getiri_net_pct FROM hl_sinyal WHERE id IN ({','.join('?' * len(parca))})",
                                 parca).fetchall():
                if s["durum"] != "acik":
                    db.execute("UPDATE hv_hl SET durum='kapandi', getiri_pct=?, getiri_net_pct=? WHERE sinyal_id=?",
                               (s["getiri_pct"], s["getiri_net_pct"], s["id"])); kapanan += 1
                    r_ = db.execute("SELECT yon, havuz_yon FROM hv_hl WHERE sinyal_id=?", (s["id"],)).fetchone()
                    if r_ and r_["havuz_yon"] and s["getiri_net_pct"] is not None:       # v8 yönündeki net getiri
                        IY.kapat(db, portfoy, f"hl:{s['id']}", s["getiri_net_pct"] * (1 if r_["havuz_yon"] == r_["yon"] else -1))
        gorulen = {r[0] for r in db.execute("SELECT sinyal_id FROM hv_hl")}
        aday = [s for s in kay.execute("SELECT id, wallet, coin, yon, giris_ts, durum, getiri_pct, getiri_net_pct FROM hl_sinyal "
                                       "WHERE giris_ts >= ? ORDER BY id DESC", (now - HL_GECMIS_GUN * 86400,)).fetchall()
                if s["id"] not in gorulen][:limit]                       # en yeni sinyaller önce (canlı ölçüm gecikmesin)
    finally:
        kay.close()
    if aday and ist is None:
        from nexora import hl
        ist = hl.Istemci()
    for s in aday:
        bit = float(s["giris_ts"]); geriye = 1 if now - bit > SURUKLENME_SN else 0
        try:
            mum = _bitisik([x for x in hl_mumlar(ist, s["coin"], bit - ISINMA * HL_TF, bit) if x[0] + HL_TF <= bit], HL_TF)  # girişten ÖNCE kapanan
        except Exception as e:
            hata += 1; db.execute("INSERT OR REPLACE INTO hv_hl(sinyal_id, wallet, coin, yon, giris_ts, durum, geriye, hata, ts) "
                                  "VALUES(?,?,?,?,?,'hata',?,?,?)", (s["id"], s["wallet"], s["coin"], s["yon"], bit, geriye,
                                                                     f"{type(e).__name__}: {str(e)[:80]}", now)); continue
        if len(mum) < EN_AZ_MUM:
            db.execute("INSERT OR REPLACE INTO hv_hl(sinyal_id, wallet, coin, yon, giris_ts, durum, geriye, hata, ts) VALUES(?,?,?,?,?,"
                       "'atlandi',?,?,?)", (s["id"], s["wallet"], s["coin"], s["yon"], bit, geriye, f"yetersiz mum ({len(mum)})", now))
            continue
        k = karar_kaydi(okumalar(mum, 1, _surum(model))[0][1], model)
        uyum = 0 if not k["yon"] else (1 if k["yon"] == s["yon"] else -1)
        kapali = s["durum"] != "acik"
        db.execute("""INSERT INTO hv_hl(sinyal_id, wallet, coin, yon, giris_ts, havuz_yon, p, okunan, oylar, uyum, durum,
                      getiri_pct, getiri_net_pct, geriye, ts, model_hash, formul, sozlesme, notr_neden)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (s["id"], s["wallet"], s["coin"], s["yon"], bit, k["yon"], k["p"], k["okunan"],
                    json.dumps(k["oylar"], separators=(",", ":")), uyum, "kapandi" if kapali else "acik",
                    s["getiri_pct"] if kapali else None, s["getiri_net_pct"] if kapali else None, geriye, now,
                    k["model_hash"], k["formul"], k["sozlesme"], k["neden"]))
        yeni += 1
        if k["yon"] and not kapali and not geriye:                    # v8 işlem yolu (kapılar + ortak portföy kapısı; emir yok)
            IY.giris(db, portfoy, "hl", HL_TF, s["coin"], k["yon"], _tutar(portfoy), f"hl:{s['id']}", model,
                     _hucre(karne, "hl", HL_TF), now)
    db.commit()
    return dict(yeni=yeni, kapanan=kapanan, hata=hata)


# ---------------------------------------------------------------------- özet (sunucu ekranı)
def _ort(xs):
    return sum(xs) / len(xs) if xs else None


def _welch_p(a, b):
    """İki yönlü Welch t testi (normal yaklaşım). Küçük örneklemde temkinli okunmalı."""
    if len(a) < 2 or len(b) < 2: return None
    ma, mb = _ort(a), _ort(b)
    va = sum((x - ma) ** 2 for x in a) / (len(a) - 1); vb = sum((x - mb) ** 2 for x in b) / (len(b) - 1)
    se = math.sqrt(va / len(a) + vb / len(b))
    if se == 0: return None
    return math.erfc(abs(ma - mb) / se / math.sqrt(2))


def btc_ozet(db):
    out = []
    for tf, ad in BTC_TF.items():
        try:
            rows = db.execute("SELECT t, yon, p, okunan, oylar, getiri_pct, durum, geriye FROM hv_btc WHERE tf=? ORDER BY t", (tf,)).fetchall()
        except sqlite3.OperationalError:                       # 8.0.1 şeması (servis henüz 8.0.2 ile açılmadı)
            rows = db.execute("SELECT t, yon, p, okunan, oylar, getiri_pct, durum, NULL AS geriye FROM hv_btc WHERE tf=? ORDER BY t",
                              (tf,)).fetchall()
        son = rows[-1] if rows else None
        kap = [r for r in rows if r["durum"] == "kapandi" and not r["geriye"]]   # 8.0.2: geriye dönük telafi kararları ölçüme girmez
        kararli = [r for r in kap if r["yon"] is not None]
        poz = [r for r in kararli if r["yon"]]
        net, onceki = [], 0
        for r in kararli:                                       # pozisyon tabanlı: maliyet yalnız pozisyon değişince
            net.append(r["yon"] * r["getiri_pct"] - abs(r["yon"] - onceki) * BTC_MALIYET_PCT / 2); onceki = r["yon"]
        sv = json.loads(son["oylar"]) if son else {}
        out.append(dict(tf=tf, ad=ad, okuma=len(rows), karar=len(kararli), pozisyonlu=len(poz),
                        geriye_donuk=sum(1 for r in rows if r["geriye"]),
                        isabet=round(100 * sum(1 for r in poz if r["yon"] * r["getiri_pct"] > 0) / len(poz), 2) if poz else None,
                        net_toplam=round(sum(net), 4) if net else None, net_ort=round(_ort(net), 5) if net else None,
                        son=None if son is None else dict(t=son["t"], yon=son["yon"], p=son["p"], okunan=son["okunan"],
                                                          yukari=sum(1 for x in sv.values() if x > 0),
                                                          asagi=sum(1 for x in sv.values() if x < 0),
                                                          notr=sum(1 for x in sv.values() if x == 0))))
    return out


def _dilim(kap, g):
    out = {}
    for ad, u in (("ayni", 1), ("ters", -1), ("notr", 0)):
        xs = [g(r) for r in kap if r["uyum"] == u]
        out[ad] = dict(n=len(xs), ort=None if not xs else round(_ort(xs), 4), kazanan=None if not xs else
                       round(100 * sum(1 for x in xs if x > 0) / len(xs), 1))
    return out


def _hukum(ayni, ters, p):
    if len(ayni) < 100 or len(ters) < 30: return "veri birikiyor (aynı yönde ≥ 100, ters yönde ≥ 30 kapanmış İLERİ sinyal gerekir)"
    if p is not None and p < 0.05 and _ort(ayni) > _ort(ters) and _ort(ayni) > 0:
        return "havuzla aynı yöndeki kopyalar anlamlı biçimde daha iyi (gölge; aktif kullanım için sahibin onayı gerekir)"
    return "fark anlamlı değil: havuz süzgeci kopya sonucunu iyileştirmiyor"


def hl_ozet(db):
    """Master komut §9: GERİYE dönük (servis açılışında geçmişe hesaplanan, girişten ≥ 30 dk sonra yazılan) ve İLERİ (canlı) kayıtlar
    AYRI raporlanır; hüküm ve 100/30 kuralı YALNIZ ileri kayıtlarla. `dilim` (hepsi) geriye uyumluluk için durur.
    Getiri: kapanan sinyal başına ORTALAMA % (toplam değil); net (getiri_net_pct), net yoksa brüt yedek (sayısı `brut_yedek`)."""
    var = {r[1] for r in db.execute("PRAGMA table_info(hv_hl)")}
    ek = ", ".join(x if x in var else f"NULL AS {x}" for x in ("model_hash", "formul", "notr_neden", "giris_ts", "ts"))
    rows = db.execute(f"SELECT uyum, durum, getiri_net_pct, getiri_pct, geriye, okunan, {ek} FROM hv_hl").fetchall()
    kap = [r for r in rows if r["durum"] == "kapandi" and (r["getiri_net_pct"] is not None or r["getiri_pct"] is not None)]
    g = lambda r: r["getiri_net_pct"] if r["getiri_net_pct"] is not None else r["getiri_pct"]
    ileri = [r for r in kap if not r["geriye"]]; geri = [r for r in kap if r["geriye"]]
    hepsi = [g(r) for r in kap]
    ayni, ters = [g(r) for r in kap if r["uyum"] == 1], [g(r) for r in kap if r["uyum"] == -1]
    p = _welch_p(ayni, ters)
    ai, ti = [g(r) for r in ileri if r["uyum"] == 1], [g(r) for r in ileri if r["uyum"] == -1]
    pi = _welch_p(ai, ti)
    neden, model = {}, {}
    for r in kap:
        if r["uyum"] == 0:
            n_ = r["notr_neden"] or "kayitsiz_eski_satir"; neden[n_] = neden.get(n_, 0) + 1
        m_ = (r["model_hash"] or "NULL")[:12] + "|" + (r["formul"] or "NULL"); model[m_] = model.get(m_, 0) + 1
    zaman_hatasi = sum(1 for r in rows if r["giris_ts"] is not None and r["ts"] is not None and r["ts"] < r["giris_ts"])
    return dict(sinyal=len(rows), kapanan=len(kap), geriye_donuk=sum(1 for r in rows if r["geriye"]),
                hata=sum(1 for r in rows if r["durum"] in ("hata", "atlandi")),
                hepsi=dict(n=len(hepsi), ort=None if not hepsi else round(_ort(hepsi), 4)), dilim=_dilim(kap, g),
                p=None if p is None else float(f"{p:.3g}"), hukum=_hukum(ai, ti, pi),
                ileri=dict(kapanan=len(ileri), dilim=_dilim(ileri, g), p=None if pi is None else float(f"{pi:.3g}")),
                geriye=dict(kapanan=len(geri), dilim=_dilim(geri, g),
                            not_="giriş öncesi mumlarla nedensel hesaplandı ama canlı yazılmadı; hükme girmez"),
                getiri_turu="kapanan sinyal başına ortalama % (toplam değil); net, yoksa brüt", 
                brut_yedek=sum(1 for r in kap if r["getiri_net_pct"] is None),
                notr_neden=neden, notr_neden_aciklama=NOTR_NEDEN, model_surum=model, zaman_hatasi=zaman_hatasi,
                okunan_ort=_ort([r["okunan"] for r in rows if r["okunan"]]))


def ozet(db_yol=None, now=None):
    db_yol = db_yol or DB
    if not os.path.exists(db_yol): return dict(var=False, mesaj="Havuz gölge servisi henüz çalışmadı")
    db = sqlite3.connect(f"file:{db_yol}?mode=ro", uri=True, timeout=30); db.row_factory = sqlite3.Row   # ekran yalnız okur
    try:
        try: nabiz = _al(db, "nabiz")
        except sqlite3.OperationalError:                      # servis veritabanını açtı ama şema henüz yazılmadı
            return dict(var=False, mesaj="Havuz gölge servisi henüz ilk turunu tamamlamadı")
        return dict(var=True, nabiz=nabiz, veri_yasi_sn=None if not nabiz else round((now or time.time()) - nabiz),
                    btc=btc_ozet(db), hl=hl_ozet(db), son_hata=_al(db, "son_hata"))
    finally:
        db.close()
