"""6.0 Yönetici Operasyon Merkezi: değer eğrisi, grup metrikleri, risk, sermaye, sistem ölçümü, üyeler, aşamalar,
grup durdur/başlat (HL ve BTC motor kapıları), arka plan önbelleği ve sunucu uçları."""
import json, os, shutil, sqlite3, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
from unittest import mock

from nexora import arka_onbellek, btc_v2, hl_paper, operasyon as O
from tests.test_komuta import Ortam, NOW, BUGUN
from tests import test_hl_paper as THP
from tests.test_btc_v2 import Quoter, seri


class EgriTests(unittest.TestCase):
    def test_egri_geriye_dogru_ve_donem(self):
        e = O.Egri([(100, 2.0), (200, -1.0), (300, 0.5)], simdi=110.0, acik=1.0, now=400)
        self.assertEqual(e(400), 110.0)                                  # şimdi: açık K/Z dahil
        self.assertEqual(e(350), 109.0)                                  # şimdiki açık K/Z çıkar
        self.assertEqual(e(250), 108.5); self.assertEqual(e(50), 107.5)
        d = O.donem(e, 400, 150)                                         # 250 → 400
        self.assertEqual(d["kz"], 1.5); self.assertAlmostEqual(d["pct"], 1.5 / 108.5 * 100, places=2)
        self.assertEqual(O.donem(O.Egri([], None, 0, 400), 400, 10), dict(kz=None, pct=None))

    def test_basamak_egri_ve_seri(self):
        b = O.BasamakEgri([(1000, 100.0), (2000, 104.0)], simdi=105.0, now=3000, bas=100.0)
        self.assertEqual(b(500), 100.0); self.assertEqual(b(1500), 100.0); self.assertEqual(b(2500), 104.0); self.assertEqual(b(3000), 105.0)
        s = O.seri(O.Egri([], 50.0, 0, NOW), NOW, "1G")
        self.assertEqual(len(s), 25); self.assertEqual(s[-1], [round(NOW), 50.0])
        self.assertEqual(len(O.seri(O.Egri([(NOW - 5 * 86400, 1.0)], 50.0, 0, NOW), NOW, "TUM")), 41)

    def test_maks_dusus(self):
        e = O.Egri([(NOW - 10 * 86400, 10.0), (NOW - 5 * 86400, -20.0)], simdi=90.0, acik=0.0, now=NOW)
        self.assertAlmostEqual(O.maks_dusus(e, NOW), 20 / 110 * 100, places=2)  # 100 → 110 → 90

    def test_seviye(self):
        self.assertEqual([O.seviye(x) for x in (0, 34, 35, 59, 60, 79, 80, 100)],
                         ["dusuk", "dusuk", "orta", "orta", "yuksek", "yuksek", "kritik", "kritik"])
        self.assertIsNone(O.seviye(None))


