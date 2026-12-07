"""Ek kapanış görevi: LightGBM / XGBoost / River / Optuna adaptörleri, veri güdümlü bağımsız aile, BTC/HL v8 işlem yolu, Master
yaşam döngüsü. Kurulu OLMAYAN kütüphanenin gerçek testi ATLANIR (skip, nedenle); çalışıyor gösterilmez. Stub kullanan testler
yalnız NEXORA kodunun çağrı sözleşmesini sınar ve adında 'sozlesme_stub' geçer — gerçek kütüphane kanıtı DEĞİLDİR."""
import importlib.util, json, os, sqlite3, sys, tempfile, types, unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np

from nexora.v8 import aile as AIL, egitim as E, master as MS, ml_adaptor as MA, sampiyon as SMP

VAR = {m: importlib.util.find_spec(m) is not None for m in ("lightgbm", "xgboost", "river", "optuna", "sklearn")}
VERI = E.sentetik_1dk(60 * 24 * 14, tohum=9)
HL15 = E.Profil("HL_015", "hl", 15)


class Durum(unittest.TestCase):
    def test_durum_gercek_ice_aktarma_ile_tutarli(self):
        d = MA.durum()
        for m, v in VAR.items():
            if not v: self.assertFalse(d[m]["var"], m); self.assertIn("neden", d[m])
        a = E.adaptorler()
        for m in ("lightgbm", "xgboost"):
            self.assertEqual(a[m][0] is not None, d[m]["var"]); self.assertEqual(a[m][1].startswith("YOK"), not d[m]["var"])

    @unittest.skipIf(VAR["lightgbm"] and VAR["xgboost"], "kurulu: güvenli hata yolu bu ortamda sınanamaz")
    def test_kutuphane_yoksa_guvenli_hata(self):
        for m in ("lightgbm", "xgboost"):
            if VAR[m]: continue
            with self.assertRaises(MA.AdaptorYok) as c: MA.toplu(m)
            self.assertIn("requirements-ml.txt", str(c.exception))
            r = E.egit(VERI, HL15, butce=2, model=m)
            self.assertEqual(r["durum"], "ENV_BLOCKED"); self.assertNotIn("model_hash", r)
        if not VAR["river"]:
            with self.assertRaises(MA.AdaptorYok): MA.cevrimici(3, "river")
        if not VAR["optuna"]:
            self.assertEqual(E.egit(VERI, HL15, butce=2, arama_yontemi="optuna")["durum"], "ENV_BLOCKED")

    def test_kurulum_dosyasi_surumleri_sabit(self):
        yol = os.path.join(os.path.dirname(__file__), "..", "requirements-ml.txt")
        satir = [x.strip() for x in open(yol, encoding="utf-8") if x.strip() and not x.startswith("#")]
        self.assertTrue(all("==" in x for x in satir))
        self.assertTrue({"lightgbm", "xgboost", "river", "optuna"} <= {x.split("==")[0] for x in satir})


def _veri(n=3000, k=6, tohum=1):
    r = np.random.default_rng(tohum); X = r.normal(size=(n, k)); y = (X[:, 0] - 0.7 * X[:, 1] + r.normal(0, .8, n) > 0).astype(int)
    return X, y


class GercekToplu(unittest.TestCase):
    def _sina(self, ad):
        X, y = _veri(); a = MA.toplu(ad).fit(X[:2000], y[:2000]); p = a.p(X[2000:])
        self.assertTrue(np.all((p > 0) & (p < 1))); self.assertGreater(((p > .5) == y[2000:]).mean(), 0.7)
        b = MA.toplu(ad).fit(X[:2000], y[:2000]); self.assertTrue(np.allclose(p, b.p(X[2000:])))      # belirlenimci
        art = a.artefakt(); self.assertGreater(art["agac"], 0); self.assertEqual(len(art["model_sha"]), 16)
        r = E.egit(VERI, HL15, butce=2, model=ad); self.assertEqual(r["model"]["tur"], ad); self.assertEqual(r["durum"], "RESEARCH")

    @unittest.skipUnless(VAR["lightgbm"], "lightgbm kurulu değil (ağ kapalı) — gerçek eğitim testi atlandı")
    def test_lightgbm_gercek(self): self._sina("lightgbm")

    @unittest.skipUnless(VAR["xgboost"], "xgboost kurulu değil (ağ kapalı) — gerçek eğitim testi atlandı")
    def test_xgboost_gercek(self): self._sina("xgboost")

    @unittest.skipUnless(VAR["river"], "river kurulu değil (ağ kapalı) — gerçek çevrimiçi test atlandı")
    def test_river_gercek_olgun_etiket(self):
        X, y = _veri(1500, 3); o = MA.cevrimici(3, "river")
        with self.assertRaises(ValueError): o.ogren(X[0], y[0], 10.0, 20.0, 15.0)                       # erken etiket
        for i in range(1500): o.ogren(X[i], y[i], float(i), float(i) + 1, float(i) + 1)
        self.assertFalse(o.ogren(X[0], y[0], 0.0, 1.0, 5.0))                                            # tekrar yok
        self.assertGreater(np.mean([(o.p(X[i]) > .5) == y[i] for i in range(1000, 1500)]), 0.7)

    @unittest.skipUnless(VAR["optuna"], "optuna kurulu değil (ağ kapalı) — gerçek TPE testi atlandı")
    def test_optuna_gercek_parametre_optimizasyonu(self):
        r = E.egit(VERI, HL15, butce=6, arama_yontemi="optuna")
        self.assertTrue(all(v["yontem"] == "optuna-tpe" for v in r["arama"].values()))
        self.assertEqual(r["model_hash"], E.egit(VERI, HL15, butce=6, arama_yontemi="optuna")["model_hash"])    # tohumlu TPE


