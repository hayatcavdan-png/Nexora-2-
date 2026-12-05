"""Madde 7: ortak atomik v8 portföy kontrolü — açık risk, günlük limit, korelasyon, mükerrer giriş, süreçler arası yarış, restart,
açık işlemde parametre kilidi, kill switch, rollback ve scalp_master v8 aktif yoluna bağlantı. Sentetik test."""
import multiprocessing as mp, os, sqlite3, tempfile, unittest
from unittest import mock

from nexora.v8 import portfoy as PF, risk as R

GUN = 1_796_083_200.0                       # UTC gün başı
DEGER = 10_000.0


def _yaris(yol, i, anahtar, q):
    p = PF.Portfoy(yol)
    q.put(p.giris("hl", f"C{i % 7}", 1, 40.0, anahtar or f"k{i}", DEGER)[0])


class Portfoy(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "p.db"); self.t = [GUN + 3600]
        self.p = PF.Portfoy(self.yol, saat=lambda: self.t[0])

    def test_islem_grup_toplam_limitleri(self):
        p = self.p
        self.assertEqual(p.giris("hl", "ETH", 1, 60.0, "a", DEGER), (False, "işlem riski sınırı (%0.5)"))
        for i in range(3): self.assertTrue(p.giris("hl", f"C{i}", 1, 50.0, f"h{i}", DEGER)[0])
        ok, neden = p.giris("hl", "C9", 1, 50.0, "h9", DEGER)
        self.assertFalse(ok); self.assertIn("grup riski", neden)
        for i in range(3): self.assertTrue(p.giris("btc", f"B{i}", 1, 50.0, f"b{i}", DEGER)[0])
        ok, neden = p.giris("scalping", "X", 1, 50.0, "s", DEGER)
        self.assertFalse(ok); self.assertIn("toplam risk", neden)

    def test_korelasyonlu_kume(self):
        rho = lambda a, b: 0.95
        self.assertTrue(self.p.giris("hl", "ETH", 1, 50.0, "a", DEGER, rho=rho)[0])
        self.assertTrue(self.p.giris("btc", "BTC", 1, 50.0, "b", DEGER, rho=rho)[0])
        ok, neden = self.p.giris("scalping", "SOL", 1, 50.0, "c", DEGER, rho=rho)
        self.assertFalse(ok); self.assertIn("korelasyonlu küme", neden)
        self.assertTrue(self.p.giris("scalping", "SOL", -1, 50.0, "d", DEGER, rho=rho)[0])      # ters yön hedge

    def test_mukerrer_anahtar(self):
        self.assertTrue(self.p.giris("hl", "ETH", 1, 10.0, "x", DEGER)[0])
        self.assertEqual(self.p.giris("hl", "SOL", 1, 10.0, "x", DEGER), (False, "mükerrer giriş (aynı anahtar)"))

    def test_gunluk_zarar_acik_riskle(self):
        p = PF.Portfoy(os.path.join(self.d, "g.db"), sinir=R.Sinir(islem_pct=0.01, grup_pct=0.05, toplam_pct=0.1, kume_pct=0.05),
                       gunluk_zarar_pct=0.02, saat=lambda: self.t[0])
        for i in range(2):
            p.giris("hl", f"C{i}", 1, 80.0, f"z{i}", DEGER); p.kapat(f"z{i}", -80.0)            # bugün −160
        ok, neden = p.giris("hl", "C5", 1, 50.0, "y", DEGER)                                     # −160 −50 = −210 > −200
        self.assertFalse(ok); self.assertIn("günlük zarar", neden)
        self.assertTrue(p.giris("hl", "C5", 1, 40.0, "y2", DEGER)[0])                            # −200 sınırda
        self.t[0] = GUN + 86400 + 10                                                              # yeni UTC gün: gerçekleşen sıfır
        self.assertTrue(p.giris("hl", "C6", 1, 50.0, "y3", DEGER)[0])

    def test_parametre_kilidi(self):
        self.assertTrue(self.p.giris("scalping", "BTC", 1, 10.0, "a", DEGER, param_hash="m1")[0])
        ok, neden = self.p.giris("scalping", "BTC", -1, 10.0, "b", DEGER, param_hash="m2")
        self.assertFalse(ok); self.assertIn("parametre kilidi", neden)
        with self.assertRaises(ValueError): self.p.sinir_degistir(R.Sinir(islem_pct=0.004))       # açık işlem varken
        self.p.kapat("a", 1.0)
        self.p.sinir_degistir(R.Sinir(islem_pct=0.004))                                           # sıkılaştırma serbest
        with self.assertRaises(ValueError): self.p.sinir_degistir(R.Sinir(islem_pct=0.006))       # gevşetme yasak

    def test_kill_switch_kalici_ve_onayli_kaldirma(self):
        self.p.kill("test")
        self.assertEqual(self.p.giris("hl", "ETH", 1, 10.0, "a", DEGER), (False, "kill switch açık"))
        q = PF.Portfoy(self.yol)                                                                  # restart
        self.assertTrue(q.kill_acik())
        with self.assertRaises(ValueError): q.kill_kaldir("evet")
        q.kill_kaldir(PF.KILL_ONAY)
        self.assertTrue(q.giris("hl", "ETH", 1, 10.0, "a", DEGER)[0])

    def test_restart_acik_riskleri_gorur_ve_gevsek_limit_yuklenmez(self):
        for i in range(3): self.p.giris("hl", f"C{i}", 1, 50.0, f"h{i}", DEGER)
        q = PF.Portfoy(self.yol, saat=lambda: self.t[0])
        self.assertEqual(q.durum()["acik"], 3)
        self.assertIn("grup riski", q.giris("hl", "C9", 1, 50.0, "h9", DEGER)[1])
        with self.assertRaises(ValueError): PF.Portfoy(self.yol, sinir=R.Sinir(islem_pct=0.01))   # restart'ta gevşetme yok

    def test_geri_al_ve_cift_kapanis(self):
        self.assertTrue(self.p.giris("hl", "ETH", 1, 50.0, "a", DEGER)[0])
        self.assertTrue(self.p.geri_al("a", "yazım hatası"))
        self.assertEqual(self.p.acik(), [])
        self.assertFalse(self.p.kapat("a", 5.0))                                                  # iptal edilen kapanmaz
        self.assertTrue(self.p.giris("hl", "ETH", 1, 50.0, "b", DEGER)[0])
        self.assertTrue(self.p.kapat("b", 3.0)); self.assertFalse(self.p.kapat("b", 3.0))
        self.assertEqual(self.p.gun_kz(), 3.0)
        self.assertEqual([o["tur"] for o in self.p.olaylar()][:4], ["kapat", "giris", "geri_al", "giris"])

    def test_sureclerarasi_yaris(self):
        """12 süreç aynı anda: grup sınırı 150 $ → en çok 3 × 40 $ kabul; aynı anahtarla 6 süreç → yalnız 1 kabul."""
        ctx = mp.get_context("fork"); q = ctx.Queue()
        ps = [ctx.Process(target=_yaris, args=(self.yol, i, None, q)) for i in range(12)]
        for x in ps: x.start()
        for x in ps: x.join(60)
        kabul = sum(q.get() for _ in ps)
        self.assertEqual(kabul, 3); self.assertLessEqual(sum(p["tutar"] for p in self.p.acik("hl")), 150.0)
        q2 = ctx.Queue(); ps = [ctx.Process(target=_yaris, args=(os.path.join(self.d, "m.db"), i, "AYNI", q2)) for i in range(6)]
        for x in ps: x.start()
        for x in ps: x.join(60)
        self.assertEqual(sum(q2.get() for _ in ps), 1)


