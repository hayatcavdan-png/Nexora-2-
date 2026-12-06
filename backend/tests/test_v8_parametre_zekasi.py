"""Master komut §6: geniş parametre kapsamı (29 ek parametrik gösterge). Sentetik test — performans iddiası DEĞİLDİR.
Nedensellik (önek eşitliği), çıktı alanı (+1/0/−1/NaN), ısınma formülü, arama aralığı içinde varsayılan, artımlı motorla eşitlik
(Supertrend 10/3, Ichimoku bulut konumu), aşamalı arama bütçesi ve 124 kart kapsam raporu."""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np

from nexora.v8 import egitim as E, isinma as IS, parametre_zekasi as PZ


def _a(n=1500, tohum=7):
    b = np.array(E.sentetik_1dk(n, tohum=tohum), float)
    return dict(t=b[:, 0].astype(np.int64), o=b[:, 1], h=b[:, 2], l=b[:, 3], c=b[:, 4], v=b[:, 5])


class Gostergeler(unittest.TestCase):
    a = _a()

    def test_nedensel_alan_isinma(self):
        for kod, (aile, uzay, f, vars_, isn, kartlar, kaynak) in PZ.GENIS.items():
            for ad, (lo, hi, tam) in uzay.items():
                self.assertTrue(lo <= vars_[ad] <= hi, f"{kod}.{ad} varsayılan aralık dışında")
            x = f(self.a, vars_)
            self.assertEqual(len(x), len(self.a["c"]), kod)
            self.assertTrue(set(np.unique(x[~np.isnan(x)])) <= {-1.0, 0.0, 1.0}, kod)
            w = IS.gereken_bar(kod, vars_); self.assertGreater(w, 0, kod)
            self.assertTrue(np.isfinite(x[w + 60:]).all(), f"{kod}: ısınma ({w}) sonrası NaN var")
            for kes in (400, 777, 1100):                                         # önek: gelecek bar geçmişi değiştirmez
                ak = {k: v[:kes] for k, v in self.a.items()}
                np.testing.assert_array_equal(f(ak, vars_), x[:kes], err_msg=f"{kod} nedensel değil ({kes})")
            uc = {ad: (hi if tam else hi) for ad, (lo, hi, tam) in uzay.items()}
            if "yavas" in uc: uc["hizli"] = uzay["hizli"][0]
            if "ust" in uc: uc["alt"] = uzay["alt"][0]
            self.assertEqual(len(f(self.a, uc)), len(self.a["c"]), kod)          # aralığın üst ucunda da çalışır

    def test_artimli_motorla_esit(self):
        from nexora.scalp_gosterge import Gostergeler as G
        g = G("8.0.2"); st, ich = [], []
        for i in range(len(self.a["c"])):
            r = g.ekle((int(self.a["t"][i]), *(float(self.a[k][i]) for k in "ohlcv"), None))
            st.append(np.nan if r.get("st_yon") is None else r["st_yon"]); ich.append(np.nan if r.get("ichi_konum") is None else r["ichi_konum"])
        v1 = PZ.supertrend(self.a, dict(n=10, k=3.0)); m = ~np.isnan(np.array(st)) & ~np.isnan(v1)
        self.assertGreater(m.sum(), 1000); self.assertGreater(np.mean(v1[m] == np.array(st)[m]), 0.99)
        v2 = PZ.ichimoku(self.a, dict(tenkan=9, kijun=26, senkou=52)); m = ~np.isnan(np.array(ich)) & ~np.isnan(v2)
        self.assertGreater(m.sum(), 1000); self.assertEqual(np.mean(v2[m] == np.array(ich)[m]), 1.0)


class Kapsam(unittest.TestCase):
    def test_124_kart_siniflanir_yapay_parametre_yok(self):
        k = PZ.kapsam(); say = k["sayim"]
        self.assertEqual(sum(say.values()), 124)
        self.assertEqual(k["kart"]["cvd"]["durum"], "VERI_YOK"); self.assertEqual(k["kart"]["adx"]["durum"], "KAPSAM_DISI")
        self.assertEqual(k["kart"]["mum_yonu"]["durum"], "PARAMETRESIZ"); self.assertEqual(k["kart"]["supertrend"]["durum"], "GENIS_PARAMETRIK")
        self.assertGreaterEqual(say["TEMEL_PARAMETRIK"] + say["GENIS_PARAMETRIK"], 50)
        for kod in PZ.PARAMETRESIZ: self.assertNotEqual(k["kart"][kod]["durum"], "GENIS_PARAMETRIK")

    def test_temel_davranis_degismez(self):
        self.assertEqual([k for k, *_ in E.OZELLIKLER], ["ema_x", "sma_fiyat", "rsi_aralik", "macd", "roc", "donchian", "bollinger",
                                                       "stoch", "obv_egim", "atr_momentum", "vwap_sapma", "ters_donus"])
        for k in PZ.GENIS: self.assertIn(k, E.OZ); self.assertNotIn(k, [x for x, *_ in E.OZELLIKLER])


class AsamaliArama(unittest.TestCase):
    def test_genis_kapsam_butceli_ve_varsayilan_ayri(self):
        p = next(x for x in E.profil_listesi() if x.id == "HL_015")
        m = E.sentetik_1dk(60 * 24 * 40, tohum=11)
        a = E.egit(m, p, butce=3, arama_yontemi="rastgele", kapsam="genis", genis_k=3)
        self.assertEqual(a.get("parametre_kapsami"), "genis"); ar = a["arama"]
        asama2 = [k for k, v in ar.items() if v.get("asama") == 2]; asama1 = [k for k, v in ar.items() if v.get("asama") == 1]
        self.assertLessEqual(len(asama2), 3); self.assertEqual(len(asama1) + len(asama2), len(PZ.GENIS))
        for k in asama1: self.assertEqual(ar[k]["deneme"], 1); self.assertFalse(ar[k]["optimize"]); self.assertIsNone(ar[k]["secilen"])
        for k in asama2:
            self.assertEqual(ar[k]["deneme"], 1 + 3)
            self.assertEqual(ar[k]["optimize"], ar[k]["secilen"] is not None and ar[k]["secilen"] != ar[k]["varsayilan"])
        self.assertEqual(a["deneme_toplam"], 12 * 3 + len(PZ.GENIS) + 3 * len(asama2))


if __name__ == "__main__":
    unittest.main()
