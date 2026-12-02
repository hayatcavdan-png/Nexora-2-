"""Ana ekran · Canlı Komuta ve Haftanın nabzı (5.37 · 01.12.2026, sahip onaylı tasarım 2). SALT OKUNUR.

Tek istekte: bugünün gerçekleşen K/Z'si (tüm paper hesaplar), üst üste artı gün serisi, günlük zarar sınırına uzaklık,
motor halkaları (Solana, Hyperliquid, BTC), son hareketler akışı, NEXO'nun kural tabanlı canlı yorumu, son 7 günün
gerçekleşen K/Z'si, haftanın en iyi işlemi / trader'ı / dikkat isteyen açık pozisyon ve bugünün sinyal hunisi.

Tanımlar (dürüstlük):
  - 'K/Z' = GERÇEKLEŞEN (kapanan işlemler; Solana'da alım ağ ücreti düşülür). Açık pozisyonların şu anki K/Z'si ayrıca verilir.
  - Gün sınırı Türkiye saatiyle (UTC+3).
  - Sinyal hunisi yalnızca Solana kopya motorunun bugünkü alım sinyalleridir; 'yalnızca izlenen' cüzdanlar sayılmaz.
Üye görünümünde yalnızca üyenin kendi Solana hesabı kullanılır ve cüzdan adresleri takma adla gösterilir."""
import os, sqlite3, time
from bisect import bisect_right

from nexora.panel import NABIZ_SURE

TZ_SN = 3 * 3600
GUN_ADI = ("Pt", "Sa", "Ça", "Pe", "Cu", "Ct", "Pz")
ERKEN_RED = ("token ", "likidite", "fiyat etkisi", "al-sat kaybı", "geri satış teklifi", "teklif tutarsız", "alış teklifi yok",
             "sinyal bayat", "model olasılığı")
IZLENEN = "cüzdan yalnızca izleniyor"


def gun_bas(ts):
    """ts'nin Türkiye saatine göre gün başlangıcı (UTC zaman damgası)."""
    return (ts + TZ_SN) // 86400 * 86400 - TZ_SN


def _ro(yol):
    if not yol or not os.path.exists(yol): return None
    c = sqlite3.connect(f"file:{yol}?mode=ro", uri=True, timeout=5); c.row_factory = sqlite3.Row
    return c


def _q(c, sql, a=()):
    try: return [dict(r) for r in c.execute(sql, a)]
    except sqlite3.OperationalError as e:
        if "no such table:" not in str(e): raise
        return []


def _oku(okuyucu, *args):
    try:
        return okuyucu(*args)
    except (OSError, sqlite3.Error, ValueError) as e:
        print(f"[komuta okuma hatası] {okuyucu.__name__} {type(e).__name__}", flush=True)
        return None


def _kisa(x):
    return x[:4] + "…" + x[-4:] if x and len(x) > 10 else (x or "")


# ---------------------------------------------------------------- hesap okuyucular
def _paper(yol, bas, now):
    """Solana (ya da SMA100 trend) paper defteri. Dönüş: dict(gunluk {gun_bas: kz}, acik_kz, olaylar, islemler, acik, ...)."""
    c = _ro(yol)
    if c is None: return None
    try:
        tr = _q(c, "SELECT ts, wallet, token, side, pnl, fee, decision, reason FROM trades WHERE ts >= ? ORDER BY id", (bas,))
        poz = _q(c, "SELECT token, qty, cost, last_price, wallet FROM positions")
        st = {r["k"]: r["v"] for r in _q(c, "SELECT k, v FROM state")}
        iz = _q(c, "SELECT token, wallet, cost, pnl, closed_ts FROM pos_iz WHERE status='closed' AND closed_ts >= ?", (bas,))
        tum = _q(c, "SELECT ts, side, pnl, fee FROM trades WHERE decision='KOPYALANDI' ORDER BY id")    # değer eğrisi için
    finally:
        c.close()
    gunluk = {}
    for t in tr:
        if t["decision"] != "KOPYALANDI": continue
        g = gun_bas(t["ts"])
        gunluk[g] = gunluk.get(g, 0.0) + ((t["pnl"] or 0.0) if t["side"] == "sell" else -(t["fee"] or 0.0))
    acik = [dict(token=p["token"], wallet=p["wallet"], pct=((p["qty"] or 0) * (p["last_price"] or 0) / p["cost"] - 1) * 100 if p["cost"] else 0.0,
                 kz=(p["qty"] or 0) * (p["last_price"] or 0) - (p["cost"] or 0), deger=(p["qty"] or 0) * (p["last_price"] or 0)) for p in poz]
    kapanan = [dict(token=r["token"], wallet=r["wallet"], ts=r["closed_ts"], pct=(r["pnl"] or 0) / r["cost"] * 100 if r["cost"] else 0.0,
                    kz=r["pnl"] or 0.0) for r in iz]
    olay = [(t["ts"], (t["pnl"] or 0.0) if t["side"] == "sell" else -(t["fee"] or 0.0)) for t in tum]
    return dict(gunluk=gunluk, acik=acik, kapanan=kapanan, islemler=[t for t in tr if t["decision"] == "KOPYALANDI"],
                sinyaller=[t for t in tr if t["side"] == "buy"], st=st, olay=olay)


