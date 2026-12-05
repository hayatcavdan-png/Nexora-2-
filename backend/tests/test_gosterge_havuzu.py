"""8.0 İndikatör Havuzu testleri: oy kuralları, en az 10 gösterge, küme oyu, geleceği görmeme, Scalping bağlantısı (yalnız gölge),
BTC / Hyperliquid gölge ölçümü (HL veritabanına yazmaz, girişten sonraki mumu kullanmaz), ekran (örnek veri yok)."""
import hashlib, json, os, random, shutil, sqlite3, sys, tempfile, threading, unittest, urllib.error, urllib.request
from unittest import mock

from nexora import gosterge_havuzu as GH, havuz_ekran, havuz_golge as HG
from nexora.scalp_gosterge import GOSTERGELER, Gostergeler

try:
    import numpy as np
except ImportError:                      # sunucuda numpy yok: laboratuvar eşitlik testi atlanır
    np = None

NOW = 1796000000


def mumlar(n=900, tf=60, t0=1790000000, tohum=7, vb=True):
    r = random.Random(tohum); c = 100.0; out = []
    for i in range(n):
        o = c; c = max(1.0, c * (1 + r.gauss(0, 0.002))); h = max(o, c) * (1 + abs(r.gauss(0, 0.0008)))
        l = min(o, c) * (1 - abs(r.gauss(0, 0.0008))); v = r.uniform(5, 50)
        out.append((t0 + i * tf, o, h, l, c, v, v * r.uniform(0.3, 0.7) if vb else None))
    return out


def model_dict(esik=0.0, w=None):
    kumeler = [dict(ad="Trend", uyeler=["ema50", "ema100", "ema200"]), dict(ad="RSI", uyeler=["rsi"]), dict(ad="MACD", uyeler=["macd"])]
    return dict(kumeler=kumeler, agirlik=w or [1.0, -0.5, 0.3], sabit=0.0, esik=esik)


def karne_dict(grup="scalping", tf=60, durum="golge", **k):
    h = dict(tf=tf, vade_sn=tf, durum=durum, model=model_dict(**k), test=dict(n=500, oran=56.0, ci_alt=55.0))
    return dict(gruplar={grup: dict(ad=grup, hucreler=[h])})