@unittest.skipUnless(VAR["sklearn"], "scikit-learn kurulu değil — sözleşme stub testi atlandı (gerçek kanıt değil)")
class SozlesmeStub(unittest.TestCase):
    """sozlesme_stub: kurulu olmayan kütüphanelerin YERİNE değil; NEXORA adaptör kodunun çağırdığı API yüzeyini (parametre geçişi,
    predict_proba sütunu, artefakt alanları) scikit-learn arkalı sahte modülle sınar. Gerçek kütüphane kanıtı DEĞİLDİR."""

    def _stub(self):
        from sklearn.linear_model import LogisticRegression
        class Clf:
            def __init__(self, **k): self.k = k; self.m = LogisticRegression()
            def fit(self, X, y): self.m.fit(X, y); return self
            def predict_proba(self, X): return self.m.predict_proba(X)
        class LgbClf(Clf):
            @property
            def booster_(s):
                return types.SimpleNamespace(model_to_string=lambda: repr(s.m.coef_), num_trees=lambda: 1,
                                             feature_importance=lambda importance_type: np.abs(s.m.coef_[0]))
        class XgbClf(Clf):
            def get_booster(s):
                return types.SimpleNamespace(get_dump=lambda: [repr(s.m.coef_)], get_score=lambda importance_type: {"f0": 1.0})
        return (types.SimpleNamespace(LGBMClassifier=LgbClf, __version__="stub"),
                types.SimpleNamespace(XGBClassifier=XgbClf, __version__="stub"))

    def test_sozlesme_stub_toplu_adaptorler(self):
        lgb, xgb = self._stub(); X, y = _veri(800)
        with mock.patch.object(MA, "_ice_aktar", lambda m: ({"lightgbm": lgb, "xgboost": xgb}.get(m), None if m in ("lightgbm", "xgboost") else "yok")):
            for ad in ("lightgbm", "xgboost"):
                a = MA.toplu(ad).fit(X, y)
                self.assertEqual(a.m.k.get("n_jobs"), 1); self.assertEqual(a.m.k.get("random_state"), MA.TOHUM)
                self.assertEqual(a.p(X).shape, (800,)); self.assertEqual(a.artefakt()["surum"], "stub")
                with self.assertRaises(ValueError): MA.toplu(ad).fit(X, np.zeros(800))                  # tek sınıf

    def test_sozlesme_stub_optuna_yolu(self):
        """Arama fonksiyonunun Optuna dalının çağrı sözleşmesi (create_study/suggest_*/optimize) — gerçek TPE değil."""
        class Tr:
            def __init__(s, r): s.r = r
            def suggest_int(s, k, a, b): return int(s.r.integers(a, b + 1))
            def suggest_float(s, k, a, b): return float(s.r.uniform(a, b))
        class Study:
            def optimize(s, f, n_trials):
                r = np.random.default_rng(0)
                for _ in range(n_trials): f(Tr(r))
        op = types.SimpleNamespace(logging=types.SimpleNamespace(set_verbosity=lambda *_: None, WARNING=0),
                                   samplers=types.SimpleNamespace(TPESampler=lambda seed: None), create_study=lambda **k: Study())
        with mock.patch.object(E, "_optuna_var", lambda: True), mock.patch.dict(sys.modules, {"optuna": op}):
            r = E.egit(VERI, HL15, butce=3, arama_yontemi="optuna")
        self.assertTrue(all(v["yontem"] == "optuna-tpe" and v["deneme"] == 3 for v in r["arama"].values()))