class GrupTests(Ortam):
    AYAR = dict(daily_loss_pct=0.05, toplam_risk=0.40, max_positions=8, max_pos_pct=0.05)

    def test_solana(self):
        g = O.grup_solana(self.sol, NOW, self.AYAR, baslangic=100.0, nabiz=NOW - 60, takip=7)
        self.assertEqual(g["durum"], "calisiyor"); self.assertEqual(g["deger"], 100.0)       # nakit 96 + açık 4
        self.assertAlmostEqual(g["acik_kz"], -1.0); self.assertEqual(g["kullanilabilir"], 96.0); self.assertEqual(g["sermaye"], 100.0)
        self.assertAlmostEqual(g["gerceklesen_kz"], 1.5 - 0.01 + 0.5 + 0.2 - 0.4)
        self.assertEqual(g["acik"], 1); self.assertEqual(g["kapasite"], 8); self.assertEqual(g["kapanan"], 1); self.assertEqual(g["basari_pct"], 100.0)
        self.assertEqual(g["sinyal_bugun"], 3); self.assertEqual(g["takip"], 7)
        self.assertAlmostEqual(g["gunluk"]["kz"], 1.49 - 1.0)                                  # bugün gerçekleşen + şimdiki açık
        self.assertEqual(g["risk"]["bilesen"]["maruziyet"], 10)                                # 4/100 / 0,40
        self.assertEqual(g["risk"]["skor"], 10); self.assertEqual(g["risk"]["seviye"], "dusuk")
        self.assertEqual(O.grup_solana(self.sol, NOW, self.AYAR, nabiz=NOW - 3600)["durum"], "baglanti_yok")
        self.p.set_kill(True)
        self.assertEqual(O.grup_solana(self.sol, NOW, self.AYAR, nabiz=NOW)["durum"], "durduruldu")
        self.assertIsNone(O.grup_solana(os.path.join(self.d, "yok.db"), NOW))

    def test_hl_ve_btc(self):
        h = O.grup_hl(self.hl, NOW)
        self.assertAlmostEqual(h["deger"], 100 + 5 - 0.2); self.assertAlmostEqual(h["gerceklesen_kz"], 0.6)
        self.assertEqual(h["kapanan"], 1); self.assertEqual(h["basari_pct"], 100.0); self.assertEqual(h["kadro"]["kopya"], 1)
        self.assertEqual(h["risk"]["skor"], round(100 * (5 / 104.8) / (hl_paper.MAKS_POZ * hl_paper.POZ_PCT)))
        self.assertEqual(h["_acik"][0]["yon"], "LONG")
        b = O.grup_btc(self.v2, NOW, fiyat=100000)
        self.assertEqual(b["deger"], 100.0); self.assertEqual(b["acik_kz"], 1.0); self.assertEqual(b["kullanilabilir"], 50.0)
        self.assertEqual(b["btc_fiyat"], 100000); self.assertEqual(b["maruziyet"], 0.5); self.assertEqual(b["risk"]["skor"], 50)
        self.assertEqual(b["durum"], "calisiyor"); self.assertEqual(b["acik"], 1)
        self.assertEqual(O.grup_btc(self.v2, NOW + 3 * 86400, fiyat=100000)["durum"], "baglanti_yok")
        self.assertEqual(O.grup_btc(self.v2, NOW, fiyat=110000)["deger"], 105.0)         # canlı fiyat yalnızca eldeki BTC'yi değerler

    def test_ozet_risk_sermaye(self):
        gr = [O.grup_solana(self.sol, NOW, self.AYAR, baslangic=100.0, nabiz=NOW), O.grup_hl(self.hl, NOW), O.grup_btc(self.v2, NOW, 100000)]
        o = O.ozet_kartlari(gr, NOW)
        self.assertAlmostEqual(o["toplam_deger"], 100 + 104.8 + 100, places=2); self.assertEqual(o["bot_sayisi"], 3)
        self.assertEqual(o["acik_islem"], 3); self.assertEqual(set(o["seriler"]), {"1G", "7G", "30G", "90G", "TUM"})
        s = O.sermaye(gr)
        self.assertAlmostEqual(sum(x["pay_pct"] for x in s["gruplar"]), 100, delta=0.2)
        r = O.risk_ozet(gr, self.AYAR)
        self.assertEqual(r["gunluk_zarar_pct"], 5.0); self.assertEqual(r["toplam_risk_pct"], 40.0)
        beklenen = round((gr[0]["risk"]["skor"] * 100 + gr[1]["risk"]["skor"] * 104.8 + 50 * 100) / 304.8)
        self.assertEqual(r["skor"], beklenen); self.assertIn("aciklama", r)
        json.dumps([O.disa(g) for g in gr])                                                    # dışa açılan veri JSON'a çevrilebilir


