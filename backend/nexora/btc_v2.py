"""BTC rejim motoru v2 (PAPER) — 01.12.2026, sahip onayı ("Hepsini onaylıyorum").

Neden yeni motor: saatlik Gemini öngörüsü (btc_ongoru) BTC'nin 4 saatlik yönünü tahmin edip al-sat yapıyordu. Bu ufukta yön
neredeyse yazı-tura; kendi sınamamızda 17 gösterge, duygu ve haber kaynaklarının hiçbiri maliyet sonrası avantaj vermedi.
Sık işlem maliyeti, %3 zarar kesmenin gereksiz tetiklenmesi ve yalnızca güçlü 'yukarı'da alım yükselişlerin çoğunu kaçırttı.
YZ artık alım yapmaz (yalnızca gölgede ölçülür). Bu motor yavaş ufukta, kanıtlanmış yöntem ailesiyle (trend takibi) çalışır.

Kural — günde bir, son KAPANMIŞ günlük mumla (geleceği görme yok):
  - Altı trend oyu: kapanış > SMA50, > SMA100, > SMA200; 30, 90, 180 günlük getiri > 0.
  - Ham maruziyet = oy / 6  (0, 1/6, …, 1): "hep ya da hiç" değil, kademeli.
  - Oynaklık ayarı: son 30 günün yıllık oynaklığı HEDEF_OYN'yi aşarsa maruziyet HEDEF_OYN / oynaklık oranında küçülür
    (asla büyümez, kaldıraç yok).
  - Bant: hedef ile mevcut maruziyet farkı BANT'tan küçükse işlem yok (maliyeti düşük tutar); hedef 0 ise her zaman çıkılır.
Bu değerler sınamadan ÖNCE sabitlendi (literatürdeki yaygın trend pencereleri); veriye göre seçilmedi.

Kabul (sina): görülmemiş dönemde (verinin son %40'ı, btc_trend ile aynı bölme) Sharpe SMA100'den yüksek VE en büyük düşüş
SMA100'den kötü değil VE getiri pozitif. Kabul edilmezse ana BTC motoru SMA100 (btc_trend_motor) olarak kalır; v2 yine
paper'da ölçülür. Gerçek emir, imza, cüzdan YOK. Fiyatlar cbBTC (Solana) için Jupiter teklifinden.

Sunucuda:  python3 -m nexora.btc_v2         # günlük motor turu (zamanlayıcı)
           python3 -m nexora.btc_v2 sina    # örneklem dışı sınama -> btc_v2_sinama.json"""
import json, math, os, sqlite3, sys, time

from nexora import btc_trend, btc_trend_motor
from nexora.btc_ongoru import BTC_DEC, BTC_MINT, USDC_DEC
from nexora.constants import USDC_MINT

SMA = (50, 100, 200)
MOM = (30, 90, 180)
OY_SAYISI = len(SMA) + len(MOM)
HEDEF_OYN = 0.45                 # yıllık oynaklık hedefi (BTC'nin uzun dönem ortalamasına yakın)
OYN_PENCERE = 30
BANT = 0.20                      # 20 puan
EN_AZ_GUN = max(SMA + MOM) + 1   # 201 kapanmış gün
MALIYET = btc_trend.MALIYET      # sınamada gidiş-dönüş maliyeti (%0,2)
BASLANGIC = 100.0
NAKIT_REZERV = 1.0
AG_UCRETI = 0.01
MAKS_ETKI_PCT = 1.0
DB = os.getenv("BTC_V2_DB", "nexora_btc_v2.db")
SINAMA_YOLU = os.getenv("BTC_V2_SINAMA", "btc_v2_sinama.json")

SEMA = """
CREATE TABLE IF NOT EXISTS v2_durum(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS v2_gun(gun TEXT PRIMARY KEY, ts REAL, kapanis REAL, oylar TEXT, oy INTEGER, oyn REAL, carpan REAL,
  hedef REAL, onceki REAL, sonra REAL, karar TEXT, neden TEXT, islem_usd REAL, fiyat REAL, varlik REAL);
CREATE TABLE IF NOT EXISTS v2_islem(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, gun TEXT, yon TEXT, usd REAL, adet REAL,
  fiyat REAL, ucret REAL, kz REAL);
"""


def acik():
    return os.getenv("BTC_V2", "1") != "0"


