"""7.1 Scalping PAPER grubu (7.3'te ARŞİV): göstergeler, sinyaller (geleceği görmeme), Pocket Option tarzı ikili sonuç, para yönetimi
sınırları (martingale yok, en çok açık işlem, strateji×coin tekilliği, günlük zarar, durdurma), strateji karnesi, arşiv grubu.
Mekanik testler ARSIV=False ile çalışır (eski kayıtların nasıl oluştuğu belgelensin); arşiv davranışı ayrıca sınanır.
Yeni Master motoru: tests/test_scalp_master.py."""
import json, os, shutil, sqlite3, sys, tempfile, threading, unittest, urllib.error, urllib.request
from unittest import mock

from nexora import arka_onbellek, operasyon as O, scalp as S

NOW = 1_796_126_400.0


def yeni(d):
    return S.Scalp(sqlite3.connect(os.path.join(d, "s.db")), saat=lambda: NOW)


class GostergeTest(unittest.TestCase):
    def test_ema_rsi_bollinger(self):
        self.assertEqual(S.ema([1, 2, 3], 3), [2.0]); self.assertEqual(S.ema([1, 2], 3), [])
        self.assertEqual(S.rsi([1.0] * 20), 50.0); self.assertEqual(S.rsi(list(range(20))), 100.0)
        self.assertLess(S.rsi(list(range(20, 0, -1))), 1.0); self.assertIsNone(S.rsi([1, 2]))
        a, o, u = S.bollinger([10.0] * 20)
        self.assertEqual((a, o, u), (10.0, 10.0, 10.0)); self.assertIsNone(S.bollinger([1.0] * 5))

    def test_sinyaller(self):
        self.assertEqual(S.sinyaller([1.0] * 10), dict(trend=0, donus=0, kirilim=0))         # az veri
        duz = [100.0] * 40
        self.assertEqual(S.sinyaller(duz + [101.0])["kirilim"], 1)
        self.assertEqual(S.sinyaller(duz + [99.0])["kirilim"], -1)
        asagi = [100 - i * 0.05 + (0.1 if i % 2 else 0) for i in range(40)]
        yukari = [100 + i * 0.05 - (0.1 if i % 2 else 0) for i in range(40)]
        self.assertEqual(S.sinyaller(asagi + [97.0])["donus"], 1)                         # bandın altı + RSI < 30
        self.assertEqual(S.sinyaller(asagi + [98.0])["donus"], 0)                         # bandın içinde: sinyal yok
        self.assertEqual(S.sinyaller(yukari + [103.0])["donus"], -1)
        dusen = [120 - i * 0.5 for i in range(35)]
        yukselen = dusen + [dusen[-1] + 0.2 + i * 1.2 for i in range(8)]
        trend = [S.sinyaller(yukselen[:i])["trend"] for i in range(30, len(yukselen) + 1)]
        self.assertIn(1, trend); self.assertNotIn(-1, trend)                               # yukarı kesişim yakalanır

    def test_ikili_sonuc(self):
        self.assertEqual(S.sonuc(1, 100, 101, 2.0), ("kazandi", 1.7, 3.7))
        self.assertEqual(S.sonuc(1, 100, 99, 2.0), ("kaybetti", -2.0, 0.0))
        self.assertEqual(S.sonuc(-1, 100, 99, 2.0), ("kazandi", 1.7, 3.7))
        self.assertEqual(S.sonuc(-1, 100, 100, 2.0), ("berabere", 0.0, 2.0))
        self.assertAlmostEqual(S.basabas(0.85), 0.5405, places=4)


class HesapTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.s = yeni(self.d)
        self.env = mock.patch.dict(os.environ, {"SCALP": "1"}); self.env.start()
        self.ars = mock.patch.object(S, "ARSIV", False); self.ars.start()

    def tearDown(self):
        self.ars.stop(); self.env.stop(); self.s.db.close(); shutil.rmtree(self.d, ignore_errors=True)

    def test_arsiv_yeni_islem_acmaz_ve_kesin_vade(self):
        """7.3: arşivde yeni işlem yok; açık kalan işlem yalnızca vadeden en çok VADE_TOLERANS_SN sonra okunan fiyatla sonuçlanır."""
        self.s.ac("trend", "BTC", 1, 100.0, NOW); self.s.ac("donus", "ETH", 1, 10.0, NOW)
        self.ars.stop()
        try:
            self.assertTrue(S.ARSIV); self.assertIsNone(self.s.ac("kirilim", "SOL", 1, 5.0, NOW))
            self.assertEqual(self.s.sonuclandir({"BTC": 101.0}, NOW + S.SURE_SN + S.VADE_TOLERANS_SN), 1)   # sınırda geçerli
            self.assertEqual(self.s.sonuclandir({"ETH": 11.0}, NOW + S.SURE_SN + S.VADE_TOLERANS_SN + 1), 1)
            r = {x[0]: x[1:] for x in self.s.db.execute("SELECT coin, durum, kz, neden FROM sc_islem")}
            self.assertEqual(r["BTC"][0], "kazandi")
            self.assertEqual(r["ETH"][:2], ("berabere", 0.0)); self.assertIn("doğrulanamadı", r["ETH"][2])      # geç fiyat → iade
        finally:
            self.ars.start()

    def test_ac_ve_sonuclandir(self):
        i = self.s.ac("trend", "BTC", 1, 100.0, NOW)
        self.assertTrue(i); self.assertAlmostEqual(self.s._al("nakit"), 98.0); self.assertAlmostEqual(self.s.varlik(), 100.0)
        self.assertEqual(self.s.sonuclandir({"BTC": 101.0}, NOW + 10), 0)                 # vade dolmadı
        self.assertEqual(self.s.sonuclandir({"BTC": 101.0}, NOW + S.SURE_SN), 1)
        self.assertAlmostEqual(self.s._al("nakit"), 101.7)                                 # 98 + 2 × 1,85
        self.s.ac("trend", "BTC", 1, 100.0, NOW + 400)
        self.s.sonuclandir({"BTC": 99.0}, NOW + 400 + S.SURE_SN)
        self.assertAlmostEqual(self.s._al("nakit"), 101.7 - 2.03, places=6)               # %2 tutar: 2,03 (101,7'nin %2'si)

    def test_kesintide_iade(self):
        self.s.ac("donus", "ETH", -1, 10.0, NOW)
        self.s.sonuclandir({"ETH": 5.0}, NOW + S.SURE_SN + 500)                          # vade fiyatı kaçırıldı
        r = self.s.db.execute("SELECT durum, kz, neden FROM sc_islem").fetchone()
        self.assertEqual((r[0], r[1]), ("berabere", 0.0)); self.assertIn("iade", r[2]); self.assertAlmostEqual(self.s._al("nakit"), 100.0)

    def test_sinirlar(self):
        self.assertTrue(self.s.ac("trend", "BTC", 1, 100.0, NOW))
        self.assertIsNone(self.s.ac("trend", "BTC", -1, 100.0, NOW))                    # strateji×coin başına tek açık
        for st, c in (("donus", "BTC"), ("kirilim", "BTC"), ("trend", "ETH"), ("donus", "ETH"), ("kirilim", "ETH")):
            self.assertTrue(self.s.ac(st, c, 1, 10.0, NOW))
        self.assertIsNone(self.s.ac("trend", "SOL", 1, 10.0, NOW))                       # en çok 6 açık
        self.assertIsNone(self.s.ac("x", "SOL", 2, 10.0, NOW)); self.assertIsNone(self.s.ac("x", "SOL", 1, 0, NOW))

    def test_martingale_yok_ve_gunluk_zarar(self):
        tutarlar = []
        for i in range(8):
            t = NOW + i * 400
            self.s.ac("trend", "BTC", 1, 100.0, t)
            tutarlar.append(self.s.db.execute("SELECT tutar FROM sc_islem ORDER BY id DESC LIMIT 1").fetchone()[0])
            self.s.sonuclandir({"BTC": 99.0}, t + S.SURE_SN)                             # hep kayıp
        self.assertTrue(all(b <= a for a, b in zip(tutarlar, tutarlar[1:])))              # kayıptan sonra tutar BÜYÜMEZ
        self.assertEqual(len(tutarlar), 8)
        n = self.s.db.execute("SELECT COUNT(*) FROM sc_islem").fetchone()[0]
        self.assertLess(n, 8)                                                              # %10 günlük zarar sonrası işlem durur

    def test_durdurma_ve_kapali(self):
        S.durdur_yaz(True, os.path.join(self.d, "s.db"))
        self.assertIsNone(self.s.ac("trend", "BTC", 1, 100.0, NOW))
        S.durdur_yaz(False, os.path.join(self.d, "s.db"))
        self.assertTrue(self.s.ac("trend", "BTC", 1, 100.0, NOW))
        with mock.patch.dict(os.environ, {"SCALP": "0"}):
            self.assertIsNone(self.s.ac("donus", "BTC", 1, 100.0, NOW))

    def test_strateji_karnesi(self):
        sat = [dict(strateji="trend", durum="kazandi" if i % 10 < 7 else "kaybetti", kz=1.0) for i in range(200)]
        sat += [dict(strateji="donus", durum="kazandi", kz=1.0)] * 10
        k = {x["kod"]: x for x in S.strateji_istat(sat)}
        self.assertEqual(k["trend"]["n"], 200); self.assertEqual(k["trend"]["oran_pct"], 70.0)
        self.assertIn("anlamlı", k["trend"]["yargi"]); self.assertEqual(k["donus"]["yargi"], "veri az")
        self.assertIsNone(k["kirilim"]["oran_pct"])


class ArsivGrupTest(unittest.TestCase):
    def test_grup_scalp_71_arsiv(self):
        d = tempfile.mkdtemp(); yol = os.path.join(d, "s.db")
        try:
            with mock.patch.dict(os.environ, {"SCALP": "1"}), mock.patch.object(S, "ARSIV", False):
                s = S.Scalp(sqlite3.connect(yol), saat=lambda: NOW)
                s.ac("trend", "BTC", 1, 100.0, NOW - 1000); s.sonuclandir({"BTC": 101.0}, NOW - 1000 + S.SURE_SN)
                s.ac("donus", "ETH", 1, 10.0, NOW - 100); s.nabiz(NOW - 10); s.db.close()
                g = O.grup_scalp_71(yol, NOW)
            self.assertEqual(g["kod"], "scalp"); self.assertEqual(g["acik"], 1)
            self.assertEqual(g["kapanan"], 1); self.assertEqual(g["basari_pct"], 100.0)
            self.assertAlmostEqual(g["deger"], 100 + 1.7); self.assertAlmostEqual(g["gerceklesen_kz"], 1.7)
            self.assertEqual(g["basabas_pct"], 54.05); self.assertEqual(g["_stratejiler"][0]["n"], 1)
            self.assertIsNone(O.grup_scalp_71(os.path.join(d, "yok.db"), NOW))
            json.dumps(O.disa(g))
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
