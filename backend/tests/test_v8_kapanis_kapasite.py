"""Kapanış görevi 9: 27 profil izole yük testi (RLIMIT_AS 768 MB, tek işçi, paylaşımlı önbellek). Üretim ölçümü değildir."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


class Kapasite(unittest.TestCase):
    def test_27_profil_dusuk_ram_altinda_biter(self):
        import v8_kapasite
        d = tempfile.mkdtemp()
        self.assertEqual(v8_kapasite.main(["--cikti", d, "--ram-mb", "768", "--gun", "6", "--butce", "2"]), 0)
        k = json.load(open(os.path.join(d, "kapasite.json")))
        self.assertEqual(k["profil"], 27); self.assertLess(k["en_yuksek_rss_kib"], 768 * 1024)
        self.assertIn("üretim RSS'i değil", k["olcum_turu"])


if __name__ == "__main__":
    unittest.main()
