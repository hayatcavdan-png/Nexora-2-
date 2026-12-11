"""7.2 Scalper gölge havuzu (Scalping grubu · 04.12.2026, sahip isteği). TAMAMEN PAPER: gerçek para yok, emir gönderilmez,
anahtar kullanılmaz; yalnızca Hyperliquid'in herkese açık verisi okunur.

Amaç: Hyperliquid'de kısa vadeli işlem yapan ve ücret + KOPYA MALİYETİ sonrasında da kârlı görünen trader'ları bulmak (keşif)
ve seçilenlerin işlemlerini WebSocket ile anında, GERÇEK gecikme ve maliyetle sanal olarak kopyalamak (gölge). Böylece
"kısa vadeli kopya gecikmeye ve ücrete dayanıyor mu?" sorusu tahminle değil veriyle yanıtlanır.

Keşif (günde bir, nexora-scalphavuz servisi):
  1. Liderlik tablosu SATIR SATIR okunur (39 MB'lık dosya tek seferde açılsa 345 MB bellek ister; akışla 12 MB).
  2. Ön süzgeç: hesap ≥ 10 bin $, ay + hafta + tüm zaman kârlı, aylık getiri ≥ %3, aylık hacim / hesap ≥ 30 (sık işlem).
  3. En iyi KESIF_ADAY adayın son 2000 dolumu (zamana göre birleştirilmiş) → Scalper DNA: pozisyon turları (sıfırdan sıfıra), tutma süresi,
     taker payı, ücret sonrası K/Z, kazanma, kâr faktörü, düşüş, likidasyon, HIP-3 payı, ve EN ÖNEMLİSİ: bizim kopya
     maliyetimiz (KOPYA_MALIYET_BPS) düşüldüğünde tur başına beklenti ("biz" ölçüleri).
  4. Karar: piyasa yapıcılar (taker payı düşük; kârı makas/iade getirisinden gelir, kopyalanamaz) ve kopya maliyetini
     karşılamayan çok kısa işlemciler elenir. Uygunlar güvenlik puanına göre sıralanır, en iyi MAKS_TAKIP gölgeye alınır.
Gölge (sürekli): allMids + userFills (WebSocket; HL kullanıcı başına sınırı nedeniyle en çok 10 cüzdan).
  - Kaynak pozisyon SIFIRDAN açınca biz o anki İŞLEM fiyatından (emir defterinde alışta en iyi satış, satışta en iyi alış; defter
    okunamazsa orta fiyat ± kayma) POZ_USD büyüklüğünde açarız; kaynak sıfıra dönünce
    kapatırız; yön değiştirirse kapat + ters aç. Kısmi büyütme/küçültme kopyalanmaz (yalnızca giriş-çıkış zamanlaması ölçülür).
  - Maliyet: taraf başı taker %0,045 + kayma %0,02. Bayat (≥ BAYAT_SN gecikmiş) açılış kopyalanmaz. HIP-3/spot kapsam dışı.
  - Her işlemde kaynağın fiyatı ile bizim fiyatımız ve gecikme (ms) kaydedilir: "kopya verimi" = bizim getiri / kaynağın getirisi.
Bu modül saf hesaplar ve veritabanı işlemleri içerir; ağ ve WebSocket döngüsü scalp_havuz_takip.py'dedir."""
import json, math, os, sqlite3, statistics as st, time

DB = os.getenv("SCALP_HAVUZ_DB", "nexora_scalp_havuz.db")
LIDER = os.getenv("HL_LIDER", "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard")
MAKS_TAKIP = 10                  # HL WebSocket: IP başına kullanıcıya özel aboneliklerde en çok 10 farklı kullanıcı
BASLANGIC = 1000.0               # sanal havuz ($)
POZ_USD = 100.0                  # kopya pozisyon büyüklüğü ($, kaldıraçsız ölçüm)
TAKER = 0.00045                  # taraf başı taker ücreti (HL temel kademe)
KAYMA = 0.0002                   # taraf başı kayma / yarım makas
KOPYA_MALIYET_BPS = 2 * (TAKER + KAYMA) * 1e4      # 13 bps: tur başına bizim ödediğimiz
GELECEK_TOLERANS_SN = 5         # V22: gelecek tarihli dolum kopyalanmaz
BAYAT_SN = 30                    # kaynağın açılışından bu kadar sonra görülen dolum kopyalanmaz
MAKS_SURE_SN = 24 * 3600         # kaynak kapatmasa da bu süre sonunda kapatılır (kaçırılmış kapanış güvencesi)
# keşif süzgeci
ON_HESAP, ON_DEVIR, ON_AY_GETIRI = 10_000.0, 30.0, 0.03
KESIF_ADAY = 300                 # dolumu incelenecek en çok aday (04.12 araştırması: uygun 5 cüzdanın sırası 32–224; 60 ile yalnızca 1i bulunurdu)
# DNA kararı
EN_AZ_TUR = 20
TUT_MAKS_DK = 120.0              # medyan tutma ≤ 2 saat: kısa vadeli
TUR_GUN_MIN = 2.0
TAKER_MIN = 50.0                 # % (altı piyasa yapıcı / makasçı)
DK1_ALTI_MAKS = 40.0             # turların en çok %40'ı 1 dk'dan kısa olabilir (saniyelik al-satı gecikmeyle yakalayamayız)
BIZ_PF_MIN = 1.3
BIZ_BPS_MIN = 5.0
DD_MAKS_PCT = 20.0
HIP3_MAKS = 50.0
EN_AZ_KANIT = 30                 # gölgede bu kadar işlemden önce yargı yok

