"""27 AI motoru: veri hakkı kapısı, gösterge ısınması, 8 aday model yarışı (kaydet/yükle/tahmin), durum makinesi, ayrı karar
motorları, paylaşımlı gösterge önbelleği. Sentetik veri yalnız işlev testidir (performans kanıtı değil)."""
import hashlib, importlib.util, json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np

from nexora.v8 import egitim as E, isinma as IS, manifest as MAN, master as MS, motor27 as M27, veri_hakki as VH

ML = all(importlib.util.find_spec(m) for m in ("sklearn", "lightgbm", "xgboost", "river", "optuna"))


def _veri_klasoru(d, grup="hl", hak=None, belge=b"lisans metni"):
    g = os.path.join(d, grup); os.makedirs(g)
    m = E.sentetik_1dk(3000, tohum=4)
    a = np.array(m, float)
    np.savez(os.path.join(g, "x.npz"), t=a[:, 0].astype(np.int64), o=a[:, 1], h=a[:, 2], l=a[:, 3], c=a[:, 4], v=a[:, 5])
    MAN.kaydet(g, "x.npz", MAN.Anahtar(grup, "hyperliquid", "perp", "ETH", "v1", "f1", 60, 0, 60), len(m), int(a[0, 0]), int(a[-1, 0]))
    if hak is not None:
        with open(os.path.join(g, "lisans.txt"), "wb") as f: f.write(belge)
        mm = MAN.oku(g); mm["kullanim_hakki"] = hak
        with open(os.path.join(g, MAN.MANIFEST_AD), "w") as f: json.dump(mm, f)
    return g


class VeriHakki(unittest.TestCase):
    def test_hak_yoksa_veri_kullanilmaz(self):
        d = tempfile.mkdtemp(); _veri_klasoru(d)
        m, neden = MS.veri_oku(d, "hl")
        self.assertIsNone(m); self.assertIn("kullanım hakkı doğrulanmadı", neden)

    def test_belgeli_hak_kabul_belge_degisirse_red(self):
        d = tempfile.mkdtemp(); sha = hashlib.sha256(b"lisans metni").hexdigest()
        g = _veri_klasoru(d, hak=dict(kaynak="hl_info_api", belge="lisans.txt", belge_sha256=sha, onaylayan="sahip", tarih="2026-12-05",
                                      amac="egitim"))
        m, k = MS.veri_oku(d, "hl"); self.assertIsNotNone(m); self.assertEqual(len(m), 3000)
        with open(os.path.join(g, "lisans.txt"), "ab") as f: f.write(b"!")
        self.assertIn("SHA256", VH.manifest_hakki(g, "hl")[1])

    def test_alternatif_piyasa_ayni_urun_sayilmaz(self):
        d = tempfile.mkdtemp(); sha = hashlib.sha256(b"x").hexdigest()
        g = _veri_klasoru(d, grup="btc", belge=b"x", hak=dict(kaynak="binance_vision_btcusdt", belge="lisans.txt", belge_sha256=sha,
                                                               onaylayan="s", tarih="2026-12-05", amac="egitim"))
        izin, neden = VH.manifest_hakki(g, "btc"); self.assertFalse(izin); self.assertIn("aynı ürün sayılmaz", neden)

    def test_kayitli_kaynaklarin_hicbiri_dogrulanmis_degil(self):
        self.assertFalse(any(v["egitim_izni"] for v in VH.kaynak_ozeti()["kaynaklar"].values()))


class Isinma(unittest.TestCase):
    def test_ema200_240dk_ve_1dk(self):
        b = IS.gereken_bar("ema", dict(n=200))
        self.assertGreaterEqual(b, 780)                                    # ≈ ln(50)·(n+1)/α → ~4n
        self.assertEqual(IS.gereken_dk("ema", dict(n=200), 240), (b + 1) * 240)
        self.assertEqual(IS.gereken_dk("ema", dict(n=200), 1), b + 1)

    def test_her_ozellik_icin_formul_ve_sinyal_izni(self):
        secim = [(k, E.VARSAYILAN[k]) for k, *_ in E.OZELLIKLER]
        i = IS.profil_isinma(secim, 180); self.assertEqual(set(i["gosterge"]), {k for k, *_ in E.OZELLIKLER})
        for k in E.OZ: self.assertGreater(IS.gereken_bar(k, E.VARSAYILAN[k]), 0, k)      # geniş kapsam dahil her kodun formülü var
        self.assertFalse(IS.sinyal_izni(secim, 180, i["bar"] - 1)[0]); self.assertTrue(IS.sinyal_izni(secim, 180, i["bar"])[0])


@unittest.skipUnless(ML, "ML kütüphaneleri yok (pip install -r backend/requirements-ml.txt)")
class ModelYarisi(unittest.TestCase):
    def test_8_aday_kaydet_yukle_tahmin_ayni(self):
        from nexora.v8 import model_yarisi as Y
        r = np.random.RandomState(1); X = r.randn(600, 4); y = (X[:, 0] + r.randn(600) > 0).astype(float)
        for ad in Y.ADAYLAR:
            m = Y._olustur(ad, 4).fit(X, y, rejim=X[:, 1]); k = Y.kaydet_dogrula(m, ad, tempfile.mkdtemp(), X[:64], X[:64, 1])
            self.assertTrue(k["yeniden_yukleme"]["tamam"], ad)
            self.assertTrue(all(len(h) == 64 for h in k["dosyalar"].values()))

    def test_sinyalsiz_veride_politika_islemsiz(self):
        from nexora.v8 import model_yarisi as Y
        r = np.random.RandomState(7); n = 3000; X = r.randn(n, 3); y = (r.rand(n) > 0.5).astype(float)
        ret = r.randn(n) * 0.001; t = np.arange(n) * 900.0
        prof = E.Profil("HL_015", "hl", 15); ix = np.arange(n); gel, dis = ix[:2400], ix[2400:]
        o = Y.yaris(X, y, ret, t + 900, t + 1860, gel, dis, prof, 0.13, X[:, 2], butce=3,
                    adaylar=("taban", "lojistik", "lightgbm"))
        self.assertEqual(o["politika"], "islemsiz"); self.assertEqual(o["dis"]["islem"], 0)
        self.assertFalse(o["dis"]["yeni_holdout"])