def _hl(yol, bas):
    c = _ro(yol)
    if c is None: return None
    try:
        poz = _q(c, "SELECT * FROM hlp_poz WHERE durum='acik' OR kapanis_ts >= ? OR acilis_ts >= ? ORDER BY id", (bas, bas))
        kopya = len(_q(c, "SELECT wallet FROM hl_kadro WHERE durum='kopya'"))
        nakit = next((r["v"] for r in _q(c, "SELECT v FROM hlp_durum WHERE k='nakit'")), None)
        olcum_ts = next((r["v"] for r in _q(c, "SELECT v FROM hlp_durum WHERE k='olcum_ts'")), None)
        kapali = _q(c, "SELECT kapanis_ts, pnl FROM hlp_poz WHERE durum='kapandi' AND kapanis_ts IS NOT NULL")
        say = lambda sql: next(iter(_q(c, sql)), {}).get("n")
        lab = dict(analiz=say("SELECT COUNT(*) n FROM hl_dna WHERE puan IS NOT NULL"),
                   kopyalanabilir=say("SELECT COUNT(*) n FROM hl_dna WHERE karar='kopyalanabilir'"),
                   deneniyor=say("SELECT COUNT(*) n FROM hl_kadro WHERE durum='deneniyor'"),
                   kopya=say("SELECT COUNT(*) n FROM hl_kadro WHERE durum='kopya'"),
                   takip=say("SELECT COUNT(DISTINCT wallet) n FROM hl_sinyal WHERE giris_ts >= strftime('%s','now') - 86400"))
        hareket = _q(c, """SELECT s.wallet, s.coin, s.yon, s.giris_ts, d.puan FROM hl_sinyal s LEFT JOIN hl_dna d ON d.wallet = s.wallet
                           ORDER BY s.giris_ts DESC LIMIT 3""")
        if not hareket: hareket = _q(c, "SELECT wallet, coin, yon, giris_ts, NULL AS puan FROM hl_sinyal ORDER BY giris_ts DESC LIMIT 3")
    finally:
        c.close()
    gunluk = {}
    for p in poz:
        if p["durum"] == "kapandi" and p["kapanis_ts"]:
            g = gun_bas(p["kapanis_ts"]); gunluk[g] = gunluk.get(g, 0.0) + (p["pnl"] or 0.0)
    pct = lambda p, k: k / p["teminat"] * 100 if p["teminat"] else 0.0
    varlik = None if nakit is None else nakit + sum((p["teminat"] or 0) + (p["anlik_pnl"] or 0) for p in poz if p["durum"] == "acik")
    return dict(gunluk=gunluk, kopya=kopya, varlik=varlik, lab=lab, veri_ts=olcum_ts, kapali=[(r["kapanis_ts"], r["pnl"] or 0.0) for r in kapali],
                hareketler=[dict(wallet=_kisa(r["wallet"]), coin=r["coin"], yon="LONG" if (r["yon"] or 0) > 0 else "SHORT", ts=r["giris_ts"],
                                 puan=r["puan"]) for r in hareket],
                acik=[dict(token=p["coin"], wallet=p["wallet"], kz=p["anlik_pnl"] or 0.0, pct=pct(p, p["anlik_pnl"] or 0.0),
                           yon=p["yon"]) for p in poz if p["durum"] == "acik"],
                kapanan=[dict(token=p["coin"], wallet=p["wallet"], ts=p["kapanis_ts"], kz=p["pnl"] or 0.0, pct=pct(p, p["pnl"] or 0.0),
                              yon=p["yon"]) for p in poz if p["durum"] == "kapandi" and p["kapanis_ts"] and p["kapanis_ts"] >= bas],
                olaylar=[p for p in poz if p["acilis_ts"] >= bas or (p["kapanis_ts"] or 0) >= bas])