SEMA = """
CREATE TABLE IF NOT EXISTS sh_durum(k TEXT PRIMARY KEY, v REAL);
CREATE TABLE IF NOT EXISTS sh_aday(wallet TEXT PRIMARY KEY, ts REAL, hesap REAL, ay_getiri_pct REAL, ay_kz REAL, tip TEXT, tur INTEGER,
  gun REAL, tur_gun REAL, tut_med_dk REAL, dk1_alti_pct REAL, taker_pct REAL, kazanma_pct REAL, pf REAL, brut_med_bps REAL, biz_bps REAL,
  biz_pf REAL, biz_kazanma_pct REAL, dd_pct REAL, liq INTEGER, hip3_pct REAL, coinler TEXT, puan REAL, karar TEXT, gerekce TEXT);
CREATE TABLE IF NOT EXISTS sh_poz(id INTEGER PRIMARY KEY AUTOINCREMENT, wallet TEXT, coin TEXT, yon INTEGER, kaynak_ts REAL, kaynak_px REAL,
  giris_ts REAL, giris_px REAL, gecikme_ms REAL, tutar REAL, durum TEXT DEFAULT 'acik', kaynak_cikis_ts REAL, kaynak_cikis_px REAL,
  cikis_ts REAL, cikis_px REAL, kz REAL, getiri_bps REAL, kaynak_bps REAL, neden TEXT);
CREATE INDEX IF NOT EXISTS sh_poz_acik ON sh_poz(wallet, coin, durum);
"""
EPS = 1e-9
KURALLAR = dict(maks_takip=MAKS_TAKIP, baslangic=BASLANGIC, poz_usd=POZ_USD, taker_pct=TAKER * 100, kayma_pct=KAYMA * 100,
                kopya_maliyet_bps=round(KOPYA_MALIYET_BPS, 1), bayat_sn=BAYAT_SN, en_az_tur=EN_AZ_TUR, tut_maks_dk=TUT_MAKS_DK,
                tur_gun_min=TUR_GUN_MIN, taker_min=TAKER_MIN, dk1_alti_maks=DK1_ALTI_MAKS, biz_pf_min=BIZ_PF_MIN, biz_bps_min=BIZ_BPS_MIN, dd_maks_pct=DD_MAKS_PCT,
                hip3_maks=HIP3_MAKS, en_az_kanit=EN_AZ_KANIT)


# ---------------------------------------------------------------- liderlik tablosu (akış)
def lider_akis(parcalar):
    """Liderlik tablosunu satır satır çözer (bellek: bir satır + bir parça). parcalar: bayt parçaları (iter_content)."""
    anahtar = b'"ethAddress"'; t = b""
    for p in parcalar:
        t += p
        while True:
            a = t.find(anahtar)
            if a < 0:                                             # ilk satırdan önce: son '{' (satır başı olabilir) korunur
                k = t.rfind(b"{"); t = t[min(k if k >= 0 else len(t), max(len(t) - len(anahtar), 0)):]; break
            b = t.find(anahtar, a + 1)
            if b < 0: break
            bas, son = t.rfind(b"{", 0, a), t.rfind(b"{", 0, b)
            yield json.loads(t[bas:son].rstrip().rstrip(b",")); t = t[son:]
    a = t.find(anahtar)
    if a >= 0:
        s = t[t.rfind(b"{", 0, a):].rstrip()
        if s.endswith(b"}"): s = s[:-1].rstrip()
        if s.endswith(b"]"): s = s[:-1].rstrip()
        yield json.loads(s)