class Havuz(unittest.TestCase):
    def test_her_gostergenin_oy_kurali_ve_karti_var(self):
        self.assertEqual({k for k, *_ in GH.ADAYLAR}, set(GH.OY))
        self.assertTrue({k for k, *_ in GOSTERGELER} <= set(GH.OY))
        self.assertEqual(len(GH.ADAYLAR), len(GOSTERGELER) + 77)            # 8.0.1: 77 standart gösterge eklendi
        self.assertEqual(len(GH.kartlar()), len(GH.ADAYLAR))
        self.assertEqual(len(GH.YON_SIRA), len(GH.ADAYLAR) - 3)             # ADX, ATR kalite; OBI yalnız canlı → 121 aday
        self.assertGreater(len(GH.YON_SIRA), GH.HAVUZ_BOYU)
        self.assertNotIn("obi", GH.YON_SIRA)
        roller = {k["kod"]: k["rol"] for k in GH.kartlar()}
        self.assertEqual(roller["adx"], "kalite"); self.assertEqual(roller["obi"], "canli"); self.assertEqual(roller["rsi"], "yon")

    def test_isinmadan_once_on_gosterge_yok_sonra_cogu_okunur(self):
        gs = Gostergeler(); say = []
        for m in mumlar(700): say.append(GH.okunan_sayisi(gs.ekle(m)))
        self.assertLess(say[0], GH.EN_AZ_GOSTERGE)
        self.assertGreaterEqual(say[-1], 40)
        self.assertTrue(all(-1 <= (x or 0) <= 1 for x in GH.oylar(gs.g).values()))

    def test_gelecegi_gormez_onek_degismezligi(self):
        """Bir mumdaki oylar, sonradan gelen mumlardan etkilenmez (tam seri ile önek ayrı ayrı hesaplanır)."""
        m = mumlar(650, tohum=11)
        gs = Gostergeler(); tam = []
        for x in m: tam.append(GH.oylar(gs.ekle(x)))
        for k in (300, 480, 649):
            gp = Gostergeler(); g = None
            for x in m[:k + 1]: g = gp.ekle(x)
            self.assertEqual(GH.oylar(g), tam[k])

    def test_on_goslergeden_az_okununca_karar_yok(self):
        md = GH.HavuzModeli(model_dict())
        g = dict(c=100.0, ema50=99.0, rsi=60.0)                              # yalnız 2 gösterge okunur
        self.assertIsNone(md.karar(g))

    def test_kume_tek_oy_ve_eksi_agirlik_ters_yon(self):
        gs = Gostergeler(); g = None
        for x in mumlar(700, tohum=3): g = gs.ekle(x)
        v = GH.oylar(g)
        md = GH.HavuzModeli(model_dict(w=[2.0, 0.0, 0.0]))
        trend = sum(v[k] or 0 for k in ("ema50", "ema100", "ema200")) / 3
        self.assertAlmostEqual(md.kume_oylari(v)[0], trend)                 # küme: üyelerin ORTALAMASI (üç oy değil)
        k = md.karar(g)
        self.assertEqual(k["yon"], (trend > 0) - (trend < 0))
        ters = GH.HavuzModeli(model_dict(w=[-2.0, 0.0, 0.0])).karar(g)
        self.assertEqual(ters["yon"], -k["yon"])
        self.assertGreaterEqual(k["okunan"], GH.EN_AZ_GOSTERGE)
        yuksek = GH.HavuzModeli(model_dict(esik=0.49, w=[0.1, 0.0, 0.0])).karar(g)
        self.assertEqual(yuksek["yon"], 0)                                   # eşik geçilmezse yön yok

    def test_karne_modelleri_elenen_hesaplanmaz(self):
        self.assertEqual(set(GH.modeller(karne_dict(durum="golge"), "scalping")), {60})
        self.assertEqual(GH.modeller(karne_dict(durum="elendi"), "scalping"), {})
        self.assertEqual(set(GH.modeller(karne_dict(durum="elendi"), "scalping", hepsi=True)), {60})
        self.assertEqual(GH.onayli(karne_dict(durum="golge"), "scalping"), {})
        self.assertEqual(set(GH.onayli(karne_dict(durum="onay"), "scalping")), {60})

    @unittest.skipIf(np is None, "numpy yok (laboratuvar yalnız geliştirme ortamında)")
    def test_laboratuvar_ile_canli_ayni_karari_verir(self):
        import havuz_lab as L
        gs = Gostergeler(); V, beklenen = [], []
        md_d = model_dict(esik=0.01); md = GH.HavuzModeli(md_d)
        for x in mumlar(800, tohum=5):
            g = gs.ekle(x)
            if GH.okunan_sayisi(g) < GH.EN_AZ_GOSTERGE: continue
            V.append(GH.oy_dizisi(g)); beklenen.append(md.karar(g)["yon"])
        X = L.kume_matrisi(np.array(V, np.int8), [k["uyeler"] for k in md_d["kumeler"]])
        yon, _ = L.yonler(np.array([md_d["sabit"]] + md_d["agirlik"]), X, md_d["esik"])
        self.assertEqual(yon.tolist(), beklenen)


class ScalpingBaglantisi(unittest.TestCase):
    def test_havuz_stratejisi_golgede_olculur_onaysiz_aktif_yok(self):
        from nexora import scalp_master as M
        from nexora.scalp_motor import CoinMotor
        db = sqlite3.connect(":memory:")
        m = M.Master(db, saat=lambda: NOW, karne={}, havuz_karne=karne_dict(durum="golge"))
        self.assertIn("havuz", m.tum_stratejiler())
        self.assertEqual(m.aktif_izin("havuz", 60, "BTC"), (False, "backtest karnesinde onay yok"))
        mot = CoinMotor("BTC", havuz=m.havuz); goren = 0
        for x in mumlar(700, tohum=9):
            for k in mot.mum(x):
                s = k.oylar.get("havuz")
                if k.tf == 60 and s:
                    goren += 1; self.assertIn(s.yon, (1, -1)); self.assertGreaterEqual(len(s.gostergeler), 1)
                    self.assertIn("İndikatör Havuzu", s.neden)
                if k.tf != 60: self.assertNotIn("havuz", k.oylar)          # modeli olmayan vadede hesaplanmaz
        self.assertGreater(goren, 0)

    def test_onayli_havuz_hucresi_aktif_izin_kuralina_girer(self):
        from nexora import scalp_master as M
        db = sqlite3.connect(":memory:")
        m = M.Master(db, saat=lambda: NOW, karne={}, havuz_karne=karne_dict(durum="onay"))
        self.assertIsNotNone(m.hucre("havuz", 60, "ETH"))
        izin, neden = m.aktif_izin("havuz", 60, "ETH")
        self.assertFalse(izin); self.assertIn("canlı gölge teyidi", neden)   # onay tek başına yetmez

    def test_karne_verilmeyen_testlerde_havuz_dosyasi_okunmaz(self):
        from nexora import scalp_master as M
        m = M.Master(sqlite3.connect(":memory:"), saat=lambda: NOW, karne={})
        self.assertEqual(m.havuz, {}); self.assertNotIn("havuz", m.tum_stratejiler())


