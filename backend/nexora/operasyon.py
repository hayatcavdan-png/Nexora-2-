"""NEXORA AI 6.0 · Yönetici Operasyon Merkezi ve işlem grubu verileri (02.12.2026). SALT OKUNUR.

Üç bağımsız PAPER işlem grubu: Solana (kopya), Hyperliquid (trader kopya), BTC (rejim motoru v2). Her grup için:
tahsis edilen sermaye, kullanılabilir nakit, portföy değeri, gerçekleşen/gerçekleşmemiş K/Z, günlük/haftalık/aylık değişim,
açık/kapanan pozisyon, başarı oranı, risk seviyesi, bot durumu, sinyal sayısı, takip edilen trader, veri güncelliği.

Dürüstlük kuralları:
  - Her sayı bir veritabanı kaydından ya da gerçek ölçümden gelir. Veri yoksa alan None döner (uygulama "—" gösterir).
  - Dönem değişimi = portföy değerindeki değişim (gerçekleşen + şimdiki açık K/Z). Geçmiş değer gerçekleşen olaylardan
    geriye doğru hesaplanır (Solana, HL); BTC'de günlük karar kayıtlarındaki değerden.
  - Risk skoru 0–100, yalnızca ölçülen bileşenlerden; formül 'risk.aciklama'da yazılıdır.
  - BTC piyasa fiyatı ile BTC grubunun portföy değeri ayrı alanlardır (fiyat yalnızca eldeki BTC'yi değerlemek için kullanılır)."""
import bisect, os, shutil, sqlite3, time

from nexora import komuta as K

SEVIYELER = ((35, "dusuk"), (60, "orta"), (80, "yuksek"), (1e9, "kritik"))
SEVIYE_AD = dict(dusuk="Düşük", orta="Orta", yuksek="Yüksek", kritik="Kritik")
NABIZ_SN = 900              # Solana takip servisi bu kadar sessizse "bağlantı yok"
HL_SESSIZ_SN = 1800         # HL ölçüm veritabanı bu kadar yazılmadıysa "bağlantı yok"
BTC_SESSIZ_SN = 36 * 3600   # BTC motoru günde bir karar verir; 36 saat karar yoksa "bağlantı yok"
ARALIKLAR = {"1G": (86400, 3600), "7G": (7 * 86400, 6 * 3600), "30G": (30 * 86400, 86400), "90G": (90 * 86400, 2 * 86400)}


def seviye(skor):
    if skor is None: return None
    return next(ad for sinir, ad in SEVIYELER if skor < sinir)


def _yuvarla(x, n=4):
    return None if x is None else round(x, n)


# ---------------------------------------------------------------- değer eğrisi
class Egri:
    """deger(t): t anındaki portföy değeri. olaylar = [(ts, gerçekleşen K/Z)], simdi = şimdiki değer, acik = şimdiki açık K/Z.
    t < now için: simdi − (t'den sonra gerçekleşenler) − acik. Önek toplamlarıyla O(log n)."""

    def __init__(self, olaylar, simdi, acik, now):
        o = sorted(olaylar)
        self.ts = [t for t, _ in o]
        self.on = [0.0]
        for _, v in o: self.on.append(self.on[-1] + v)
        self.simdi, self.acik, self.now = simdi, acik, now

    def __call__(self, t):
        if self.simdi is None: return None
        if t >= self.now: return self.simdi
        i = bisect.bisect_right(self.ts, t)
        return self.simdi - (self.on[-1] - self.on[i]) - self.acik

    def ilk(self):
        return self.ts[0] if self.ts else None


class BasamakEgri:
    """BTC: günlük karar kayıtlarındaki değer (basamak) + şimdiki değer."""

    def __init__(self, noktalar, simdi, now, bas=None):
        self.n = sorted(noktalar); self.ts = [t for t, _ in self.n]
        self.simdi, self.now, self.bas = simdi, now, bas

    def __call__(self, t):
        if t >= self.now: return self.simdi
        i = bisect.bisect_right(self.ts, t)
        if i == 0: return self.bas if self.bas is not None else (self.n[0][1] if self.n else self.simdi)
        return self.n[i - 1][1]

    def ilk(self):
        return self.ts[0] if self.ts else None


