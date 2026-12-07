"""NEXORA 8 — Scalping PERP PAPER motoru (Hyperliquid fiyatı; BTC / ETH / SOL; LONG / SHORT; kaldıraçsız). GERÇEK EMİR YOK.

İki hesap, tek muhasebe kuralı (scalp_urun.muhasebe):
  paper  1.000 $ sanal sermaye. Aday yalnız şu kapıların HEPSİNDEN geçerse açılır (ilk başarısız neden kaydedilir):
           1. veri: taze (≤ BAYAT_SN) ve ters olmayan kotasyon + ATR var (eksik / bayat fiyatla işlem yok)
           2. pozitif beklenti KANITI: perp karnesinde (lab, yeni bağımsız test penceresi) blok-bootstrap alt sınırı > 0, etkin
              örneklem ≥ RISK.en_az_kanit_n, maliyet sınıfı DOGRULANMIS (araştırma sonucu yetmez) ve manuel onay kaydı
           3. Scalping risk: işlem riski %0,5, günlük zarar %3, en çok 3 açık, coin başına 1, kayıp serisi beklemesi, kaldıraç 1
           4. ORTAK portföy kapısı (v8.portfoy): grup / toplam / korelasyonlu küme / günlük / mükerrer / kill switch — atomik
  golge  sermayesiz ölçüm: her uzman adayı (kanıttan bağımsız) birim nominal (100 $) ile aynı dolum / çıkış / maliyet kuralıyla
         kaydedilir; canlı kanıt burada birikir. Gölge sonuçları paper varlığını ve portföy kapısını etkilemez.

AI (YZSecici) parite, yön, strateji, parametre ve SL/TP/trailing seviyelerini profil aralıklarında SEÇER; risk sınırını yükseltemez
(RiskSiniri yalnız sikilastir ile değişir), kanıtsız adayı açtıramaz. Martingale yok: boyut = f(güncel varlık, stop mesafesi).
HL kopya grubu (hl_paper) ile muhasebe ve strateji paylaşılmaz: ayrı veritabanı (SCALP_PERP_DB), ayrı varlık.
"""
import json, math, os, sqlite3, time

from nexora.v8 import istatistik as IST
from nexora.v8 import scalp_urun as U

DB = os.getenv("SCALP_PERP_DB", "nexora_scalp_perp.db")
KARNE_YOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "veri", "scalp_perp_karne.json")
BASLANGIC = 1000.0
GOLGE_NOMINAL = 100.0
GUN = 86400

SEMA = """
CREATE TABLE IF NOT EXISTS sp_durum(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS sp_poz(id INTEGER PRIMARY KEY AUTOINCREMENT, hesap TEXT, profil TEXT, coin TEXT, yon INTEGER, strateji TEXT,
  param TEXT, seviye TEXT, karar_ts REAL, durum TEXT, risk_usd REAL, miktar REAL, nominal REAL, atr REAL,
  giris_ts REAL, giris_px REAL, giris_spread_pct REAL, giris_kayma_pct REAL, giris_kayma_olculdu INTEGER, giris_ucret REAL,
  sl REAL, tp REAL, iz REAL, azami_ts REAL, cikis_ts REAL, cikis_px REAL, cikis_neden TEXT, cikis_spread_pct REAL, cikis_kayma_pct REAL,
  cikis_kayma_olculdu INTEGER, cikis_ucret REAL, fonlama REAL, fonlama_bilinmeyen INTEGER, brut REAL, net REAL, net_r REAL,
  kanit_sinifi TEXT, kanit_neden TEXT, bosluk INTEGER DEFAULT 0, pf_anahtar TEXT, sozlesme TEXT, iz_log TEXT);
CREATE INDEX IF NOT EXISTS sp_poz_durum ON sp_poz(hesap, durum);
CREATE TABLE IF NOT EXISTS sp_olay(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, tur TEXT, poz INTEGER, metin TEXT);
CREATE TABLE IF NOT EXISTS sp_fonlama(coin TEXT, saat INTEGER, oran REAL, PRIMARY KEY(coin, saat));
CREATE TABLE IF NOT EXISTS sp_karar(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, profil TEXT, coin TEXT, yon INTEGER, strateji TEXT,
  izin INTEGER, neden TEXT);
"""
ACIK = ("bekliyor", "acik")


