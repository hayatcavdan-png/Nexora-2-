import os, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nexora import surekli_ogrenme as S


class G121Ogrenme(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.t = [1000.0]
        self.o = S.Ogrenici(os.path.join(self.d, "og.sqlite3"), os.path.join(self.d, "cp.json"), [0.0, 0.0], saat=lambda: self.t[0], ram=lambda: 10)
        for i in range(40):
            self.o.tahmin_kaydet(f"e{i:02d}", f"BTC|{i}", [1.0, -1.0 if i % 2 else 1.0], 1000 + i * 60, 1060 + i * 60, uretim_ts=1000 + i * 60)
        self.t[0] = 10 ** 6
        for i in range(40): self.o.sonuc_kaydet(f"e{i:02d}", 1 if i % 3 else -1)
        self.o.ogren()

    def tearDown(self): self.o.kapat()

    def test_arsiv_kopyalar_dogrular_kaldirmaz_idempotent(self):
        ar = os.path.join(self.d, "arsiv.sqlite3")
        r = S.arsivle(self.o, ar, once_ts=1000 + 20 * 60 + 60)
        self.assertEqual(r["durum"], "OK"); self.assertEqual(r["tablolar"]["og_tahmin"]["arsiv"], 20); self.assertEqual(r["kaldirilan"], 0)
        self.assertEqual(self.o.db.execute("SELECT COUNT(*) FROM og_tahmin").fetchone()[0], 40)
        self.assertEqual(S.arsivle(self.o, ar, once_ts=1000 + 20 * 60 + 60)["tablolar"]["og_ogrenme"]["arsiv"], 20)
        with self.assertRaises(ValueError): S.arsivle(self.o, self.o.yol, 0)

    def test_arsiv_bozulursa_uyusmaz(self):
        ar = os.path.join(self.d, "arsiv.sqlite3"); S.arsivle(self.o, ar, 10 ** 9)
        c = sqlite3.connect(ar); c.execute("UPDATE og_ogrenme SET durum='x' WHERE sira=1"); c.commit(); c.close()
        self.assertEqual(S.arsivle(self.o, ar, 10 ** 9)["durum"], "ARSIV_UYUSMAZ")

    def test_disk_ve_wal_kapisi(self):
        self.assertEqual(S.disk_wal_kapisi(self.o, bos_mb=100)["durum"], "DURDURULDU")
        n = self.o.n; r = S.ogren_korumali(self.o, bos_mb=100); self.assertEqual(r["durum"], "DURDURULDU"); self.assertEqual(self.o.n, n)
        r = S.disk_wal_kapisi(self.o, wal_mb_maks=0, bos_mb=10 ** 6)
        self.assertEqual(r["durum"], "OK"); self.assertEqual(self.o.disk()["wal"], 0)

    def test_rejim_yeterliligi(self):
        r = S.rejim_yeterliligi([("trend", 1)] * 120 + [("yatay", -1)] * 30 + [("yatay", 0), (None, None)], en_az=100)
        self.assertEqual(r["trend"]["durum"], "YETERLI"); self.assertEqual(r["yatay"]["durum"], "YETERSIZ")
        self.assertEqual(r["yatay"]["haric"], 1); self.assertIn("BILINMIYOR", r)

    def test_hafiza_tekillik_salt_okunur(self):
        y = os.path.join(self.d, "research_memory.sqlite3"); c = sqlite3.connect(y)
        c.execute("CREATE TABLE tahmin(coin, ts, model)"); c.executemany("INSERT INTO tahmin VALUES(?,?,?)", [("BTC", 1, "m"), ("BTC", 1, "m"), ("ETH", 1, None)])
        c.commit(); c.close(); m1 = os.stat(y).st_mtime_ns
        r = S.hafiza_tekillik(y, "tahmin", ["coin", "ts"], "model")
        self.assertEqual((r["tekrar_grubu"], r["model_kimligi_bos"], r["durum"]), (1, 1, "SORUN"))
        self.assertEqual(os.stat(y).st_mtime_ns, m1)
        self.assertEqual(S.hafiza_tekillik(y, "tahmin", ["yok"])["durum"], "SEMA_UYUMSUZ")
        self.assertEqual(S.hafiza_tekillik(y + "x", "t", ["a"])["durum"], "DATA_BLOCKED")
        with self.assertRaises(PermissionError): S.Ogrenici(y, y + ".cp", [0.0])


if __name__ == "__main__":
    unittest.main()