def donem(egri, now, sure):
    son, bas = egri(now), egri(now - sure)
    if son is None or bas is None: return dict(kz=None, pct=None)
    return dict(kz=round(son - bas, 4), pct=round((son - bas) / bas * 100, 2) if bas > 0 else None)


def seri(egri, now, aralik="7G"):
    if egri(now) is None: return []
    if aralik == "TUM":
        ilk = egri.ilk() or now - 86400
        sure = max(now - ilk, 86400); adim = sure / 40
    else:
        sure, adim = ARALIKLAR[aralik]
    noktalar = [now - sure + i * adim for i in range(int(sure // adim))] + [now]
    return [[round(t), round(egri(t), 4)] for t in noktalar]


def maks_dusus(egri, now, gun=30):
    """Son `gun` günde saatlik değerlerde en büyük tepe→dip düşüşü (%)."""
    tepe, en = None, 0.0
    for i in range(gun * 24 + 1):
        v = egri(now - (gun * 24 - i) * 3600)
        if v is None: return None
        tepe = v if tepe is None or v > tepe else tepe
        if tepe > 0: en = max(en, (tepe - v) / tepe)
    return round(en * 100, 2)


# ---------------------------------------------------------------- gruplar
def _say(c, sql, a=()):
    r = K._q(c, sql, a)
    return (list(r[0].values())[0] if r else None) or 0


def grup_solana(yol, now, ayar=None, baslangic=None, nabiz=None, takip=None):
    """Solana kopya grubu (ana paper defteri ya da üyenin kendi defteri)."""
    ayar = ayar or {}
    s = K._paper(yol, K.gun_bas(now) - 31 * 86400, now)
    if s is None: return None
    c = K._ro(yol)
    try:
        kap = K._q(c, "SELECT COUNT(*) n, SUM(CASE WHEN pnl > 0 THEN 1 ELSE 0 END) k FROM pos_iz WHERE status='closed'")
        kapanan, kazanan = (kap[0]["n"] or 0, kap[0]["k"] or 0) if kap else (0, 0)
        son_kap = (K._q(c, """SELECT token, wallet, opened_ts, closed_ts, cost, pnl, durum AS neden FROM pos_iz WHERE status='closed'
                              ORDER BY closed_ts DESC LIMIT 20""") or
                   K._q(c, """SELECT token, wallet, opened_ts, closed_ts, cost, pnl FROM pos_iz WHERE status='closed'
                              ORDER BY closed_ts DESC LIMIT 20"""))
        acik_iz = {r["token"]: r for r in K._q(c, "SELECT token, opened_ts FROM pos_iz WHERE status='open'")}
    finally:
        c.close()
    st = s["st"]
    try: nakit = float(st.get("cash"))
    except (TypeError, ValueError): nakit = None
    acik_deger = sum(x["deger"] for x in s["acik"]); acik_kz = sum(x["kz"] for x in s["acik"])
    deger = None if nakit is None else nakit + acik_deger
    eg = Egri(s.get("olay", []), deger, acik_kz, now)
    bugun = K.gun_bas(now)
    sinyal = sum(1 for t in s["sinyaller"] if t["ts"] >= bugun and (t["reason"] or "") != K.IZLENEN)
    # risk: günlük zarar sınırının kullanılan kısmı ve toplam açık pozisyon payının toplam risk sınırına oranı
    limit, toplam_risk = ayar.get("daily_loss_pct"), ayar.get("toplam_risk")
    bilesen = {}
    try:
        ds = float(st.get("day_start"))
        if limit and deger is not None and ds > 0: bilesen["gunluk_zarar"] = max(0.0, (ds - deger) / ds) / limit
    except (TypeError, ValueError):
        pass
    if toplam_risk and deger: bilesen["maruziyet"] = (acik_deger / deger) / toplam_risk
    skor = round(min(100.0, 100 * max(bilesen.values()))) if bilesen else None
    durum = "durduruldu" if st.get("kill") == "1" else ("baglanti_yok" if not nabiz or now - nabiz > NABIZ_SN else "calisiyor")
    return dict(
        kod="solana", ad="Solana", durum=durum, sermaye=baslangic, kullanilabilir=_yuvarla(nakit), deger=_yuvarla(deger),
        gerceklesen_kz=_yuvarla(eg.on[-1]), acik_kz=_yuvarla(acik_kz),
        gunluk=donem(eg, now, now - bugun), haftalik=donem(eg, now, 7 * 86400), aylik=donem(eg, now, 30 * 86400),
        acik=len(s["acik"]), kapasite=ayar.get("max_positions"), kapanan=kapanan,
        basari_pct=round(100 * kazanan / kapanan, 1) if kapanan else None,
        risk=dict(skor=skor, seviye=seviye(skor), bilesen={k: round(v * 100) for k, v in bilesen.items()}),
        sinyal_bugun=sinyal, takip=takip, veri_ts=nabiz, veri_yasi_sn=round(now - nabiz) if nabiz else None,
        kullanilan=_yuvarla(acik_deger), seri=seri(eg, now),
        _egri=eg, _acik=[dict(x, acilis_ts=(acik_iz.get(x["token"]) or {}).get("opened_ts")) for x in s["acik"]], _kapanan=son_kap)


def grup_hl(yol, now, durum_cozumle=True):
    c = K._ro(yol)
    if c is None: return None
    try:
        dur = {r["k"]: r["v"] for r in K._q(c, "SELECT k, v FROM hlp_durum")}
        if "nakit" not in dur: return None                 # HL paper hiç başlamamış
        poz = K._q(c, "SELECT * FROM hlp_poz ORDER BY id")
        kadro = {r["durum"]: r["n"] for r in K._q(c, "SELECT durum, COUNT(*) n FROM hl_kadro GROUP BY durum")}
        bugun = K.gun_bas(now)
        sinyal = _say(c, "SELECT COUNT(*) FROM hl_sinyal WHERE giris_ts >= ?", (bugun,))
        takip = _say(c, "SELECT COUNT(DISTINCT wallet) FROM hl_sinyal WHERE giris_ts >= ?", (now - 7 * 86400,))
    finally:
        c.close()
    from nexora import hl_paper
    acik = [p for p in poz if p["durum"] == "acik"]; kapali = [p for p in poz if p["durum"] == "kapandi" and p["kapanis_ts"]]
    teminat = sum(p["teminat"] or 0 for p in acik); acik_kz = sum(p["anlik_pnl"] or 0 for p in acik)
    nakit = dur.get("nakit"); deger = nakit + teminat + acik_kz
    eg = Egri([(p["kapanis_ts"], p["pnl"] or 0.0) for p in kapali], deger, acik_kz, now)
    kazanan = sum(1 for p in kapali if (p["pnl"] or 0) > 0)
    limit = hl_paper.MAKS_POZ * hl_paper.POZ_PCT
    skor = round(min(100.0, 100 * (teminat / deger) / limit)) if deger > 0 and limit > 0 else None
    try: yazim = os.path.getmtime(yol)
    except OSError: yazim = None
    if dur.get("durduruldu"): durum = "durduruldu"
    elif not hl_paper.acik_mi(): durum = "kapali"
    elif not yazim or now - yazim > HL_SESSIZ_SN: durum = "baglanti_yok"
    else: durum = "calisiyor"
    return dict(
        kod="hl", ad="Hyperliquid", durum=durum, sermaye=hl_paper.BASLANGIC, kullanilabilir=_yuvarla(nakit), deger=_yuvarla(deger),
        gerceklesen_kz=_yuvarla(eg.on[-1]), acik_kz=_yuvarla(acik_kz),
        gunluk=donem(eg, now, now - K.gun_bas(now)), haftalik=donem(eg, now, 7 * 86400), aylik=donem(eg, now, 30 * 86400),
        acik=len(acik), kapasite=hl_paper.MAKS_POZ, kapanan=len(kapali), basari_pct=round(100 * kazanan / len(kapali), 1) if kapali else None,
        risk=dict(skor=skor, seviye=seviye(skor), bilesen=dict(teminat=skor) if skor is not None else {}),
        sinyal_bugun=sinyal, takip=takip, kadro=dict(kopya=kadro.get("kopya", 0), deneniyor=kadro.get("deneniyor", 0),
                                                     elendi=kadro.get("elendi", 0)),
        veri_ts=yazim, veri_yasi_sn=round(now - yazim) if yazim else None, kullanilan=_yuvarla(teminat), seri=seri(eg, now),
        _egri=eg,
        _acik=[dict(token=p["coin"], wallet=p["wallet"], yon="LONG" if (p["yon"] or 0) > 0 else "SHORT", acilis_ts=p["acilis_ts"],
                    giris_px=p["giris_px"], teminat=p["teminat"], buyukluk=p["buyukluk"], kaldirac=p["kaldirac"], kz=p["anlik_pnl"] or 0.0,
                    pct=(p["anlik_pnl"] or 0.0) / p["teminat"] * 100 if p["teminat"] else None) for p in acik],
        _kapanan=[dict(token=p["coin"], wallet=p["wallet"], yon="LONG" if (p["yon"] or 0) > 0 else "SHORT", opened_ts=p["acilis_ts"],
                       closed_ts=p["kapanis_ts"], giris_px=p["giris_px"], cikis_px=p["cikis_px"], cost=p["teminat"], pnl=p["pnl"] or 0.0,
                       buyukluk=p["buyukluk"], kaldirac=p["kaldirac"],
                       neden=p["neden"]) for p in sorted(kapali, key=lambda p: -p["kapanis_ts"])[:20]])


def grup_btc(yol, now, fiyat=None):
    """BTC rejim motoru v2 hesabı. fiyat: canlı BTC fiyatı (yalnızca eldeki BTC'yi değerlemek için); yoksa son karar fiyatı."""
    c = K._ro(yol)
    if c is None: return None
    try:
        st = {r["k"]: float(r["v"]) for r in K._q(c, "SELECT k, v FROM v2_durum")}
        if "nakit" not in st: return None
        gunler = K._q(c, "SELECT gun, ts, fiyat, varlik, oy, oyn, hedef, sonra, karar, neden FROM v2_gun ORDER BY gun")
        isl = K._q(c, "SELECT ts, yon, usd, adet, fiyat, ucret, kz FROM v2_islem ORDER BY id")
    finally:
        c.close()
    from nexora import btc_v2
    son = gunler[-1] if gunler else None
    px = fiyat or (son["fiyat"] if son else None) or st.get("bas_fiyat")
    nakit, adet, maliyet = st.get("nakit", 0.0), st.get("adet", 0.0), st.get("maliyet", 0.0)
    btc_deger = adet * px if px else 0.0
    deger = nakit + btc_deger
    acik_kz = btc_deger - maliyet if adet else 0.0
    eg = BasamakEgri([(g["ts"], g["varlik"]) for g in gunler if g["varlik"] is not None], deger, now, bas=btc_v2.BASLANGIC)
    satis = [x for x in isl if x["yon"] == "sat" and x["kz"] is not None]
    maruz = btc_deger / deger if deger > 0 else 0.0
    oyn = (son or {}).get("oyn")
    skor = round(min(100.0, 100 * maruz * (oyn / btc_v2.HEDEF_OYN))) if oyn else round(100 * maruz)
    son_ts = son["ts"] if son else None
    if st.get("durduruldu"): durum = "durduruldu"
    elif not btc_v2.acik(): durum = "kapali"
    elif not son_ts or now - son_ts > BTC_SESSIZ_SN: durum = "baglanti_yok"
    else: durum = "calisiyor"
    return dict(
        kod="btc", ad="BTC", durum=durum, sermaye=btc_v2.BASLANGIC, kullanilabilir=_yuvarla(nakit), deger=_yuvarla(deger),
        gerceklesen_kz=_yuvarla(sum(x["kz"] for x in satis)), acik_kz=_yuvarla(acik_kz),
        gunluk=donem(eg, now, now - K.gun_bas(now)), haftalik=donem(eg, now, 7 * 86400), aylik=donem(eg, now, 30 * 86400),
        acik=1 if adet > 1e-10 else 0, kapasite=1, kapanan=len(satis),
        basari_pct=round(100 * sum(1 for x in satis if x["kz"] > 0) / len(satis), 1) if satis else None,
        risk=dict(skor=skor, seviye=seviye(skor), bilesen=dict(maruziyet=round(100 * maruz), oynaklik=round(100 * oyn) if oyn else None)),
        sinyal_bugun=1 if son and son["gun"] == time.strftime("%Y-%m-%d", time.gmtime(now - 86400)) else 0,
        takip=btc_v2.OY_SAYISI, oy=(son or {}).get("oy"), maruziyet=round(maruz, 4), btc_fiyat=px,
        veri_ts=son_ts, veri_yasi_sn=round(now - son_ts) if son_ts else None, kullanilan=_yuvarla(btc_deger), seri=seri(eg, now),
        _egri=eg,
        _acik=[dict(token="BTC", yon="LONG", adet=adet, maliyet=maliyet, deger=btc_deger, kz=acik_kz, giris_px=maliyet / adet if adet else None,
                    guncel_px=px, pct=acik_kz / maliyet * 100 if maliyet else None)] if adet > 1e-10 else [],
        _kapanan=[dict(token="BTC", yon=x["yon"], closed_ts=x["ts"], usd=x["usd"], adet=x["adet"], fiyat=x["fiyat"], pnl=x["kz"])
                  for x in reversed(isl[-20:])],
        _gunler=[dict(gun=g["gun"], karar=g["karar"], neden=g["neden"], oy=g["oy"], hedef=g["hedef"], sonra=g["sonra"], fiyat=g["fiyat"],
                      varlik=g["varlik"]) for g in reversed(gunler[-14:])])


SCALP_SESSIZ_SN = 300       # scalping servisi 5 dk nabız yazmadıysa "bağlantı yok"


def grup_scalp(yol, now, yol_eski=None):
    """7.3 Scalping Master Robot grubu (aktif PAPER hesap; ayrıntı nexora/scalp_ekran.py). Master veritabanı yoksa None."""
    from nexora import scalp_ekran
    return scalp_ekran.grup(yol, now, yol_eski)


def grup_scalp_71(yol, now):
    """7.1 Scalping arşivi (yeni işlem açmaz): Pocket Option kuralıyla sabit süreli ikili işlemler (gerçek para yok)."""
    c = K._ro(yol)
    if c is None: return None
    try:
        dur = {r["k"]: r["v"] for r in K._q(c, "SELECT k, v FROM sc_durum")}
        if "nakit" not in dur: return None
        isl = K._q(c, "SELECT * FROM sc_islem ORDER BY id")
        from nexora import scalp_robot
        robot = scalp_robot.ozet(c, now)
    finally:
        c.close()
    from nexora import scalp
    acik = [x for x in isl if x["durum"] == "acik"]; kapali = [x for x in isl if x["durum"] != "acik" and x["cikis_ts"]]
    acik_tutar = sum(x["tutar"] or 0 for x in acik)
    deger = dur["nakit"] + acik_tutar
    eg = Egri([(x["cikis_ts"], x["kz"] or 0.0) for x in kapali], deger, 0.0, now)
    karar = [x for x in kapali if x["durum"] in ("kazandi", "kaybetti")]
    kaz = sum(1 for x in karar if x["durum"] == "kazandi")
    bugun = K.gun_bas(now)
    gun_kz = sum(x["kz"] or 0 for x in kapali if x["cikis_ts"] >= bugun)
    gun_bas_deger = deger - gun_kz
    bilesen = dict(acik_tutar=round(100 * (acik_tutar / deger) / (scalp.MAKS_ACIK * scalp.TUTAR_PCT)) if deger > 0 else 0)
    if gun_bas_deger > 0: bilesen["gunluk_zarar"] = round(100 * max(0.0, -gun_kz / gun_bas_deger) / scalp.GUNLUK_ZARAR)
    skor = min(100, max(bilesen.values())) if bilesen else None
    nabiz = dur.get("nabiz")
    if dur.get("durduruldu"): durum = "durduruldu"
    elif not scalp.acik_mi(): durum = "kapali"
    elif not nabiz or now - nabiz > SCALP_SESSIZ_SN: durum = "baglanti_yok"
    else: durum = "calisiyor"
    return dict(
        kod="scalp", ad="Scalping", durum=durum, sermaye=scalp.BASLANGIC, kullanilabilir=_yuvarla(dur["nakit"]), deger=_yuvarla(deger),
        gerceklesen_kz=_yuvarla(eg.on[-1]), acik_kz=0.0,
        gunluk=donem(eg, now, now - bugun), haftalik=donem(eg, now, 7 * 86400), aylik=donem(eg, now, 30 * 86400),
        acik=len(acik), kapasite=scalp.MAKS_ACIK, kapanan=len(karar), basari_pct=round(100 * kaz / len(karar), 1) if karar else None,
        risk=dict(skor=skor, seviye=seviye(skor), bilesen=bilesen),
        sinyal_bugun=sum(1 for x in isl if x["ts"] >= bugun), takip=len(scalp.STRATEJILER) * len(scalp.COINLER),
        basabas_pct=round(100 * scalp.basabas(), 2), odeme_pct=round(100 * scalp.ODEME), sure_dk=scalp.SURE_SN // 60,
        veri_ts=nabiz, veri_yasi_sn=round(now - nabiz) if nabiz else None, kullanilan=_yuvarla(acik_tutar), seri=seri(eg, now),
        _egri=eg, _stratejiler=scalp.strateji_istat(karar), _robot=dict(hesaplar=robot, kurallar=scalp_robot.KURALLAR),
        _acik=[dict(token=x["coin"], yon="LONG" if x["yon"] > 0 else "SHORT", acilis_ts=x["ts"], giris_px=x["giris_px"], buyukluk=x["tutar"],
                    kz=None, neden=f"{scalp.STRATEJI_AD.get(x['strateji'], x['strateji'])} · vade {time.strftime('%H:%M', time.gmtime(x['vade_ts'] + scalp.TZ_SN))}")
               for x in acik],
        _kapanan=[dict(token=x["coin"], yon="LONG" if x["yon"] > 0 else "SHORT", opened_ts=x["ts"], closed_ts=x["cikis_ts"], giris_px=x["giris_px"],
                       cikis_px=x["cikis_px"], cost=x["tutar"], pnl=x["kz"] or 0.0,
                       neden=scalp.STRATEJI_AD.get(x["strateji"], x["strateji"]) + " · " + {"kazandi": "kazandı", "kaybetti": "kaybetti"}.get(x["durum"], "berabere"))
                  for x in sorted(kapali, key=lambda x: -x["cikis_ts"])[:20]])


def disa(g):
    """İç alanları (_ ile başlayan) atar."""
    return None if g is None else {k: v for k, v in g.items() if not k.startswith("_")}


# ---------------------------------------------------------------- sistem ölçümü
_CPU = {"onceki": None}


def sistem_olcum(proc="/proc", disk="/"):
    """Gerçek ölçüm: CPU (iki okuma arası /proc/stat farkı; ilk okumada 1 dk yük ortalaması / çekirdek), RAM (MemAvailable),
    disk (kök bölüm), çalışma süresi. Okunamayan alan None."""
    out = dict(cpu_pct=None, ram_pct=None, disk_pct=None, calisma_sn=None, yuk=None, cekirdek=os.cpu_count())
    try:
        with open(f"{proc}/stat") as f: p = [float(x) for x in f.readline().split()[1:]]
        bos, top = p[3] + (p[4] if len(p) > 4 else 0), sum(p)
        o = _CPU["onceki"]; _CPU["onceki"] = (bos, top)
        if o and top > o[1]: out["cpu_pct"] = round(100 * (1 - (bos - o[0]) / (top - o[1])), 1)
    except (OSError, ValueError, IndexError):
        pass
    try:
        with open(f"{proc}/loadavg") as f: out["yuk"] = float(f.read().split()[0])
        if out["cpu_pct"] is None and out["cekirdek"]: out["cpu_pct"] = round(min(100.0, 100 * out["yuk"] / out["cekirdek"]), 1)
    except (OSError, ValueError, IndexError):
        pass
    try:
        m = {}
        with open(f"{proc}/meminfo") as f:
            for satir in f:
                k, _, v = satir.partition(":"); m[k] = float(v.split()[0])
        if m.get("MemTotal"): out["ram_pct"] = round(100 * (1 - m["MemAvailable"] / m["MemTotal"]), 1)
    except (OSError, ValueError, KeyError, IndexError):
        pass
    try:
        d = shutil.disk_usage(disk); out["disk_pct"] = round(100 * d.used / d.total, 1)
    except OSError:
        pass
    try:
        with open(f"{proc}/uptime") as f: out["calisma_sn"] = round(float(f.read().split()[0]))
    except (OSError, ValueError, IndexError):
        pass
    return out


def db_gecikme(yol):
    """Veritabanı sağlık ölçümü: salt okunur bağlantı + basit sorgu süresi (ms)."""
    t0 = time.monotonic()
    try:
        c = K._ro(yol)
        if c is None: return dict(durum="yok", gecikme_ms=None, hata="veritabanı bulunamadı")
        try: c.execute("SELECT COUNT(*) FROM state").fetchone()
        finally: c.close()
        return dict(durum="ok", gecikme_ms=round((time.monotonic() - t0) * 1000, 1), hata=None)
    except sqlite3.Error as e:
        return dict(durum="hata", gecikme_ms=None, hata=type(e).__name__)


# ---------------------------------------------------------------- üyeler, aşamalar, keşif
def uyeler(uyelik_yol, hesap_yol, now=None):
    now = now or time.time()
    c = K._ro(uyelik_yol)
    if c is None: return None
    try:
        toplam = _say(c, "SELECT COUNT(*) FROM uye")
        oturum = _say(c, "SELECT COUNT(DISTINCT uye) FROM oturum WHERE bitis > ?", (now,))
        yeni = _say(c, "SELECT COUNT(*) FROM uye WHERE ts >= ?", (now - 7 * 86400,))
    finally:
        c.close()
    bot = None
    h = K._ro(hesap_yol)
    if h is not None:
        try: bot = _say(h, "SELECT COUNT(*) FROM hesap WHERE bot=1")
        finally: h.close()
    return dict(toplam=toplam, aktif=bot, pasif=None if bot is None else max(0, toplam - bot), oturum_acik=oturum, yeni_7g=yeni,
                paket=None, tanim="aktif = paper botu açık üye; pasif = botu kapalı ya da hesabı açılmamış üye; paket sistemi yok")


def uye_listesi(uyelik_yol, hesap_yol, now=None):
    """6.0 yönetici üye listesi. Kişisel veri korunur: e-posta MASKELİ (ab***@alan), parola/oturum/anahtar bilgisi verilmez."""
    from nexora.uyelik import maskele
    now = now or time.time()
    c = K._ro(uyelik_yol)
    if c is None: return []
    try:
        uyeler = K._q(c, "SELECT * FROM uye ORDER BY id")
        oturum = {r["uye"]: r["b"] for r in K._q(c, "SELECT uye, MAX(bitis) b FROM oturum GROUP BY uye")}
    finally:
        c.close()
    hesap = {}
    h = K._ro(hesap_yol)
    if h is not None:
        try: hesap = {r["uye"]: r for r in K._q(h, "SELECT uye, bot, baslangic, acilis FROM hesap")}
        finally: h.close()
    out = []
    for u in uyeler:
        hs = hesap.get(u["id"])
        try: ep = maskele(u.get("eposta") or "")
        except ValueError: ep = "***"
        out.append(dict(id=u["id"], eposta=ep, rol=u.get("rol") or "uye", kayit_ts=u.get("ts"),
                        bot=None if hs is None else bool(hs["bot"]), hesap=hs is not None, baslangic=None if hs is None else hs["baslangic"],
                        oturum_acik=bool(oturum.get(u["id"]) and oturum[u["id"]] > now)))
    return out


def asamalar(rows):
    if not rows: return None
    gruplar = {}
    for r in rows: gruplar.setdefault(r.get("grup") or "Diğer", []).append(r)
    liste = [dict(ad=g, yuzde=round(sum(x.get("yuzde") or 0 for x in rs) / len(rs)), sayi=len(rs),
                  tamam=all((x.get("yuzde") or 0) >= 100 for x in rs)) for g, rs in gruplar.items()]
    return dict(genel=round(sum(r.get("yuzde") or 0 for r in rows) / len(rows)), gruplar=liste,
                tamamlanan=sum(1 for r in rows if (r.get("yuzde") or 0) >= 100), toplam=len(rows))


def kesif(cuz, hl_lab=None, tarama_csv="cuzdan_tarama.csv", analiz_csv="cuzdan_analiz.csv"):
    """cuz: panel.cuzdanlar() sonucu (arka plan önbelleğinden; hazır değilse None)."""
    son = None
    for y in (tarama_csv, analiz_csv):
        try: son = max(son or 0, os.path.getmtime(y))
        except OSError: pass
    o = (cuz or {}).get("ozet") or {}
    liste = (cuz or {}).get("cuzdanlar") or []
    kar = o.get("kararlar") or {}
    return dict(hazir=cuz is not None, taranan=o.get("taranan"), analiz=o.get("analiz"), kopyalanabilir=o.get("kopyalanabilir"),
                takip=o.get("takipte"), deneniyor=sum(1 for r in liste if not r.get("takipte") and r.get("karar") == "kopyalanabilir") if cuz else None,
                yuksek_skor=sum(1 for r in liste if (r.get("kalite_puani") or 0) >= 70) if cuz else None,
                reddedilen=(sum(kar.values()) - kar.get("kopyalanabilir", 0)) if kar else None,
                kara_liste=o.get("kara_liste"), son_tarama_ts=son, hl=hl_lab)


# ---------------------------------------------------------------- birleşik
def risk_ozet(gruplar, ayar):
    var = [g for g in gruplar if g and g.get("risk", {}).get("skor") is not None and g.get("deger")]
    toplam = sum(g["deger"] for g in var)
    skor = round(sum(g["risk"]["skor"] * g["deger"] for g in var) / toplam) if toplam > 0 else None
    uyari = []
    for g in gruplar:
        if not g: continue
        sv = g["risk"].get("seviye")
        if sv in ("yuksek", "kritik"): uyari.append(f"{g['ad']}: risk {SEVIYE_AD[sv].lower()} (skor {g['risk']['skor']})")
        if g["durum"] == "baglanti_yok": uyari.append(f"{g['ad']}: veri akışı gecikti")
    deger = sum(g["deger"] or 0 for g in gruplar if g)
    kullanilan = sum(g.get("kullanilan") or 0 for g in gruplar if g)
    return dict(skor=skor, seviye=seviye(skor), maks_pozisyon_pct=_pct(ayar.get("max_pos_pct")),
                gunluk_zarar_pct=_pct(ayar.get("daily_loss_pct")), toplam_risk_pct=_pct(ayar.get("toplam_risk")),
                maks_pozisyon=ayar.get("max_positions"),
                sermaye_kullanim_pct=round(100 * kullanilan / deger, 1) if deger > 0 else None, uyarilar=uyari,
                gruplar=[dict(kod=g["kod"], skor=g["risk"]["skor"], seviye=g["risk"]["seviye"]) for g in gruplar if g],
                aciklama="Grup skoru 0–100: Solana = max(günlük zarar sınırının kullanılan payı, açık pozisyon payı / toplam risk "
                         "sınırı); Hyperliquid = kullanılan teminat / izinli en fazla teminat; BTC = BTC'deki pay × (oynaklık / %45 hedef). "
                         "Genel skor gruplar değerleriyle ağırlıklı ortalamadır. 0–34 düşük, 35–59 orta, 60–79 yüksek, 80+ kritik. "
                         "Limitler Solana kopya motorunun geçerli ayarlarıdır.")


def _pct(x):
    return None if x is None else round(100 * x, 2)


def sermaye(gruplar):
    var = [g for g in gruplar if g and g.get("deger") is not None]
    toplam = sum(g["deger"] for g in var)
    return dict(toplam=round(toplam, 2) if var else None,
                gruplar=[dict(kod=g["kod"], deger=round(g["deger"], 2), pay_pct=round(100 * g["deger"] / toplam, 1) if toplam > 0 else None,
                              kullanilan=_yuvarla(g.get("kullanilan"), 2), kullanilabilir=_yuvarla(g.get("kullanilabilir"), 2),
                              tahsis=g.get("sermaye")) for g in var],
                not_="Pay, grupların şu anki portföy değerinden hesaplanır; sabit bir dağılım ayarı yoktur.")


def ozet_kartlari(gruplar, now):
    var = [g for g in gruplar if g]
    egriler = [g["_egri"] for g in var]
    def toplam(t):
        v = [e(t) for e in egriler]
        return None if not v or any(x is None for x in v) else sum(v)
    class T:
        def __call__(self, t): return toplam(t)
        def ilk(self):
            i = [e.ilk() for e in egriler if e.ilk()]
            return min(i) if i else None
    te = T()
    bugun = K.gun_bas(now)
    return dict(toplam_deger=_yuvarla(toplam(now), 2), aktif_bot=sum(1 for g in var if g["durum"] == "calisiyor"), bot_sayisi=len(var),
                acik_islem=sum(g["acik"] for g in var), gunluk=donem(te, now, now - bugun), haftalik=donem(te, now, 7 * 86400),
                aylik=donem(te, now, 30 * 86400), maks_dusus_pct=maks_dusus(te, now) if var else None,
                seriler={a: seri(te, now, a) for a in list(ARALIKLAR) + ["TUM"]} if var else {})