class DurdurTests(unittest.TestCase):
    def test_hl_durdurulunca_yeni_pozisyon_acilmaz_acik_kapanir(self):
        yol, db = THP.kur(); THP.gecmis(db, THP.IYI, 0.5)
        p = hl_paper.HlPaper(db, saat=lambda: 1_000_000.0)
        sid = THP.sinyal(db, THP.IYI, "BTC", 1, 100.0, 1_000_000.0, defter=100.0)
        self.assertEqual(p.adim({"BTC": 100.0}, now=1_000_010.0)["acilan"], 1)
        hl_paper.durdur_yaz(yol, True)
        THP.sinyal(db, THP.IYI, "ETH", 1, 10.0, 1_000_020.0, defter=10.0)
        self.assertEqual(p.adim({"BTC": 100.0, "ETH": 10.0}, now=1_000_030.0)["acilan"], 0)
        self.assertEqual(db.execute("SELECT neden FROM hlp_atla").fetchone()[0], "grup durduruldu (yönetici)")
        THP.kapat(db, sid, 110.0)
        self.assertEqual(p.adim({"BTC": 110.0}, now=1_000_100.0)["kapanan"], 1)           # açık pozisyonun çıkışı sürer
        hl_paper.durdur_yaz(yol, False)
        THP.sinyal(db, THP.IYI, "SOL", 1, 10.0, 1_000_200.0, defter=10.0)
        self.assertEqual(p.adim({"SOL": 10.0}, now=1_000_210.0)["acilan"], 1)

    def test_btc_durdurulunca_alim_yok(self):
        d = tempfile.mkdtemp(); yol = os.path.join(d, "v2.db")
        try:
            with mock.patch.dict(os.environ, {"BTC_V2": "1"}):
                btc_v2.durdur_yaz(True, yol)
                db = btc_v2.baglan(yol)
                k = seri(mu=0.004, oyn=0.005)
                g = lambda now: [(1.7e9 + (i - len(k) + 1) * 86400, c) for i, c in enumerate(k)]
                r = btc_v2.calistir(db, Quoter(k[-1]), g, now=1.8e9)
                self.assertEqual(r["karar"], "bekle"); self.assertIn("durduruldu", r["neden"])
                self.assertEqual(db.execute("SELECT COUNT(*) FROM v2_islem").fetchone()[0], 0)
                db.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


def _yaz(yol, metin):
    with open(yol, "w") as f: f.write(metin)


class OlcumTests(unittest.TestCase):
    def test_sistem_olcum_sahte_proc(self):
        d = tempfile.mkdtemp()
        try:
            _yaz(os.path.join(d, "stat"), "cpu  100 0 100 800 0 0 0 0 0 0\n")
            _yaz(os.path.join(d, "loadavg"), "0.50 0.4 0.3 1/100 123\n")
            _yaz(os.path.join(d, "meminfo"), "MemTotal: 1000 kB\nMemFree: 100 kB\nMemAvailable: 250 kB\n")
            _yaz(os.path.join(d, "uptime"), "3600.5 100\n")
            O._CPU["onceki"] = None
            o = O.sistem_olcum(proc=d, disk=d)
            self.assertEqual(o["ram_pct"], 75.0); self.assertEqual(o["calisma_sn"], 3600); self.assertEqual(o["yuk"], 0.5)
            self.assertIsNotNone(o["disk_pct"]); self.assertIsNotNone(o["cpu_pct"])            # ilk okumada yük ortalamasından
            _yaz(os.path.join(d, "stat"), "cpu  150 0 150 900 0 0 0 0 0 0\n")     # 100 meşgul / 200 toplam
            self.assertEqual(O.sistem_olcum(proc=d, disk=d)["cpu_pct"], 50.0)
            bos = O.sistem_olcum(proc=os.path.join(d, "yok"), disk=os.path.join(d, "yok"))
            self.assertIsNone(bos["ram_pct"]); self.assertIsNone(bos["disk_pct"]); self.assertIsNone(bos["calisma_sn"])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_uyeler_ve_asamalar(self):
        d = tempfile.mkdtemp()
        try:
            u = sqlite3.connect(os.path.join(d, "u.db"))
            u.executescript("CREATE TABLE uye(id INTEGER PRIMARY KEY, ts REAL); CREATE TABLE oturum(ozet TEXT, uye INTEGER, bitis REAL);")
            u.executemany("INSERT INTO uye VALUES(?,?)", [(1, NOW - 30 * 86400), (2, NOW - 86400), (3, NOW - 100)])
            u.executemany("INSERT INTO oturum VALUES(?,?,?)", [("a", 1, NOW + 10), ("b", 1, NOW + 20), ("c", 2, NOW - 1)]); u.commit(); u.close()
            h = sqlite3.connect(os.path.join(d, "h.db"))
            h.executescript("CREATE TABLE hesap(uye INTEGER, bot INTEGER); INSERT INTO hesap VALUES(1,1),(2,0);"); h.commit(); h.close()
            r = O.uyeler(os.path.join(d, "u.db"), os.path.join(d, "h.db"), NOW)
            self.assertEqual((r["toplam"], r["aktif"], r["pasif"], r["oturum_acik"], r["yeni_7g"]), (3, 1, 2, 1, 2))
            self.assertIsNone(r["paket"])
            self.assertIsNone(O.uyeler(os.path.join(d, "yok.db"), os.path.join(d, "h.db")))
        finally:
            shutil.rmtree(d, ignore_errors=True)
        a = O.asamalar([dict(grup="A", yuzde=100), dict(grup="A", yuzde=50), dict(grup="B", yuzde=100)])
        self.assertEqual(a["genel"], 83); self.assertEqual(a["tamamlanan"], 2)
        self.assertEqual(a["gruplar"][0], dict(ad="A", yuzde=75, sayi=2, tamam=False)); self.assertTrue(a["gruplar"][1]["tamam"])
        self.assertIsNone(O.asamalar([]))

    def test_kesif(self):
        cuz = dict(ozet=dict(taranan=400, analiz=120, kopyalanabilir=9, takipte=6, kara_liste=3,
                             kararlar={"kopyalanabilir": 9, "zayıf": 100, "bot": 11}),
                   cuzdanlar=[dict(takipte=True, karar="kopyalanabilir", kalite_puani=80), dict(takipte=False, karar="kopyalanabilir", kalite_puani=60)])
        k = O.kesif(cuz, dict(analiz=50), tarama_csv="/yok", analiz_csv="/yok")
        self.assertEqual((k["taranan"], k["kopyalanabilir"], k["takip"], k["deneniyor"], k["yuksek_skor"], k["reddedilen"]), (400, 9, 6, 1, 1, 111))
        self.assertTrue(k["hazir"]); self.assertEqual(k["hl"], dict(analiz=50))
        bos = O.kesif(None)
        self.assertFalse(bos["hazir"]); self.assertIsNone(bos["taranan"]); self.assertIsNone(bos["deneniyor"])