# ---------------------------------------------------------------- kural (saf)
def maruziyet_at(k, i):
    """i. günün kapanışında hedef maruziyet. Dönüş: dict(hedef, oy, oylar, oyn, carpan) ya da yeterli geçmiş yoksa None."""
    if i < EN_AZ_GUN - 1 or i >= len(k): return None
    oylar = {}
    for n in SMA: oylar[f"SMA{n}"] = k[i] > sum(k[i - n + 1:i + 1]) / n
    for n in MOM: oylar[f"Mom{n}g"] = k[i] > k[i - n]
    oy = sum(oylar.values())
    g = [math.log(k[j] / k[j - 1]) for j in range(i - OYN_PENCERE + 1, i + 1)]
    ort = sum(g) / len(g)
    oyn = math.sqrt(sum((x - ort) ** 2 for x in g) / (len(g) - 1)) * math.sqrt(365)
    carpan = 1.0 if oyn <= HEDEF_OYN else HEDEF_OYN / oyn
    return dict(hedef=round(oy / OY_SAYISI * carpan, 4), oy=oy, oylar=oylar, oyn=round(oyn, 4), carpan=round(carpan, 4))


def karar_ver(hedef, mevcut, bant=BANT):
    """('al'|'sat'|'bekle', neden). Saf fonksiyon."""
    fark = hedef - mevcut
    if hedef <= 0 and mevcut > 0.001: return "sat", "tüm trend oyları aşağı: nakde geç"
    if abs(fark) < bant: return "bekle", f"fark {100 * abs(fark):.0f} puan < {100 * bant:.0f} bant"
    return ("al", f"maruziyet %{100 * mevcut:.0f} → %{100 * hedef:.0f}") if fark > 0 else \
           ("sat", f"maruziyet %{100 * mevcut:.0f} → %{100 * hedef:.0f}")


# ---------------------------------------------------------------- sınama
def _olcu(getiriler, maruz, islem):
    n = len(getiriler)
    if n == 0: return None
    deger, tepe, dd = 1.0, 1.0, 0.0
    for g in getiriler:
        deger *= 1 + g; tepe = max(tepe, deger); dd = min(dd, deger / tepe - 1)
    ort = sum(getiriler) / n
    sd = math.sqrt(sum((x - ort) ** 2 for x in getiriler) / n) if n > 1 else 0.0
    yil = n / 365
    return dict(gun=n, getiri_pct=round((deger - 1) * 100, 1),
                yillik_pct=round((deger ** (1 / yil) - 1) * 100, 1) if yil > 0 and deger > 0 else None,
                en_buyuk_dusus_pct=round(dd * 100, 1), sharpe=round(ort / sd * math.sqrt(365), 2) if sd > 0 else None,
                piyasada_pct=round(sum(maruz) / n * 100, 1), islem=islem)


def simule(k, bas, bit, maliyet=MALIYET, bant=BANT):
    """[bas, bit) aralığında v2: i. gün kapanışında karar, i+1 getirisi. Maruziyet fiyatla kayar (gerçekçi); maliyet işlem
    gören kesir başına gidiş-dönüşün yarısı."""
    e, getiri, maruz, islem = 0.0, [], [], 0
    for i in range(bas, min(bit, len(k) - 1)):
        m = maruziyet_at(k, i)
        if m is not None:
            ne, _ = karar_ver(m["hedef"], e, bant)
            if ne != "bekle":
                getiri_maliyet = maliyet / 2 * abs(m["hedef"] - e); e = m["hedef"]; islem += 1
            else:
                getiri_maliyet = 0.0
        else:
            getiri_maliyet = 0.0
        r = k[i + 1] / k[i] - 1
        getiri.append(e * r - getiri_maliyet); maruz.append(e)
        e = e * (1 + r) / (1 + e * r) if e > 0 else 0.0           # fiyat hareketiyle kayan maruziyet
    return _olcu(getiri, maruz, islem)