# ---------------------------------------------------------------------------------------------------------- kanıt karnesi
def karne_yukle(yol=None):
    try:
        with open(yol or KARNE_YOL, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError):
        return None


def kanit_izni(karne, profil, coin, strateji, risk=U.RISK):
    """Pozitif beklenti kanıtı. Dönüş: (izin, neden, hücre)."""
    h = (((karne or {}).get("hucreler") or {}).get(profil) or {}).get(coin) or {}
    h = h.get(strateji) if strateji in h else None
    if not h: return False, "pozitif beklenti kanıtı yok (perp karnesinde hücre yok)", None
    k = h.get("kanit") or {}
    if k.get("sozlesme") != U.SC_LAB_PERP.hash(): return False, "karne sözleşme hash'i güncel perp sözleşmesi değil", h
    if not k.get("bagimsiz_test"): return False, "yeni bağımsız test penceresi yok (önceki dış testler yeniden kullanılamaz)", h
    if k.get("sinif") != "DOGRULANMIS": return False, f"araştırma sonucu (maliyet/veri doğrulanmadı): {', '.join(k.get('neden') or [])}", h
    ci = dict(alt=k.get("alt"), n_etkin=k.get("n_etkin") or 0)
    ok, n = IST.kabul(ci, risk.en_az_kanit_n)
    if not ok: return False, f"pozitif beklenti kanıtlanmadı: {n}", h
    if not h.get("onay"): return False, "manuel onay kaydı yok (otomatik terfi yok)", h
    return True, None, h


# ---------------------------------------------------------------------------------------------------------- AI seçici
class YZSecici:
    """Uzman adaylarından işlem seçer. Aday: dict(profil, coin, yon, strateji, param, guven (0..1), seviye_oneri=dict(sl, tp, iz_tetik,
    iz_mesafe)). Seviyeler profil aralığına kırpılır; risk sınırı yalnız sıkılaştırılabilir; kanıtsız aday paper'a gidemez."""

    def __init__(self, risk=U.RISK):
        self.risk = U.sikilastir(U.RISK, risk)            # AI daha gevşek sınırla kurulamaz

    def risk_degistir(self, yeni):
        self.risk = U.sikilastir(self.risk, yeni); return self.risk

    def sec(self, adaylar, karne):
        out = []
        for a in adaylar:
            prof = U.PROFILLER.get(a["profil"])
            if prof is None or a["coin"] not in U.COINLER or a.get("yon") not in (U.LONG, U.SHORT):
                out.append(dict(a, izin=False, neden="profil / coin / yön geçersiz")); continue
            so = a.get("seviye_oneri") or {}
            karne_sev = ((kanit_izni(karne, a["profil"], a["coin"], a["strateji"], self.risk)[2] or {}).get("seviye") or {})
            kaynak = {**karne_sev, **so}
            sev = U.Seviyeler.sec(prof, kaynak.get("sl", prof.sl_atr[0] * 2), kaynak.get("tp", prof.tp_atr[0] * 2),
                                  kaynak.get("iz_tetik", prof.iz_tetik_atr[1]), kaynak.get("iz_mesafe", prof.iz_mesafe_atr[1]))
            izin, neden, h = kanit_izni(karne, a["profil"], a["coin"], a["strateji"], self.risk)
            alt = ((h or {}).get("kanit") or {}).get("alt")
            skor = (alt or 0.0) * float(a.get("guven", 0.5))
            out.append(dict(a, seviye=sev, izin=izin, neden=neden, skor=skor))
        out.sort(key=lambda x: (not x["izin"], -x.get("skor", 0.0)))
        secilen, coin_var = [], set()
        for x in out:
            if x["izin"] and x["coin"] in coin_var: x = dict(x, izin=False, neden="aynı coinde daha iyi aday seçildi")
            if x["izin"]: coin_var.add(x["coin"])
            secilen.append(x)
        return secilen


