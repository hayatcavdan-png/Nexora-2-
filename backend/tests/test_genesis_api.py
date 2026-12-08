"""genesis_api: GERÇEK üretim latest/memory_status/arşiv özeti fixture'larıyla geriye uyumluluk ve fail-closed denetimleri."""
import json, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nexora import genesis_api as A

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "genesis")
ESKI_ANAHTAR = ["schema", "mode", "activation", "financial_approval", "independent_validation", "stale", "ages", "research", "memory", "archive"]


class GenesisApi(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        for f in ("latest.json", "memory_status.json", "api_archive_summary.json"): shutil.copy(os.path.join(FIX, f), self.d)
        self.t = json.load(open(os.path.join(FIX, "memory_status.json")))["updated_utc"] + 30

    def tearDown(self): shutil.rmtree(self.d)

    def yaz(self, ad, d): json.dump(d, open(os.path.join(self.d, ad), "w"))

    def test_gercek_dosyalarla_eski_sozlesme_aynen(self):
        o = A.genesis_ozet(self.d, self.t)
        self.assertEqual(list(o)[:10], ESKI_ANAHTAR)
        self.assertEqual((o["schema"], o["mode"], o["activation"], o["financial_approval"], o["independent_validation"]),
                         (1, "RESEARCH_ONLY", False, False, False))
        self.assertFalse(o["stale"]); self.assertEqual(o["http_durumu"], 200); self.assertNotIn("g12", o)
        self.assertEqual(len(o["research"]["profiles"]), 12)
        self.assertTrue(all(p["decision"] == "WAIT" for p in o["research"]["profiles"]))
        self.assertEqual(o["memory"]["scope"], "DELAYED_NEXT_BAR_DIAGNOSTIC"); self.assertEqual(o["archive"]["model_files"], 528)

    def test_bayat_veri_503(self):
        o = A.genesis_ozet(self.d, self.t + 3600); self.assertTrue(o["stale"]); self.assertEqual(o["http_durumu"], 503)
        o = A.genesis_ozet(self.d, self.t - 7200); self.assertTrue(o["stale"])                       # gelecekten gelen zaman da bayat

    def test_aktivasyon_profil_boyut_fail_closed(self):
        x = json.load(open(os.path.join(self.d, "latest.json")))
        self.yaz("latest.json", dict(x, activation=True))
        with self.assertRaisesRegex(ValueError, "activation"): A.genesis_ozet(self.d, self.t)
        self.yaz("latest.json", dict(x, profiles=x["profiles"][:11]))
        with self.assertRaisesRegex(ValueError, "profiles"): A.genesis_ozet(self.d, self.t)
        self.yaz("latest.json", dict(x, dolgu="x" * 300000))
        with self.assertRaisesRegex(ValueError, "size"): A.genesis_ozet(self.d, self.t)
        os.remove(os.path.join(self.d, "latest.json"))
        with self.assertRaises(FileNotFoundError): A.genesis_ozet(self.d, self.t)

    def test_g12_alani_istege_bagli_ve_kilitli(self):
        self.yaz("g12_status.json", dict(activation=False, independent_validation=False, karar="WAIT", profil_parite="BIREBIR"))
        self.assertEqual(A.genesis_ozet(self.d, self.t)["g12"]["karar"], "WAIT")
        self.yaz("g12_status.json", dict(activation=True, independent_validation=False))
        with self.assertRaisesRegex(ValueError, "g12_activation"): A.genesis_ozet(self.d, self.t)

    def test_cagri_bicimi_degismedi(self):
        import inspect
        p = inspect.signature(A.genesis_ozet).parameters
        self.assertTrue(all(v.default is not inspect.Parameter.empty for v in p.values()))


if __name__ == "__main__":
    unittest.main()
