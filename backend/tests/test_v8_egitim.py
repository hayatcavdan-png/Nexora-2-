"""Madde 5: eğitim hattı — nedensellik (önek değişmezliği), boş veride sahte kazanç yok, artefakt paritesi, purge, aile şartı
aktivasyonda, bütçe, CLI üretim koruması ve 27 profilin fixture ile uçtan uca çalışması. Performans KANITI değildir."""
import json, os, sys, tempfile, unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nexora.v8 import egitim as E  # noqa: E402
import v8_egitim as CLI  # noqa: E402


def rastgele_yuruyus(n=60 * 24 * 12, tohum=5):
    r = np.random.default_rng(tohum); c = 100 * np.exp(np.cumsum(r.normal(0, 1e-3, n))); o = np.concatenate([[100.0], c[:-1]])
    return dict(t=1_795_996_800 + 60 * np.arange(n, dtype=np.int64), o=o, h=np.maximum(o, c) * 1.0002, l=np.minimum(o, c) * 0.9998,
                c=c, v=r.uniform(1, 50, n))


class Hat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = E.fixture(n_dk=60 * 24 * 30)
        cls.o = E.birlestir(cls.m, 15)

    def test_ozellikler_gelecegi_gormez(self):
        p = {k: E.varsayilan(k) for k in E.UZAY}
        X, ek = E.ozellikler(self.o, p, list(E.UZAY))
        kes = {k: v[:400] for k, v in self.o.items()}
        X2, ek2 = E.ozellikler(kes, p, list(E.UZAY))
        np.testing.assert_array_equal(X[:400], X2); np.testing.assert_array_equal(ek[:400], ek2)
        self.assertTrue(ek[:5].all(axis=0).any())                          # ısınma: ilk mumlarda eksik var

    def test_birlestirme_yalniz_tam_mum_ve_hizali(self):
        m = {k: np.delete(v, 7) for k, v in self.m.items()}                # 1 dakika eksik → o 15 dk mumu yok
        o = E.birlestir(m, 15)
        self.assertEqual(len(o["t"]), len(self.o["t"]) - 1); self.assertTrue((o["t"] % 900 == 0).all())
        with self.assertRaises(ValueError): E.birlestir({k: v[::-1] for k, v in self.m.items()}, 15)

    def test_etiket_ve_purge(self):
        y, ret, hazir = E.etiket(self.o, 900, 2)
        gel, hold, s0 = E.bolme(self.o["t"], hazir)
        self.assertTrue((hazir[gel] < s0).all()); self.assertFalse((gel & hold).any())
        i = 10; self.assertAlmostEqual(ret[i], self.o["c"][i + 2] / self.o["o"][i + 1] - 1)
        for tr, va in E.ic_katlar(self.o["t"], hazir, gel, 3): self.assertTrue((hazir[tr] <= self.o["t"][va[0]]).all())

    def test_bos_veride_sahte_kazanc_yok(self):
        a = E.calistir(rastgele_yuruyus(), dict(id="HL_015", grup="hl", mum_dk=15), butce=dict(deneme=4), motor="yerel",
                       kanit_turu="fixture", ablasyon=False)
        self.assertLess(a["holdout"]["dlog"], 0.01)                         # bilgi yok → taban orandan anlamlı iyi değil
        self.assertLessEqual(a["holdout"]["ev"], 0.0)                       # maliyet sonrası artı yok

    def test_artefakt_paritesi_aile_ve_aktivasyon(self):
        a = E.calistir(self.m, dict(id="BTC_060", grup="btc", mum_dk=60), butce=dict(deneme=3), motor="yerel", kanit_turu="fixture",
                       ablasyon=True)
        self.assertEqual(a["serilestirme_parite_maks"], 0.0)
        self.assertFalse(a["aktivasyon"]["izin"]); self.assertIn("bağımsız aile 7 < 10", a["aktivasyon"]["neden"][0])
        self.assertEqual([x["k"] for x in a["ablasyon"]], list(E.ABLASYON_K))
        self.assertEqual(a["ablasyon"][-1]["k"], 15); self.assertEqual(len(a["ablasyon"][-1]["gostergeler"]), len(E.UZAY))
        m = E.Model.yukle(json.loads(json.dumps(a["model"])))
        X, _ = E.ozellikler(E.birlestir(self.m, 60), a["parametre"], a["gostergeler"])
        self.assertEqual(len(m.olasilik(X)), len(X))

    def test_butce_ust_siniri(self):
        a = E.calistir(self.m, dict(id="HL_060", grup="hl", mum_dk=60), butce=dict(deneme=10_000, sure_sn=0), motor="yerel",
                       kanit_turu="fixture", ablasyon=False)
        self.assertEqual(a["arama"]["butce"]["deneme"], E.UST_SINIR["deneme"]); self.assertEqual(a["arama"]["deneme"], 1)

    @unittest.skipUnless(E.adaptorler().get("lightgbm"), "lightgbm kurulu değil (isteğe bağlı)")
    def test_lightgbm_adaptoru_serilestirme(self):
        a = E.calistir(self.m, dict(id="SC_015", grup="scalping", mum_dk=15), butce=dict(deneme=2), tur="lightgbm", motor="yerel",
                       kanit_turu="fixture", ablasyon=False)
        self.assertEqual(a["serilestirme_parite_maks"], 0.0); self.assertEqual(a["model"]["tur"], "lightgbm")


class Cli(unittest.TestCase):
    def test_uretimde_calismaz(self):
        with mock.patch.dict(os.environ, {"NEXORA_RUNTIME": "paper"}), self.assertRaises(SystemExit):
            CLI.main(["--fixture", "--profil", "HL_015", "--cikti", tempfile.mkdtemp()])

    def test_27_profil_fixture_ile_calisir(self):
        d = tempfile.mkdtemp()
        with mock.patch.dict(os.environ, {"NEXORA_RUNTIME": "test"}):
            oz = CLI.main(["--fixture", "--hepsi", "--deneme", "1", "--ic-kat", "2", "--ablasyon-yok", "--motor", "yerel",
                           "--bellek-mb", "0", "--cikti", d])
        self.assertEqual(len(oz), 27)
        tamam = [o for o in oz if o["durum"] == "tamam"]
        self.assertTrue(all(not o["aktivasyon"] and o["kanit_turu"] == "fixture" for o in tamam))
        self.assertEqual(len(tamam), 27, [o for o in oz if o["durum"] != "tamam"])
        self.assertTrue(os.path.exists(os.path.join(d, "ozet.json")))


if __name__ == "__main__":
    unittest.main()