class BtcGolge(unittest.TestCase):
    def test_yalniz_kapanmis_mum_ve_sonuc(self):
        tf = 14400; bas = NOW - 700 * tf - (NOW % tf)
        seri = mumlar(702, tf=tf, t0=bas, tohum=4)                         # son mum henüz kapanmamış olabilir
        db = HG.db_ac(":memory:")
        now = seri[-1][0] + tf - 60                                          # son mum açık
        r = HG.btc_turu(db, karne_dict("btc", tf), now, getir=lambda t: seri if t == tf else [])
        satir = db.execute("SELECT t, yon, okunan, durum FROM hv_btc WHERE tf=? ORDER BY t", (tf,)).fetchall()
        self.assertEqual(r["yeni"], HG.SON_BTC)
        self.assertEqual(satir[-1][0], seri[-2][0] + tf)                     # son KAPANMIŞ mumun kapanışı
        self.assertTrue(all(s[2] >= GH.EN_AZ_GOSTERGE for s in satir))
        self.assertEqual(satir[-1][3], "acik")
        r2 = HG.btc_turu(db, karne_dict("btc", tf), now + tf, getir=lambda t: seri if t == tf else [])
        self.assertGreaterEqual(r2["kapanan"], 1)
        k = db.execute("SELECT giris_px, cikis_px, getiri_pct FROM hv_btc WHERE tf=? AND t=?", (tf, seri[-1][0])).fetchone()
        self.assertEqual((k[0], k[1]), (seri[-1][1], seri[-1][4]))           # sonuç = bir sonraki mumun açılış → kapanış
        oz = HG.btc_ozet(db)
        self.assertEqual(oz[0]["tf"], tf); self.assertIsNotNone(oz[0]["son"])

    def test_modelsiz_hucrede_karar_yok_okuma_var(self):
        tf = 86400; seri = mumlar(400, tf=tf, t0=NOW - 400 * tf - NOW % tf, tohum=2)
        db = HG.db_ac(":memory:")
        HG.btc_turu(db, {}, NOW, getir=lambda t: seri if t == tf else [])
        rows = db.execute("SELECT yon, okunan FROM hv_btc").fetchall()
        self.assertTrue(rows); self.assertTrue(all(r[0] is None and r[1] >= GH.EN_AZ_GOSTERGE for r in rows))


class SahteHl:
    """candleSnapshot: istenen aralığı ve GİRİŞTEN SONRAKİ uç değerli mumları da döndürür (servis bunları atmalı)."""

    def __init__(self, seri):
        self.seri = seri; self.istek = []

    def info(self, govde):
        q = govde["req"]; self.istek.append(q)
        bas, bit = q["startTime"] // 1000, q["endTime"] // 1000
        out = [m for m in self.seri if bas <= m[0] <= bit + 3 * 900]
        return [dict(t=m[0] * 1000, T=(m[0] + 899) * 1000, o=str(m[1]), h=str(m[2] * (50 if m[0] + 900 > bit else 1)),
                     l=str(m[3]), c=str(m[4] * (3 if m[0] + 900 > bit else 1)), v=str(m[5]), n=1) for m in out]


