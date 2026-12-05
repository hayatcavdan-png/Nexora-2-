"""Madde 6: Master AI DAG — kontrol noktası (kod/konfig hash), gerçek iş günlüğü, dosya sözleşmesi (SHA/kaynak/lisans), veri engeli,
olgun etiket, model hash sayaçları, manuel onaysız terfi yok, geri alma. Ağ / harici API yok."""
import hashlib, json, os, sys, tempfile, unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nexora.v8 import ajan as AJ, egitim as E, sampiyon as SP, usta as U  # noqa: E402

P = dict(id="HL_060", grup="hl", mum_dk=60)
BUTCE = dict(deneme=2, ic_kat=2)


class Usta(unittest.TestCase):
    def test_fixture_dag_kontrol_noktasi_ve_gunluk(self):
        d = tempfile.mkdtemp()
        s = U.calistir(d, [P], butce=BUTCE, fixture=True, fixture_gun=30)
        self.assertEqual(s["HL_060"]["hata"], []); self.assertEqual(sorted(s["HL_060"]["calisan"]), sorted(U.ADIMLAR))
        r = json.load(open(os.path.join(d, "giden", "HL_060.json"), encoding="utf-8"))
        self.assertFalse(r["adimlar"]["risk"]["paper_izni"]); self.assertEqual(r["adimlar"]["denetim"]["karar"], "arastirma")
        self.assertIsNone(r["adimlar"]["risk"]["sampiyon"])                              # ilk aday şampiyon olmaz
        s2 = U.calistir(d, [P], butce=BUTCE, fixture=True, fixture_gun=30)
        self.assertEqual(s2["HL_060"]["calisan"], [])                                    # kontrol noktası: tekrar çalışmaz
        a = AJ.Ajan(os.path.join(d, "ajan.db"), "usta:HL_060")
        self.assertEqual(len([g for g in a.gunluk() if g["durum"] == "tamam"]), len(U.ADIMLAR))
        s3 = U.calistir(d, [P], butce=dict(BUTCE, deneme=3), fixture=True, fixture_gun=30)   # konfig değişti → yeniden
        self.assertIn("veri", s3["HL_060"]["calisan"])

    def test_kod_degisince_adim_yeniden_calisir(self):
        d = tempfile.mkdtemp(); a = AJ.Ajan(os.path.join(d, "a.db"), "x")
        f1 = lambda b: 1
        self.assertEqual(a.calistir(dict(s=(f1, [])))["calisan"], ["s"]); self.assertEqual(a.calistir(dict(s=(f1, [])))["calisan"], [])
        with mock.patch.object(AJ, "kod_hash", lambda f: "baska"):
            self.assertEqual(a.calistir(dict(s=(f1, [])))["calisan"], ["s"])

    def test_dosya_sozlesmesi_ve_veri_engeli(self):
        d = tempfile.mkdtemp(); g = os.path.join(d, "gelen"); os.makedirs(g)
        s = U.calistir(d, [P], butce=BUTCE)
        self.assertEqual(s["HL_060"]["hata"], ["veri"]); self.assertIn("ozellik", s["HL_060"]["atlandi"])
        r = json.load(open(os.path.join(d, "giden", "HL_060.json"), encoding="utf-8")); self.assertIn("veri engeli", r["hata"]["veri"])
        m = E.fixture(n_dk=60 * 24 * 30); np.savez(os.path.join(g, "HL_060.npz"), **m)
        sha = hashlib.sha256(open(os.path.join(g, "HL_060.npz"), "rb").read()).hexdigest()
        json.dump(dict(sha256="0" * 64, kaynak="test", lisans="test"), open(os.path.join(g, "HL_060.json"), "w"))
        with self.assertRaises(ValueError): U.gelen_dogrula(g, "HL_060")
        json.dump(dict(sha256=sha, kaynak="test"), open(os.path.join(g, "HL_060.json"), "w"))
        with self.assertRaises(ValueError): U.gelen_dogrula(g, "HL_060")                 # lisans yok
        json.dump(dict(sha256=sha, kaynak="sentetik test", lisans="test"), open(os.path.join(g, "HL_060.json"), "w"))
        s = U.calistir(d, [P], butce=BUTCE)
        self.assertEqual(s["HL_060"]["hata"], [])

    def test_golge_olgun_etiket_surum_sayaci_onay_ve_geri_alma(self):
        d = tempfile.mkdtemp(); U.calistir(d, [P], butce=BUTCE, fixture=True, fixture_gun=30)
        k = SP.Kayit(os.path.join(d, "sampiyon.db"))
        aday = k.db.execute("SELECT model_hash FROM v8_model WHERE profil='HL_060'").fetchone()[0]
        k.db.execute("INSERT INTO v8_model VALUES('eski','HL_060','sampiyon','{}',0)"); k.db.commit()
        rng = np.random.default_rng(1); satir = []
        for i in range(400):
            y = int(rng.random() < 0.5); t = 1_800_000_000 + 3600 * i
            for mh, p in (("eski", 0.5), (aday, 0.8 if y else 0.2)):
                satir.append(dict(model_hash=mh, karar_at=t, etiket_at=t + 3600, p=p, y=y, y_at=t + 3600))
        satir.append(dict(model_hash=aday, karar_at=9e9, etiket_at=9e9 + 60, p=0.5, y=1, y_at=9e9))   # erken etiket → red
        with open(os.path.join(d, "gelen", "HL_060_golge.jsonl"), "w") as f: f.write("\n".join(json.dumps(x) for x in satir))
        a = AJ.Ajan(os.path.join(d, "ajan.db"), "usta:HL_060"); a.db.execute("DELETE FROM ajan_adim WHERE adim IN ('golge','risk')"); a.db.commit()
        U.calistir(d, [P], butce=BUTCE, fixture=True, fixture_gun=30)
        r = json.load(open(os.path.join(d, "giden", "HL_060.json"), encoding="utf-8"))["adimlar"]["golge"]
        self.assertEqual(r["sayac"]["red"], 1); self.assertEqual(r["olgun_etiket_bu_model"], 400)
        self.assertTrue(r["karsilastirma"]["gecti"], r)
        self.assertEqual(k.terfi("HL_060", aday, 1.0), (False, "manuel onay yok"))
        k.onayla("HL_060", aday, "kurucu", 2.0); self.assertEqual(k.terfi("HL_060", aday, 3.0), (True, None))
        self.assertEqual(k.sampiyon("HL_060"), aday)
        self.assertEqual(k.geri_al("HL_060", "kurucu", 4.0), (True, None)); self.assertEqual(k.sampiyon("HL_060"), "eski")


if __name__ == "__main__":
    unittest.main()
