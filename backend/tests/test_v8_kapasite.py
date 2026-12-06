"""Madde 9: ortak bar önbelleği (profiller arası paylaşım, salt okunur, LRU), önbellekli eğitimin önbelleksizle birebir aynı olması,
SQLite geri basınçlı yazma kuyruğu (kilit altında satır kaybı yok, dolu kuyruk = geri basınç, yazıcı hatası yükselir). Sentetik."""
import os, sqlite3, sys, tempfile, threading, time, unittest

from nexora.v8 import egitim as E, onbellek as OB


class BarOnbellekTest(unittest.TestCase):
    def setUp(self):
        self.m1 = E.fixture(n_dk=60 * 24 * 3, tohum=2)

    def test_ayni_feed_bar_basina_bir_kez_birlesir(self):
        ob = OB.BarOnbellek(); cagri = []

        def uret(m, b):
            cagri.append(b); return E.birlestir(m, b)
        for _ in range(3):                                                   # 3 grup × 9 bar = 27 profil
            for b in (1, 3, 5, 15, 30, 60, 120, 180, 240): ob.al(self.m1, b, uret)
        self.assertEqual(len(cagri), 9); r = ob.rapor(); self.assertEqual((r["iska"], r["isabet"]), (9, 18))
        o = ob.al(self.m1, 15, uret)
        with self.assertRaises(ValueError): o["c"][0] = 0.0                  # paylaşılan dizi değiştirilemez

    def test_farkli_feed_ayri_anahtar_ve_lru(self):
        m2 = E.fixture(n_dk=60 * 24 * 3, tohum=3)
        self.assertNotEqual(OB.feed_kimligi(self.m1), OB.feed_kimligi(m2))
        tek = OB._boyut(E.birlestir(self.m1, 1))
        ob = OB.BarOnbellek(maks_bayt=int(tek * 1.5))
        ob.al(self.m1, 1, E.birlestir); ob.al(m2, 1, E.birlestir)
        self.assertEqual(ob.rapor()["kayit"], 1); self.assertEqual(ob.rapor()["atilan"], 1); self.assertLessEqual(ob.bayt, ob.maks)

    def test_onbellekli_egitim_birebir_ayni(self):
        p = dict(id="HL_015", grup="hl", mum_dk=15); m1 = E.fixture(n_dk=60 * 24 * 30, tohum=5)
        b = dict(deneme=2, sure_sn=60, ic_kat=2)
        a1 = E.calistir(m1, p, butce=b, motor="yerel", kanit_turu="fixture", ablasyon=False)
        a2 = E.calistir(m1, p, butce=b, motor="yerel", kanit_turu="fixture", ablasyon=False, onbellek=OB.BarOnbellek())
        for k in ("model_hash", "holdout", "parametre", "gostergeler"): self.assertEqual(a1[k], a2[k], k)


class YazmaKuyruguTest(unittest.TestCase):
    def _db(self):
        yol = os.path.join(tempfile.mkdtemp(), "q.db"); k = sqlite3.connect(yol)
        k.execute("CREATE TABLE t(a INTEGER PRIMARY KEY, b TEXT)"); k.commit(); k.close(); return yol

    def test_kilit_altinda_kayip_yok(self):
        yol = self._db(); q = OB.YazmaKuyrugu(yol, "INSERT INTO t VALUES(?,?)", maks=50, toplu=20)
        kilit = sqlite3.connect(yol, isolation_level=None); kilit.execute("BEGIN IMMEDIATE")      # yazıcıyı bloke et
        alinan = sum(q.koy((i, "x"), zaman_asimi=0.01) for i in range(200))
        self.assertLess(alinan, 200); self.assertGreater(q.geri_basinc, 0)                      # dolu kuyruk → geri basınç
        time.sleep(0.2); kilit.execute("COMMIT"); kilit.close()
        r = q.kapat()
        self.assertGreater(r["kilit_tekrar"], 0); self.assertEqual(r["yazilan"], alinan)
        self.assertEqual(sqlite3.connect(yol).execute("SELECT COUNT(*) FROM t").fetchone()[0], alinan)

    def test_cok_ureticili_tum_satirlar_yazilir(self):
        yol = self._db(); q = OB.YazmaKuyrugu(yol, "INSERT INTO t VALUES(?,?)", maks=30, toplu=10)

        def ur(i):
            for j in range(100):
                while not q.koy((i * 1000 + j, "y"), zaman_asimi=0.01): time.sleep(0.001)
        ts = [threading.Thread(target=ur, args=(i,)) for i in range(8)]
        for t in ts: t.start()
        for t in ts: t.join()
        self.assertEqual(q.kapat()["yazilan"], 800)
        self.assertEqual(sqlite3.connect(yol).execute("SELECT COUNT(*) FROM t").fetchone()[0], 800)

    def test_yazici_hatasi_sessiz_yutulmaz(self):
        yol = self._db(); q = OB.YazmaKuyrugu(yol, "INSERT INTO t VALUES(?,?)")
        q.koy((1, "a")); q.koy((1, "b"))                                                          # birincil anahtar çakışması
        with self.assertRaises(sqlite3.IntegrityError): q.kapat()


class YukAraci(unittest.TestCase):
    def test_yazma_yuku_kayipsiz(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "araclar"))
        import v8_yuk_testi as Y
        r = Y.yazma_yuku(satir_profil=200, kuyruk=100)
        self.assertEqual(r["kayip"], 0); self.assertEqual(r["veritabaninda"], 27 * 200)


if __name__ == "__main__":
    unittest.main()