class OnbellekTests(unittest.TestCase):
    def setUp(self): arka_onbellek.temizle()

    def test_ilk_hesap_bekler_bayat_eski_degeri_verir_hata_korur(self):
        n = {"i": 0}
        def fn():
            n["i"] += 1
            if n["i"] == 3: raise RuntimeError("bozuk")
            return n["i"]
        self.assertEqual(arka_onbellek.al("x", 60, fn)[0], 1)
        self.assertEqual(arka_onbellek.al("x", 60, fn)[0], 1); self.assertEqual(n["i"], 1)     # taze: yeniden hesap yok
        v, ts, _ = arka_onbellek.al("x", 0, fn)                                                 # bayat: eski değer hemen
        self.assertIn(v, (1, 2))
        for _ in range(50):
            if arka_onbellek.al("x", 1e9, fn)[0] == 2: break
            time.sleep(0.02)
        self.assertEqual(arka_onbellek.al("x", 1e9, fn)[0], 2)
        arka_onbellek.al("x", 0, fn)                                                            # 3. hesap hata verir
        for _ in range(50):
            v, _, hata = arka_onbellek.al("x", 1e9, fn)
            if hata: break
            time.sleep(0.02)
        self.assertEqual(v, 2); self.assertIn("bozuk", hata)                                    # son iyi değer korunur

    def test_uzun_ilk_hesap_none_doner(self):
        olay = threading.Event()
        def yavas(): olay.wait(2); return 5
        self.assertIsNone(arka_onbellek.al("y", 60, yavas, bekle=0.05)[0])
        olay.set()
        for _ in range(50):
            if arka_onbellek.al("y", 60, yavas)[0] == 5: break
            time.sleep(0.02)
        self.assertEqual(arka_onbellek.al("y", 60, yavas)[0], 5)