class HlGolge(unittest.TestCase):
    def _hl_db(self, d):
        from nexora import hl
        yol = os.path.join(d, "hl.db"); o = hl.Olcer(yol, istemci=object()); o.db.close()
        db = sqlite3.connect(yol)
        db.execute("INSERT INTO hl_sinyal(id, wallet, coin, yon, giris_ts, giris_px, durum) VALUES(1,'0xa','BTC',1,?,100,'acik')", (NOW - 600,))
        db.execute("INSERT INTO hl_sinyal(id, wallet, coin, yon, giris_ts, giris_px, durum, getiri_pct, getiri_net_pct) "
                   "VALUES(2,'0xb','ETH',-1,?,100,'kapandi',1.5,1.2)", (NOW - 5 * 86400,))
        db.commit(); db.close()
        return yol

    def _ozet(self, yol):
        return hashlib.sha256(open(yol, "rb").read()).hexdigest()

    def test_girisinden_sonraki_mumu_kullanmaz_ve_hl_db_degismez(self):
        with tempfile.TemporaryDirectory() as d:
            yol = self._hl_db(d); once = self._ozet(yol)
            seri = mumlar(9000, tf=900, t0=NOW - 7000 * 900 - NOW % 900, tohum=8, vb=False)
            ist = SahteHl(seri); db = HG.db_ac(os.path.join(d, "havuz.db"))
            karne = karne_dict("hl", 900, durum="elendi")                    # süzgeç: elenen hücrenin modeli de ölçülür
            r = HG.hl_turu(db, karne, NOW, ist=ist, hl_yol=yol)
            self.assertEqual(r["yeni"], 2)
            self.assertEqual(self._ozet(yol), once)                          # kopya veritabanına hiçbir şey yazılmadı
            s1 = db.execute("SELECT * FROM hv_hl WHERE sinyal_id=1").fetchone()
            bit = NOW - 600
            beklenen = [m for m in seri if bit - HG.ISINMA * 900 <= m[0] and m[0] + 900 <= bit]
            g = HG.okumalar([(m[0], m[1], m[2], m[3], m[4], m[5], None) for m in beklenen], 1)[0][1]
            k = HG.karar_kaydi(g, GH.HavuzModeli(model_dict()))
            self.assertEqual(json.loads(s1["oylar"]), {a: b for a, b in k["oylar"].items()})
            self.assertEqual(s1["havuz_yon"], k["yon"])
            self.assertEqual(s1["uyum"], 0 if not k["yon"] else (1 if k["yon"] == 1 else -1))
            self.assertEqual(s1["durum"], "acik"); self.assertEqual(s1["geriye"], 0)
            s2 = db.execute("SELECT durum, getiri_net_pct, geriye FROM hv_hl WHERE sinyal_id=2").fetchone()
            self.assertEqual((s2[0], s2[1], s2[2]), ("kapandi", 1.2, 1))     # geriye dönük, kapanmış sonuç kopyalandı
            # kaynak sinyal kapanınca sonuç kopyalanır; HL veritabanını yalnız test değiştirir
            k_ = sqlite3.connect(yol); k_.execute("UPDATE hl_sinyal SET durum='kapandi', getiri_pct=-0.4, getiri_net_pct=-0.5 WHERE id=1")
            k_.commit(); k_.close()
            r2 = HG.hl_turu(db, karne, NOW + 60, ist=ist, hl_yol=yol)
            self.assertEqual(r2["kapanan"], 1)
            oz = HG.hl_ozet(db)
            self.assertEqual(oz["kapanan"], 2); self.assertIn("veri birikiyor", oz["hukum"])

    def test_hl_db_yoksa_sessizce_atlar(self):
        db = HG.db_ac(":memory:")
        self.assertEqual(HG.hl_turu(db, {}, NOW, ist=None, hl_yol="/yok/hl.db")["yeni"], 0)


