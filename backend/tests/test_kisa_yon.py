import os, random, unittest

from nexora import kisa_yon as Y


def rastgele_yuruyus(n, tohum=1, kayma=0.0):
    r = random.Random(tohum); k = [100.0]
    for _ in range(n - 1): k.append(k[-1] * (1 + kayma + r.gauss(0, 0.001)))
    return k


class YonTest(unittest.TestCase):
    def test_basa_bas_ve_beklenen(self):
        self.assertAlmostEqual(Y.basa_bas(0.80), 1 / 1.8)
        d = Y.degerlendir(50, 100, 1, 0.80)
        self.assertAlmostEqual(d["ev"], 0.5 * 0.8 - 0.5)            # %50 isabet: işlem başına −0,10 $
        self.assertFalse(d["anlamli"])
        self.assertTrue(Y.degerlendir(700, 1000, 1)["anlamli"])
        self.assertFalse(Y.degerlendir(58, 100, 30)["anlamli"])     # tek tek iyi görünen, çoklu sınamada geçmez

    def test_ozellik_gelecegi_gormez(self):
        k = rastgele_yuruyus(200)
        k2 = k[:120] + [1.0] * 80
        self.assertEqual(Y.ozellik(k, 110), Y.ozellik(k2, 110))
        self.assertIsNone(Y.ozellik(k, 10))

    def test_rastgele_yuruyuste_avantaj_yok(self):
        sonuc = Y.sina({"X": rastgele_yuruyus(6000, 3)}, ufuklar=(5,))
        self.assertFalse(any(d["anlamli"] for d in sonuc))

    def test_ogrenilebilir_desende_lojistik_bulur(self):
        # her mum bir öncekinin tersine gider: geri dönüş ve lojistik bunu öğrenebilmeli
        k = [100.0]
        r = random.Random(5)
        for i in range(5999): k.append(k[-1] * (1 + (0.002 if i % 2 == 0 else -0.0019) + r.gauss(0, 0.0002)))
        s = {d["model"]: d for d in Y.sina({"X": k}, ufuklar=(1,))}
        self.assertGreater(s["lojistik"]["isabet"], 90)
        self.assertTrue(s["lojistik"]["anlamli"])

    def test_scalp_stratejileri_canli_kuralla_ayni(self):
        from nexora import scalp
        k = rastgele_yuruyus(300, 7)
        for i in (100, 200, 299):
            beklenen = scalp.sinyaller(k[i - 59:i + 1])
            for m in Y.SCALP:
                self.assertEqual(Y.tahmin(m, k, i, 5)[0], beklenen[m] or None)


class IzStopTest(unittest.TestCase):
    def test_varsayilan_kapali_ve_esik(self):
        from nexora.decision import iz_stop_asildi
        os.environ.pop("IZ_STOP_PCT", None)
        self.assertFalse(iz_stop_asildi(10.0, 8.0, 0.0, 37.5))                       # kapalı: hiçbir şey yapmaz
        self.assertTrue(iz_stop_asildi(10.0, 10.9, 0.0, 37.5, geri=0.20, aktif=0))    # %37,5 zirveden %9'a: %20'den fazla geri
        self.assertFalse(iz_stop_asildi(10.0, 12.0, 0.0, 37.5, geri=0.20, aktif=0))   # %20'de: henüz %12,7 geri
        self.assertFalse(iz_stop_asildi(10.0, 9.0, 0.0, 5.0, geri=0.10, aktif=10))    # %10 kâr hiç görülmedi
