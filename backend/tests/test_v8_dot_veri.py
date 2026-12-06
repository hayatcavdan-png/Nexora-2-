"""Madde 10: Dot verisi yalnız doğrulanabilirse içe alınır (SHA-256, manifest, OHLCV bütünlüğü); kullanılmış dış dönemler işaretlenir;
aktivasyon yok; usta dosya sözleşmesi bozuk veriyi reddeder. Sentetik test."""
import json, os, shutil, tempfile, unittest

import numpy as np

from nexora.v8 import dot_veri as DV, egitim as E, usta as U

T_V04_DIS = 1_793_059_200 - 86400 * 3            # 2026-10-26 − 3 gün (V04 dış dönemi 2026-10-26 → 11-06)


class DotVeri(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.m1 = E.fixture(n_dk=60 * 24 * 6, tohum=4, t0=T_V04_DIS)

    def tearDown(self): shutil.rmtree(self.d, ignore_errors=True)

    def _yaz(self, m1, **ek):
        k = os.path.join(self.d, "dot.npz"); np.savez(k, **m1)
        man = dict(sha256=DV.sha256(k), kaynak="Dot V06 ham arşivi (test)", lisans="sahip verisi", varlik="BTC perp", venue="hyperliquid")
        man.update(ek); mj = os.path.join(self.d, "dot.json")
        with open(mj, "w") as f: json.dump(man, f)
        return k, mj

    def test_gecerli_veri_ice_alinir_kullanilmis_donem_isaretlenir(self):
        k, mj = self._yaz(self.m1)
        ok, u = DV.ice_aktar(k, mj, "BTC_240", os.path.join(self.d, "gelen"))
        self.assertTrue(ok, u); self.assertFalse(u["aktivasyon"]); self.assertEqual(u["dogrulama"]["eksik_dakika"], 0)
        self.assertTrue(any(x["donem"] == "V04" for x in u["kullanilmis_donem"]))         # yeni holdout sayılmaz
        d, ust = U.gelen_dogrula(os.path.join(self.d, "gelen"), "BTC_240")                  # usta sözleşmesi kabul eder
        self.assertEqual(len(d["t"]), len(self.m1["t"])); self.assertEqual(ust["sha256"], u["sha256"])

    def test_sha_manifest_ve_alan_eksikligi_reddedilir(self):
        k, mj = self._yaz(self.m1, sha256="0" * 64)
        self.assertIn("SHA-256", DV.ice_aktar(k, mj, "X", self.d)[1]["neden"])
        k, mj = self._yaz(self.m1, lisans="")
        self.assertIn("lisans", DV.ice_aktar(k, mj, "X", self.d)[1]["neden"])
        k, mj = self._yaz({x: v for x, v in self.m1.items() if x != "v"})
        self.assertIn("alanı eksik", DV.ice_aktar(k, mj, "X", self.d)[1]["neden"])
        self.assertFalse(os.path.exists(os.path.join(self.d, "X.npz")))

    def test_bozuk_ohlcv_reddedilir(self):
        for ad, boz in (("tekrar", lambda m: m["t"].__setitem__(5, m["t"][4])), ("hizasız", lambda m: m["t"].__setitem__(5, m["t"][5] + 7)),
                        ("OHLC", lambda m: m["h"].__setitem__(9, m["l"][9] * 0.5)), ("hacim", lambda m: m["v"].__setitem__(3, -1.0)),
                        ("fiyat", lambda m: m["c"].__setitem__(3, np.nan))):
            m = {x: v.copy() for x, v in self.m1.items()}; boz(m)
            k, mj = self._yaz(m)
            ok, u = DV.ice_aktar(k, mj, "X", os.path.join(self.d, "g"))
            self.assertFalse(ok, ad)
        self.assertFalse(os.path.exists(os.path.join(self.d, "g", "X.npz")))

    def test_bosluk_hata_degil_sayilir_ve_csv(self):
        m = {x: np.delete(v, range(100, 130)) for x, v in self.m1.items()}
        r, h = DV.dogrula_ohlcv(m); self.assertEqual(h, []); self.assertEqual(r["eksik_dakika"], 30)
        csv = os.path.join(self.d, "d.csv")
        np.savetxt(csv, np.column_stack([m[x] for x in DV.ALANLAR])[:200], delimiter=",", header="t,o,h,l,c,v", comments="", fmt="%.10g")
        self.assertEqual(len(DV.oku(csv)["t"]), 200)

    def test_usta_bozuk_gelen_veriyi_reddeder(self):
        g = os.path.join(self.d, "gelen"); os.makedirs(g)
        m = {x: v.copy() for x, v in self.m1.items()}; m["t"][7] = m["t"][6]
        np.savez(os.path.join(g, "SC_001.npz"), **m)
        with open(os.path.join(g, "SC_001.json"), "w") as f:
            json.dump(dict(sha256=DV.sha256(os.path.join(g, "SC_001.npz")), kaynak="x", lisans="y"), f)
        with self.assertRaisesRegex(ValueError, "tekrar eden zaman"): U.gelen_dogrula(g, "SC_001")


if __name__ == "__main__":
    unittest.main()