class YerelCevrimici(unittest.TestCase):
    def test_yerel_cevrimici_olgun_etiket_ve_ogrenme(self):
        X, y = _veri(3000, 3); o = MA.cevrimici(3, "yerel")
        with self.assertRaises(ValueError): o.ogren(X[0], y[0], 10.0, 20.0, 19.9)
        for i in range(2000): o.ogren(X[i], y[i], float(i), float(i) + 60, float(i) + 60)
        self.assertEqual(o.artefakt()["ogrenilen"], 2000); self.assertEqual(o.artefakt()["tur"], "cevrimici_lojistik")
        self.assertGreater(np.mean([(o.p(X[i]) > .5) == y[i] for i in range(2000, 3000)]), 0.7)


class VeriAilesi(unittest.TestCase):
    def test_bagimsiz_gizli_sinyaller_aile_olur_kopyalar_birlesir(self):
        r = np.random.default_rng(3); n = 6000; L = 12
        gizli = r.choice([-1, 1], size=(n, L))
        V = np.repeat(gizli, 3, axis=1).astype(np.int8)                                                 # her sinyal 3 göstergede
        gur = r.random(V.shape) < 0.1; V[gur] = -V[gur]; V[r.random(V.shape) < 0.05] = 2                 # gürültü + eksik
        kod = [f"g{i}" for i in range(V.shape[1])]
        a = AIL.veri_aileleri(V, kod, 2)
        self.assertEqual(a["aile_sayisi"], L); self.assertGreaterEqual(a["meff"], 10)
        self.assertLess(a["capraz_en_buyuk_rho"], AIL.AILE_KOR); self.assertTrue(AIL.kabul(a)[0])
        tek = AIL.veri_aileleri(np.repeat(gizli[:, :1], 30, axis=1).astype(np.int8), [f"t{i}" for i in range(30)], 2)
        self.assertEqual(tek["aile_sayisi"], 1); self.assertFalse(AIL.kabul(tek)[0])                     # 30 kopya = 1 aile

    def test_ortak_destek_yetersizse_bagimsiz_sayilmaz(self):
        V = np.full((1000, 2), 2, np.int8); V[:300, 0] = 1; V[700:, 1] = -1                             # hiç ortak satır yok
        a = AIL.veri_aileleri(V, ["a", "b"], 2)                     # v3: iki sütun da sabit (hep +1 / hep −1) → bilgisiz, aile değil
        self.assertEqual((a["aile_sayisi"], sorted(a["bilgisiz"])), (0, ["a", "b"]))
        V[:300:2, 0] = -1; V[701::2, 1] = 1                                                             # değişken, yine ortak satır yok
        self.assertEqual(AIL.veri_aileleri(V, ["a", "b"], 2)["aile_sayisi"], 1)
        V = np.full((1000, 2), 2, np.int8); V[:100, 0] = 1; V[900:, 1] = -1                             # kendi verisi de yetersiz (v2)
        a = AIL.veri_aileleri(V, ["a", "b"], 2); self.assertEqual((a["aile_sayisi"], a["veri_yok"]), (0, ["a", "b"]))

    def test_canli_model_veri_haritasini_kullanir(self):
        from nexora import gosterge_havuzu as GH
        kod = list(GH.YON_SIRA[:12]); har = {k: f"A{i:02d}" for i, k in enumerate(kod)}
        d = dict(kumeler=[dict(uyeler=[k]) for k in kod], agirlik=[0.5] * 12, sabit=0.0, esik=0.0, kural="v2", formul_surum="8.0.2",
                 aile=dict(yontem=AIL.YONTEM, harita=har, aile_sayisi=12, meff=11.2))
        m = GH.HavuzModeli(d); self.assertTrue(m.aile_yeterli)
        d["aile"]["meff"] = 7.0; self.assertFalse(GH.HavuzModeli(d).aile_yeterli)                       # Meff de şart


