"""Madde 7: tek maliyet sözleşmesi — HL ücret / boyuta özel defter VWAP / oracle fonlama / bilinmeyen maliyet, BTC alış ücreti dahil
K/Z'nin tüketicide (btc_ongoru.ozet) tutarlılığı ve geçmiş kaydın yazılmaması, Scalping vade / ödeme / iade. Sentetik test."""
import os, tempfile, unittest

from nexora.v8 import maliyet as MAL

H = 1_796_083_200                                     # saat sınırı


class HL(unittest.TestCase):
    def test_boyuta_ozel_vwap_kuyrugu_yurur(self):
        asks = [(100.0, 1.0), (101.0, 1.0), (103.0, 10.0)]
        self.assertEqual(MAL.defter_vwap(asks, 50.0), (100.0, 0.5))
        px, adet = MAL.defter_vwap(asks, 250.0)                         # 100 + 101 + 49 $ @103
        self.assertAlmostEqual(adet, 1 + 1 + 49 / 103); self.assertAlmostEqual(px, 250.0 / adet)
        self.assertGreater(px, 100.0)
        self.assertIsNone(MAL.defter_vwap(asks, 10_000.0)[0])             # derinlik yetmez → bilinmiyor
        self.assertIsNone(MAL.defter_vwap([(100.0, -1.0)], 10.0)[0])

    def test_fonlama_oracle_ile_ve_eksik_saat_bilinmiyor(self):
        oran = {H + 3600: 0.0001, H + 7200: -0.0002}; oracle = {H + 3600: 2000.0, H + 7200: 2100.0}
        f, _ = MAL.fonlama(oran, oracle, H + 10, H + 7200, 1, 2.0)        # long: +oran öder, −oran alır
        self.assertAlmostEqual(f, -2 * 2000 * 0.0001 + 2 * 2100 * 0.0002)
        f2, _ = MAL.fonlama(oran, oracle, H + 10, H + 7200, -1, 2.0)
        self.assertAlmostEqual(f2, -f)
        self.assertEqual(MAL.fonlama(oran, oracle, H + 10, H + 3599, 1, 2.0), (0.0, None))   # saat sınırı geçilmedi
        f3, neden = MAL.fonlama({H + 3600: 0.0001}, oracle, H + 10, H + 7200, 1, 2.0)
        self.assertIsNone(f3); self.assertIn("1 saatin", neden)

    def test_hl_islem_ucret_vwap_fonlama_ve_bilinmeyen(self):
        asks = [(100.0, 1.0), (101.0, 5.0)]; bids = [(110.0, 0.5), (109.0, 5.0)]
        oran = {H + 3600: 0.0001}; oracle = {H + 3600: 105.0}
        r = MAL.hl_islem(1, 150.0, asks, bids, oran, oracle, H + 5, H + 4000)
        adet = 1 + 50 / 101; cik = (0.5 * 110 + (adet - 0.5) * 109) / adet
        self.assertAlmostEqual(r["adet"], adet); self.assertAlmostEqual(r["cikis_vwap"], cik)
        bek = adet * (cik - 150 / adet) - 150 * 0.045 / 100 - adet * cik * 0.045 / 100 - adet * 105 * 0.0001
        self.assertAlmostEqual(r["toplam"], bek); self.assertFalse(r["kademe_dogrulandi"]); self.assertEqual(r["bilinmeyen"], [])
        r2 = MAL.hl_islem(1, 150.0, asks, bids, {}, {}, H + 5, H + 4000)
        self.assertIsNone(r2["toplam"]); self.assertIn("fonlama", r2["bilinmeyen"][0])           # 0 varsayılmaz
        r3 = MAL.hl_islem(1, 150.0, asks, [(110.0, 0.1)], oran, oracle, H + 5, H + 4000)
        self.assertIsNone(r3["toplam"]); self.assertIn("çıkış fiyatı", r3["bilinmeyen"][0])
        self.assertAlmostEqual(MAL.hl_islem(1, 150.0, asks, bids, oran, oracle, H + 5, H + 4000, taker_pct=0.03)["taker_pct"], 0.03)

    def test_lab_ve_paper_ayni_sozlesme(self):
        import havuz_lab
        from nexora.v8 import egitim
        self.assertEqual(havuz_lab.MALIYET_PCT, dict(hl=0.13, btc=0.2)); self.assertEqual(egitim.MALIYET_PCT, havuz_lab.MALIYET_PCT)
        # defter = orta ± kayma ve fonlama 0 iken paper maliyeti lab'ın gidiş-dönüş yüzdesine eşit
        m, k = 100.0, MAL.HL_KAYMA_PCT / 100
        r = MAL.hl_islem(1, 1000.0, [(m * (1 + k), 1e9)], [(m * (1 - k), 1e9)], {}, {}, H + 1, H + 2)
        self.assertAlmostEqual(-r["toplam"] / 1000 * 100, MAL.gidis_donus_pct("hl"), places=3)
        self.assertAlmostEqual(MAL.btc_islem(1000.0, 1000.0)["toplam"] / -10, MAL.gidis_donus_pct("btc"))
        with self.assertRaises(ValueError): MAL.gidis_donus_pct("scalping")


class SC(unittest.TestCase):
    def test_vade_odeme_iade(self):
        self.assertEqual(MAL.sc_sonuc(1, 100.0, 101.0, 10.0, 0.85), ("kazandi", 8.5, 18.5))
        self.assertEqual(MAL.sc_sonuc(-1, 100.0, 101.0, 10.0, 0.85), ("kaybetti", -10.0, 0.0))
        self.assertEqual(MAL.sc_sonuc(1, 100.0, 100.0, 10.0, 0.85), ("berabere", 0.0, 10.0))
        self.assertEqual(MAL.sc_sonuc(1, 100.0, None, 10.0, 0.85), ("gecersiz", 0.0, 10.0))


class BTCTuketici(unittest.TestCase):
    def test_ozet_ucret_dahil_ve_kayit_degismez(self):
        from nexora import btc_ongoru, core
        yol = os.path.join(tempfile.mkdtemp(), "b.db")
        p = core.Paper(yol, ekosistem="btc", dagit=False); fee = core.CFG["net_fee_usd"]
        p.record_buy("b1", "w", "BTC", 20.0, 2_000_000, 8); p.record_sell("s1", "w", "BTC", 20.0 + 1.5 * fee)
        once = [tuple(r) for r in p.db.execute("SELECT * FROM trades ORDER BY id")]
        o = btc_ongoru.ozet(p)
        sat = next(x for x in o["islemler"] if x["yon"] == "sell")
        self.assertAlmostEqual(sat["pnl_kayitli"], 0.5 * fee)              # kayıt: alış ücreti yok → kâr görünür
        self.assertAlmostEqual(sat["pnl"], -0.5 * fee)                     # ücret dahil: zarar
        self.assertEqual(o["kazanma_pct"], 0.0)                            # tüketici ücret dahil sayar
        self.assertTrue(o["pnl_mutabakat"]["mutabik"])
        self.assertAlmostEqual(o["kz"], sat["pnl"], places=2)              # portföy K/Z ile işlem K/Z tutarlı
        self.assertEqual(once, [tuple(r) for r in p.db.execute("SELECT * FROM trades ORDER BY id")])


if __name__ == "__main__":
    unittest.main()