def on_suzgec(r):
    """Liderlik satırı → aday özeti ya da None."""
    try:
        hesap = float(r.get("accountValue") or 0)
        p = {k: {a: float(b) for a, b in v.items()} for k, v in r.get("windowPerformances") or []}
        ay, hafta, tum = p["month"], p["week"], p["allTime"]
    except (KeyError, TypeError, ValueError):
        return None
    w = (r.get("ethAddress") or "").lower()
    if not w.startswith("0x") or hesap < ON_HESAP or ay["pnl"] <= 0 or hafta["pnl"] <= 0 or tum["pnl"] <= 0: return None
    if ay["roi"] < ON_AY_GETIRI or ay["vlm"] / hesap < ON_DEVIR: return None
    return dict(wallet=w, hesap=hesap, ay_getiri=ay["roi"], ay_kz=ay["pnl"], devir=ay["vlm"] / hesap)


def kesif_sec(adaylar, n=KESIF_ADAY):
    """Dolumu incelenecek adaylar: yarısı aylık getiriye, yarısı aylık kâra göre (tekrarsız, en çok n)."""
    a = sorted(adaylar, key=lambda x: -x["ay_getiri"]); b = sorted(adaylar, key=lambda x: -x["ay_kz"])
    out, gor = [], set()
    for x in (y for cift in zip(a, b) for y in cift):
        if x["wallet"] not in gor: gor.add(x["wallet"]); out.append(x)
        if len(out) >= n: break
    return out


# ---------------------------------------------------------------- Scalper DNA (saf)
def _f(d, k, v=0.0):
    try: return float(d.get(k) if d.get(k) is not None else v)
    except (TypeError, ValueError): return v


def kapsam_disi(coin):
    """Spot ('@..', 'A/B') ve HIP-3 ('dex:COIN') coin'leri gölgede kopyalanmaz (fiyatları ana allMids'te yok)."""
    return not coin or coin.startswith("@") or "/" in coin or ":" in coin or coin.startswith("#")


def kendi_likidasyonu(d, wallet=None):
    """Dolum, cüzdanın KENDİ likidasyonu mu? HL 'liquidation' alanını karşı tarafın dolumuna da yazar (likide olan pozisyonu
    karşılayan piyasa yapıcı vb.); bu yüzden liquidatedUser cüzdanın kendisi olmalı. wallet verilmezse her likidasyon sayılır."""
    l = d.get("liquidation")
    if not l: return False
    if wallet is None or not isinstance(l, dict): return True
    return (l.get("liquidatedUser") or "").lower() == wallet.lower()


def turlar(dolumlar, wallet=None):
    """Dolumlardan pozisyon turları (sıfırdan sıfıra). dolumlar: HL dolum sözlükleri (sıra fark etmez).
    Dönüş: (turlar, toplamlar, (ilk_ms, son_ms)). Pencereden önce açılmış pozisyonun turu sayılmaz; K/Z'si toplama girer."""
    f = sorted(dolumlar, key=lambda d: d.get("time") or 0)
    acik, out = {}, []
    top = dict(pnl=0.0, ucret=0.0, notional=0.0, taker=0.0, liq=0, n=0)
    for d in f:
        coin = d.get("coin") or ""
        if coin.startswith("@") or "/" in coin or d.get("dir") in ("Buy", "Sell"): continue          # spot hariç
        px, sz, sp = _f(d, "px"), _f(d, "sz"), _f(d, "startPosition")
        cpnl, fee, crossed, liq = _f(d, "closedPnl"), _f(d, "fee"), bool(d.get("crossed")), 1 if kendi_likidasyonu(d, wallet) else 0
        once = sp; sonra = sp + (sz if d.get("side") == "B" else -sz)
        top["pnl"] += cpnl; top["ucret"] += fee; top["notional"] += px * sz; top["taker"] += px * sz if crossed else 0.0
        top["liq"] += liq; top["n"] += 1
        r = acik.get(coin)
        if r is None and abs(once) < EPS:
            r = acik[coin] = dict(coin=coin, ac=d["time"], maks=0.0, giris_n=0.0, giris_sz=0.0, pnl=0.0, ucret=0.0, n=0, liq=0)
        if r is None: continue
        r["pnl"] += cpnl; r["ucret"] += fee; r["n"] += 1; r["liq"] += liq
        if abs(sonra) > abs(once) and once * sonra >= 0:
            r["giris_n"] += px * sz; r["giris_sz"] += sz
        r["maks"] = max(r["maks"], abs(sonra) if once * sonra >= 0 else abs(once))
        if abs(sonra) < EPS or once * sonra < 0:
            px_g = r["giris_n"] / r["giris_sz"] if r["giris_sz"] else px
            r.update(kapa=d["time"], notional=r["maks"] * px_g); out.append(r); acik.pop(coin)
            if once * sonra < 0:                                                    # yön değişti: yeni tur başlar
                acik[coin] = dict(coin=coin, ac=d["time"], maks=abs(sonra), giris_n=abs(sonra) * px, giris_sz=abs(sonra),
                                  pnl=0.0, ucret=0.0, n=0, liq=0)
    return out, top, ((f[0].get("time") or 0, f[-1].get("time") or 0) if f else (0, 0))


