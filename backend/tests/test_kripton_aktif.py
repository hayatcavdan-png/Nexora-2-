"""NATIVE V2 — Kripton AKTİF (yalnız geri alma) ve AÇIK ARAŞTIRMA modu. Pasif testlerden ayrı tutulur."""
import unittest
from unittest import mock

from _kripton_ortak import mod, motor_kos
from nexora import gosterge_havuzu as GH, kripton_kapi
from nexora.ortak_matematik import OrtakGostergeler
from nexora.scalp_gosterge import Gostergeler
from nexora.scalp_kripton import KriptonGostergeleri
from nexora.scalp_strateji import KRIPTON
from test_scalp_master import seri


class AktifTest(unittest.TestCase):
    def test_geri_alma_eski_davranis(self):
        akt = motor_kos("aktif")
        self.assertTrue(sum(1 for k in akt for s in KRIPTON if k.oylar.get(s)))
        self.assertTrue(sum(1 for k in akt for s in k.oylar if s.startswith("kk:") and k.oylar[s]))
        self.assertTrue(kripton_kapi.OZGU_ALANLAR <= set(akt[-1].g))
        with mod("aktif"):
            g = akt[-1].g
            self.assertTrue(any(md.karar(g) is not None for md in GH.modeller(GH.karne_yukle(), "scalping").values()))

    def test_arastirma_modu_yalniz_bayrakla_ve_surec_ici(self):
        with mod("pasif"):
            argv = kripton_kapi.lab_kapisi(["lab.py", kripton_kapi.ARASTIRMA_BAYRAGI, "a"])
            self.assertEqual(argv, ["lab.py", "a"]); self.assertTrue(kripton_kapi.aktif())
            import os
            self.assertNotEqual(os.environ.get("NEXORA_KRIPTON"), "aktif")               # ortama sızmaz
        self.assertFalse(kripton_kapi.arastirma_modu())                                  # mod() eski hâline döndürdü

    def test_ortak_ema100_rsi7_kripton_sinifiyla_ayni(self):
        kr, om = KriptonGostergeleri(), OrtakGostergeler()
        for x in seri(800):
            a = {"hma": None}; b = {}
            kr.ekle(x, a); om.ekle(x, b)
            self.assertEqual((a["ema100"], a["rsi7"]), (b["ema100"], b["rsi7"]))

    def test_aktifte_kripton_hesabi_cagrilir(self):
        with mod("aktif"), mock.patch.object(KriptonGostergeleri, "ekle", autospec=True, side_effect=lambda s, m, g: g) as e:
            gs = Gostergeler()
            for x in seri(50): gs.ekle(x)
            self.assertEqual(e.call_count, 50)


if __name__ == "__main__":
    unittest.main()