class SunucuTests(Ortam):
    def test_operasyon_grup_ve_kontrol(self):
        d = self.d
        env = mock.patch.dict(os.environ, dict(NEXORA_API_KEY="k", NEXORA_DB=self.sol, UYELIK_DB=os.path.join(d, "u.db"), HL_DB=self.hl,
                                               BTC_V2_DB=self.v2, BTC_V2_SINAMA=os.path.join(d, "s.json"),
                                               TRACKER_DB=os.path.join(d, "t.db"), BTC_TREND_DB=os.path.join(d, "tr.db"),
                                               SCALP_DB=os.path.join(d, "yok_scalp.db"),     # 7.1.1: sunucudaki gerçek nexora_scalp.db'ye dokunmasın
                                               SCALP_MASTER_DB=os.path.join(d, "yok_scalp_master.db")))   # 7.3: Master veritabanı da
        env.start()
        dizin = mock.patch("nexora.hesap.DIZIN", os.path.join(d, "hesap")); dizin.start()
        arka_onbellek.temizle()
        try:
            sys.modules.pop("server", None)
            import server
            with mock.patch.object(btc_v2, "DB", self.v2), mock.patch.object(btc_v2, "SINAMA_YOLU", os.path.join(d, "s.json")), \
                 mock.patch.object(server, "_cuzdanlar_hesap", lambda: dict(ozet=dict(taranan=5, kararlar={}), cuzdanlar=[])), \
                 mock.patch.object(server, "_kopya_ozet_hesap", lambda: dict(gun=30, kopyalanan=[], deneniyor=0, deneniyor_liste=[])):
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
                K = {"X-API-Key": "k"}
                try:
                    c, o = call("/operasyon", **K)
                    self.assertEqual(c, 200)
                    for alan in ("ozet", "gruplar", "sermaye", "risk", "kesif", "servisler", "sistem", "uyeler", "asamalar", "piyasa"):
                        self.assertIn(alan, o)
                    self.assertEqual([g["kod"] for g in o["gruplar"]], ["solana", "hl", "btc"])
                    self.assertFalse(any(k.startswith("_") for g in o["gruplar"] for k in g))
                    self.assertEqual(o["ozet"]["bot_sayisi"], 3)
                    c, g = call("/grup?kod=hl", **K)
                    self.assertEqual(c, 200); self.assertEqual(len(g["acik_liste"]), 1); self.assertTrue(g["kontrol"])
                    self.assertIn("TUM", g["seriler"])
                    self.assertEqual(call("/grup?kod=xyz", **K)[0], 200)                         # bilinmeyen: veri_yok
                    c, r = call("/grup/durdur", {"kod": "hepsi"}, **K)
                    self.assertEqual(c, 200); self.assertTrue(r["ok"]); self.assertEqual(r["durduruldu"], dict(solana=True, hl=True, btc=True, scalp=None))   # scalp DB yok: None
                    c, g = call("/grup?kod=btc", **K)
                    self.assertEqual(g["durum"], "durduruldu")
                    c, r = call("/grup/baslat", {"kod": "btc"}, **K)
                    self.assertTrue(r["ok"]); self.assertEqual(r["durduruldu"], dict(btc=False))
                    self.assertEqual(call("/grup/durdur", {"kod": "x"}, **K)[0], 400)
                    c, k = call("/kopya-ozet", **K)
                    self.assertEqual(c, 200); self.assertIn("_ts", k)
                    tok = call("/uye/kayit", {"eposta": "op@x.co", "parola": "parola-123"})[1]["oturum"]
                    U = {"X-Oturum": tok}
                    self.assertEqual(call("/operasyon", **U)[0], 403)
                    self.assertEqual(call("/grup/durdur", {"kod": "hepsi"}, **U)[0], 403)
                    self.assertEqual(call("/grup?kod=hl", **U)[0], 403)
                    c, g = call("/grup?kod=solana", **U)
                    self.assertEqual(c, 200); self.assertTrue(g.get("hesap_yok"))
                    self.assertEqual(call("/operasyon")[0], 401)
                    c, ul = call("/uyeler", **K)
                    self.assertEqual(c, 200); self.assertEqual(ul["uyeler"][0]["eposta"], "o***@x.co")       # maskeli (2 harfli ad: tek harf)
                    self.assertNotIn("op@x.co", json.dumps(ul)); self.assertNotIn("ozet", json.dumps(ul["uyeler"][0]))
                    self.assertEqual(call("/uyeler", **U)[0], 403)
                finally:
                    srv.shutdown(); srv.server_close()
        finally:
            dizin.stop(); env.stop(); sys.modules.pop("server", None); arka_onbellek.temizle()


if __name__ == "__main__":
    unittest.main()