class Ekran(unittest.TestCase):
    def test_karne_yokken_ornek_veri_yok(self):
        with tempfile.TemporaryDirectory() as d:
            e = havuz_ekran.ekran(NOW, karne={}, havuz_db=os.path.join(d, "yok.db"), scalp_db=os.path.join(d, "yok2.db"))
        self.assertFalse(e["karne_var"]); self.assertEqual(e["gruplar"], [])
        self.assertEqual(len(e["kartlar"]), len(GH.ADAYLAR)); self.assertTrue(all(k["lab"] == [] for k in e["kartlar"]))
        self.assertTrue(all(k["havuzda"] is None and k["sira"] is None for k in e["kartlar"]))   # seçim yok → uydurma sıra yok
        self.assertIsNone(e["canli"]["scalping"]); self.assertFalse(e["canli"]["servis_var"])
        self.assertEqual(e["en_az_gosterge"], 10)

    def test_karne_ile_hucre_ve_kart_laboratuvari(self):
        k = karne_dict("scalping", 60, durum="elendi")
        h = k["gruplar"]["scalping"]["hucreler"][0]
        h.update(olcut="ikili", kumeler=[dict(ad="Trend", uyeler=["ema50", "ema100"], agirlik=0.5)],
                 gostergeler=[dict(kod="ema50", deger=49.1, n=1000, elendi=False, kume="Trend", agirlik=0.5),
                              dict(kod="rvol", deger=50.0, n=1000, elendi=True, neden="bilgi taşımıyor")])
        with tempfile.TemporaryDirectory() as d:
            e = havuz_ekran.ekran(NOW, karne=k, havuz_db=os.path.join(d, "yok.db"), scalp_db=os.path.join(d, "yok2.db"))
        self.assertEqual(e["gruplar"][0]["hucreler"][0]["durum_ad"], "Elendi")
        kart = {x["kod"]: x for x in e["kartlar"]}
        self.assertEqual(kart["ema50"]["kullanilan_hucre"], 1); self.assertEqual(kart["rvol"]["elenen_hucre"], 1)

    def test_hucre_sayaci_ve_grup_kodu(self):
        k = karne_dict("scalping", 180, durum="golge")
        k["gruplar"]["scalping"]["hucreler"][0]["gostergeler"] = [dict(kod="ema50", deger=49.1, n=1000, elendi=False, kume="T", agirlik=-0.1)]
        with tempfile.TemporaryDirectory() as d:
            e = havuz_ekran.ekran(NOW, karne=k, havuz_db=os.path.join(d, "yok.db"), scalp_db=os.path.join(d, "yok2.db"))
        self.assertEqual(e["hucre_sayac"], dict(onay=0, golge=1, elendi=0))
        lab = {x["kod"]: x for x in e["kartlar"]}["ema50"]["lab"][0]
        self.assertEqual((lab["grup_kod"], lab["hucre_durum"]), ("scalping", "golge"))

    def test_ozet_golge_veritabanina_yazmaz(self):
        with tempfile.TemporaryDirectory() as d:
            bos = os.path.join(d, "bos.db"); sqlite3.connect(bos).close()           # şemasız dosya
            self.assertFalse(HG.ozet(bos, NOW)["var"])
            yol = os.path.join(d, "h.db")
            db = HG.db_ac(yol); HG._yaz(db, "nabiz", NOW); db.commit(); db.close()
            once = hashlib.sha256(open(yol, "rb").read()).hexdigest()
            o = HG.ozet(yol, NOW + 60)
            self.assertTrue(o["var"]); self.assertEqual(o["veri_yasi_sn"], 60)
            self.assertEqual(hashlib.sha256(open(yol, "rb").read()).hexdigest(), once)


class GercekKarne(unittest.TestCase):
    """Depodaki karne (havuz_lab.py çıktısı) kurallarla tutarlı mı? Sayıları sabitlemez; kuralı denetler."""
    def setUp(self):
        self.k = GH.karne_yukle()
        if not self.k: self.skipTest("karne yok")

    def test_durumlar_kurala_uygun_ve_en_az_on_gosterge(self):
        basabas = self.k["yontem"]["basabas_pct"]
        for kod, G in self.k["gruplar"].items():
            for h in G["hucreler"]:
                if h.get("okunan_min") is not None: self.assertGreaterEqual(h["okunan_min"], GH.EN_AZ_GOSTERGE)
                dg, t = h.get("dogrulama"), h.get("test")
                ikili = h["olcut"] == "ikili"
                if h["durum"] == "onay":
                    self.assertLess(dg["p_holm"], 0.05)
                    self.assertGreater(t["ci_alt"] if ikili else t["alt"], basabas if ikili else 0)
                    self.assertGreaterEqual(t["n"], 200)
                elif h["durum"] == "golge":           # doğrulamada maliyet / ödeme sonrası artı olmalı (ikili: başa baş üstü)
                    self.assertGreater(dg["oran"] if ikili else dg["ort"], basabas if ikili else 0)
                else:
                    self.assertEqual(h["durum"], "elendi")
                    if dg: self.assertLessEqual(dg["oran"] if ikili else dg["ort"], basabas if ikili else 0)

    def test_yalniz_gecen_hucreler_canli_model_olur(self):
        for grup, G in self.k["gruplar"].items():
            gecen = {h["tf"] for h in G["hucreler"] if h["durum"] in ("onay", "golge")}
            self.assertEqual(set(GH.modeller(self.k, grup)), gecen)
            self.assertEqual(set(GH.onayli(self.k, grup)), {h["tf"] for h in G["hucreler"] if h["durum"] == "onay"})


