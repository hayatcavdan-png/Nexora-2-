"""7.1 Scalping PAPER grubu: göstergeler, sinyaller (geleceği görmeme), Pocket Option tarzı ikili sonuç, para yönetimi sınırları
(martingale yok, en çok açık işlem, strateji×coin tekilliği, günlük zarar, durdurma), strateji karnesi, servis turu, sunucu uçları."""
import json, os, shutil, sqlite3, sys, tempfile, threading, unittest, urllib.error, urllib.request
from unittest import mock

from nexora import arka_onbellek, operasyon as O, scalp as S
import scalp_takip as T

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

    def tearDown(self):
        self.env.stop(); self.s.db.close(); shutil.rmtree(self.d, ignore_errors=True)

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


class ServisTest(unittest.TestCase):
    def test_tur_sinyal_acar_ve_sonuclandirir(self):
        d = tempfile.mkdtemp()
        try:
            s = yeni(d)
            class Sahte:
                def ortalar(self): return {"BTC": 101.0, "ETH": 10.0, "SOL": 5.0, "DOGE": 1.0}
                def info(self, govde):
                    coin = govde["req"]["coin"]; bas = int((NOW // 60 - 40) * 60)
                    k = [100.0] * 39 + [102.0] if coin == "BTC" else [10.0] * 40
                    return [dict(t=(bas + i * 60) * 1000, c=str(c)) for i, c in enumerate(k)] + [dict(t=int(NOW // 60 * 60) * 1000, c="999")]
            with mock.patch.dict(os.environ, {"SCALP": "1"}):
                kap, ac = T.tur(s, Sahte(), NOW + 3, True)
                self.assertEqual(kap, 0); self.assertEqual(ac, 3)                          # yalnız BTC; oluşan mum (999) kullanılmadı
                r = {x[0]: x[1:] for x in s.db.execute("SELECT strateji, coin, yon, giris_px FROM sc_islem")}
                self.assertEqual(r, dict(kirilim=("BTC", 1, 101.0), trend=("BTC", 1, 101.0), donus=("BTC", -1, 101.0)))
                self.assertEqual(T.tur(s, Sahte(), NOW + 3 + S.SURE_SN, False)[0], 3)
                self.assertIsNotNone(s._al("nabiz"))
            s.db.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)


class OperasyonTest(unittest.TestCase):
    def test_grup_ve_sunucu(self):
        d = tempfile.mkdtemp(); yol = os.path.join(d, "s.db")
        try:
            with mock.patch.dict(os.environ, {"SCALP": "1"}):
                s = S.Scalp(sqlite3.connect(yol), saat=lambda: NOW)
                s.ac("trend", "BTC", 1, 100.0, NOW - 1000); s.sonuclandir({"BTC": 101.0}, NOW - 1000 + S.SURE_SN)
                s.ac("donus", "ETH", 1, 10.0, NOW - 100); s.nabiz(NOW - 10); s.db.close()
                g = O.grup_scalp(yol, NOW)
            self.assertEqual(g["kod"], "scalp"); self.assertEqual(g["durum"], "calisiyor"); self.assertEqual(g["acik"], 1)
            self.assertEqual(g["kapanan"], 1); self.assertEqual(g["basari_pct"], 100.0)
            self.assertAlmostEqual(g["deger"], 100 + 1.7); self.assertAlmostEqual(g["gerceklesen_kz"], 1.7)
            self.assertEqual(g["basabas_pct"], 54.05); self.assertEqual(g["_stratejiler"][0]["n"], 1)
            self.assertEqual(O.grup_scalp(yol, NOW + 3600)["durum"], "baglanti_yok")
            self.assertIsNone(O.grup_scalp(os.path.join(d, "yok.db"), NOW))
            json.dumps(O.disa(g))
            env = mock.patch.dict(os.environ, dict(NEXORA_API_KEY="k", NEXORA_DB=os.path.join(d, "p.db"), UYELIK_DB=os.path.join(d, "u.db"),
                                                   SCALP_DB=yol, HL_DB=os.path.join(d, "h.db"), BTC_V2_DB=os.path.join(d, "v.db"),
                                                   SCALP_HAVUZ_DB=os.path.join(d, "yok_havuz.db")))
            env.start(); dizin = mock.patch("nexora.hesap.DIZIN", os.path.join(d, "hesap")); dizin.start()
            arka_onbellek.temizle(); sys.modules.pop("server", None)
            try:
                import server
                from http.server import ThreadingHTTPServer
                srv = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                base = f"http://127.0.0.1:{srv.server_address[1]}"
                def call(path, body=None):
                    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                                 headers={"X-API-Key": "k"}, method="GET" if body is None else "POST")
                    try:
                        with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
                    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
                try:
                    c, o = call("/grup?kod=scalp")
                    self.assertEqual(c, 200); self.assertEqual(len(o["stratejiler"]), 3); self.assertEqual(len(o["acik_liste"]), 1)
                    self.assertIn("scalp", [g["kod"] for g in call("/operasyon")[1]["gruplar"]])
                    c, r = call("/grup/durdur", {"kod": "scalp"})
                    self.assertTrue(r["ok"]); self.assertEqual(r["durduruldu"], dict(scalp=True))
                    self.assertEqual(call("/grup?kod=scalp")[1]["durum"], "durduruldu")
                    self.assertTrue(call("/grup/baslat", {"kod": "hepsi"})[1]["ok"])
                finally:
                    srv.shutdown(); srv.server_close()
            finally:
                dizin.stop(); env.stop(); sys.modules.pop("server", None); arka_onbellek.temizle()
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
