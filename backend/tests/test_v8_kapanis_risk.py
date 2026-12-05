"""Kapanış görevi 7: ortak atomik portföy kapısı (yarış, restart, mükerrer, günlük limit, parametre kilidi, kill switch, geri alma),
Scalping v8 giriş yoluna bağlılık ve HL günlük zarar sınırı."""
import os, sqlite3, sys, tempfile, unittest
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora.v8 import risk as R
from nexora.v8.portfoy import PortfoyKapisi


def _yaris(arg):
    yol, i = arg
    k = PortfoyKapisi(yol, deger=1000.0)
    return k.rezerve(f"k{i}", "hl", f"C{i}", 1, 5.0)[0]


class Portfoy(unittest.TestCase):
    def setUp(self):
        self.yol = os.path.join(tempfile.mkdtemp(), "pf.db"); self.t = [1_800_000_000.0]
        self.k = PortfoyKapisi(self.yol, deger=1000.0, saat=lambda: self.t[0])

    def test_yaris_toplam_ve_grup_siniri_asilmaz(self):
        with ProcessPoolExecutor(6) as ex: sonuc = list(ex.map(_yaris, [(self.yol, i) for i in range(12)]))
        self.assertEqual(sum(sonuc), 3)                                   # grup %1,5 × 1000 = 15 → 3 × 5
        self.assertAlmostEqual(sum(p["tutar"] for p in self.k.acik()), 15.0)

    def test_restart_durumu_korur_ve_limit_gevsetilemez(self):
        self.assertTrue(self.k.rezerve("a", "btc", "BTC", 1, 5.0)[0])
        k2 = PortfoyKapisi(self.yol, deger=1000.0)
        self.assertEqual(len(k2.acik()), 1)
        k2.limit_sikilastir(R.Sinir(islem_pct=0.004))
        with self.assertRaises(ValueError): PortfoyKapisi(self.yol, deger=1000.0, sinir=R.Sinir())   # kayıtlıdan gevşek
        self.assertFalse(k2.rezerve("b", "hl", "ETH", 1, 4.5)[0])

    def test_mukerrer_parametre_kilidi_geri_al(self):
        self.assertTrue(self.k.rezerve("x", "scalping", "BTC", 1, 3.0, param_hash="m1")[0])
        self.assertIn("mükerrer", self.k.rezerve("x", "scalping", "BTC", 1, 3.0)[1])
        self.assertIn("mükerrer", self.k.rezerve("y", "scalping", "BTC", 1, 3.0)[1])
        self.assertIn("parametre kilidi", self.k.rezerve("z", "scalping", "ETH", 1, 3.0, param_hash="m2")[1])
        self.assertTrue(self.k.geri_al("x")); self.assertEqual(self.k.acik(), [])
        self.assertTrue(self.k.rezerve("z", "scalping", "ETH", 1, 3.0, param_hash="m2")[0])

    def test_gunluk_zarar_ve_kill_switch(self):
        for i in range(4):
            a = f"p{i}"; self.assertTrue(self.k.rezerve(a, "hl", f"C{i}", 1, 5.0)[0]); self.k.onayla(a); self.k.kapat(a, -5.0)
        self.assertIn("günlük zarar", self.k.rezerve("q", "btc", "BTC", 1, 1.0)[1])
        self.t[0] += 86400                                                 # yeni UTC günü
        self.assertTrue(self.k.rezerve("q", "btc", "BTC", 1, 1.0)[0])
        self.k.kill_switch(True, "kurucu", "test")
        self.assertIn("kill switch", self.k.rezerve("r", "hl", "SOL", 1, 1.0)[1])
        with self.assertRaises(ValueError): self.k.kill_switch(True, "")


class ScalpBaglanti(unittest.TestCase):
    def test_scalping_aktif_giris_portfoy_kapisindan_gecer(self):
        from unittest import mock
        from nexora import scalp_master as M
        from tests.test_scalp_master import NOW, karar, onayli_karne
        db = sqlite3.connect(":memory:")
        k = PortfoyKapisi(":memory:", deger=1000.0, saat=lambda: NOW)
        k.kill_switch(True, "kurucu", "test")
        with mock.patch.object(M.Master, "_v8_izin", lambda *a: (True, None)):
            m = M.Master(db, saat=lambda: NOW, karne=onayli_karne(), portfoy=k)
            db.execute("INSERT INTO sm_ozet(hesap, strateji, tf, kazandi, kaybetti) VALUES('golge','donus',60,60,40)"); db.commit()
            f, ac = m.karar([karar()], {"BTC": dict(ok=True)}, NOW)
        self.assertEqual(ac, []); self.assertTrue(any("portföy kapısı" in (x.get("risk_neden") or "") for x in f))


class HlGunluk(unittest.TestCase):
    def test_gunluk_zarar_siniri_yeni_pozisyonu_durdurur(self):
        from nexora import hl, hl_paper as HP
        o = hl.Olcer(":memory:"); db = o.db
        p = HP.HlPaper(db, saat=lambda: 1_800_000_000.0)
        now = 1_800_000_000.0
        db.execute("INSERT INTO hlp_poz(sinyal_id, coin, yon, durum, kapanis_ts, pnl) VALUES(1,'BTC',1,'kapandi',?,?)", (now - 10, -6.0))
        self.assertTrue(p.gunluk_limit_doldu(now))
        self.assertFalse(p.gunluk_limit_doldu(now + 86400))


if __name__ == "__main__":
    unittest.main()
