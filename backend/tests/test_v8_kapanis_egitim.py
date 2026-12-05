"""Kapanış görevi 5–6: 27 profil eğitim hattı ve Master AI (sentetik FIXTURE; gerçek performans iddiası yok)."""
import json, os, sqlite3, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np

from nexora.v8 import egitim as E, master as MS, sampiyon as SMP
from nexora.v8.ajan import Ajan


class UtcBirlestirme(unittest.TestCase):
    def test_180_dk_tam_utc_3_saat_eksik_doldurulmaz(self):
        m = E.sentetik_1dk(60 * 24 * 2, tohum=2)
        b = E.utc_birlestir(m, 180)
        self.assertTrue(np.all(b[:, 0] % 10800 == 0)); self.assertEqual(len(b), 16)
        bir = m[:200] + m[201:]                                            # bir dakika eksik → o 3 saatlik mum yok
        self.assertEqual(len(E.utc_birlestir(bir, 180)), 15)
        i = 3; dil = m[i * 180:(i + 1) * 180]
        self.assertEqual(tuple(b[i, 1:6]), (dil[0][1], max(x[2] for x in dil), min(x[3] for x in dil), dil[-1][4], sum(x[5] for x in dil)))


class Egitim(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = E.sentetik_1dk(60 * 24 * 20, tohum=5)
        cls.a = E.egit(cls.m, E.Profil("HL_015", "hl", 15), butce=5)

    def test_artefakt_ve_kurallar(self):
        a = self.a
        self.assertEqual(a["durum"], "RESEARCH"); self.assertEqual(len(a["model_hash"]), 16)
        self.assertGreaterEqual(a["deneme_toplam"], len(E.OZELLIKLER) * 5)
        self.assertIn(a["arama"]["ema_x"]["yontem"], ("optuna-tpe", "tohumlu-rastgele"))
        self.assertEqual(set(a["kombinasyon"]), set(E.KOMBINASYON))
        self.assertTrue(a["ablasyon"]); self.assertIn("ece", a["dis"]); self.assertIn("hep_uzun", a["dis"]["taban"])
        self.assertIn("yeni holdout değil", " ".join(a["gerekce"]))
        self.assertTrue(all(v.startswith(("var", "YOK", "kurulu")) for v in a["adaptorler"].values()))

    def test_belirlenimci(self):
        b = E.egit(self.m, E.Profil("HL_015", "hl", 15), butce=5)
        self.assertEqual(b["model_hash"], self.a["model_hash"])

    def test_dis_blok_secime_girmez(self):
        """Dış bloktaki fiyatlar değişse de parametre seçimi, kalibrasyon ve eşik aynı kalır."""
        n = len(self.m); kes = int(n * 0.85)
        m2 = self.m[:kes] + [(t, o * 1.5, h * 1.5, l * 1.5, c * 1.5, v) for t, o, h, l, c, v in self.m[kes:]]
        b = E.egit(m2, E.Profil("HL_015", "hl", 15), butce=5)
        self.assertEqual([x["p"] for x in b["secim"]], [x["p"] for x in self.a["secim"]])
        self.assertEqual(b["kalibrasyon"], self.a["kalibrasyon"]); self.assertEqual(b["esik"], self.a["esik"])

    def test_gbm_adaptoru(self):
        if E.adaptorler()["gbm"][0] is None: self.skipTest("sklearn yok")
        b = E.egit(self.m, E.Profil("BTC_060", "btc", 60), butce=3, model="gbm")
        self.assertEqual(b["model"]["tur"], "gbm")

    def test_veri_yetersiz_data_blocked(self):
        self.assertEqual(E.egit(self.m[:500], E.Profil("BTC_240", "btc", 240))["durum"], "DATA_BLOCKED")


class MasterAI(unittest.TestCase):
    def test_27_profil_dag_checkpoint_hata_ve_yasam_dongusu(self):
        d = tempfile.mkdtemp()
        profs = E.profil_listesi(); self.assertEqual(len(profs), 27); self.assertEqual(len({p.id for p in profs}), 27)
        m = MS.Master(d, dict(fixture=60 * 24 * 12, butce=3))
        sec = [p for p in profs if p.id in ("HL_015", "SC_005", "BTC_240")]
        s = m.calistir(sec)
        self.assertEqual(s["profil"], 3)
        self.assertEqual(s["profiller"]["BTC_240"]["egitim"], "DATA_BLOCKED")          # 12 gün 240 dk = 72 bar < 400
        self.assertEqual(s["profiller"]["HL_015"]["egitim"], "RESEARCH")
        k = SMP.Kayit(os.path.join(d, "sampiyon.db"))
        self.assertIsNone(k.sampiyon("HL_015"))                                       # otomatik terfi yok
        self.assertEqual(k.db.execute("SELECT rol FROM v8_model WHERE profil='HL_015'").fetchone()[0], "aday")
        s2 = MS.Master(d, dict(fixture=60 * 24 * 12, butce=3)).calistir(sec)           # kontrol noktası: tekrar çalışmaz
        self.assertTrue(all(v["calisan"] == [] for v in s2["profiller"].values()))
        s3 = MS.Master(d, dict(fixture=60 * 24 * 12, butce=4)).calistir(sec[:1])       # konfig değişti → yeniden
        self.assertIn("egitim", s3["profiller"][sec[0].id]["calisan"])
        is_ = sqlite3.connect(os.path.join(d, "master.db")).execute("SELECT COUNT(*) FROM v8_master_is").fetchone()[0]
        self.assertEqual(is_, 7)

    def test_veri_yoksa_data_blocked_uydurma_yok(self):
        s = MS.Master(tempfile.mkdtemp(), dict(veri=None)).calistir(E.profil_listesi()[:2])
        self.assertTrue(all(v["egitim"] == "DATA_BLOCKED" for v in s["profiller"].values()))

    def test_cli(self):
        import v8_ajan
        d = tempfile.mkdtemp()
        self.assertEqual(v8_ajan.main(["--cikti", d, "--master", "--fixture", str(60 * 24 * 8), "--butce", "2", "--profil", "HL_030"]), 0)
        r = json.load(open(os.path.join(d, "v8_master_rapor.json")))
        self.assertEqual(list(r["profiller"]), ["HL_030"])


if __name__ == "__main__":
    unittest.main()
