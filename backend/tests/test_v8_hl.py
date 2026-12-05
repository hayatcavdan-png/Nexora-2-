"""NEW-HL-MICRO: boyuta duyarlı dolum (ölçülen defter büyüklüğünden büyük pozisyona daha iyi dolum uydurulmaz), bilinmeyen fonlama
0 sayılmaz, fiyatsız görülen kapanış kaybolmaz (tekrar denenir). Gerçek emir / ağ yok."""
import os, tempfile, unittest

from nexora import hl, hl_paper as P
from tests.test_hl import FakeIst, W, d
from tests.test_hl_paper import IYI, kapat, kur, sinyal


class Olcer(unittest.TestCase):
    def setUp(self):
        self.now = [10_000.0]; self.ist = FakeIst()
        self.ist.defter = lambda coin: ([(self.ist.mids[coin] * 0.999, 1e6)], [(self.ist.mids[coin] * 1.001, 1e6)])
        self.o = hl.Olcer(os.path.join(tempfile.mkdtemp(), "h.db"), self.ist, saat=lambda: self.now[0])

    def test_fiyatsiz_kapanis_kaybolmaz(self):
        self.ist.fonlama = lambda c, a, b: [0.0]
        self.ist.fills[W] = [d(1, 9990, "BTC", "B", 1, 0, 99.0)]; self.o.tur([W])
        del self.ist.mids["BTC"]                                                  # kapanış dolumu geldi, orta fiyat yok
        self.ist.fills[W].append(d(2, 10_050, "BTC", "A", 1, 1, 105.0)); self.now[0] = 10_060; self.o.tur([W])
        sg = self.o.db.execute("SELECT * FROM hl_sinyal").fetchone()
        self.assertEqual(sg["durum"], "acik"); self.assertEqual(sg["kapanis_kaynak_px"], 105.0)
        self.ist.mids["BTC"] = 104.0; self.now[0] = 10_120; self.o.tur([W])      # aynı dolum tekrar gelmez; zamanlı kapanış
        sg = self.o.db.execute("SELECT * FROM hl_sinyal").fetchone()
        self.assertEqual(sg["durum"], "kapandi"); self.assertEqual(sg["cikis_px"], 104.0); self.assertIn("gecikmeli", sg["neden"])
        self.assertEqual(sg["kaynak_cikis_px"], 105.0)

    def test_bilinmeyen_fonlama_net_getiri_uydurmaz(self):
        def hata(*a): raise TimeoutError("fonlama yok")
        self.ist.fonlama = hata
        self.ist.fills[W] = [d(1, 9990, "BTC", "B", 1, 0, 99.0)]; self.o.tur([W])
        self.ist.fills[W].append(d(2, 10_050, "BTC", "A", 1, 1, 101.0)); self.now[0] = 10_060; self.o.tur([W])
        sg = self.o.db.execute("SELECT * FROM hl_sinyal").fetchone()
        self.assertEqual(sg["durum"], "kapandi"); self.assertIsNotNone(sg["getiri_defter_pct"])
        self.assertIsNone(sg["fonlama_pct"]); self.assertIsNone(sg["getiri_net_pct"])


class Paper(unittest.TestCase):
    def test_defter_yalniz_olculen_buyuklukte(self):
        sg = dict(boyut_usd=100.0)
        self.assertEqual(P.HlPaper._dolum(sg, 100.05, 100.0, 1, 15.0), (100.05, "defter"))
        px, k = P.HlPaper._dolum(sg, 100.01, 100.0, 1, 5_000.0)                 # büyük pozisyon: kötü olan (orta + kayma)
        self.assertEqual(k, "defter>boyut"); self.assertAlmostEqual(px, 100.0 * (1 + P.KAYMA_PCT / 100))
        px, _ = P.HlPaper._dolum(sg, 99.90, 100.0, -1, 5_000.0)                  # satış: düşük olan
        self.assertAlmostEqual(px, 99.90)
        self.assertEqual(P.HlPaper._dolum(sg, None, 100.0, -1, 15.0)[1], "orta+kayma")

    def test_bilinmeyen_fonlama_isaretlenir(self):
        yol, db = kur(); p = P.HlPaper(db, saat=lambda: 1_000_000.0)
        sid = sinyal(db, IYI, "ETH", 1, 10.0, 999_990.0, defter=10.0); p.adim({"ETH": 10.0}, 1_000_000.0)
        kapat(db, sid, 11.0, fon=None); p.adim({"ETH": 11.0}, 1_000_100.0)
        r = db.execute("SELECT fonlama, neden, pnl FROM hlp_poz").fetchone()
        self.assertIsNone(r["fonlama"]); self.assertIn("fonlama bilinmiyor", r["neden"]); self.assertIsNotNone(r["pnl"])


if __name__ == "__main__":
    unittest.main()