# ---------------------------------------------------------------------------------------------------------- motor
class PaperMotor:
    def __init__(self, db, saat=time.time, karne=None, portfoy=None, risk=U.RISK, maliyet=U.MALIYET, baslangic=BASLANGIC):
        self.db, self.saat = db, saat
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SEMA)
        self.risk = U.sikilastir(U.RISK, risk)
        self.m = maliyet
        self.karne = karne if karne is not None else karne_yukle()
        self.yz = YZSecici(self.risk)
        if portfoy is None and os.getenv("V8_PORTFOY_DB"):
            from nexora.v8.portfoy import PortfoyKapisi
            portfoy = PortfoyKapisi(os.getenv("V8_PORTFOY_DB"), deger=float(os.getenv("V8_PORTFOY_DEGER", baslangic)), saat=saat)
        self.portfoy = portfoy
        if self._al("nakit") is None:
            self._yaz("nakit", baslangic); self._yaz("baslangic", baslangic); self._yaz("baslangic_ts", saat())
        self.kot = {}                    # coin → (ts, bid, ask, alinma)
        self.poz = {}                    # id → (satır dict, Pozisyon)
        for r in self.db.execute("SELECT * FROM sp_poz WHERE durum='acik'"):
            self.poz[r["id"]] = (dict(r), self._pozisyon(dict(r)))
        self.db.commit()

    # -- durum
    def _al(self, k, vars=None):
        r = self.db.execute("SELECT v FROM sp_durum WHERE k=?", (k,)).fetchone()
        return vars if r is None else json.loads(r[0])

    def _yaz(self, k, v):
        self.db.execute("INSERT OR REPLACE INTO sp_durum VALUES(?,?)", (k, json.dumps(v)))

    def olay(self, tur, poz, metin, now=None):
        self.db.execute("INSERT INTO sp_olay(ts, tur, poz, metin) VALUES(?,?,?,?)", (now or self.saat(), tur, poz, str(metin)[:400]))

    def acik(self, hesap="paper"):
        return [dict(r) for r in self.db.execute("SELECT * FROM sp_poz WHERE hesap=? AND durum IN ('bekliyor','acik') ORDER BY id", (hesap,))]

    def varlik(self):
        """Nakit + açık pozisyonların bağlı nominali (kaldıraçsız: nominal nakitten ayrılır)."""
        return self._al("nakit") + sum(r["nominal"] or 0 for r in self.acik())

    def gun_kz(self, now):
        g = now - now % GUN
        return float(self.db.execute("SELECT COALESCE(SUM(net),0) FROM sp_poz WHERE hesap='paper' AND durum='kapandi' AND cikis_ts>=?",
                                     (g,)).fetchone()[0])

    def seri(self):
        n, son = 0, None
        for r in self.db.execute("SELECT net, cikis_ts FROM sp_poz WHERE hesap='paper' AND durum='kapandi' ORDER BY cikis_ts DESC, id DESC LIMIT 20"):
            if r["net"] >= 0: break
            n += 1; son = son or r["cikis_ts"]
        return n, son

    # -- veri
    def kotasyon(self, coin, ts, bid, ask, alinma=None, defter=None):
        """Zaman damgalı BBO. Bayat / ters / sırasız kotasyon fiyat sayılmaz. Bekleyen girişleri doldurur, açık pozisyon çıkışlarını
        tetikler. Dönüş: kapanan pozisyon id'leri."""
        alinma = ts if alinma is None else alinma
        if not (bid and ask and math.isfinite(bid) and math.isfinite(ask) and 0 < bid < ask): return []
        if alinma - ts > U.BAYAT_SN: return []
        onceki = self.kot.get(coin)
        if onceki and ts < onceki[0]: return []
        bosluk = bool(onceki and ts - onceki[0] > U.BAYAT_SN)
        self.kot[coin] = (ts, bid, ask, alinma)
        for r in [r for r in self.acik("paper") + self.acik("golge") if r["coin"] == coin and r["durum"] == "bekliyor"]:
            self._doldur(r, ts, bid, ask, defter)
        kapanan = []
        mid = (bid + ask) / 2
        for pid, (r, p) in list(self.poz.items()):
            if r["coin"] != coin: continue
            neden = p.tetik(ts, mid)
            if neden: kapanan.append(self._kapat(pid, ts, bid, ask, neden, defter, bosluk))
        self.db.commit()
        return kapanan

    def fonlama_orani(self, coin, saat_ts, oran):
        self.db.execute("INSERT OR REPLACE INTO sp_fonlama VALUES(?,?,?)", (coin, int(saat_ts), float(oran))); self.db.commit()

    def bar(self, coin, profil, t_bitis, kapanis):
        """Profil barı kapandı: o profilin açık pozisyonlarında iz (trailing) güncellenir; olay yazılır."""
        for pid, (r, p) in self.poz.items():
            if r["coin"] != coin or r["profil"] != profil: continue
            yeni = p.bar_kapanisi(t_bitis, kapanis)
            if yeni is not None:
                self.db.execute("UPDATE sp_poz SET iz=?, iz_log=? WHERE id=?", (yeni, json.dumps(p.iz_log), pid))
                self.olay("iz", pid, json.dumps(p.iz_log[-1]), t_bitis)
        self.db.commit()

    def zaman(self, now):
        """Azami süre ve bayat veri: süresi dolan pozisyon taze kotasyonla kapanır; kotasyon bayatsa kapanmaz (olay yazılır) ve
        ilk taze kotasyonda (boşluk) kapanır. Süresi dolan bekleyen giriş iptal edilir (muhasebe yok)."""
        for r in self.acik("paper") + self.acik("golge"):
            if r["durum"] == "bekliyor" and now - r["karar_ts"] > U.GIRIS_BEKLE_SN: self._iptal(r, "giriş için taze kotasyon gelmedi", now)
        for pid, (r, p) in list(self.poz.items()):
            if now < p.azami_ts: continue
            k = self.kot.get(r["coin"])
            if k and now - k[0] <= U.BAYAT_SN: self._kapat(pid, k[0], k[1], k[2], "azami_sure", None, False)
            elif not self._al(f"bayat:{pid}"):
                self._yaz(f"bayat:{pid}", now); self.olay("bayat", pid, "azami süre doldu, kotasyon bayat: ilk taze kotasyonda kapanacak", now)
        self.db.commit()

    # -- karar
    def _veri_ok(self, coin, now):
        k = self.kot.get(coin)
        if k is None: return False, "fiyat yok"
        if now - k[0] > U.BAYAT_SN: return False, f"bayat fiyat ({now - k[0]:.1f} sn)"
        return True, None

    def karar(self, adaylar, now=None, atr=None, korelasyon=None):
        """adaylar: uzman profillerinin aday listesi (YZSecici biçimi). atr: {(profil, coin): ATR}. Gölgeye her geçerli aday yazılır;
        paper'a yalnız bütün kapılardan geçenler. Dönüş: dict(acilan=[id], golge=[id], red=[(aday, neden)])."""
        now = now or self.saat()
        acilan, golge, red = [], [], []
        for a in self.yz.sec(adaylar, self.karne):
            a_atr = (atr or {}).get((a["profil"], a["coin"]))
            vok, vneden = self._veri_ok(a["coin"], now)
            if a.get("neden") == "profil / coin / yön geçersiz": red.append((a, a["neden"])); continue
            if vok and a_atr and not self._golge_var(a):
                golge.append(self._bekleyen("golge", a, a_atr, GOLGE_NOMINAL, None, now))
            neden = None
            if not vok: neden = f"veri: {vneden}"
            elif not a_atr: neden = "veri: ATR yok"
            elif not a["izin"]: neden = a["neden"]
            else: neden = self._risk(a, a_atr, now, korelasyon)
            if neden is None:
                iid = self._paper_ac(a, a_atr, now)
                if isinstance(iid, str): neden = iid
                else: acilan.append(iid)
            self.db.execute("INSERT INTO sp_karar(ts, profil, coin, yon, strateji, izin, neden) VALUES(?,?,?,?,?,?,?)",
                            (now, a["profil"], a["coin"], a["yon"], a["strateji"], int(neden is None), neden))
            if neden: red.append((a, neden))
        self.db.commit()
        return dict(acilan=acilan, golge=golge, red=red)

    def _golge_var(self, a):
        return self.db.execute("SELECT 1 FROM sp_poz WHERE hesap='golge' AND durum IN ('bekliyor','acik') AND profil=? AND coin=? AND strateji=?",
                               (a["profil"], a["coin"], a["strateji"])).fetchone() is not None

    def _risk(self, a, a_atr, now, korelasyon):
        r = self.risk; acik = self.acik("paper")
        varlik = self.varlik()
        g = self._al("gun"); gkz = self.gun_kz(now)
        if g is None or g["gun"] != now - now % GUN: g = dict(gun=now - now % GUN, bas=varlik - gkz); self._yaz("gun", g)
        if -gkz >= r.gunluk_zarar_pct * g["bas"]: return f"günlük zarar sınırı (%{100 * r.gunluk_zarar_pct:g}) doldu"
        n, son = self.seri()
        if n >= r.kayip_serisi and son and now - son < r.bekleme_sn: return f"art arda {n} kayıp: {r.bekleme_sn // 60} dk bekleme"
        if len(acik) >= r.maks_acik: return f"en çok {r.maks_acik} açık Scalping pozisyonu"
        if any(x["coin"] == a["coin"] for x in acik): return "aynı coinde açık pozisyon var"
        if korelasyon is not None:
            for x in acik:
                k = korelasyon(a["coin"], x["coin"])
                if k is not None and abs(k) >= 0.8 and x["yon"] * (1 if k > 0 else -1) == a["yon"] and \
                        sum(1 for y in acik if y["yon"] == a["yon"]) >= 2:
                    return f"korelasyonlu aynı yönlü pozisyon sınırı ({x['coin']} ρ={k:.2f})"
        return None

    def _paper_ac(self, a, a_atr, now):
        _, bid, ask, _ = self.kot[a["coin"]]
        giris_tahmin = ask if a["yon"] > 0 else bid
        stop = giris_tahmin - a["yon"] * a["seviye"].sl_atr * a_atr
        acik_nom = sum(x["nominal"] or 0 for x in self.acik("paper"))
        q, nom, risk_usd = U.boyut(self.varlik(), giris_tahmin, stop, self.risk, acik_nom, self.m)
        if q <= 0: return "boyut sıfır (kaldıraçsız nominal tavanı / varlık)"
        if nom > self._al("nakit") + 1e-9: return "nakit yetersiz (kaldıraçsız)"
        pf = None
        if self.portfoy is not None:
            pf = f"scp:{a['profil']}:{a['coin']}:{a['strateji']}:{now}"
            ok, n = self.portfoy.rezerve(pf, "scalping", a["coin"], a["yon"], risk_usd,
                                         param_hash=f"{a['strateji']}:{json.dumps(a.get('param'), sort_keys=True)}",
                                         temel_tutar=self.varlik() * self.risk.islem_risk_pct)
            if not ok: return f"portföy kapısı: {n}"
        try:
            iid = self._bekleyen("paper", a, a_atr, nom, risk_usd, now, pf)
        except Exception:
            if pf: self.portfoy.geri_al(pf, "kayıt yazılamadı")
            raise
        self._yaz("nakit", self._al("nakit") - nom)          # rezervasyon dolumda onaylanır; dolum olmazsa geri alınır
        return iid

    def _bekleyen(self, hesap, a, a_atr, nominal, risk_usd, now, pf=None):
        s = a["seviye"]
        c = self.db.execute("""INSERT INTO sp_poz(hesap, profil, coin, yon, strateji, param, seviye, karar_ts, durum, risk_usd, nominal, atr,
            pf_anahtar, sozlesme) VALUES(?,?,?,?,?,?,?,?,'bekliyor',?,?,?,?,?)""",
                            (hesap, a["profil"], a["coin"], a["yon"], a["strateji"], json.dumps(a.get("param"), sort_keys=True),
                             json.dumps(dict(sl=s.sl_atr, tp=s.tp_atr, iz_tetik=s.iz_tetik_atr, iz_mesafe=s.iz_mesafe_atr)), now,
                             risk_usd, nominal, a_atr, pf, (U.SC_PAPER_PERP if hesap == "paper" else U.SC_GOLGE_PERP).hash()))
        return c.lastrowid

    def _doldur(self, r, ts, bid, ask, defter):
        if ts < r["karar_ts"]: return
        if ts - r["karar_ts"] > U.GIRIS_BEKLE_SN: self._iptal(r, "giriş için taze kotasyon gelmedi", ts); return
        s = json.loads(r["seviye"]); sev = U.Seviyeler(s["sl"], s["tp"], s["iz_tetik"], s["iz_mesafe"])
        tahmin = ask if r["yon"] > 0 else bid
        q = r["nominal"] / tahmin
        if r["hesap"] == "paper":                                    # gerçek dolumla risk rezervi aşılamaz
            stop = tahmin - r["yon"] * sev.sl_atr * r["atr"]
            q = min(q, U.boyut(r["risk_usd"] / self.risk.islem_risk_pct, tahmin, stop, self.risk, 0.0, self.m)[0])
        px, d = U.dolum(r["yon"], True, bid, ask, q, defter, self.m)
        ucret = self.m.ucret(q * px)
        p = U.Pozisyon(r["coin"], r["yon"], q, px, ts, r["atr"], sev, U.PROFILLER[r["profil"]].azami_pozisyon_dk * 60, ucret)
        nom_gercek = q * px
        if r["hesap"] == "paper":
            self._yaz("nakit", self._al("nakit") + r["nominal"] - nom_gercek)
            if r["pf_anahtar"] and self.portfoy is not None: self.portfoy.onayla(r["pf_anahtar"])
        self.db.execute("""UPDATE sp_poz SET durum='acik', giris_ts=?, giris_px=?, miktar=?, nominal=?, giris_spread_pct=?, giris_kayma_pct=?,
            giris_kayma_olculdu=?, giris_ucret=?, sl=?, tp=?, azami_ts=? WHERE id=?""",
                        (ts, px, q, nom_gercek, d["spread_pct"], d["kayma_pct"], int(d["kayma_olculdu"]), ucret, p.sl, p.tp, p.azami_ts, r["id"]))
        r = dict(r, durum="acik", giris_ts=ts, giris_px=px, miktar=q, nominal=nom_gercek, giris_ucret=ucret, giris_kayma_olculdu=int(d["kayma_olculdu"]))
        self.poz[r["id"]] = (r, p)
        self.olay("giris", r["id"], f"{U.YON_AD[r['yon']]} {r['coin']} {q:.6g} @ {px:.6g} SL {p.sl:.6g} TP {p.tp:.6g}", ts)

    def _iptal(self, r, neden, now):
        self.db.execute("UPDATE sp_poz SET durum='iptal', cikis_neden=? WHERE id=? AND durum='bekliyor'", (neden, r["id"]))
        if r["hesap"] == "paper":
            self._yaz("nakit", self._al("nakit") + (r["nominal"] or 0))
            if r["pf_anahtar"] and self.portfoy is not None:
                self.portfoy.geri_al(r["pf_anahtar"], neden)
        self.olay("iptal", r["id"], neden, now)

    def _pozisyon(self, r):
        s = json.loads(r["seviye"]); sev = U.Seviyeler(s["sl"], s["tp"], s["iz_tetik"], s["iz_mesafe"])
        p = U.Pozisyon(r["coin"], r["yon"], r["miktar"], r["giris_px"], r["giris_ts"], r["atr"], sev,
                       U.PROFILLER[r["profil"]].azami_pozisyon_dk * 60, r["giris_ucret"] or 0.0)
        p.iz_log = json.loads(r["iz_log"] or "[]")
        if p.iz_log: p.iz = p.iz_log[-1]["iz"]; p.en_iyi = p.iz_log[-1]["en_iyi"]
        return p

    def _kapat(self, pid, ts, bid, ask, neden, defter, bosluk):
        r, p = self.poz.pop(pid)
        px, d = U.dolum(r["yon"], False, bid, ask, p.miktar, defter, self.m)
        cu = self.m.ucret(p.miktar * px)
        oranlar = {int(h): o for h, o in self.db.execute("SELECT saat, oran FROM sp_fonlama WHERE coin=? AND saat>? AND saat<=?",
                                                         (r["coin"], p.giris_ts, ts))}
        fo, bil, _ = U.fonlama(r["yon"], p.miktar * p.giris_px, p.giris_ts, ts, oranlar, self.m)
        mu = U.muhasebe(r["yon"], p.miktar, p.giris_px, px, p.giris_ucret, cu, fo)
        sinif, kn = U.kanit_durumu(bool(r["giris_kayma_olculdu"]) and d["kayma_olculdu"], bil, self.m.ucret_dogrulandi)
        net_r = mu["net"] / r["risk_usd"] if r.get("risk_usd") else mu["net"] / max(1e-12, p.miktar * abs(p.giris_px - p.sl))
        self.db.execute("""UPDATE sp_poz SET durum='kapandi', cikis_ts=?, cikis_px=?, cikis_neden=?, cikis_spread_pct=?, cikis_kayma_pct=?,
            cikis_kayma_olculdu=?, cikis_ucret=?, fonlama=?, fonlama_bilinmeyen=?, brut=?, net=?, net_r=?, kanit_sinifi=?, kanit_neden=?,
            bosluk=?, iz=?, iz_log=? WHERE id=?""",
                        (ts, px, neden, d["spread_pct"], d["kayma_pct"], int(d["kayma_olculdu"]), cu, fo, bil, mu["brut"], mu["net"], net_r,
                         sinif, "; ".join(kn), int(bosluk), p.iz, json.dumps(p.iz_log), pid))
        if r["hesap"] == "paper":
            self._yaz("nakit", self._al("nakit") + r["nominal"] + mu["net"])
            if r["pf_anahtar"] and self.portfoy is not None: self.portfoy.kapat(r["pf_anahtar"], mu["net"])
        self.olay("cikis", pid, f"{neden} @ {px:.6g} net {mu['net']:+.4f} ({sinif}{', boşluk' if bosluk else ''})", ts)
        return pid

    # -- rapor
    def ozet(self, now=None):
        now = now or self.saat()
        kap = [dict(r) for r in self.db.execute("SELECT * FROM sp_poz WHERE durum='kapandi' ORDER BY cikis_ts DESC LIMIT 200")]
        def say(h):
            x = [r for r in kap if r["hesap"] == h]
            return dict(n=len(x), net=round(sum(r["net"] for r in x), 4), kazanan=sum(1 for r in x if r["net"] > 0),
                        arastirma=sum(1 for r in x if r["kanit_sinifi"] == "ARASTIRMA"))
        return dict(surum=U.URUN_SURUM, model="kripto PERP PAPER (sabit ödeme yok)", varlik=round(self.varlik(), 4),
                    nakit=round(self._al("nakit"), 4), baslangic=self._al("baslangic"), gun_kz=round(self.gun_kz(now), 4),
                    acik=self.acik("paper"), golge_acik=len(self.acik("golge")), paper=say("paper"), golge=say("golge"),
                    son_islemler=kap[:30], risk=U.asdict(self.risk),
                    karne=dict(var=self.karne is not None, hucre=sum(len(v) for v in ((self.karne or {}).get("hucreler") or {}).values())),
                    son_red=[dict(r) for r in self.db.execute("SELECT ts, profil, coin, yon, strateji, neden FROM sp_karar WHERE izin=0 ORDER BY id DESC LIMIT 20")])