def _pf(v):
    kaz, kay = sum(x for x in v if x > 0), -sum(x for x in v if x < 0)
    return round(kaz / kay, 2) if kay > 0 else (99.0 if kaz > 0 else None)


def dna(dolumlar, hesap, wallet=None):
    """Scalper DNA'sı. 'biz_*' ölçüleri kaynağın brüt hareketinden bizim kopya maliyetimiz düşülerek hesaplanır.
    Kâr ölçüleri YALNIZCA kopyalayabildiğimiz turlardan (ana perp coin'leri) çıkar: gölge HIP-3 (hisse/emtia) turlarını kopyalamaz,
    bu yüzden trader'ın oradaki başarısı bize taşınmaz. hip3_pct tüm turlar içindeki kapsam dışı payıdır."""
    rt, top, (bas, son) = turlar(dolumlar, wallet)
    gun = max((son - bas) / 86_400_000, 0.25)
    rt_tum = [r for r in rt if r.get("notional", 0) > 0]
    rt = [r for r in rt_tum if not kapsam_disi(r["coin"])]
    taker = 100 * top["taker"] / top["notional"] if top["notional"] else 0.0
    temel = dict(tur=len(rt), tur_tum=len(rt_tum), gun=round(gun, 1), taker_pct=round(taker, 1), liq=top["liq"],
                 hip3_pct=round(100 * (len(rt_tum) - len(rt)) / len(rt_tum), 1) if rt_tum else 0.0)
    if len(rt) < 5: return dict(temel, tip="az veri")
    tut = sorted((r["kapa"] - r["ac"]) / 60_000 for r in rt)
    brut = [r["pnl"] / r["notional"] * 1e4 for r in rt]
    net = [(r["pnl"] - r["ucret"]) / r["notional"] * 1e4 for r in rt]
    biz = [b - KOPYA_MALIYET_BPS for b in brut]
    kum = tepe = dd = 0.0
    for r in sorted(rt, key=lambda r: r["kapa"]):
        kum += r["pnl"] - r["ucret"]; tepe = max(tepe, kum); dd = min(dd, kum - tepe)
    say = {}
    for r in rt: say[r["coin"]] = say.get(r["coin"], 0) + 1
    ana = sorted(say.items(), key=lambda kv: -kv[1])
    tur_gun, med = len(rt) / gun, st.median(tut)
    tip = ("piyasa yapıcı" if taker < 35 else "scalper" if med <= 15 and tur_gun >= 8 else "kısa vade" if med <= TUT_MAKS_DK
           else "gün içi" if med <= 24 * 60 else "swing")
    return dict(temel, tip=tip, tur_gun=round(tur_gun, 1), tut_med_dk=round(med, 1),
                dk1_alti_pct=round(100 * sum(1 for x in tut if x < 1) / len(tut), 1),
                net_usd=round(top["pnl"] - top["ucret"], 2), kazanma_pct=round(100 * sum(1 for x in net if x > 0) / len(net), 1),
                pf=_pf(net), brut_med_bps=round(st.median(brut), 1), biz_bps=round(st.mean(biz), 1), biz_pf=_pf(biz),
                biz_kazanma_pct=round(100 * sum(1 for x in biz if x > 0) / len(biz), 1),
                dd_pct=round(100 * dd / hesap, 1) if hesap else None, coinler=[c for c, _ in ana[:4]])