def sina(mumlar, maliyet=MALIYET):
    """Görülmemiş dönemde v2'yi SMA100 ve BTC'yi tutmakla kıyaslar. mumlar: [(kapanis_ts, kapanis)]."""
    k = [c for _, c in mumlar]
    if len(k) < 400: raise ValueError(f"yetersiz veri ({len(k)} gün)")
    bol = int(len(k) * btc_trend.EGITIM_ORAN); ilk = EN_AZ_GUN - 1
    tut, sma = [True] * len(k), btc_trend.sinyal(k, "sma", 100)
    sonuc = {}
    for ad, f in (("v2", lambda a, b: simule(k, a, b, maliyet)), ("sma100", lambda a, b: btc_trend.olc(k, sma, a, b, maliyet)),
                  ("tut", lambda a, b: btc_trend.olc(k, tut, a, b, maliyet))):
        sonuc[ad] = dict(egitim=f(ilk, bol), sinama=f(bol, len(k)), tum=f(ilk, len(k)))
    v, s = sonuc["v2"]["sinama"], sonuc["sma100"]["sinama"]
    kabul = bool((v["sharpe"] or -9) > (s["sharpe"] or -9) and v["en_buyuk_dusus_pct"] >= s["en_buyuk_dusus_pct"]
                 and v["getiri_pct"] > 0)
    return dict(ts=time.time(), gun=len(k), bas=mumlar[ilk][0], bolum=mumlar[bol][0], bit=mumlar[-1][0],
                maliyet_pct=maliyet * 100, sonuc=sonuc, kabul=kabul,
                kurallar=dict(sma=list(SMA), mom=list(MOM), hedef_oyn=HEDEF_OYN, bant=BANT))


def sinama_yaz(r, yol=SINAMA_YOLU):
    with open(yol + ".tmp", "w") as f: json.dump(r, f, ensure_ascii=False)
    os.replace(yol + ".tmp", yol)


def sinama_oku(yol=SINAMA_YOLU):
    try:
        with open(yol) as f: d = json.load(f)
        return d if isinstance(d.get("sonuc"), dict) else None
    except (OSError, ValueError, AttributeError):
        return None


def rapor_satirlari(r):
    t = lambda ts: time.strftime("%Y-%m-%d", time.gmtime(ts))
    L = [f"BTC rejim v2 sınaması · {r['gun']} gün · görülmemiş dönem {t(r['bolum'])} → {t(r['bit'])} · maliyet %{r['maliyet_pct']:.1f}",
         f"{'strateji':<8}{'getiri%':>10}{'yıllık%':>9}{'düşüş%':>9}{'Sharpe':>8}{'piyasada%':>11}{'işlem':>7}"]
    for ad in ("v2", "sma100", "tut"):
        s = r["sonuc"][ad]["sinama"]; f = lambda x: "-" if x is None else x
        L.append(f"{ad:<8}{s['getiri_pct']:>10}{f(s['yillik_pct']):>9}{s['en_buyuk_dusus_pct']:>9}{f(s['sharpe']):>8}"
                 f"{s['piyasada_pct']:>11}{s['islem']:>7}")
    L.append("KABUL: v2 riske göre SMA100'den iyi; ana BTC motoru v2." if r["kabul"]
             else "KABUL EDİLMEDİ: v2 görülmemiş dönemde SMA100'ü riske göre geçemedi; ana motor SMA100 kalır, v2 paper'da ölçülür.")
    return L


# ---------------------------------------------------------------- paper motor
def baglan(yol=None):
    db = sqlite3.connect(yol or DB, timeout=30); db.row_factory = sqlite3.Row
    db.executescript(SEMA)
    return db


def _al(db, k):
    r = db.execute("SELECT v FROM v2_durum WHERE k=?", (k,)).fetchone()
    return None if r is None else float(r[0])


def _yaz(db, k, v):
    db.execute("INSERT OR REPLACE INTO v2_durum VALUES(?,?)", (k, str(v)))


def durdur_yaz(durdur, yol=None, now=None):
    """6.0 yönetici kontrolü: BTC rejim grubunu durdurur/başlatır. Durdurulunca yeni ALIM yapılmaz; mevcut BTC tutulur,
    hedef düşerse satış (risk azaltma) yine yapılır."""
    db = baglan(yol)
    try:
        _yaz(db, "durduruldu", 1 if durdur else 0); _yaz(db, "durdur_ts", now or time.time()); db.commit()
    finally:
        db.close()
    return bool(durdur)


