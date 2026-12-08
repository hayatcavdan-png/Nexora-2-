"""G12-2 salt okunur scalping denetim aracı: SENTETİK DB (gerçek üretim verisi değil)."""
import hashlib, json, os, shutil, sqlite3, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nexora import scalp_master as M
import scalp_denetim as D

NOW = 1_796_126_400.0


def sentetik_db(yol):
    db = sqlite3.connect(yol); db.executescript(M.SEMA)
    def islem(hesap, coin, tf, strateji, durum, neden=None, dt=100):
        db.execute("INSERT INTO sm_islem(hesap, karar_ts, coin, tf, strateji, durum, sonuc_neden, tutar) VALUES(?,?,?,?,?,?,?,1)",
                   (hesap, NOW - dt, coin, tf, strateji, durum, neden))
    for i in range(6): islem("golge", "BTC", 60, "k_wavetrend", "kazandi", dt=100 + i)
    for i in range(4): islem("golge", "BTC", 60, "k_wavetrend", "kaybetti", dt=200 + i)
    islem("golge", "BTC", 60, "k_wavetrend", "berabere")
    islem("golge", "BTC", 60, "k_wavetrend", "gecersiz", "vade fiyatı doğrulanamadı (vade fiyatı bayat (37 sn)): iade")
    islem("golge", "ETH", 180, "uyumsuzluk", "gecersiz", "vade fiyatı doğrulanamadı (işlem süresince fiyat akışı kesildi): iade")
    islem("golge", "ETH", 180, "uyumsuzluk", "gecersiz", "giriş fiyatı 10 sn içinde gelmedi")
    islem("golge", "ETH", 180, "uyumsuzluk", "kaybetti", dt=3 * 86400)                   # 24 saat dışı, 7 gün içi
    islem("golge", "SOL", 60, "eski", "kazandi", dt=30 * 86400)                          # 7 gün dışı
    islem("aktif", "BTC", 60, "k_wavetrend", "acik")
    db.executemany("INSERT INTO sm_ozet VALUES(?,?,?,?,?,?,?,?)", [
        ("golge", "k_wavetrend", 60, 150, 90, 3, 12, 37.5), ("golge", "uyumsuzluk", 180, 40, 60, 0, 30, -26.0),
        ("golge", "k_ce_macd_rsi", 180, 10, 5, 0, 1, 3.5)])
    db.executemany("INSERT INTO sm_strateji VALUES(?,?,?,?,?)", [("uyumsuzluk", 180, "karantina", "canlı oran düşük", NOW - 10)])
    db.commit(); db.close()


class DenetimTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "sm.db"); sentetik_db(self.yol)
        self.sha = hashlib.sha256(open(self.yol, "rb").read()).hexdigest()

    def tearDown(self): shutil.rmtree(self.d, ignore_errors=True)

    def rapor(self, karne=None):
        db = D.ro_baglan(self.yol)
        try: return D.denetle(db, NOW, karne)
        finally: db.close()

    def test_salt_okunur_yazma_reddedilir_ve_dosya_degismez(self):
        db = D.ro_baglan(self.yol)
        with self.assertRaises(sqlite3.OperationalError): db.execute("INSERT INTO sm_durum VALUES('x', 1)")
        db.close(); self.rapor()
        self.assertEqual(hashlib.sha256(open(self.yol, "rb").read()).hexdigest(), self.sha)
        self.assertFalse(os.path.exists(self.yol + "-wal"))

    def test_sema(self):
        r = self.rapor(); self.assertTrue(r["sema"]["ok"]); self.assertEqual(r["sema"]["eksik_tablo"], [])
        db = sqlite3.connect(self.yol); db.execute("DROP TABLE sm_saat"); db.commit(); db.close()
        r = self.rapor(); self.assertFalse(r["sema"]["ok"]); self.assertEqual(r["sema"]["eksik_tablo"], ["sm_saat"])

    def test_kapsama_24s_7g(self):
        r = self.rapor()
        self.assertEqual(r["kapsama"]["s24"]["toplam"], 15); self.assertEqual(r["kapsama"]["g7"]["toplam"], 16)
        self.assertEqual(r["kapsama"]["s24"]["hesap"]["aktif"], {"acik": 1})

    def test_gecersiz_gruplama_ve_oran(self):
        g = self.rapor()["gecersiz"]["s24"]
        self.assertEqual((g["bitti"], g["gecersiz"]), (14, 3))
        nedenler = {x["neden"] for x in g["neden"]}
        self.assertEqual(nedenler, {"vade fiyatı doğrulanamadı / vade fiyatı bayat", "giriş fiyatı # sn içinde gelmedi",
                                    "vade fiyatı doğrulanamadı / işlem süresince fiyat akışı kesildi"})
        eth = next(x for x in g["coin_tf"] if x["coin"] == "ETH"); self.assertEqual((eth["gecersiz"], eth["bitti"]), (2, 2))

    def test_kazanma_paydasi_berabere_ve_gecersizi_disarida_birakir(self):
        k = next(x for x in self.rapor()["golge"] if x["strateji"] == "k_wavetrend")
        self.assertEqual(k["payda"], 240); self.assertEqual(k["kazanma"], 0.625)
        self.assertAlmostEqual(k["basabas"], round(1 / 1.85, 4)); self.assertLess(k["wilson_alt"], k["kazanma"])

    def test_karantina_ve_izlenen(self):
        r = self.rapor()
        self.assertEqual(r["karantina"]["liste"], ["uyumsuzluk:180"])
        iz = {(x["strateji"], x["tf"]): x for x in r["izlenen"]}
        self.assertEqual(iz[("uyumsuzluk", 180)]["durum"], "karantina"); self.assertEqual(iz[("k_wavetrend", 60)]["payda"], 240)

    def test_paper_engel_kodlari_ve_esik_degismez(self):
        karne = dict(hucreler=[dict(strateji="k_wavetrend", tf=60, coin=None, onay=True, test=dict(ci_alt=56.0))])
        e = {(x["strateji"], x["tf"]): x for x in self.rapor(karne)["paper_engel"]}
        self.assertEqual(e[("k_wavetrend", 60)]["kod"], ["BAGIMSIZ_DIS_TEST_YOK"])        # yalnız bağımsız dış test eksik
        self.assertIn("KARANTINA", e[("uyumsuzluk", 180)]["kod"]); self.assertIn("KARNE_ONAY_YOK", e[("uyumsuzluk", 180)]["kod"])
        self.assertIn("CANLI_BASABAS_ALTI", e[("uyumsuzluk", 180)]["kod"])
        self.assertIn("CANLI_TEYIT_EKSIK:15/100", e[("k_ce_macd_rsi", 180)]["kod"])
        self.assertTrue(all(not x["paper_hazir"] for x in e.values()))
        self.assertEqual(self.rapor()["esikler"]["CANLI_TEYIT_N"], M.CANLI_TEYIT_N)

    def test_android_ozeti_ve_bayraklar(self):
        r = self.rapor()
        self.assertEqual(r["android"]["karar"], "WAIT"); self.assertEqual(r["android"]["karantina"], 1)
        self.assertEqual(r["bayraklar"], dict(orders_submitted=False, production_changed=False, auto_paper_activation=False))

    def test_cli_cikti_db_uzerine_yazamaz(self):
        b = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        p = subprocess.run([sys.executable, os.path.join(b, "scalp_denetim.py"), self.yol, "--out", self.yol], cwd=b,
                           capture_output=True, text=True)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(hashlib.sha256(open(self.yol, "rb").read()).hexdigest(), self.sha)
        out = os.path.join(self.d, "r.json")
        p = subprocess.run([sys.executable, os.path.join(b, "scalp_denetim.py"), self.yol, "--out", out, "--simdi", str(NOW)],
                           cwd=b, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr); self.assertTrue(json.load(open(out))["salt_okunur"])


if __name__ == "__main__":
    unittest.main()