def _v2(yol, bas):
    c = _ro(yol)
    if c is None: return None
    try:
        isl = _q(c, "SELECT * FROM v2_islem WHERE ts >= ? ORDER BY id", (bas,))
        gun = _q(c, "SELECT * FROM v2_gun ORDER BY gun DESC LIMIT 1")
        tum_gun = _q(c, "SELECT ts, varlik FROM v2_gun ORDER BY gun")
        st = {r["k"]: float(r["v"]) for r in _q(c, "SELECT k, v FROM v2_durum")}
    finally:
        c.close()
    gunluk = {}
    for x in isl:
        if x["yon"] == "sat" and x["kz"] is not None:
            g = gun_bas(x["ts"]); gunluk[g] = gunluk.get(g, 0.0) + x["kz"]
    son = gun[0] if gun else None
    acik_kz = (st.get("adet", 0) * son["fiyat"] - st.get("maliyet", 0)) if son and st.get("adet") else 0.0
    return dict(gunluk=gunluk, islemler=isl, son=son, acik_kz=acik_kz, egri=[(r["ts"], r["varlik"]) for r in tum_gun])


# ---------------------------------------------------------------- birleşik özet
def ozet(paper_yol, hl_yol=None, v2_yol=None, btc=None, now=None, sembol_bul=None, uye=False, gunluk_limit=None, maks_poz=None,
         trend_yol=None, uye_bot=None):
    """btc: server'ın hazırladığı ana BTC motoru özeti dict(ana, maruziyet, kz_pct, tut_pct, durum) ya da None.
    sembol_bul(mints) -> {mint: sembol}; uye=True: yalnızca Solana, cüzdanlar takma adla."""
    now = now or time.time()
    bugun = gun_bas(now); hafta_bas = bugun - 6 * 86400
    gecmis_bas = hafta_bas - 30 * 86400
    s = _oku(_paper, paper_yol, gecmis_bas, now) or dict(gunluk={}, acik=[], kapanan=[], islemler=[], sinyaller=[], st={})
    h = None if uye else _oku(_hl, hl_yol, gecmis_bas)
    btc = dict(btc) if btc and not uye else None
    trend = _oku(_paper, trend_yol, gecmis_bas, now) if btc and btc.get("varlik") is not None and btc.get("ana") == "sma100" else None
    b = _oku(_v2, v2_yol, gecmis_bas) if btc and btc.get("ana") == "v2" else None
    if b and b["son"]:
        btc["varlik"] = b["son"]["varlik"]
        btc["veri_ts"] = b["son"]["ts"]
    adlar = {}
    if sembol_bul:
        try: adlar = sembol_bul([x["token"] for x in s["acik"] + s["kapanan"] + s["islemler"]]) or {}
        except Exception: adlar = {}
    ad = lambda m: adlar.get(m) or _kisa(m)
    if uye:
        from nexora.uye_ekran import takma_ad
        kim = takma_ad
    else:
        kim = _kisa

    gunler_ = {}
    for kaynak in (s, h, b, trend):
        for g, v in ((kaynak or {}).get("gunluk") or {}).items(): gunler_[g] = gunler_.get(g, 0.0) + v
    sol_var = "cash" in s["st"]
    hl_var = h is not None and h["varlik"] is not None
    hesap_bugun = dict(solana=round(s["gunluk"].get(bugun, 0.0), 4)) if sol_var else {}
    if hl_var: hesap_bugun["hl"] = round(h["gunluk"].get(bugun, 0.0), 4)
    if b is not None: hesap_bugun["btc"] = round(b["gunluk"].get(bugun, 0.0), 4)
    if trend is not None: hesap_bugun["btc"] = round(trend["gunluk"].get(bugun, 0.0), 4)
    bugun_kz = round(sum(hesap_bugun.values()), 4) if hesap_bugun else None
    acik_kz = (sum(x["kz"] for x in s["acik"]) + sum(x["kz"] for x in (h or {}).get("acik", []))
               + ((b or {}).get("acik_kz") or 0.0) + sum(x["kz"] for x in (trend or {}).get("acik", [])))

    seri, g = 0, bugun if gunler_.get(bugun, 0.0) > 0 else bugun - 86400     # bugün henüz artı değilse dünden say
    while gunler_.get(g, 0.0) > 0 and seri < 60: seri += 1; g -= 86400

    zs = None                                                 # günlük zarar sınırına uzaklık (Solana motorunun kendi kuralı)
    try:
        ds, nakit = float(s["st"].get("day_start")), float(s["st"].get("cash"))
    except (TypeError, ValueError):
        ds = nakit = None
    if ds and ds > 0 and gunluk_limit and s["st"].get("day") == time.strftime("%Y-%m-%d", time.localtime(now)):
        eq = nakit + sum(x["deger"] for x in s["acik"])
        kayip = max(0.0, (ds - eq) / ds)
        kullanilan = min(1.0, kayip / gunluk_limit)
        zs = dict(limit_pct=round(100 * gunluk_limit, 2), kayip_pct=round(100 * kayip, 2), uzaklik_pct=round(100 * (1 - kullanilan)))

    durdu = s["st"].get("kill") == "1"
    try: sol_varlik = round(float(s["st"].get("cash")) + sum(x["deger"] for x in s["acik"]), 4)
    except (TypeError, ValueError): sol_varlik = None
    sol_ts = float(s["st"]["takip_nabiz"]) if s["st"].get("takip_nabiz") else None
    def olcum_durumu(ts, esik):
        return "ölçüm yok" if ts is None else "veri eski" if not 0 <= now - ts <= esik else "çalışıyor"
    sol_durum = "durduruldu" if durdu or uye_bot is False else olcum_durumu(sol_ts, NABIZ_SURE)
    motorlar = [dict(kod="solana", ad="Solana", acik=len(s["acik"]) if sol_var else None, kapasite=maks_poz,
                     bugun=hesap_bugun.get("solana"), varlik=sol_varlik, veri_ts=sol_ts, durum=sol_durum)]
    if h is not None:
        from nexora.hl_paper import MAKS_POZ, acik_mi
        hl_durum = olcum_durumu(h["veri_ts"], 5 * int(os.getenv("HL_TUR_SN", "75"))) if acik_mi() else "kapalı"
        motorlar.append(dict(kod="hl", ad="Hyperliquid", acik=len(h["acik"]) if hl_var else None, kapasite=MAKS_POZ,
                             bugun=hesap_bugun.get("hl"), kopya=h["kopya"], veri_ts=h["veri_ts"],
                             varlik=round(h["varlik"], 4) if hl_var else None, durum=hl_durum))
    if btc:
        durum = btc.get("durum") or ("kapalı" if btc.get("etkin") is False else olcum_durumu(btc.get("veri_ts"), 30 * 3600))
        motorlar.append(dict(btc, kod="btc", ad="BTC rejim" if btc.get("ana") == "v2" else "BTC trend",
                             bugun=hesap_bugun.get("btc"), durum=durum))

    # akış: son hareketler (en yeni 6)
    akis = []
    for t in s["islemler"][-12:]:
        akis.append(dict(ts=t["ts"], hesap="SOL", metin=f"{ad(t['token'])} " + ("satıldı" if t["side"] == "sell" else "alındı"),
                         kz=round(t["pnl"], 4) if t["side"] == "sell" and t["pnl"] is not None else None))
    for p in (h or {}).get("olaylar", [])[-12:]:
        yon = "long" if p["yon"] > 0 else "short"
        if p["durum"] == "kapandi" and p["kapanis_ts"]:
            akis.append(dict(ts=p["kapanis_ts"], hesap="HL", metin=f"{p['coin']} {yon} kapandı",
                             pct=round(p["pnl"] / p["teminat"] * 100, 2) if p["teminat"] else None, kz=round(p["pnl"] or 0, 4)))
        akis.append(dict(ts=p["acilis_ts"], hesap="HL", metin=f"{p['coin']} {yon} açıldı", kz=None))
    for x in (b or {}).get("islemler", [])[-6:]:
        akis.append(dict(ts=x["ts"], hesap="BTC", metin=("BTC alındı" if x["yon"] == "al" else "BTC satıldı") + f" · {x['usd']:.2f}$",
                         kz=round(x["kz"], 4) if x["kz"] is not None else None))
    for t in (trend or {}).get("islemler", [])[-6:]:
        akis.append(dict(ts=t["ts"], hesap="BTC", metin="BTC satıldı" if t["side"] == "sell" else "BTC alındı",
                         kz=round(t["pnl"], 4) if t["side"] == "sell" and t["pnl"] is not None else None))
    if b and b.get("son"):
        bs = b["son"]
        akis.append(dict(ts=bs["ts"], hesap="BTC", metin=f"Maruziyet %{round(100 * (bs['sonra'] or 0))}" +
                         (" korundu" if bs["karar"] == "bekle" else " ayarlandı"), kz=None))
    akis = sorted(akis, key=lambda a: -a["ts"])[:6]

    # haftanın nabzı
    gunler = []
    for i in range(7):
        g = hafta_bas + i * 86400
        gunler.append(dict(gun="Bugün" if g == bugun else GUN_ADI[time.gmtime(g + TZ_SN).tm_wday], ts=g, kz=round(gunler_.get(g, 0.0), 4)))
    kap = [dict(x, hesap="SOL", ad=ad(x["token"])) for x in s["kapanan"] if x["ts"] >= hafta_bas] + \
          [dict(x, hesap="HL", ad=x["token"]) for x in (h or {}).get("kapanan", []) if x["ts"] >= hafta_bas]
    en_iyi = max(kap, key=lambda x: x["pct"], default=None)
    tr = {}
    for x in kap: tr.setdefault((x["hesap"], x["wallet"]), []).append(x["kz"])
    ti = max(tr.items(), key=lambda kv: sum(kv[1]), default=None)
    acik_tum = [dict(x, hesap="SOL", ad=ad(x["token"])) for x in s["acik"]] + [dict(x, hesap="HL", ad=x["token"]) for x in (h or {}).get("acik", [])]
    dikkat = min(acik_tum, key=lambda x: x["pct"], default=None)
    hafta = dict(gunler=gunler, toplam=round(sum(x["kz"] for x in gunler), 4), arti_gun=sum(1 for x in gunler if x["kz"] > 0),
                 en_iyi_islem=None if en_iyi is None else dict(ad=en_iyi["ad"], hesap=en_iyi["hesap"], pct=round(en_iyi["pct"], 2)),
                 en_iyi_trader=None if not ti or sum(ti[1]) <= 0 else dict(ad=kim(ti[0][1]), hesap=ti[0][0], kz=round(sum(ti[1]), 4),
                                                                           islem=len(ti[1])),
                 dikkat=None if dikkat is None or dikkat["pct"] >= 0 else dict(ad=dikkat["ad"], hesap=dikkat["hesap"], pct=round(dikkat["pct"], 2)))

    sin = [t for t in s["sinyaller"] if t["ts"] >= bugun and (t["reason"] or "") != IZLENEN]
    erken = sum(1 for t in sin if t["decision"] != "KOPYALANDI" and (t["reason"] or "").startswith(ERKEN_RED))
    huni = dict(gelen=len(sin), guvenlik=len(sin) - erken, kopyalanan=sum(1 for t in sin if t["decision"] == "KOPYALANDI")) if sol_var else None

    toplam = deger_serisi(s, h, b, sol_varlik, now, trend, (btc or {}).get("varlik"))
    toplam["eksik"] = [kod for kod in ("solana", "hl", "btc") if kod not in hesap_bugun and (not uye or kod == "solana")]
    return dict(ts=now, uye=uye, bugun=dict(kz=bugun_kz, acik_kz=round(acik_kz, 4) if hesap_bugun else None, hesaplar=hesap_bugun), seri=seri, toplam=toplam,
                hl_radar=None if h is None else dict(h["lab"], hareketler=h["hareketler"],
                                                    varlik=None if h["varlik"] is None else round(h["varlik"], 2), acik=len(h["acik"])),
                zarar_siniri=zs, motorlar=motorlar, calisan=sum(1 for m in motorlar if m["durum"] == "çalışıyor"),
                akis=akis, nexo=nexo_yorum(bugun_kz, seri, motorlar, akis, zs, durdu), hafta=hafta, huni=huni)


