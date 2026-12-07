"""Kapanış görevi 9–10 (yedek daldan taşındı): SQLite geri basınçlı yazma kuyruğu (kilit altında kayıp yok, dolu kuyruk = geri basınç,
yazıcı hatası yutulmaz) ve 1 dk OHLCV bütünlük denetimi (bozuk dosya hak doğrulansa bile eğitime girmez). Sentetik test."""
import hashlib, json, os, sqlite3, sys, tempfile, threading, time, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np

from nexora.v8 import egitim as E, manifest as MAN, master as MS, veri_butunlugu as VB, yazma_kuyrugu as YK


def _db():
    yol = os.path.join(tempfile.mkdtemp(), "q.db"); k = sqlite3.connect(yol)
    k.execute("CREATE TABLE t(a INTEGER PRIMARY KEY, b TEXT)"); k.commit(); k.close(); return yol


class YazmaKuyrugu(unittest.TestCase):
    def test_kilit_altinda_kayip_yok_ve_geri_basinc(self):
        yol = _db(); q = YK.YazmaKuyrugu(yol, "INSERT INTO t VALUES(?,?)", maks=50, toplu=20)
        kilit = sqlite3.connect(yol, isolation_level=None); kilit.execute("BEGIN IMMEDIATE")
        alinan = sum(q.koy((i, "x"), zaman_asimi=0.01) for i in range(200))
        self.assertLess(alinan, 200); self.assertGreater(q.geri_basinc, 0)
        time.sleep(0.2); kilit.execute("COMMIT"); kilit.close()
        r = q.kapat()
        self.assertGreater(r["kilit_tekrar"], 0); self.assertEqual(r["yazilan"], alinan)
        self.assertEqual(sqlite3.connect(yol).execute("SELECT COUNT(*) FROM t").fetchone()[0], alinan)

    def test_cok_ureticili_tum_satirlar_yazilir(self):
        yol = _db(); q = YK.YazmaKuyrugu(yol, "INSERT INTO t VALUES(?,?)", maks=30, toplu=10)

        def ur(i):
            for j in range(100):
                while not q.koy((i * 1000 + j, "y"), zaman_asimi=0.01): time.sleep(0.001)
        ts = [threading.Thread(target=ur, args=(i,)) for i in range(8)]
        for t in ts: t.start()
        for t in ts: t.join()
        self.assertEqual(q.kapat()["yazilan"], 800)

    def test_yazici_hatasi_yutulmaz(self):
        q = YK.YazmaKuyrugu(_db(), "INSERT INTO t VALUES(?,?)"); q.koy((1, "a")); q.koy((1, "b"))
        with self.assertRaises(sqlite3.IntegrityError): q.kapat()

    def test_kapasite_yazma_yuku_kayipsiz(self):
        import v8_kapasite
        r = v8_kapasite.yazma_yuku(satir_profil=200, kuyruk=100)
        self.assertEqual(r["kayip"], 0); self.assertEqual(r["veritabaninda"], 27 * 200)


def _dizi(n=3000):
    a = np.array(E.sentetik_1dk(n, tohum=4), float)
    return dict(t=a[:, 0].astype(np.int64), o=a[:, 1], h=a[:, 2], l=a[:, 3], c=a[:, 4], v=a[:, 5])


class OHLCVButunluk(unittest.TestCase):
    def test_gecerli_ve_bosluk_hata_degil(self):
        d = _dizi(); self.assertEqual(VB.dogrula_ohlcv(d)[1], [])
        r, h = VB.dogrula_ohlcv({k: np.delete(v, range(100, 130)) for k, v in d.items()})
        self.assertEqual(h, []); self.assertEqual(r["eksik_dakika"], 30)

    def test_bozuk_satirlar(self):
        for ad, boz in (("tekrar", lambda m: m["t"].__setitem__(5, m["t"][4])), ("hizasız", lambda m: m["t"].__setitem__(5, m["t"][5] + 7)),
                        ("OHLC", lambda m: m["h"].__setitem__(9, m["l"][9] * 0.5)), ("hacim", lambda m: m["v"].__setitem__(3, -1.0)),
                        ("fiyat", lambda m: m["c"].__setitem__(3, np.nan))):
            m = _dizi(); boz(m)
            self.assertTrue(VB.dogrula_ohlcv(m)[1], ad)

    def test_hakli_ama_bozuk_dosya_egitime_girmez(self):
        d = tempfile.mkdtemp(); g = os.path.join(d, "hl"); os.makedirs(g)
        m = _dizi(); m["t"][7] = m["t"][6]                                   # tekrar eden dakika
        np.savez(os.path.join(g, "x.npz"), **m)
        MAN.kaydet(g, "x.npz", MAN.Anahtar("hl", "hyperliquid", "perp", "ETH", "v1", "f1", 60, 0, 60), len(m["t"]),
                   int(m["t"][0]), int(m["t"][-1]))
        with open(os.path.join(g, "lisans.txt"), "wb") as f: f.write(b"lisans metni")
        mm = MAN.oku(g); mm["kullanim_hakki"] = dict(kaynak="hl_info_api", belge="lisans.txt", onaylayan="sahip", tarih="2026-12-06",
                                                     belge_sha256=hashlib.sha256(b"lisans metni").hexdigest(), amac="egitim")
        with open(os.path.join(g, MAN.MANIFEST_AD), "w") as f: json.dump(mm, f)
        veri, neden = MS.veri_oku(d, "hl")
        self.assertIsNone(veri); self.assertIn("veri bütünlüğü", neden); self.assertIn("tekrar eden zaman", neden)


if __name__ == "__main__":
    unittest.main()
