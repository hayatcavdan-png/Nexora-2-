"""7.1 Pocket Robot kuralının sanal ölçümü: kademeler (×2,3), dört gösterge oyu, art arda zincir, 7 kayıpta döngü kaybı,
kasa yetmeyince batma ve yeni tur, berabere tekrarı, 5 döngülük oturum, durdurma, kesinti iadesi, özet, servis turu ve sunucu."""
import json, os, shutil, sqlite3, tempfile, unittest
from unittest import mock

from nexora import operasyon as O, scalp as S, scalp_robot as R
import scalp_takip as T

NOW = 1_796_126_400.0


class SafTest(unittest.TestCase):
    def test_kademeler_ve_dayanma(self):
        self.assertEqual(R.KADEMELER, [1.0, 2.3, 5.3, 12.2, 28.0, 64.4, 148.0])          # videodaki "Smart Scaling"
        self.assertAlmostEqual(sum(R.KADEMELER), 261.2)
        self.assertEqual((R.dayanir(1261), R.dayanir(100), R.dayanir(0.5)), (7, 5, 0))

    def test_sinyal(self):
        dus = [300 - 0.0004 * i * i for i in range(250)]
        yon, oy = R.robot_sinyal(dus)
        self.assertEqual(yon, -1); self.assertEqual((oy["macd"], oy["ma50"], oy["ma200"]), (-1, -1, -1))
        self.assertEqual(R.robot_sinyal([100 + 0.0004 * i * i for i in range(250)])[0], 1)
        self.assertEqual(R.robot_sinyal([100.0] * 250)[0], 0)
        self.assertEqual(R.robot_sinyal([1.0] * 150), (0, None))                          # MA200 için az veri


class HesapTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "s.db")
        self.env = mock.patch.dict(os.environ, {"SCALP": "1"}); self.env.start()
        self.r = R.Robot(sqlite3.connect(self.yol), saat=lambda: NOW)

    def tearDown(self):
        self.env.stop(); self.r.db.close(); shutil.rmtree(self.d, ignore_errors=True)

    def islemler(self, kod="r5"):
        return self.r.db.execute("SELECT adim, tutar, giris_px, cikis_px, durum, kz, tur FROM sr_islem WHERE hesap=? ORDER BY id", (kod,)).fetchall()

    def test_katlama_zinciri(self):
        self.assertTrue(self.r.basla("r5", "BTC", -1, 100.0, NOW))                          # AŞAĞI
        self.assertFalse(self.r.basla("r5", "ETH", 1, 10.0, NOW))                           # oturum sürerken yenisi yok
        self.assertEqual(self.r.adim({"BTC": 101.0}, NOW + 4), 0)                            # vade dolmadı
        self.r.adim({"BTC": 101.0}, NOW + 5)                                                  # kayıp → 2,3 $
        self.r.adim({"BTC": 100.5}, NOW + 10)                                                 # kazanç → döngü biter
        i = self.islemler()
        self.assertEqual([(x["adim"], x["tutar"], x["durum"]) for x in i], [(1, 1.0, "kaybetti"), (2, 2.3, "kazandi"), (1, 1.0, "acik")])
        self.assertEqual(i[1]["giris_px"], i[0]["cikis_px"]); self.assertEqual(i[2]["giris_px"], 100.5)   # art arda zincir
        d = self.r.db.execute("SELECT sonuc, adim, kz FROM sr_dongu").fetchone()
        self.assertEqual((d[0], d[1]), ("kazandi", 2)); self.assertAlmostEqual(d[2], -1 + 2.3 * 0.92)
        self.assertAlmostEqual(self.r.hesap("r5")["nakit"], 1261 - 1 - 2.3 + 2.3 * 1.92 - 1)
        self.assertEqual(self.r.oturum("r5")["dongu"], 1)

    def test_yedi_kayip_dongu_kaybi(self):
        self.r.basla("r5", "BTC", 1, 100.0, NOW)
        px = 100.0
        for k in range(7):
            px -= 1; self.r.adim({"BTC": px}, NOW + 5 * (k + 1))
        self.assertIsNone(self.r.oturum("r5")); self.assertIsNone(self.r.acik_islem("r5"))
        self.assertEqual([x["tutar"] for x in self.islemler()], R.KADEMELER)
        d = self.r.db.execute("SELECT sonuc, adim, kz FROM sr_dongu").fetchone()
        self.assertEqual((d[0], d[1]), ("kaybetti", 7)); self.assertAlmostEqual(d[2], -261.2)
        h = self.r.hesap("r5"); self.assertAlmostEqual(h["nakit"], 1261 - 261.2); self.assertEqual(h["en_uzun_seri"], 7)

    def test_kasa_yetmeyince_batma(self):
        self.r._yaz("r5", nakit=50.0); self.r.db.commit()
        self.r.basla("r5", "BTC", 1, 100.0, NOW)
        for k in range(5):
            self.r.adim({"BTC": 99.0 - k}, NOW + 5 * (k + 1))                                # 1+2,3+5,3+12,2+28 = 48,8 kayıp
        h = self.r.hesap("r5")
        self.assertEqual((h["tur"], h["batma"]), (2, 1)); self.assertEqual(h["nakit"], R.BASLANGIC)   # yeni tur
        self.assertEqual(self.r.db.execute("SELECT sonuc FROM sr_dongu").fetchone()[0], "kasa")
        oz = {x["kod"]: x for x in R.ozet(self.r.db, NOW)}["r5"]
        self.assertAlmostEqual(oz["toplam_kz"], -48.8); self.assertEqual(oz["batma"], 1)       # sıfırlama kaybı gizlemez

    def test_berabere_ayni_adim(self):
        self.r.basla("r5", "BTC", 1, 100.0, NOW)
        self.r.adim({"BTC": 99.0}, NOW + 5)                                                   # kayıp → adım 2
        self.r.adim({"BTC": 99.0}, NOW + 10)                                                  # berabere → adım 2 tekrar
        self.assertEqual([(x["adim"], x["durum"]) for x in self.islemler()], [(1, "kaybetti"), (2, "berabere"), (2, "acik")])
        self.assertAlmostEqual(self.r.hesap("r5")["nakit"], 1261 - 1 - 2.3)

    def test_bes_dongu_oturum(self):
        self.r.basla("r60", "ETH", 1, 10.0, NOW)
        for k in range(5): self.r.adim({"ETH": 11.0 + k}, NOW + 60 * (k + 1))
        self.assertIsNone(self.r.oturum("r60")); self.assertEqual(len(self.islemler("r60")), 5)
        self.assertEqual(self.r.db.execute("SELECT COUNT(*) FROM sr_dongu WHERE sonuc='kazandi'").fetchone()[0], 5)

    def test_durdurma_ve_kesinti(self):
        S.durdur_yaz(True, self.yol)
        self.assertFalse(self.r.basla("r5", "BTC", 1, 100.0, NOW))
        S.durdur_yaz(False, self.yol)
        self.r.basla("r5", "BTC", 1, 100.0, NOW)
        self.r.adim({"BTC": 99.0}, NOW + 5)                                                   # kayıp, adım 2 açıldı
        S.durdur_yaz(True, self.yol)
        self.r.adim({"BTC": 98.0}, NOW + 10)                                                  # sonuçlanır, yenisi açılmaz
        self.assertIsNone(self.r.oturum("r5")); self.assertIsNone(self.r.acik_islem("r5"))
        self.assertEqual(self.r.db.execute("SELECT sonuc FROM sr_dongu ORDER BY id DESC").fetchone()[0], "durduruldu")
        S.durdur_yaz(False, self.yol)
        self.r.basla("r60", "SOL", 1, 5.0, NOW)
        self.r.adim({}, NOW + 60 + R.KESINTI_SN + 1)                                           # vade fiyatı yok → iade
        r = self.r.db.execute("SELECT durum, kz, neden FROM sr_islem WHERE hesap='r60'").fetchone()
        self.assertEqual((r[0], r[1]), ("berabere", 0)); self.assertIn("iade", r[2]); self.assertIsNone(self.r.oturum("r60"))
        self.assertEqual(self.r.hesap("r60")["nakit"], R.BASLANGIC)
        with mock.patch.dict(os.environ, {"SCALP": "0"}):
            self.assertFalse(self.r.basla("r60", "SOL", 1, 5.0, NOW))

    def test_ozet(self):
        self.r.basla("r5", "BTC", -1, 100.0, NOW)
        self.r.adim({"BTC": 101.0}, NOW + 5); self.r.adim({"BTC": 100.0}, NOW + 10)
        oz = {x["kod"]: x for x in R.ozet(self.r.db, NOW + 11)}
        a = oz["r5"]
        self.assertEqual((a["islem"], a["kazanan"], a["dongu_kazanilan"]), (2, 1, 1)); self.assertEqual(a["dongu_dagilim"]["2"], 1)
        self.assertEqual(a["oturum"]["dongu"], 2); self.assertEqual(a["oturum"]["yon"], "AŞAĞI"); self.assertEqual(a["dayanir"], 7)
        self.assertEqual(len(a["egri"]), 2); self.assertEqual(a["basabas_pct"], 52.08)
        self.assertEqual(oz["r60"]["islem"], 0); self.assertIsNone(oz["r60"]["oran_pct"])
        json.dumps(oz)
        self.assertEqual(R.ozet(sqlite3.connect(os.path.join(self.d, "bos.db"))), [])