def calistir(db, quoter, gunluk_fn=None, now=None):
    """Bir tur (günde bir karar; aynı gün için ikinci kez karar verilmez). Dönüş: dict(durum, karar, neden, ...)."""
    if not acik(): return dict(durum="kapali")
    now = now or time.time()
    try:
        g = gunluk_fn(now) if gunluk_fn else btc_trend_motor.gunluk(limit=EN_AZ_GUN + 40, now=now)
        k = [c for _, c in g]
        m = maruziyet_at(k, len(k) - 1)
        if m is None: raise ValueError("yetersiz günlük veri")
    except Exception as e:
        return dict(durum="hata", hata=f"BTC günlük verisi: {type(e).__name__}")
    gun = time.strftime("%Y-%m-%d", time.gmtime(g[-1][0]))
    if db.execute("SELECT 1 FROM v2_gun WHERE gun=?", (gun,)).fetchone():
        return dict(durum="ok", karar="bekle", neden="bugünün kararı verildi", gun=gun)
    if _al(db, "nakit") is None:
        _yaz(db, "nakit", BASLANGIC); _yaz(db, "adet", 0.0); _yaz(db, "maliyet", 0.0)
        _yaz(db, "bas_ts", now); _yaz(db, "bas_fiyat", k[-1]); db.commit()
    nakit, adet, maliyet = _al(db, "nakit"), _al(db, "adet"), _al(db, "maliyet")
    fiyat = k[-1]
    try:
        if adet > 0:                                          # değerleme: elimizdekini şimdi satsak ne alırdık
            q = quoter.quote(BTC_MINT, USDC_MINT, int(adet * 10 ** BTC_DEC))
            fiyat = q["out_amount"] / 10 ** USDC_DEC / adet
    except Exception as e:
        return dict(durum="hata", hata=f"değerleme teklifi yok: {type(e).__name__}")   # gün yazılmaz: sonraki tur yeniden dener
    varlik = nakit + adet * fiyat
    mevcut = adet * fiyat / varlik if varlik > 0 else 0.0
    ne, neden = karar_ver(m["hedef"], mevcut)
    if ne == "al" and _al(db, "durduruldu"):              # 6.0: yönetici durdurdu: yeni alım yok; riski azaltan satış sürer
        ne, neden = "bekle", "grup durduruldu (yönetici): yeni alım yapılmıyor"
    islem_usd = 0.0
    try:
        if ne == "al":
            usd = round(min((m["hedef"] - mevcut) * varlik, nakit - NAKIT_REZERV - AG_UCRETI), 2)
            if usd < 1.0:
                ne, neden = "bekle", "yetersiz nakit"
            else:
                q = quoter.quote(USDC_MINT, BTC_MINT, int(usd * 10 ** USDC_DEC))
                etki = q.get("price_impact_pct")
                if etki is not None and etki > MAKS_ETKI_PCT:
                    return dict(durum="ertelendi", karar="bekle", neden=f"fiyat etkisi yüksek (%{etki:.2f})")
                al_adet = q["out_amount"] / 10 ** BTC_DEC
                nakit -= usd + AG_UCRETI; adet += al_adet; maliyet += usd + AG_UCRETI; islem_usd = usd
                db.execute("INSERT INTO v2_islem(ts,gun,yon,usd,adet,fiyat,ucret,kz) VALUES(?,?,?,?,?,?,?,NULL)",
                           (now, gun, "al", usd, al_adet, usd / al_adet, AG_UCRETI))
        elif ne == "sat":
            sat_adet = adet if m["hedef"] <= 0 else min(adet, (mevcut - m["hedef"]) * varlik / fiyat)
            q = quoter.quote(BTC_MINT, USDC_MINT, int(sat_adet * 10 ** BTC_DEC))
            gelir = q["out_amount"] / 10 ** USDC_DEC - AG_UCRETI
            pay = maliyet * (sat_adet / adet) if adet > 0 else 0.0
            nakit += gelir; adet -= sat_adet; maliyet -= pay; islem_usd = -gelir
            if adet < 1e-10: adet, maliyet = 0.0, 0.0
            db.execute("INSERT INTO v2_islem(ts,gun,yon,usd,adet,fiyat,ucret,kz) VALUES(?,?,?,?,?,?,?,?)",
                       (now, gun, "sat", gelir, sat_adet, (gelir + AG_UCRETI) / sat_adet, AG_UCRETI, round(gelir - pay, 6)))
    except Exception as e:
        db.rollback()
        return dict(durum="ertelendi", karar="bekle", neden=f"teklif alınamadı: {type(e).__name__}")
    varlik = nakit + adet * fiyat
    sonra = adet * fiyat / varlik if varlik > 0 else 0.0
    _yaz(db, "nakit", nakit); _yaz(db, "adet", adet); _yaz(db, "maliyet", maliyet)
    db.execute("""INSERT INTO v2_gun(gun,ts,kapanis,oylar,oy,oyn,carpan,hedef,onceki,sonra,karar,neden,islem_usd,fiyat,varlik)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
               (gun, now, k[-1], json.dumps(m["oylar"]), m["oy"], m["oyn"], m["carpan"], m["hedef"], round(mevcut, 4),
                round(sonra, 4), ne, neden, round(islem_usd, 2), fiyat, round(varlik, 4)))
    db.commit()
    return dict(durum="ok", karar=ne, neden=neden, gun=gun, hedef=m["hedef"], onceki=round(mevcut, 4), sonra=round(sonra, 4),
                varlik=round(varlik, 4))


def ozet(yol=None, sinama_yolu=None):
    """API/ekran: motor durumu, oylar, canlı paper sonucu, karar günlüğü, sınama. Veritabanı yoksa bos=True."""
    yol = yol or DB
    sn = sinama_oku(sinama_yolu or SINAMA_YOLU)
    sin = None
    if sn:
        sin = dict(ts=sn.get("ts"), kabul=bool(sn.get("kabul")), bolum=sn.get("bolum"), bit=sn.get("bit"),
                   **{ad: sn["sonuc"].get(ad, {}).get("sinama") for ad in ("v2", "sma100", "tut")})
    ana = "v2" if sin and sin["kabul"] else "sma100"
    if not os.path.exists(yol):
        return dict(bos=True, acik=acik(), mod="PAPER", sinama=sin, ana_motor=ana)
    c = sqlite3.connect(f"file:{yol}?mode=ro", uri=True); c.row_factory = sqlite3.Row
    try:
        durum = {r["k"]: float(r["v"]) for r in c.execute("SELECT k, v FROM v2_durum")}
        gunler = [dict(r) for r in c.execute("SELECT * FROM v2_gun ORDER BY gun DESC LIMIT 400")]
        islem = [dict(r) for r in c.execute("SELECT * FROM v2_islem ORDER BY id DESC LIMIT 20")]
        n_islem = c.execute("SELECT COUNT(*) FROM v2_islem").fetchone()[0]
    finally:
        c.close()
    if not gunler:
        return dict(bos=True, acik=acik(), mod="PAPER", sinama=sin, ana_motor=ana)
    son = gunler[0]
    seri = [g["varlik"] for g in reversed(gunler)]
    tepe, dd = seri[0], 0.0
    for v in seri: tepe = max(tepe, v); dd = min(dd, v / tepe - 1)
    bf = durum.get("bas_fiyat")
    return dict(bos=False, acik=acik(), mod="PAPER", varlik_turu="cbBTC (Solana)", baslangic=BASLANGIC,
                varlik=round(son["varlik"], 2), kz_pct=round((son["varlik"] / BASLANGIC - 1) * 100, 2),
                btc_tut_pct=round((son["kapanis"] / bf - 1) * 100, 2) if bf else None,
                en_kotu_pct=round(dd * 100, 2), maruziyet=son["sonra"], hedef=son["hedef"], oy=son["oy"], oy_sayisi=OY_SAYISI,
                oylar=json.loads(son["oylar"] or "{}"), oyn=son["oyn"], carpan=son["carpan"], gun=son["gun"],
                islem=n_islem, gunluk=[{a: g[a] for a in ("gun", "kapanis", "oy", "hedef", "onceki", "sonra", "karar", "neden", "varlik")}
                                       for g in gunler[:14]],
                islemler=[{a: x[a] for a in ("ts", "yon", "usd", "fiyat", "kz")} for x in islem],
                sinama=sin, ana_motor=ana,
                kurallar=dict(sma=list(SMA), mom=list(MOM), hedef_oyn_pct=round(HEDEF_OYN * 100), bant_puan=round(BANT * 100)))


def main(argv):
    if argv[:1] == ["sina"]:
        r = sina(btc_trend.gunluk_mumlar())
        sinama_yaz(r); print("\n".join(rapor_satirlari(r))); return 0
    if not acik():
        print("BTC rejim v2 kapalı (BTC_V2=0).", flush=True); return 0
    from nexora import gizle as _gizle
    _gizle.kur()
    from nexora.market import JupiterQuoter
    db = baglan()
    try:
        d = calistir(db, JupiterQuoter())
    finally:
        db.close()
    print(f"BTC rejim v2: {d.get('durum')} · {d.get('karar')} ({d.get('neden') or d.get('hata')})", flush=True)
    return 0 if d.get("durum") != "hata" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