ARALIKLAR = {"1G": (86400, 3600), "7G": (7 * 86400, 6 * 3600), "30G": (30 * 86400, 86400)}


def deger_serisi(s, h, b, sol_varlik, now, trend=None, btc_varlik=None):
    """Tüm paper hesapların toplam değer eğrisi (5.38 ana sayfa grafiği). Geçmiş noktalar gerçekleşen K/Z'den geriye doğru
    hesaplanır (değer(t) = şimdiki değer − t'den sonra gerçekleşenler − şimdiki açık K/Z); son nokta şimdiki toplam değerdir.
    BTC rejim hesabı günlük değerlerinden. Dönüş: dict(deger, seriler={aralık: [[ts, değer], ...]})."""
    def seri(kaynak, alan, varlik):
        if varlik is None: return lambda t: 0.0
        acik = sum(x["kz"] for x in kaynak.get("acik", []))
        zaman, birikim = [], [0.0]
        for ts, v in sorted(kaynak.get(alan, [])):
            zaman.append(ts)
            birikim.append(birikim[-1] + v)
        return lambda t: varlik if t >= now else varlik - (birikim[-1] - birikim[bisect_right(zaman, t)]) - acik
    hv = (h or {}).get("varlik")
    sol = seri(s, "olay", sol_varlik)
    hlv = seri(h or {}, "kapali", hv)
    btct = seri(trend or {}, "olay", btc_varlik)
    e = (b or {}).get("egri") or []
    btc_zaman = [ts for ts, _ in e]
    def btc(t):
        if t >= now: return btc_varlik or 0.0
        if b is None: return btct(t) if trend is not None else 0.0
        i = bisect_right(btc_zaman, t)
        return e[i - 1][1] if i else 0.0
    if sol_varlik is None and hv is None and btc_varlik is None:
        return dict(deger=None, seriler={})
    toplam = round(sol(now) + hlv(now) + btc(now), 2)
    seriler = {}
    for ad, (sure, adim) in ARALIKLAR.items():
        noktalar = [now - sure + i * adim for i in range(int(sure // adim))] + [now]
        seriler[ad] = [[round(t), round(sol(t) + hlv(t) + btc(t), 4)] for t in noktalar]
    # Panelde her motorun kendi paper eğrisi gösterilir. BTC v2'nin ilk ölçümünden önce nokta üretilmez.
    gruplar = {}
    sure, adim = ARALIKLAR["1G"]
    gun = [now - sure + i * adim for i in range(int(sure // adim))] + [now]
    for kod, varlik, oku in (("solana", sol_varlik, sol), ("hl", hv, hlv), ("btc", btc_varlik, btc)):
        if varlik is None: continue
        if kod == "btc" and b is None and trend is None: continue
        gruplar[kod] = [[round(t), round(oku(t), 4)] for t in gun
                       if kod != "btc" or b is None or t >= now or (btc_zaman and t >= btc_zaman[0])]
    return dict(deger=toplam, seriler=seriler, gruplar=gruplar)


def nexo_yorum(kz, seri, motorlar, akis, zs, durdu):
    """NEXO'nun kural tabanlı canlı yorumu: dict(metin, ifade, poz). İfade adları uygulamadaki NexoIfade ile aynı."""
    if durdu:
        return dict(metin="Acil durdurma açık: yeni alım yapmıyorum. Açık pozisyonlar yerinde, başlatınca nöbete dönerim.",
                    ifade="UYKU", poz="SERBEST")
    if kz is None:
        return dict(metin="Paper hesap ölçümü bekleniyor.", ifade="GULUS", poz="SELAM")
    p = []
    if kz > 0: p.append(f"Bugün +{kz:.2f}$ öndeyiz!")
    elif kz < 0: p.append(f"Bugün {kz:.2f}$ gerideyiz; risk sınırları devrede.")
    else: p.append("Bugün henüz kapanan işlem yok; sinyalleri tartıyorum.")
    son = next((a for a in akis if a.get("kz") is not None and a["hesap"] in ("HL", "SOL")), None)
    if son: p.append(f"Son kapanış: {son['metin']} ({'+' if son['kz'] >= 0 else ''}{son['kz']:.2f}$).")
    btc = next((m for m in motorlar if m["kod"] == "btc"), None)
    if btc and btc.get("maruziyet") is not None:
        p.append(f"BTC'de %{round(100 * btc['maruziyet'])} içerideyim." if btc["maruziyet"] > 0 else "BTC'de nakitteyim, trend zayıf.")
    if seri >= 2: p.append(f"{seri} gündür üst üste artıdayız.")
    if zs and zs["uzaklik_pct"] < 40: p.append(f"Günlük zarar sınırına yaklaştık (%{zs['uzaklik_pct']} pay kaldı), temkinliyim.")
    ifade = "SEVINC" if kz > 0 else ("ENDISE" if kz < 0 or (zs and zs["uzaklik_pct"] < 40) else "GULUS")
    return dict(metin=" ".join(p), ifade=ifade, poz="SEVINC" if kz > 0 else "SELAM")