class ServisTest(unittest.TestCase):
    def test_tur_robot_oturum_acar(self):
        d = tempfile.mkdtemp()
        try:
            db = sqlite3.connect(os.path.join(d, "s.db")); s = S.Scalp(db, saat=lambda: NOW); r = R.Robot(db, saat=lambda: NOW)
            class Sahte:
                def ortalar(self): return {"BTC": 200.0, "ETH": 10.0, "SOL": 5.0}
                def info(self, govde):
                    coin = govde["req"]["coin"]; bas = int((NOW // 60 - 250) * 60)
                    k = [300 - 0.0004 * i * i for i in range(250)] if coin == "BTC" else [10.0] * 250
                    return [dict(t=(bas + i * 60) * 1000, c=str(c)) for i, c in enumerate(k)]
            with mock.patch.dict(os.environ, {"SCALP": "1"}):
                T.tur(s, Sahte(), NOW + 3, True, r)
                acik = db.execute("SELECT hesap, coin, yon, tutar FROM sr_islem WHERE durum='acik' ORDER BY hesap").fetchall()
                self.assertEqual([tuple(x) for x in acik], [("r5", "BTC", -1, 1.0), ("r60", "BTC", -1, 1.0)])
                self.assertTrue(r.aktif())
                T.tur(s, Sahte(), NOW + 9, False, r)                                          # r5 vadesi doldu (berabere) → aynı adım
                self.assertEqual(db.execute("SELECT COUNT(*) FROM sr_islem WHERE hesap='r5'").fetchone()[0], 2)
            db.close()
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_grup_scalp_robot_alani(self):
        d = tempfile.mkdtemp(); yol = os.path.join(d, "s.db")
        try:
            with mock.patch.dict(os.environ, {"SCALP": "1"}):
                db = sqlite3.connect(yol); S.Scalp(db, saat=lambda: NOW).nabiz(NOW); R.Robot(db, saat=lambda: NOW).basla("r60", "BTC", 1, 100.0, NOW)
                db.close()
                g = O.grup_scalp(yol, NOW + 5)
            rb = g["_robot"]
            self.assertEqual([h["kod"] for h in rb["hesaplar"]], ["r5", "r60"]); self.assertEqual(rb["kurallar"]["kademeler"][-1], 148.0)
            self.assertIsNotNone(rb["hesaplar"][1]["oturum"]); self.assertNotIn("_robot", O.disa(g))
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