class IslemYolu(unittest.TestCase):
    def _ortam(self):
        from nexora import gosterge_havuzu as GH
        from nexora.v8 import islem_yolu as IY
        from nexora.v8.portfoy import PortfoyKapisi
        db = sqlite3.connect(":memory:"); kapi = PortfoyKapisi(":memory:", deger=1000.0, saat=lambda: 1.8e9)
        kod = list(GH.YON_SIRA[:12])
        m = GH.HavuzModeli(dict(kumeler=[dict(uyeler=[k]) for k in kod], agirlik=[.5] * 12, sabit=0.0, esik=0.0, kural="v2",
                                formul_surum="8.0.2", aile=dict(harita={k: f"A{i}" for i, k in enumerate(kod)}, aile_sayisi=12, meff=12)))
        h = dict(tf=14400, durum="onay", v8=dict(model_hash=m.hash))
        return db, kapi, m, h, IY

    def test_bugunku_sozlesmeyle_kapali_ve_nedeni_kayitli(self):
        db, kapi, m, h, IY = self._ortam()
        ok, neden = IY.giris(db, kapi, "btc", 14400, "BTC", 1, 5.0, "btc:1", m, h, 1.8e9)
        self.assertFalse(ok); self.assertIn("ürün sözleşmesi", neden); self.assertEqual(kapi.acik(), [])
        self.assertEqual(db.execute("SELECT izin, neden FROM v8_giris").fetchone()[0], 0)

    def test_tum_kapilar_acikken_portfoy_rezerve_ve_kapanis(self):
        db, kapi, m, h, IY = self._ortam()
        with mock.patch.object(IY.SOZ, "farklar", lambda a, b: []):
            self.assertIn("manuel onay", IY.giris(db, kapi, "hl", 900, "ETH", 1, 5.0, "hl:1", m, h, 1.8e9)[1])
            IY.onay_kaydi(db, m.hash, "kurucu")
            self.assertEqual(IY.giris(db, kapi, "hl", 900, "ETH", 1, 5.0, "hl:2", m, h, 1.8e9), (True, None))
            self.assertIn("mükerrer", IY.giris(db, kapi, "hl", 900, "ETH", 1, 5.0, "hl:3", m, h, 1.8e9)[1])
            self.assertTrue(IY.kapat(db, kapi, "hl:2", -2.0)); self.assertAlmostEqual(kapi.gunluk_kz(), -0.1)
            kapi.kill_switch(True, "kurucu")
            self.assertIn("kill switch", IY.giris(db, kapi, "btc", 14400, "BTC", -1, 5.0, "btc:9", m, dict(h), 1.8e9)[1])

    def test_btc_dongusu_portfoy_ile_calisir_emir_yok(self):
        from nexora import havuz_golge as HG
        from tests.test_gosterge_havuzu import NOW, karne_dict, mumlar
        from nexora.v8.portfoy import PortfoyKapisi
        tf = 14400; seri = mumlar(1100, tf=tf, t0=NOW - 1098 * tf - NOW % tf, tohum=4)
        db = HG.db_ac(":memory:"); kapi = PortfoyKapisi(":memory:", deger=1000.0)
        HG.btc_turu(db, karne_dict("btc", tf), seri[-1][0] + 60, getir=lambda t: seri if t == tf else [], portfoy=kapi)
        self.assertEqual(kapi.acik(), [])                                                                # 8.0.1 model: yol kapalı


class MasterYasamDongusu(unittest.TestCase):
    def test_model_kaydi_olgun_etiket_surukleme_cevrimici(self):
        d = tempfile.mkdtemp()
        a = E.egit(VERI, HL15, butce=2); orta = a["dis_kayit"]["etiket_at"][len(a["dis_kayit"]["etiket_at"]) // 2]
        s = MS.Master(d, dict(fixture=60 * 24 * 14, butce=2, simdi=orta)).calistir([HL15])
        self.assertEqual(s["profiller"]["HL_015"]["hata"], [])
        aj = sqlite3.connect(os.path.join(d, "ajan.db"))
        yd = json.loads(aj.execute("SELECT sonuc FROM ajan_adim WHERE adim='yasam_dongusu'").fetchone()[0])
        mk = json.loads(aj.execute("SELECT sonuc FROM ajan_adim WHERE adim='model_kaydi'").fetchone()[0])
        self.assertTrue(os.path.exists(os.path.join(d, mk["yol"])))
        self.assertGreater(yd["olgun_etiket"], 0); self.assertGreater(yd["bekleyen_etiket"], 0)            # yalnız olgun etiket
        self.assertEqual(yd["cevrimici"]["ogrenilen"], yd["olgun_etiket"])
        self.assertTrue(yd["cevrimici"]["yontem"].startswith("river" if VAR["river"] else "cevrimici_lojistik"))
        self.assertFalse(yd["otomatik_terfi"]); self.assertIsNotNone(yd["psi"])
        k = SMP.Kayit(os.path.join(d, "sampiyon.db"))
        bek = k.db.execute("SELECT COUNT(*) FROM v8_tahmin WHERE y IS NULL").fetchone()[0]
        self.assertEqual(bek, yd["bekleyen_etiket"])


if __name__ == "__main__":
    unittest.main()