class DurumMakinesi(unittest.TestCase):
    def test_fixture_gercek_durumu_yukseltmez(self):
        d, _ = M27.durum_belirle(dict(durum="FIXTURE"), dict(durum="RESEARCH"), dict(durum="TRAINED", politika="model",
                                                                                      dis=dict(yeni_holdout=True, net_alt=1)))
        self.assertEqual(d, "DATA_BLOCKED")

    def test_gecisler(self):
        V = dict(durum="VAR"); eg = dict(durum="RESEARCH", aileler=list(range(10)))
        y = lambda **k: dict(dict(durum="TRAINED", politika="model", dis=dict(yeni_holdout=False, net_alt=0.1)), **k)
        self.assertEqual(M27.durum_belirle(V, eg, y())[0], "VALIDATION_PENDING")
        self.assertEqual(M27.durum_belirle(V, eg, y(politika="islemsiz"))[0], "REJECTED")
        self.assertEqual(M27.durum_belirle(V, eg, dict(durum="HATA", _hata="x"))[0], "TRAINING_FAILED")
        ok = y(dis=dict(yeni_holdout=True, net_alt=0.1))
        self.assertEqual(M27.durum_belirle(V, eg, ok)[0], "SHADOW_READY")
        self.assertEqual(M27.durum_belirle(V, eg, ok, golge_kanit=dict(kabul=True))[0], "SHADOW_READY")   # onay yok
        self.assertEqual(M27.durum_belirle(V, eg, ok, golge_kanit=dict(kabul=True), onay=True)[0], "PAPER_APPROVED")

    def test_tablo_27_motor_hepsi_veri_engeli(self):
        t = M27.tablo(None)
        self.assertEqual(t["toplam"], 27); self.assertEqual(t["sayac"]["DATA_BLOCKED"], 27); self.assertEqual(t["paper_onayli"], 0)
        adlar = {m["motor"] for m in t["motorlar"]}
        self.assertTrue({"HL-01", "HL-240", "BTC-180", "SC-01", "SC-240"} <= adlar)
        self.assertTrue(all(set(m["bilesenler"]) == set(M27.BILESENLER) for m in t["motorlar"]))
        self.assertEqual(t["ucret"]["durum"], "DOGRULANAMADI")


class KararMotorlari(unittest.TestCase):
    def satir(self, durum):
        return [dict(profil="HL_015", motor="HL-15", grup="hl", durum=durum, isinma=dict(bar=100)),
                dict(profil="BTC_060", motor="BTC-60", grup="btc", durum=durum, isinma=dict(bar=100))]

    def test_onaysiz_motor_islem_yok_ve_gruplar_ayri(self):
        k = M27.KararMotoru("hl", self.satir("SHADOW_READY"))
        r = k.degerlendir("HL_015", 0.7, 1.0, 0.1); self.assertFalse(r["izin"]); self.assertIn("PAPER_APPROVED", r["neden"])
        self.assertFalse(k.degerlendir("BTC_060", 0.7, 1.0, 0.1)["izin"])

    def test_ev_long_short_ve_isinma(self):
        k = M27.KararMotoru("hl", self.satir("PAPER_APPROVED"))
        self.assertEqual(k.degerlendir("HL_015", 0.3, 1.0, 0.1)["yon"], -1)
        self.assertFalse(k.degerlendir("HL_015", 0.52, 1.0, 0.1)["izin"])       # EV ≤ 0 (maliyet)
        self.assertFalse(k.degerlendir("HL_015", 0.9, 1.0, 0.1, yeterli_bar=10)["izin"])
        self.assertEqual(k.profil_sec([dict(profil="HL_015", p_yukari=0.8, hareket_pct=1.0, maliyet_pct=0.1)])["yon"], 1)


class Onbellek(unittest.TestCase):
    def test_ikinci_cagri_onbellekten(self):
        from nexora.v8 import gosterge_onbellek as GO
        b = E.utc_birlestir(E.sentetik_1dk(6000, tohum=2), 15)
        a = dict(t=b[:, 0].astype(np.int64), o=b[:, 1], h=b[:, 2], l=b[:, 3], c=b[:, 4], v=b[:, 5])
        s = [("ema_x", E.VARSAYILAN["ema_x"]), ("rsi_aralik", E.VARSAYILAN["rsi_aralik"])]
        o = GO.Onbellek(os.path.join(tempfile.mkdtemp(), "g")); x1 = o.X(a, 15, s); x2 = o.X(a, 15, s)
        self.assertTrue(np.array_equal(x1, x2)); self.assertEqual((o.hesap, o.isabet), (2, 2))
        self.assertTrue(np.array_equal(x1, E._X(a, s))); o.kapat()


if __name__ == "__main__":
    unittest.main()