@unittest.skipIf(np is None, "numpy yok")
class LabOlcut(unittest.TestCase):
    def test_ikili_olumlu_basa_bas_ustu_demek(self):
        import havuz_lab as L
        self.assertFalse(L._olumlu("ikili", dict(n=1000, oran=53.0)))          # %50 üstü ama başa baş altı: olumlu DEĞİL
        self.assertTrue(L._olumlu("ikili", dict(n=1000, oran=54.5)))
        self.assertFalse(L._olumlu("getiri", dict(n=1000, ort=-0.001)))
        self.assertTrue(L._olumlu("getiri", dict(n=1000, ort=0.001)))


class SunucuUcu(unittest.TestCase):
    def test_havuz_yalniz_kurucuya(self):
        d = tempfile.mkdtemp()
        env = mock.patch.dict(os.environ, dict(NEXORA_API_KEY="k", NEXORA_DB=os.path.join(d, "p.db"), UYELIK_DB=os.path.join(d, "u.db"),
                                               HAVUZ_DB=os.path.join(d, "h.db"), SCALP_MASTER_DB=os.path.join(d, "s.db"),
                                               NEXORA_V8_EGITIM_DIR=os.path.join(d, "eg"), NEXORA_V8_USTA_DIR=os.path.join(d, "us"),
                                               NEXORA_V8_PORTFOY=os.path.join(d, "pf.db")))
        os.makedirs(os.path.join(d, "eg")); os.makedirs(os.path.join(d, "us", "giden"))
        with open(os.path.join(d, "eg", "HL_015.json"), "w") as f:
            json.dump(dict(kanit_turu="fixture", model=dict(tur="lojistik"), model_hash="m1", gostergeler=["rsi", "adx"],
                           aileler=["momentum", "trend_guc"], parametre={"rsi": [14]}, holdout=dict(dlog=-0.01, ev=-0.2),
                           arama=dict(motor="yerel", deneme=3), aktivasyon=dict(izin=False, neden=["bağımsız aile 2 < 10"])), f)
        with open(os.path.join(d, "us", "giden", "HL_015.json"), "w") as f:
            json.dump(dict(ozet=dict(tamam=7), hata={}, adimlar=dict(denetim=dict(karar="arastirma"), golge=dict(olgun_etiket_bu_model=0),
                                                                    risk=dict(sampiyon=None))), f)
        env.start(); dizin = mock.patch("nexora.hesap.DIZIN", os.path.join(d, "hesap")); dizin.start()
        hdb = mock.patch.object(HG, "DB", os.path.join(d, "h.db")); hdb.start()
        try:
            sys.modules.pop("server", None)
            import server
            from http.server import ThreadingHTTPServer
            srv = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            def call(path, body=None, **h):
                req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers=h,
                                             method="GET" if body is None else "POST")
                try:
                    with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
                except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
            try:
                c, x = call("/havuz", **{"X-API-Key": "k"})
                self.assertEqual(c, 200); self.assertEqual(x["en_az_gosterge"], 10); self.assertEqual(x["mod"], "PAPER")
                self.assertFalse(x["canli"]["servis_var"]); self.assertIsNone(x["canli"]["scalping"])
                self.assertFalse(os.path.exists(os.path.join(d, "h.db")))      # ekran okuması gölge veritabanı yaratmaz
                v8 = x["v8"]; ps = {p["id"]: p for p in v8["profiller"]}
                self.assertEqual(len(ps), 27)
                self.assertEqual(ps["HL_015"]["egitim"]["model_hash"], "m1"); self.assertFalse(ps["HL_015"]["egitim"]["aktivasyon"])
                self.assertEqual(ps["HL_015"]["ajan"]["denetim"], "arastirma")
                self.assertIsNone(ps["BTC_240"]["egitim"]); self.assertIsNone(ps["BTC_240"]["ajan"])     # dosya yok → uydurma yok
                self.assertTrue(all(p["risk"]["paper_izni"] is False for p in ps.values()))
                self.assertEqual(v8["portfoy"], dict(var=False, kill=None, acik=0))
                self.assertFalse(os.path.exists(os.path.join(d, "pf.db")))     # ekran okuması portföy dosyası yaratmaz
                tok = call("/uye/kayit", {"eposta": "hv@x.co", "parola": "parola-123"})[1]["oturum"]
                self.assertEqual(call("/havuz", **{"X-Oturum": tok})[0], 403)
                self.assertEqual(call("/havuz")[0], 401)
            finally:
                srv.shutdown(); srv.server_close()
        finally:
            hdb.stop(); dizin.stop(); env.stop(); sys.modules.pop("server", None); shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
