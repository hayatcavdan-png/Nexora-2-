"""G12-5 sürekli öğrenme adayı: SENTETİK belirlenimci olay akışı (gerçek piyasa sonucu değil)."""
import json, math, os, random, shutil, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nexora import surekli_ogrenme as O

T0 = 1_796_126_400.0


def akis(n, tohum=3):
    r = random.Random(tohum); out = []
    for i in range(n):
        x = [r.gauss(0, 1), r.gauss(0, 1)]
        y = 1 if r.random() < 1 / (1 + math.exp(-(1.5 * x[0] - 0.5 * x[1]))) else -1
        out.append((f"e{i:05d}", f"BTC|{T0 + 60 * (i + 1)}", x, T0 + 60 * i, T0 + 60 * (i + 1), y))
    return out


class Temel(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = os.path.join(self.d, "ogrenme_hafizasi.sqlite3"); self.cp = os.path.join(self.d, "cp.json")

    def tearDown(self): shutil.rmtree(self.d, ignore_errors=True)

    def og(self, **k):
        return O.Ogrenici(self.db, self.cp, [0.0, 0.0], 0.0, lr=0.05, saat=lambda: T0, ram=lambda: 50.0, **k)

    def besle(self, o, olaylar):
        for oid, ana, x, hb, hs, y in olaylar:
            p, n = o.tahmin_kaydet(oid, ana, x, hb, hs, uretim_ts=hb); assert p is not None, n
            o.sonuc_kaydet(oid, y, gozlem_ts=hs)


class Sira(Temel):
    def test_once_tahmin_sonra_sonuc_sonra_ogrenme(self):
        o = self.og()
        self.assertEqual(o.tahmin_kaydet("a", "k", [1.0, 0.0], T0, T0 + 60, uretim_ts=T0 + 1)[1], "HEDEF_BASLADI")
        o.tahmin_kaydet("a", "k", [1.0, 0.0], T0, T0 + 60, uretim_ts=T0)
        self.assertEqual(o.sonuc_kaydet("a", 1, gozlem_ts=T0 + 30), (False, "HEDEF_BITMEDI"))
        self.assertEqual(o.ogren()["ogrenildi"], 0)                                     # sonuç yokken ağırlık değişmez
        self.assertEqual(o.m.w, [0.0, 0.0])
        self.assertEqual(o.sonuc_kaydet("b", 1, gozlem_ts=T0 + 60), (False, "TAHMIN_YOK"))
        o.sonuc_kaydet("a", 1, gozlem_ts=T0 + 60)
        self.assertEqual(o.ogren()["ogrenildi"], 1); self.assertGreater(o.m.w[0], 0)
        self.assertEqual(o.sonuc_kaydet("a", -1, gozlem_ts=T0 + 70), (False, "SONUC_TEKRAR"))
        self.assertEqual(o.ogren()["ogrenildi"], 0)                                     # ikinci kez öğrenilmez

    def test_beraberlik_gecersiz_ayni_olay_ve_degismezlik(self):
        o = self.og()
        for oid, ana, y in [("a", "BTC|1", 0), ("b", "BTC|2", None), ("c", "BTC|3", 1), ("d", "BTC|3", 1)]:
            o.tahmin_kaydet(oid, ana, [1.0, 1.0], T0, T0 + 60, uretim_ts=T0); o.sonuc_kaydet(oid, y, gozlem_ts=T0 + 60)
        r = o.ogren()
        self.assertEqual((r["beraberlik"], r["gecersiz"], r["ogrenildi"], r["ayni_olay"]), (1, 1, 1, 1))
        with self.assertRaises(sqlite3.IntegrityError): o.db.execute("UPDATE og_tahmin SET p=0.9 WHERE olay_id='a'")
        with self.assertRaises(sqlite3.IntegrityError): o.db.execute("DELETE FROM og_tahmin WHERE olay_id='a'")
        with self.assertRaises(sqlite3.IntegrityError): o.db.execute("UPDATE og_sonuc SET y=1 WHERE olay_id='a'")

    def test_gec_gelen_sonuc_sirali_islenir(self):
        o = self.og(); olay = akis(6)
        for oid, ana, x, hb, hs, y in olay: o.tahmin_kaydet(oid, ana, x, hb, hs, uretim_ts=hb)
        for oid, ana, x, hb, hs, y in reversed(olay): o.sonuc_kaydet(oid, y, gozlem_ts=hs + 999)
        o.ogren()
        sira = [r[0] for r in o.db.execute("SELECT olay_id FROM og_ogrenme ORDER BY sira")]
        self.assertEqual(sira, [e[0] for e in olay])


class Sinirlar(Temel):
    def test_lr_siniri_kirpma_nan(self):
        with self.assertRaises(ValueError): O.OnlineLR([0.0], lr=0.5)
        with self.assertRaises(ValueError): O.OnlineLR([float("nan")])
        m = O.OnlineLR([0.0], lr=O.LR_MAKS)
        for _ in range(10_000): m.guncelle([1e6], 1.0)
        self.assertLessEqual(abs(m.w[0]), O.W_MAKS)
        self.assertFalse(m.guncelle([float("inf")], 1.0)); self.assertFalse(m.guncelle([1.0, 2.0], 1.0))

    def test_ram_asiminda_durur(self):
        o = O.Ogrenici(self.db, self.cp, [0.0, 0.0], ram=lambda: 500.0, saat=lambda: T0)
        self.assertEqual(o.ogren()["durum"], "DURDURULDU")

    def test_mevcut_hafiza_ve_uretim_db_reddedilir(self):
        for ad in ("research_memory.sqlite3", "nexora_scalp_master.db"):
            with self.assertRaises(PermissionError): O.Ogrenici(os.path.join(self.d, ad), self.cp, [0.0])

    def test_kilit_degistirilemez_ve_terfi_yok(self):
        with self.assertRaises(TypeError): O.KILIT["otomatik_terfi"] = True
        with self.assertRaises(PermissionError): O.terfi_et()
        self.assertFalse(O.river_durumu()["uretimde_gerekli"])


class Checkpoint(Temel):
    def test_restart_sonrasi_deterministik_devam(self):
        olay = akis(400)
        tek = self.og(); self.besle(tek, olay); tek.ogren(); w_tek = list(tek.m.w); tek.kapat()
        d2 = tempfile.mkdtemp()
        try:
            db2, cp2 = os.path.join(d2, "h.sqlite3"), os.path.join(d2, "cp.json")
            a = O.Ogrenici(db2, cp2, [0.0, 0.0], 0.0, lr=0.05, saat=lambda: T0, ram=lambda: 50.0)
            self.besle(a, olay); a.ogren(en_cok=173); a.kapat()                       # yarıda "çöktü"
            b = O.Ogrenici(db2, cp2, [0.0, 0.0], 0.0, lr=0.05, saat=lambda: T0, ram=lambda: 50.0)
            self.assertEqual(b.cursor, 173)
            b.ogren(); self.assertEqual(b.m.w, w_tek); self.assertEqual(b.n, 400)
        finally:
            shutil.rmtree(d2, ignore_errors=True)

    def test_checkpoint_atomik_ve_sha_korumali(self):
        o = self.og(); self.besle(o, akis(10)); o.ogren()
        d = json.load(open(self.cp)); self.assertEqual(d["sha256"], O.sha_agirlik(d["w"], d["b"]))
        self.assertEqual([f for f in os.listdir(self.d) if ".tmp." in f], [])
        d["w"][0] += 1.0; json.dump(d, open(self.cp, "w"))
        with self.assertRaises(ValueError): O.checkpoint_oku(self.cp)

    def test_baslangic_arsivi_aday_ve_geri_donus(self):
        o = self.og(); bas = O.sha_agirlik([0.0, 0.0], 0.0)
        self.besle(o, akis(50)); o.ogren(); aday = o.aday_kaydet("aday-1")
        self.assertNotEqual(aday, bas)
        with self.assertRaises(sqlite3.IntegrityError): o.db.execute("UPDATE og_aday SET w='{}' WHERE surum='baslangic'")
        self.assertEqual(o.geri_don("baslangic"), bas); self.assertEqual(o.m.w, [0.0, 0.0])
        self.assertEqual(o.geri_don("aday-1"), aday)


class Olcum(Temel):
    def test_prequential_referans_ve_blok(self):
        o = self.og()
        for e in akis(600): self.besle(o, [e]); o.ogren()                              # tahmin → sonuç → öğrenme, olay olay
        p = o.prequential()
        self.assertEqual(p["n"], 600); self.assertEqual(p["sabit_05_brier"], 0.25)
        self.assertLess(p["brier"], 0.25)                                               # sentetik akışta öğrenilebilir sinyal var
        self.assertTrue(0 < p["sinif_orani"] < 1)
        b = o.blok_ortalama(blok=50); self.assertEqual(b["blok"], 12); self.assertLess(b["fark_ort"], 0)
        self.assertGreater(o.disk()["db"], 0)
        a = o.android_ozet(); self.assertNotIn("w", a); self.assertEqual(a["terfi"], "YOK")

    def test_ilk_tahmin_kaybi_onceki_agirlikla(self):
        o = self.og(); self.besle(o, akis(1)); o.ogren()
        r = o.db.execute("SELECT loss_brier FROM og_ogrenme").fetchone()[0]
        self.assertAlmostEqual(r, 0.25)                                                 # ağırlık 0 → p=0,5 (güncellemeden önce)

    def test_drift_alarmi_terfiden_ayri(self):
        ph = O.PageHinkley(min_n=10, esik=0.5)
        self.assertFalse(any(ph.ekle(0.1) for _ in range(50)))
        self.assertTrue(any(ph.ekle(0.9) for _ in range(50)))


class Dondurma(Temel):
    def test_dondurma_holdout_7_tam_gun(self):
        o = self.og(); m = O.dondur(os.path.join(self.d, "dondur.json"), o, simdi=T0 + 3600)
        self.assertEqual(m["holdout_bas"], (int((T0 + 3600) // 86400) + 1) * 86400)
        with self.assertRaises(FileExistsError): O.dondur(os.path.join(self.d, "dondur.json"), o, simdi=T0 + 7200)
        self.assertEqual(O.holdout_durumu(m, 999, m["holdout_bas"] + 6.9 * 86400)["durum"], "BEKLE")
        self.assertEqual(O.holdout_durumu(m, 50, m["holdout_bas"] + 7 * 86400)["durum"], "UZAT")
        r = O.holdout_durumu(m, 300, m["holdout_bas"] + 7 * 86400); self.assertEqual(r["durum"], "DEGERLENDIRILEBILIR")
        self.assertEqual(r["terfi"], "ELLE_ONAY_GEREKIR")

    def test_geri_cekme_ve_hafiza_denetimi(self):
        self.assertEqual(O.geri_cekme_karari(0.27, 0.25, 50)["karar"], "YETERSIZ_ORNEK")
        self.assertEqual(O.geri_cekme_karari(0.27, 0.25, 500)["karar"], "GERI_CEK")
        self.assertEqual(O.geri_cekme_karari(0.24, 0.25, 500)["karar"], "DEVAM")
        p = os.path.join(self.d, "research_memory.sqlite3"); c = sqlite3.connect(p)
        c.execute("CREATE TABLE tahmin(id TEXT PRIMARY KEY)"); c.execute("INSERT INTO tahmin VALUES('x')"); c.commit(); c.close()
        once = open(p, "rb").read()
        r = O.hafiza_denetim(p); self.assertEqual((r["durum"], r["tablolar"]), ("OK", {"tahmin": 1}))
        self.assertEqual(open(p, "rb").read(), once)
        self.assertEqual(O.hafiza_denetim(os.path.join(self.d, "yok.sqlite3"))["durum"], "DATA_BLOCKED")


if __name__ == "__main__":
    unittest.main()