def karar(d):
    """(karar, gerekçe, puan). karar: 'uygun' ya da 'uygun_degil'. Gerekçe '<kısa neden>: <ayrıntı>' biçimindedir (uygulamada
    elenme nedenleri kısa nedene göre sayılır). Puan 0–100: maliyet sonrası PF (40) + tur başı beklenti (30) + düşük düşüş (20) + kanıt (10)."""
    red = lambda g: ("uygun_degil", g, 0.0)
    if d.get("tip") == "az veri" or (d.get("tur") or 0) < EN_AZ_TUR: return red(f"az veri: {d.get('tur', 0)} tur (en az {EN_AZ_TUR})")
    if d["tip"] == "piyasa yapıcı": return red(f"piyasa yapıcı: taker %{d['taker_pct']:.0f}; kâr makas ve iadeden gelir, kopyalanamaz")
    if d["liq"]: return red(f"likidasyon: kendisi {d['liq']} kez likide oldu")
    if (d.get("dk1_alti_pct") or 0) > DK1_ALTI_MAKS:
        return red(f"çok hızlı: turların %{d['dk1_alti_pct']:.0f}'i 1 dakikadan kısa (gecikmeyle kopyalanamaz)")
    if d["tut_med_dk"] > TUT_MAKS_DK: return red(f"uzun tutma: medyan {d['tut_med_dk']:.0f} dk (en çok {TUT_MAKS_DK:.0f})")
    if d["tur_gun"] < TUR_GUN_MIN: return red(f"seyrek: günde {d['tur_gun']} tur (en az {TUR_GUN_MIN:.0f})")
    if d["taker_pct"] < TAKER_MIN: return red(f"düşük taker: %{d['taker_pct']:.0f} (en az %{TAKER_MIN:.0f})")
    if (d.get("hip3_pct") or 0) > HIP3_MAKS: return red(f"HIP-3 ağırlıklı: turların %{d['hip3_pct']:.0f}'i hisse/emtia (kopyalanmaz)")
    if d["biz_bps"] < BIZ_BPS_MIN or (d["biz_pf"] or 0) < BIZ_PF_MIN:
        return red(f"maliyet sonrası zayıf: tur başı {d['biz_bps']:+.1f} bps, PF {d['biz_pf']} (kopya maliyeti {KOPYA_MALIYET_BPS:.0f} bps)")
    if d["dd_pct"] is not None and d["dd_pct"] < -DD_MAKS_PCT: return red(f"yüksek düşüş: %{d['dd_pct']:.0f} (en çok %{DD_MAKS_PCT:.0f})")
    puan = (40 * min(d["biz_pf"], 3.0) / 3.0 + 30 * min(max(d["biz_bps"], 0.0), 50.0) / 50.0
            + 20 * (1 - min(abs(d["dd_pct"] or 0.0), DD_MAKS_PCT) / DD_MAKS_PCT) + 10 * min(d["tur"], 200) / 200)
    return "uygun", f"uygun: maliyet sonrası tur başı {d['biz_bps']:+.1f} bps, PF {d['biz_pf']}, medyan {d['tut_med_dk']:.0f} dk", round(puan, 1)