class ScalpMasterBaglanti(unittest.TestCase):
    """v8 İndikatör Havuzu aktif girişi ortak portföyden geçer; vade sonucu portföyde kapanır; v8 dışı işlem portföye girmez."""

    def setUp(self):
        from nexora import scalp_master as M
        from nexora.v8 import sozlesme as SOZ
        from tests.test_v8_scalp import V8Kapi
        self.M = M
        k = V8Kapi("test_env_ile_v8_kapisi_kapatilamaz"); k.setUp(); self.db = k.db
        g = SOZ.sc_golge(M.ODEME[60]).hash()
        self.pf = PF.Portfoy(os.path.join(tempfile.mkdtemp(), "p.db"), saat=lambda: GUN)
        self.m, self.mh = k._havuz(g)
        self.m._v8p = self.pf
        self.db.execute("INSERT INTO sm_kanit(model_hash, sozlesme, tf, kazandi, kaybetti) VALUES(?,?,60,70,30)", (self.mh, g))
        self.m._yaz(f"v8_onay:{self.mh}", 1)

    def _karar(self, urun_tamam=True):
        from nexora.scalp_strateji import Sinyal
        from tests.test_scalp_master import NOW, karar
        k = karar(coin="BTC", oylar={"havuz": Sinyal(1, 1.0, "havuz", ["rsi"])})
        if not urun_tamam: return self.m.karar([k], {"BTC": dict(ok=True)}, NOW), NOW
        with mock.patch.object(self.M, "urun_eksik", return_value=""):
            return self.m.karar([k], {"BTC": dict(ok=True)}, NOW), NOW

    def test_aktif_v8_portfoyden_gecer_ve_kapanir(self):
        (f, ac), now = self._karar()
        self.assertEqual(len(ac), 1, [x.get("risk_neden") or x.get("izin_neden") for x in f])
        self.assertEqual([p["anahtar"] for p in self.pf.acik("scalping")], [self.M.v8_anahtar("BTC", 60, now)])
        self.m.fiyat("BTC", now + 0.5, 100.0); self.m.fiyat("BTC", now + 45, 101.0); self.m.fiyat("BTC", now + 61, 101.0)
        self.assertEqual(self.pf.acik(), [])
        self.assertGreater(self.pf.gun_kz(GUN), 0)

    def test_kill_switch_v8_aktif_girisi_durdurur(self):
        self.pf.kill("test")
        (f, ac), _ = self._karar()
        self.assertEqual(ac, [])
        self.assertTrue(any("v8 portföy: kill switch" in (x.get("risk_neden") or "") for x in f))

    def test_yazim_hatasinda_rezervasyon_geri_alinir(self):
        asil = self.M.Master._islem_yaz

        def bozuk(m, hesap, *a):
            if hesap == "aktif": raise sqlite3.OperationalError("disk")
            return asil(m, hesap, *a)
        with mock.patch.object(self.M.Master, "_islem_yaz", bozuk):
            with self.assertRaises(sqlite3.OperationalError): self._karar()
        self.assertEqual(self.pf.acik(), [])
        self.assertEqual(self.pf.olaylar(1)[0]["tur"], "geri_al")

    def test_urun_dogrulanmadan_v8_aktif_yok(self):
        (f, ac), _ = self._karar(urun_tamam=False)
        self.assertEqual(ac, []); self.assertIn("DATA_BLOCKED", f[0]["izin_neden"])
        self.assertEqual(self.pf.acik(), [])


if __name__ == "__main__":
    unittest.main()