# ---------------------------------------------------------------------------------------------------------- canlı uzmanlar
class Uzmanlar:
    """Dokuz bağımsız profil uzmanı (canlı). 1 dk mumlardan UTC hizalı profil barları üretir (eksik dakikalı bar ÜRETİLMEZ — lab ile
    aynı utc_birlestir kuralı), bar kapanışında aday üretir ve motorun trailing güncellemesini çağırır.
    Strateji kaynakları: (1) perp karnesindeki ayarlı hücreler (kanıt kapısı motorda), (2) gösterge havuzunun varsayılan
    parametreli stratejileri — yalnız GÖLGE ölçümü için (karnede kanıtı olmadığından paper'a gidemezler)."""

    EN_AZ_BAR = 64

    def __init__(self, karne=None, varsayilan_golge=True, en_cok_bar=400):
        from nexora.v8 import egitim as E
        self.E, self.karne, self.en_cok = E, karne, en_cok_bar
        self.bar = {}                     # (coin, dk) → [(t, o, h, l, c, v)]
        self.kova = {}                    # (coin, dk) → [1 dk mumlar]
        self.varsayilan = [(f"g:{k}", E.VARSAYILAN[k]) for k, *_ in E.OZELLIKLER] if varsayilan_golge else []

    def tohumla(self, coin, dk, barlar):
        self.bar[(coin, dk)] = list(barlar)[-self.en_cok:]

    def _stratejiler(self, profil, coin):
        h = (((self.karne or {}).get("hucreler") or {}).get(profil) or {}).get(coin) or {}
        out = [(s, x.get("param") or {}, x.get("seviye")) for s, x in h.items()]
        ad = {s for s, *_ in out}
        return out + [(s, p, None) for s, p in self.varsayilan if s not in ad]

    def mum(self, coin, m1):
        """Kapanmış 1 dk mum (t = başlangıç). Dönüş: (adaylar, atr {(profil, coin): ATR}, kapanan [(profil, t_bitis, kapanış)])."""
        import numpy as np
        adaylar, atrs, kapanan = [], {}, []
        for prof in U.PROFILLER.values():
            dk = prof.mum_dk; sn = dk * 60; anahtar = (coin, dk)
            b0 = int(m1[0]) - int(m1[0]) % sn
            kv = self.kova.setdefault(anahtar, [])
            if kv and kv[0][0] - kv[0][0] % sn != b0: kv.clear()           # yeni kova; önceki eksik kaldıysa bar üretilmez
            kv.append(tuple(m1[:6]))
            if int(m1[0]) + 60 != b0 + sn: continue                          # bar henüz kapanmadı
            b = self.E.utc_birlestir(kv, dk); kv.clear()
            if not len(b): continue                                         # eksik dakika: bar yok (boşluk doldurulmaz)
            L = self.bar.setdefault(anahtar, [])
            if L and L[-1][0] + sn != b[0][0]: L.clear()                    # profil barında boşluk: durum sıfırlanır (ısınma)
            L.append(tuple(float(x) for x in b[0])); del L[:-self.en_cok]
            t_bitis = int(b[0][0]) + sn; kapanan.append((prof.id, t_bitis, float(b[0][4])))
            if len(L) < self.EN_AZ_BAR: continue
            arr = np.asarray(L, float); a = dict(t=arr[:, 0].astype(np.int64), o=arr[:, 1], h=arr[:, 2], l=arr[:, 3], c=arr[:, 4], v=arr[:, 5])
            x = U.atr(list(a["h"]), list(a["l"]), list(a["c"]), prof.atr_n)
            if not x: continue
            atrs[(prof.id, coin)] = x
            from nexora.v8 import scalp_lab_perp as LP
            for s, p, sev in self._stratejiler(prof.id, coin):
                try: y = int(LP.sinyal(a, s, p)[-1])
                except Exception: continue                                   # bozuk parametre: aday yok
                if y: adaylar.append(dict(profil=prof.id, coin=coin, yon=y, strateji=s, param=p, guven=0.5,
                                          seviye_oneri=sev or {}, karar_ts=t_bitis))
        return adaylar, atrs, kapanan