# ---------------------------------------------------------------- veritabanı ve gölge motoru
class Havuz:
    def __init__(self, db, saat=time.time, fiyat=None):
        """fiyat(coin, alis) → o anki İŞLEM fiyatı (alışta en iyi satış, satışta en iyi alış; emir defterinden). Verilmezse ya da
        yanıt alınamazsa orta fiyat ± kayma kullanılır. Not: HL WebSocket allMids akışı ~10 sn'de bir yenilenir; kısa işlemlerde bu
        bayatlık sonucu bozar, bu yüzden servis her kopya olayında defteri REST ile okur (ağırlık 2)."""
        self.db, self.saat, self.fiyat = db, saat, fiyat
        db.row_factory = sqlite3.Row
        db.executescript(SEMA)
        if self._al("nakit") is None: self._yaz("nakit", BASLANGIC); self._yaz("baslangic_ts", saat()); db.commit()
        self.kaynak = {}                       # (wallet, coin) -> kaynak pozisyon büyüklüğü (son dolumdan)
        self._gorulen, self._gorulen_sira = set(), []          # işlenen dolum kimlikleri (tid; yeniden bağlanmada çift işlemeyi önler)

    def _al(self, k):
        r = self.db.execute("SELECT v FROM sh_durum WHERE k=?", (k,)).fetchone()
        return r[0] if r else None

    def _yaz(self, k, v):
        self.db.execute("INSERT OR REPLACE INTO sh_durum VALUES(?,?)", (k, v))

    def nabiz(self, now=None):
        self._yaz("nabiz", now or self.saat()); self.db.commit()

    def durduruldu(self):
        return bool(self._al("durduruldu"))

    # ------------------------------------------------ keşif sonucu
    def kesif_yaz(self, satirlar, now=None):
        """satirlar: [dict(on_suzgec alanları + dna alanları)]. Kararı verir, en iyi MAKS_TAKIP'i 'takip' yapar. Dönüş: takip listesi."""
        now = now or self.saat()
        for s in satirlar:
            k, g, p = karar(s); s.update(karar=k, gerekce=g, puan=p)
        uygun = sorted((s for s in satirlar if s["karar"] == "uygun"), key=lambda s: -s["puan"])
        for s in uygun[:MAKS_TAKIP]: s["karar"] = "takip"
        self.db.execute("DELETE FROM sh_aday")
        for s in satirlar:
            self.db.execute("INSERT OR REPLACE INTO sh_aday VALUES(" + ",".join("?" * 25) + ")",
                            (s["wallet"], now, s.get("hesap"), round(100 * (s.get("ay_getiri") or 0), 1), s.get("ay_kz"), s.get("tip"),
                             s.get("tur"), s.get("gun"), s.get("tur_gun"), s.get("tut_med_dk"), s.get("dk1_alti_pct"), s.get("taker_pct"),
                             s.get("kazanma_pct"), s.get("pf"), s.get("brut_med_bps"), s.get("biz_bps"), s.get("biz_pf"),
                             s.get("biz_kazanma_pct"), s.get("dd_pct"), s.get("liq"), s.get("hip3_pct"), json.dumps(s.get("coinler") or []),
                             s.get("puan"), s["karar"], s.get("gerekce")))
        self._yaz("son_kesif_ts", now); self._yaz("kesif_aday", len(satirlar)); self.db.commit()
        return [s["wallet"] for s in uygun[:MAKS_TAKIP]]

    def takip_listesi(self):
        return [r[0] for r in self.db.execute("SELECT wallet FROM sh_aday WHERE karar='takip' ORDER BY puan DESC")]

    # ------------------------------------------------ gölge kopya
    def acik(self, wallet, coin):
        return self.db.execute("SELECT * FROM sh_poz WHERE wallet=? AND coin=? AND durum='acik'", (wallet, coin)).fetchone()

    def _px(self, coin, alis, mids, now):
        """(işlem fiyatı, an). Defter okunduysa an, okumadan SONRAKİ zamandır (gecikmeye okuma süresi de girer)."""
        if self.fiyat is not None:
            try:
                p = self.fiyat(coin, alis)
                if p: return float(p), max(now, self.saat())
            except Exception:
                pass
        m = mids.get(coin)
        return (m * (1 + KAYMA if alis else 1 - KAYMA), now) if m else (None, now)

    def _ac(self, wallet, coin, yon, d, giris, now):
        self.db.execute("""INSERT INTO sh_poz(wallet, coin, yon, kaynak_ts, kaynak_px, giris_ts, giris_px, gecikme_ms, tutar)
                           VALUES(?,?,?,?,?,?,?,?,?)""",
                        (wallet, coin, yon, d["time"] / 1000, _f(d, "px"), now, giris, round(now * 1000 - d["time"]), POZ_USD))

    def _kapat(self, p, cikis, now, neden, d=None):
        brut = p["yon"] * (cikis - p["giris_px"]) / p["giris_px"]
        kz = p["tutar"] * brut - p["tutar"] * 2 * TAKER
        kaynak_px = _f(d, "px") if d else None
        kaynak_bps = (p["yon"] * (kaynak_px - p["kaynak_px"]) / p["kaynak_px"] * 1e4) if kaynak_px and p["kaynak_px"] else None
        self.db.execute("""UPDATE sh_poz SET durum='kapandi', kaynak_cikis_ts=?, kaynak_cikis_px=?, cikis_ts=?, cikis_px=?, kz=?, getiri_bps=?,
                           kaynak_bps=?, neden=? WHERE id=?""",
                        (d["time"] / 1000 if d else None, kaynak_px, now, cikis, round(kz, 6), round(kz / p["tutar"] * 1e4, 2),
                         None if kaynak_bps is None else round(kaynak_bps, 2), neden, p["id"]))
        self._yaz("nakit", (self._al("nakit") or BASLANGIC) + kz)
        return kz

    def dolum(self, wallet, d, mids, now=None):
        """Takip edilen cüzdanın CANLI bir dolumunu işler. mids: {coin: orta fiyat}. Dönüş: 'acildi'|'kapandi'|'dondu'|None."""
        now = now or self.saat(); wallet = wallet.lower(); coin = d.get("coin") or ""
        if kapsam_disi(coin) or d.get("dir") in ("Buy", "Sell") or not self._yeni(d): return None
        sz, once = _f(d, "sz"), _f(d, "startPosition")
        sonra = once + (sz if d.get("side") == "B" else -sz)
        self.kaynak[(wallet, coin)] = sonra
        p = self.acik(wallet, coin)
        sonuc = None
        if p is not None and (abs(sonra) < EPS or once * sonra < 0):
            px, t = self._px(coin, p["yon"] < 0, mids, now)
            if px: self._kapat(p, px, t, "kaynak kapattı" if abs(sonra) < EPS else "kaynak yön değiştirdi", d); sonuc = "kapandi"
        acilis = (abs(once) < EPS and abs(sonra) > EPS) or once * sonra < 0
        if acilis and self.acik(wallet, coin) is None and not self.durduruldu() and -GELECEK_TOLERANS_SN <= now - d["time"] / 1000 <= BAYAT_SN:
            yon = 1 if sonra > 0 else -1
            px, t = self._px(coin, yon > 0, mids, now)
            if px: self._ac(wallet, coin, yon, d, px, t); sonuc = "dondu" if sonuc == "kapandi" else "acildi"
        if sonuc: self.db.commit()
        return sonuc

    def _yeni(self, d):
        tid = d.get("tid")
        if tid is None: return True
        if tid in self._gorulen: return False
        self._gorulen.add(tid); self._gorulen_sira.append(tid)
        if len(self._gorulen_sira) > 20_000:
            for t in self._gorulen_sira[:10_000]: self._gorulen.discard(t)
            del self._gorulen_sira[:10_000]
        return True

    def telafi(self, wallet, dolumlar, mids, now=None):
        """Yeniden bağlanınca gelen anlık görüntü (snapshot): bağlantı kopukken kaynak bir kopyamızı KAPATMIŞSA kopyayı şimdiki
        fiyattan kapatır (gecikmenin bedeli bize yazılır). Yeni pozisyon AÇILMAZ (bayat). Dönüş: kapatılan kopya sayısı."""
        now = now or self.saat(); wallet = wallet.lower(); n = 0
        for d in dolumlar: self._yeni(d)                      # anlık görüntüdeki dolumlar bir daha işlenmesin
        for p in self.db.execute("SELECT * FROM sh_poz WHERE wallet=? AND durum='acik'", (wallet,)).fetchall():
            son = None
            for d in sorted((d for d in dolumlar if d.get("coin") == p["coin"] and (d.get("time") or 0) / 1000 > p["kaynak_ts"]),
                            key=lambda d: d.get("time") or 0):
                once = _f(d, "startPosition"); sonra = once + (_f(d, "sz") if d.get("side") == "B" else -_f(d, "sz"))
                if abs(sonra) < EPS or once * sonra < 0: son = d; break
            if son is None: continue
            px, t = self._px(p["coin"], p["yon"] < 0, mids, now)
            if px: self._kapat(p, px, t, "kaynak kapattı (bağlantı kopukken)", son); n += 1
        if n: self.db.commit()
        return n

    def zaman_asimi(self, mids, now=None):
        """MAKS_SURE_SN'den uzun açık kalan kopyaları (kaçırılmış kapanış güvencesi) o anki fiyattan kapatır."""
        now = now or self.saat(); n = 0
        for p in self.db.execute("SELECT * FROM sh_poz WHERE durum='acik' AND giris_ts < ?", (now - MAKS_SURE_SN,)).fetchall():
            px, t = self._px(p["coin"], p["yon"] < 0, mids, now)
            if px: self._kapat(p, px, t, "süre aşımı"); n += 1
        if n: self.db.commit()
        return n

    def takipten_cikan(self, takip, mids, now=None):
        """Takip listesinden çıkan cüzdanların açık kopyalarını kapatır (artık dolumları izlenmeyecek)."""
        now = now or self.saat(); n = 0; t = set(takip)
        for p in self.db.execute("SELECT * FROM sh_poz WHERE durum='acik'").fetchall():
            if p["wallet"] in t: continue
            px, an = self._px(p["coin"], p["yon"] < 0, mids, now)
            if px: self._kapat(p, px, an, "takipten çıktı"); n += 1
        if n: self.db.commit()
        return n


def mesaj_isle(havuz, m, mids, now=None):
    """WebSocket mesajı: allMids → fiyatlar; userFills (anlık görüntü HARİÇ) → dolum. Dönüş: işlenen olay sayısı."""
    ch, d = m.get("channel"), m.get("data") or {}
    if ch == "allMids":
        for k, v in (d.get("mids") or {}).items():
            try: mids[k] = float(v)
            except (TypeError, ValueError): pass
        return 0
    if ch == "userFills" and not d.get("isSnapshot"):
        w = (d.get("user") or "").lower(); n = 0
        for f in d.get("fills") or []:
            if havuz.dolum(w, f, mids, now): n += 1
        return n
    return 0


# ---------------------------------------------------------------- özet (sunucu; salt okunur bağlantı)
def _istat(rows):
    k = [r for r in rows if r["kz"] is not None]
    if not k: return dict(islem=0, kazanma_pct=None, pf=None, ort_bps=None, kaynak_ort_bps=None, verim_pct=None, gecikme_ms=None, kz=0.0)
    bps = [r["getiri_bps"] for r in k]; kb = [r["kaynak_bps"] for r in k if r["kaynak_bps"] is not None]
    gec = sorted(r["gecikme_ms"] for r in k if r["gecikme_ms"] is not None)
    ort, kort = st.mean(bps), (st.mean(kb) if kb else None)
    return dict(islem=len(k), kazanma_pct=round(100 * sum(1 for x in bps if x > 0) / len(bps), 1), pf=_pf(bps), ort_bps=round(ort, 1),
                kaynak_ort_bps=None if kort is None else round(kort, 1),
                verim_pct=round(100 * ort / kort) if kort and kort > 0 else None,
                gecikme_ms=gec[len(gec) // 2] if gec else None, kz=round(sum(r["kz"] for r in k), 2))


def ozet(c, now=None, sessiz_sn=180):
    """Sunucu için havuz özeti. c: salt okunur bağlantı ya da veritabanı yolu. Tablo yoksa None."""
    now = now or time.time()
    kapat = False
    if isinstance(c, str):
        if not os.path.exists(c): return None
        c = sqlite3.connect(f"file:{c}?mode=ro", uri=True, timeout=5); kapat = True
    c.row_factory = sqlite3.Row
    try:
        try:
            dur = {r["k"]: r["v"] for r in c.execute("SELECT k, v FROM sh_durum")}
            aday = [dict(r) for r in c.execute("SELECT * FROM sh_aday ORDER BY (karar='takip') DESC, puan DESC, biz_bps DESC")]
            poz = [dict(r) for r in c.execute("SELECT * FROM sh_poz ORDER BY id")]
        except sqlite3.OperationalError:
            return None
    finally:
        if kapat: c.close()
    if "nakit" not in dur: return None
    kapali = [p for p in poz if p["durum"] == "kapandi"]
    acik = [p for p in poz if p["durum"] == "acik"]
    nabiz = dur.get("nabiz")
    durum = ("durduruldu" if dur.get("durduruldu") else "baglanti_yok" if not nabiz or now - nabiz > sessiz_sn else "calisiyor")
    takip, poz_cuzdan = [], list(dict.fromkeys(p["wallet"] for p in poz))
    adaylar = {a["wallet"]: a for a in aday}
    sira = [a for a in aday if a["karar"] == "takip" or a["wallet"] in poz_cuzdan]
    sira += [dict(wallet=w, karar="eski", coinler="[]") for w in poz_cuzdan if w not in adaylar]   # son keşifte listede olmayanlar
    for a in sira:
        a = dict({k: None for k in ("tip", "tut_med_dk", "tur_gun", "taker_pct", "biz_bps", "biz_pf", "kazanma_pct", "dd_pct", "puan",
                                    "hesap")}, **a)
        rows = [p for p in kapali if p["wallet"] == a["wallet"]]
        i = _istat(rows)
        yargi = ("veri az" if i["islem"] < EN_AZ_KANIT else "kopya kârlı" if (i["pf"] or 0) >= 1.2 and i["ort_bps"] > 0
                 else "kopya zararda" if i["ort_bps"] < 0 else "belirsiz")
        takip.append(dict(wallet=a["wallet"], karar=a["karar"], tip=a["tip"], tut_med_dk=a["tut_med_dk"], tur_gun=a["tur_gun"],
                          taker_pct=a["taker_pct"], dna_biz_bps=a["biz_bps"], dna_biz_pf=a["biz_pf"], dna_kazanma_pct=a["kazanma_pct"],
                          dd_pct=a["dd_pct"], puan=a["puan"], coinler=json.loads(a["coinler"] or "[]"), hesap=a["hesap"],
                          acik=sum(1 for p in acik if p["wallet"] == a["wallet"]), yargi=yargi, **i))
    kum, egri = 0.0, []
    for p in sorted(kapali, key=lambda p: p["cikis_ts"] or 0):
        kum += p["kz"] or 0.0; egri.append([round(p["cikis_ts"]), round(kum, 2)])
    if len(egri) > 120: egri = egri[:: math.ceil(len(egri) / 120)] + [egri[-1]]
    say = {}
    for a in aday: say[a["karar"]] = say.get(a["karar"], 0) + 1
    elenen = {}
    for a in aday:
        if a["karar"] == "uygun_degil":
            neden = (a["gerekce"] or "?").split(":")[0]; elenen[neden] = elenen.get(neden, 0) + 1
    genel = _istat(kapali)
    return dict(durum=durum, nabiz=nabiz, baslangic=BASLANGIC, nakit=round(dur["nakit"], 2), toplam_kz=round(dur["nakit"] - BASLANGIC, 2),
                acik=len(acik), son_kesif_ts=dur.get("son_kesif_ts"), kesif_aday=int(dur.get("kesif_aday") or 0),
                takip_sayisi=say.get("takip", 0), uygun_sayisi=say.get("uygun", 0) + say.get("takip", 0), elenen=say.get("uygun_degil", 0),
                elenme_nedenleri=sorted(([k, v] for k, v in elenen.items()), key=lambda kv: -kv[1])[:5],
                takip=takip, egri=egri, kurallar=KURALLAR, **{f"genel_{k}": v for k, v in genel.items()})
