"""Kaggle eğitim hatalarının kapatılması: 'cannot pickle module' kök nedeni, kaydet/yükle/tahmin eşitliği (LightGBM, XGBoost, River,
sklearn), modül koruması, Android JSON model paketi + sınırlı süreçte hafif çıkarım, kalıcı Optuna kontrol noktası, veri kapsamı
(dış pencereler hariç), örneklem yeterliliği, BTC perp koruması, scalping maliyet kapısı, havuz özellik nedenselliği, Kaggle koşucusu.
Sentetik veri yalnız işlev testidir (performans kanıtı değil)."""
import hashlib, importlib.util, json, os, pickle, shutil, subprocess, sys, tempfile, unittest

KOK = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, KOK); sys.path.insert(0, os.path.join(KOK, "..", "kaggle"))
import numpy as np

from nexora.v8 import egitim as E, manifest as MAN, motor27 as M27, veri_hakki as VH, veri_kapsami as VK

ML = all(importlib.util.find_spec(m) for m in ("sklearn", "lightgbm", "xgboost", "river", "optuna"))


def _Xy(n=500, d=4, s=3):
    r = np.random.RandomState(s); X = r.randn(n, d); y = (X[:, 0] - 0.5 * X[:, 1] + r.randn(n) * 0.7 > 0).astype(int)
    return X, y


def _river(X, y):
    from nexora.v8 import ml_adaptor as MA
    rv = MA.River(X.shape[1])
    for i, (x, t) in enumerate(zip(X, y)): rv.ogren(list(x), int(t), karar_at=i, etiket_at=i + 1, simdi=i + 1)
    return rv


class _Eski:                                            # eski research_runner adaptörünün davranışı: modülü öznitelikte tutar
    def __init__(self): self.lgb = np; self.w = [1.0]


@unittest.skipUnless(ML, "ML kütüphaneleri yok (pip install -r backend/requirements-ml.txt)")
class KokNeden(unittest.TestCase):
    def test_hata_yeniden_uretilir_ve_adaptorler_modulsuz(self):
        from nexora.v8 import ml_adaptor as MA
        with self.assertRaisesRegex(TypeError, "module"): pickle.dumps(_Eski())
        X, y = _Xy()
        for m in (MA.LightGBM(n_estimators=20).fit(X, y), MA.XGBoost(n_estimators=20).fit(X, y), _river(X[:100], y[:100])):
            self.assertEqual(MA.modul_ara(m), [], type(m).__name__); pickle.loads(pickle.dumps(m))

    def test_modul_nesnesi_kaydedilmez(self):
        from nexora.v8 import ml_adaptor as MA
        self.assertEqual(MA.modul_ara(_Eski()), ["kok.lgb"])
        d = tempfile.mkdtemp()
        with self.assertRaises(MA.ModulNesnesi): MA.kaydet(_Eski(), d, "eski")
        self.assertEqual(os.listdir(d), [], "yarım dosya kalmamalı")


@unittest.skipUnless(ML, "ML kütüphaneleri yok")
class RunnerYamasi(unittest.TestCase):
    def setUp(self):
        import research_runner_yamasi as Y; self.Y = Y

    def test_dort_kutuphane_kaydet_yukle_tahmin_esit(self):
        import lightgbm, xgboost
        from sklearn.linear_model import LogisticRegression
        from nexora.v8 import ml_adaptor as MA
        X, y = _Xy(); d = tempfile.mkdtemp()
        modeller = dict(lgb_ham=lightgbm.LGBMClassifier(n_estimators=25, verbose=-1).fit(X, y),
                        xgb_ham=xgboost.XGBClassifier(n_estimators=25).fit(X, y),
                        lgb_adaptor=MA.LightGBM(n_estimators=25).fit(X, y), xgb_adaptor=MA.XGBoost(n_estimators=25).fit(X, y),
                        sklearn=LogisticRegression().fit(X, y), river=_river(X[:300], y[:300]))
        turler = {}
        for ad, m in modeller.items():
            k = self.Y.guvenli_kaydet(m, d, ad, X_ornek=X[:128])
            self.assertTrue(k["esitlik"]["tamam"], (ad, k)); turler[ad] = k["tur"]
            p = self.Y.guvenli_yukle(os.path.join(d, f"{ad}.kayit.json"), d)(X[:8]); self.assertEqual(len(p), 8)
        self.assertEqual(turler, dict(lgb_ham="lightgbm", xgb_ham="xgboost", lgb_adaptor="lightgbm", xgb_adaptor="xgboost",
                                      sklearn="pickle", river="pickle"))

    def test_sha_degisirse_yuklenmez(self):
        from sklearn.linear_model import LogisticRegression
        X, y = _Xy(); d = tempfile.mkdtemp(); k = self.Y.guvenli_kaydet(LogisticRegression().fit(X, y), d, "m")
        with open(os.path.join(d, k["dosya"]), "ab") as f: f.write(b"x")
        with self.assertRaisesRegex(ValueError, "SHA"): self.Y.guvenli_yukle(k, d)

    def test_dump_korumasi_ac_kapa(self):
        self.assertTrue(self.Y.yama_uygula())
        try:
            with self.assertRaises(self.Y.ModulNesnesi): pickle.dumps(_Eski())
            self.assertEqual(pickle.loads(pickle.dumps([1, 2])), [1, 2])
            self.assertFalse(self.Y.yama_uygula())                               # idempotent
        finally:
            self.assertTrue(self.Y.yama_kaldir())
        with self.assertRaisesRegex(TypeError, "module"): pickle.dumps(_Eski())   # özgün davranış geri


@unittest.skipUnless(ML, "ML kütüphaneleri yok")
class ModelPaketi(unittest.TestCase):
    def test_json_paket_esitlik_sinirli_surec_kurcalama(self):
        import lightgbm, xgboost
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from nexora.v8 import model_paketi as P
        X, y = _Xy()
        secim = [("ema_x", E.VARSAYILAN["ema_x"]), ("rsi_aralik", E.VARSAYILAN["rsi_aralik"])]
        for ad, m, tol in (("lgb", lightgbm.LGBMClassifier(n_estimators=30, verbose=-1).fit(X, y), 1e-9),
                           ("xgb", xgboost.XGBClassifier(n_estimators=30).fit(X, y), 1e-6),
                           ("skl", make_pipeline(StandardScaler(), LogisticRegression()).fit(X, y), 1e-9)):
            p = P.paketle(m, "HL_015", 15, secim); self.assertTrue(P.dogrula(p))
            self.assertGreater(p["isinma_bar"], 0)
            yol = os.path.join(tempfile.mkdtemp(), f"{ad}.nexora-model.json"); P.yaz(p, yol)
            ref = m.predict_proba(X[:64])[:, 1]
            self.assertLess(np.max(np.abs(P.tahmin(P.oku(yol), X[:64]) - ref)), tol, ad)
            ps, bilgi = P.sinirli_tahmin(yol, X[:16])
            self.assertLess(np.max(np.abs(ps - ref[:16])), tol, ad)
            self.assertEqual(bilgi["agir"], [], "sunucu çıkarımı ağır kütüphane yüklememeli")
            j = json.load(open(yol)); j["esik"] = 0.9
            with open(yol, "w") as f: json.dump(j, f)
            with self.assertRaisesRegex(ValueError, "SHA"): P.oku(yol)


@unittest.skipUnless(ML, "ML kütüphaneleri yok")
class OptunaKontrolNoktasi(unittest.TestCase):
    def test_ikinci_kosu_deneme_tekrarlamaz(self):
        prof = E.Profil("HL_015", "hl", 15); m = E.sentetik_1dk(60 * 24 * 25, tohum=5)
        depo = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "optuna.sqlite")
        a1 = E.egit(m, prof, butce=3, arama_yontemi="optuna", optuna_depo=depo, calisma="t")
        a2 = E.egit(m, prof, butce=3, arama_yontemi="optuna", optuna_depo=depo, calisma="t")
        self.assertEqual(a1.get("model_hash"), a2.get("model_hash"))
        s = json.dumps(a2, default=str, ensure_ascii=False)
        self.assertIn("kalıcı", s); self.assertIn("yeni 0)", s)
        self.assertNotIn("yeni 0)", json.dumps(a1, default=str, ensure_ascii=False))


class VeriKapsami(unittest.TestCase):
    def test_323903_aciklamasi_ve_ek_gun(self):
        k = VK.kapsam()
        self.assertEqual(k["v06_gelistirme_gun"], 75); self.assertEqual(k["v06_gelistirme_dk_3coin"], 324000)
        self.assertAlmostEqual(k["kullanilabilir_gun"], 179, delta=0.5); self.assertAlmostEqual(k["ek_gun"], 104, delta=0.5)
        for bas, bit, _ in k["kullanilabilir"]:                         # hiçbir dış pencereyle kesişmez
            for db, dbt, _ in k["dis_pencereler"]: self.assertTrue(bit <= db or bas >= dbt, (bas, bit, db, dbt))

    def test_orneklem_esikleri_dusurulmez(self):
        r = {dk: VK.orneklem(75, dk, 4 * dk, dk)["dis_bagimsiz"] for dk in (60, 120, 180, 240)}
        self.assertEqual(r, {60: 82, 120: 37, 180: 22, 240: 14})
        self.assertFalse(any(VK.orneklem(75, dk, 4 * dk, dk)["dis_yeterli"] for dk in r))
        self.assertTrue(VK.orneklem(179, 60, 240, 60)["dis_yeterli"])
        self.assertFalse(VK.orneklem(179, 240, 960, 240)["dis_yeterli"])


def _klasor(d, grup, venue, urun, hak=True, maliyet=False):
    g = os.path.join(d, grup); os.makedirs(g)
    a = np.array(E.sentetik_1dk(1500, tohum=2), float)
    np.savez(os.path.join(g, "x.npz"), t=a[:, 0].astype(np.int64), o=a[:, 1], h=a[:, 2], l=a[:, 3], c=a[:, 4], v=a[:, 5])
    MAN.kaydet(g, "x.npz", MAN.Anahtar(grup, venue, urun, "BTC", "v1", "f1", 60, 0, 60), len(a), int(a[0, 0]), int(a[-1, 0]))
    mm = MAN.oku(g)
    if hak:
        with open(os.path.join(g, "l.txt"), "wb") as f: f.write(b"L")
        mm["kullanim_hakki"] = dict(kaynak="hl_info_api", belge="l.txt", belge_sha256=hashlib.sha256(b"L").hexdigest(),
                                    onaylayan="s", tarih="2026-12-05", amac="egitim")
    if maliyet:
        mm["maliyet_kaniti"] = {}
        for k in VH.MALIYET_KALEMLERI:
            with open(os.path.join(g, k + ".csv"), "wb") as f: f.write(k.encode())
            mm["maliyet_kaniti"][k] = dict(dosya=k + ".csv", sha256=hashlib.sha256(k.encode()).hexdigest())
    with open(os.path.join(g, MAN.MANIFEST_AD), "w") as f: json.dump(mm, f)
    return g


class KorumaKapilari(unittest.TestCase):
    def test_btc_usd_perp_ile_egitilmez(self):
        izin, neden = VH.manifest_hakki(_klasor(tempfile.mkdtemp(), "btc", "hyperliquid", "perp"), "btc")
        self.assertFalse(izin, neden)

    def test_scalping_on_egitim_ve_maliyet_ayri(self):
        s = VH.scalping_asamalari(_klasor(tempfile.mkdtemp(), "scalping", "hyperliquid", "perp"))
        self.assertTrue(s["on_egitim"][0], s); self.assertFalse(s["maliyet"][0]); self.assertEqual(len(s["maliyet"][1]), 3)
        self.assertTrue(VH.scalping_asamalari(_klasor(tempfile.mkdtemp(), "scalping", "hyperliquid", "perp", maliyet=True))["maliyet"][0])
        self.assertFalse(VH.scalping_asamalari(_klasor(tempfile.mkdtemp(), "scalping", "hyperliquid", "perp", hak=False))["on_egitim"][0])

    def test_maliyet_kaniti_yoksa_paper_yok(self):
        V = dict(durum="VAR"); eg = dict(durum="RESEARCH", aileler=list(range(10)))
        ok = dict(durum="TRAINED", politika="model", dis=dict(yeni_holdout=True, net_alt=0.1))
        d, neden = M27.durum_belirle(V, eg, ok, golge_kanit=dict(kabul=True), onay=True, maliyet_kaniti=False)
        self.assertEqual(d, "SHADOW_READY"); self.assertIn("kayma", neden)
        self.assertEqual(M27.durum_belirle(V, eg, ok, golge_kanit=dict(kabul=True), onay=True)[0], "PAPER_APPROVED")


class HavuzOzellik(unittest.TestCase):
    def test_121_nedensel_kart_ve_onek_nedenselligi(self):
        from nexora.v8 import havuz_ozellik as H
        u, red = H.uygun_kartlar(); self.assertEqual(len(u), 121)
        self.assertFalse({"adx", "atr", "obi"} & set(u))
        b = E.utc_birlestir(E.sentetik_1dk(60 * 24 * 4, tohum=8), 15)
        k = u[:20]; V, _ = H.oy_matrisi(b, k); n = len(b) // 2
        Vk, _ = H.oy_matrisi(b[:n], k)
        self.assertTrue(np.array_equal(np.asarray(V)[:n], np.asarray(Vk)), "gelecek bar geçmiş oyu değiştirmemeli")


@unittest.skipUnless(ML, "ML kütüphaneleri yok")
class KaggleKosucu(unittest.TestCase):
    def test_kontrol_noktasi_atla_ve_kapilar(self):
        d = tempfile.mkdtemp(); v = os.path.join(d, "veri"); os.makedirs(v)
        for c, s in (("BTC", 1), ("SOL", 2)):
            a = np.array(E.sentetik_1dk(60 * 24 * 30, tohum=s, t0=1776211200), float)   # 2026-04-15: dış pencere dışı
            np.savez(os.path.join(v, c + ".npz"), t=a[:, 0].astype(np.int64), o=a[:, 1], h=a[:, 2], l=a[:, 3], c=a[:, 4], v=a[:, 5])
        with open(os.path.join(v, "lisans.txt"), "w") as f: f.write("TEST")
        with open(os.path.join(v, "hak.json"), "w") as f:
            json.dump(dict(kaynak="hl_info_api", belge="lisans.txt", onaylayan="t", tarih="2026-12-05"), f)
        kos = [sys.executable, "-W", "ignore", os.path.join(KOK, "kaggle_egitim.py"), "--veri", v, "--hak", os.path.join(v, "hak.json"),
               "--cikti", os.path.join(d, "o"), "--butce", "2", "--isci", "2", "--havuzsuz"]
        r1 = subprocess.run(kos + ["--sadece", "SOL:HL_015,BTC:BTC_060", "--atla", "SOL:HL_001"], capture_output=True, text=True, timeout=600)
        self.assertIn("SOL:HL_015: VALIDATION_PENDING", r1.stdout, r1.stderr[-800:])
        self.assertIn("BTC:BTC_060: DATA_BLOCKED", r1.stdout)
        self.assertNotIn("PAPER_APPROVED", r1.stdout.replace("PAPER_APPROVED yok", ""))
        r2 = subprocess.run(kos + ["--sadece", "SOL:HL_015"], capture_output=True, text=True, timeout=600)
        self.assertIn("ATLANDI", r2.stdout, r2.stderr[-800:])
        r3 = subprocess.run(kos[:6] + ["--cikti", os.path.join(d, "o2"), "--sadece", "SOL:HL_015", "--butce", "2"],
                            capture_output=True, text=True, timeout=600)
        self.assertIn("DATA_BLOCKED", r3.stdout)                       # hak belgesi yoksa veri kullanılmaz


def _bosluklu_bar(prof, n1=600, n2=500, bosluk_bar=3, tohum=9):
    m = np.array(E.sentetik_1dk((n1 + n2 + bosluk_bar) * prof.mum_dk, tohum=tohum, t0=1776211200), float)
    b = E.utc_birlestir(m, prof.mum_dk)
    b = np.concatenate([b[:n1], b[n1 + bosluk_bar:n1 + bosluk_bar + n2]])          # ortada bosluk_bar eksik
    return dict(t=b[:, 0].astype(np.int64), o=b[:, 1], h=b[:, 2], l=b[:, 3], c=b[:, 4], v=b[:, 5]), n1


class BoslukSifirlama(unittest.TestCase):
    """Dot gap-reset düzeltmeleri (nexora-kaggle-1-dot-gap-1): gösterge boşluk üzerinden hesaplanmaz, ısınma her parçada yeniden."""
    def test_parcalar_ve_gosterge_yalniz_kendi_parcasindan(self):
        prof = E.Profil("HL_015", "hl", 15); a, n1 = _bosluklu_bar(prof)
        p = [x.tolist() for x in E.parcalar(a["t"], prof.tf)]
        self.assertEqual((len(p), len(p[0]), p[1][0]), (2, n1, n1))
        a["_tf"] = prof.tf
        for kod in ("ema_x", "rsi_aralik", "macd"):
            f = E.ozellik(a, kod, E.VARSAYILAN[kod])
            from nexora.v8 import isinma as IS
            w = max(147, IS.gereken_bar(kod, E.VARSAYILAN[kod]))
            self.assertTrue(np.isnan(f[n1:n1 + w]).all(), f"{kod}: boşluktan sonra ısınma yok")
            ikinci = {k: v[n1:] for k, v in a.items() if k != "_tf"}
            g = np.asarray(E.OZ[kod][2](ikinci, E.VARSAYILAN[kod]), float)
            self.assertTrue(np.allclose(f[n1 + w:], g[w:], equal_nan=True), f"{kod}: ikinci parça yalnız kendi verisinden")

    def test_koruma_isinma_ve_utc_karar_izgarasi(self):
        prof = E.Profil("HL_015", "hl", 15, karar_bar=4); a, n1 = _bosluklu_bar(prof)
        ok = E.koruma(a, prof, 147)
        self.assertFalse(ok[:147].any()); self.assertFalse(ok[n1:n1 + 147].any())
        self.assertTrue((((a["t"][ok]) // prof.tf) % 4 == 0).all())

    def test_rejim_olcusu_gelecegi_gormez(self):
        from nexora.v8 import model_yarisi as Y
        prof = E.Profil("HL_015", "hl", 15); a, _ = _bosluklu_bar(prof)
        r1 = Y.rejim_olcusu(a); n = 300
        r2 = Y.rejim_olcusu({k: v[:n] for k, v in a.items()})
        self.assertTrue(np.array_equal(r1[:n], r2), "eksik değer doldurma geleceğe bakmamalı (medyan değil 0)")

    def test_veri_imzasi_icerik_tabanli(self):
        import importlib; K = importlib.import_module("kaggle_egitim")
        d = tempfile.mkdtemp()
        with open(os.path.join(d, "BTC.csv"), "w") as f: f.write("t,o\n1,2\n")
        i1 = K.veri_imzasi(d)
        with open(os.path.join(d, "BTC.csv"), "w") as f: f.write("t,o\n1,3\n")          # aynı boyut, farklı içerik
        self.assertNotEqual(i1, K.veri_imzasi(d))

    @unittest.skipUnless(ML, "ML kütüphaneleri yok")
    def test_sozlesme_ile_siki_ornek_sayimi(self):
        d = tempfile.mkdtemp(); v = os.path.join(d, "veri"); os.makedirs(v)
        a = np.array(E.sentetik_1dk(60 * 24 * 20, tohum=3, t0=1776211200), float)
        np.savez(os.path.join(v, "SOL.npz"), t=a[:, 0].astype(np.int64), o=a[:, 1], h=a[:, 2], l=a[:, 3], c=a[:, 4], v=a[:, 5])
        with open(os.path.join(v, "lisans.txt"), "w") as f: f.write("TEST")
        with open(os.path.join(v, "hak.json"), "w") as f:
            json.dump(dict(kaynak="hl_info_api", belge="lisans.txt", onaylayan="t", tarih="2026-12-06"), f)
        with open(os.path.join(d, "contract.json"), "w") as f: json.dump({"HL_060": [1, 1]}, f)
        r = subprocess.run([sys.executable, "-W", "ignore", os.path.join(KOK, "kaggle_egitim.py"), "--veri", v, "--hak", os.path.join(v, "hak.json"),
                            "--cikti", os.path.join(d, "o"), "--sadece", "SOL:HL_060", "--butce", "2", "--havuzsuz",
                            "--dot-contract", os.path.join(d, "contract.json")], capture_output=True, text=True, timeout=600)
        self.assertIn("SOL:HL_060: DATA_BLOCKED tanı için", r.stdout, r.stderr[-800:])        # 20 gün × 60 dk: tanı bloğu < 100 örnek, eşik düşmez


DUCK = importlib.util.find_spec("duckdb") is not None


class BoslukOnarim(unittest.TestCase):
    """Eksik dakika onarımı: işlem → yeniden kurulum; işlem yok + defter kanıtı → düz mum; kanıt yok → kesinti (uydurma yok)."""
    def _mum(self, t0=1767225600, n=20, bos=(5, 6, 7, 8, 9)):      # 2026-01-01; 5 dakikalık boşluk
        t = [t0 + 60 * i for i in range(n) if i not in bos]
        return np.array([(x, 100 + i, 101 + i, 99 + i, 100.5 + i, 3.0) for i, x in enumerate(t)], float), t0

    def test_eksik_dakika_ve_fills_ohlcv(self):
        from nexora.v8 import bosluk_onarim as BO
        a, t0 = self._mum()
        self.assertEqual(BO.eksik_dakikalar(a[:, 0]).tolist(), [t0 + 60 * i for i in (5, 6, 7, 8, 9)])
        f = BO.fills_dakika([t0 + 301, t0 + 310, t0 + 305, t0 + 359], [10, 12, 9, 11], [1, -2, 1, 1])
        self.assertEqual(f, {t0 + 300: (10.0, 12.0, 9.0, 11.0, 5.0)})              # zamana göre sıralı: ilk 10, son 11

    def test_uc_sinif_ve_uydurma_yok(self):
        from nexora.v8 import bosluk_onarim as BO
        a, t0 = self._mum(); m = lambda i: t0 + 60 * i
        fills = {m(5): (104.0, 105.0, 103.5, 104.2, 2.0)}
        defter = {m(6), m(7), m(9)}                                   # 8: kanıt yok → kesinti; 9: önceki (8) eksik → kesinti
        b, k, r = BO.onar(a, fills, defter)
        self.assertEqual((r["eksik_dk"], r["fills_perp"], r["islemsiz"], r["kesinti"]), (5, 1, 2, 2))
        sat = {int(x[0]): x for x in b}
        self.assertEqual(tuple(sat[m(5)][1:]), (104.0, 105.0, 103.5, 104.2, 2.0))
        self.assertTrue(all(sat[m(i)][1] == sat[m(i)][4] == 104.2 and sat[m(i)][5] == 0 for i in (6, 7)))   # düz, hacim 0
        self.assertNotIn(m(8), sat); self.assertNotIn(m(9), sat)
        self.assertEqual((r["parca_once"], r["parca_sonra"], r["en_uzun_kesinti_dk"]), (2, 2, 2))
        self.assertEqual(int((k == BO.FILLS).sum()), 1); self.assertEqual(int((k == BO.ISLEMSIZ).sum()), 2)
        b2, _, r2 = BO.onar(a, fills, defter | {m(8)})               # 8 de kanıtlanınca tek parça
        self.assertEqual((r2["kesinti"], r2["parca_sonra"]), (0, 1)); self.assertEqual(len(b2), 20)

    @unittest.skipUnless(DUCK, "duckdb yok")
    def test_reservoir_parquet_okuma(self):
        import duckdb
        from nexora.v8 import bosluk_onarim as BO
        a, t0 = self._mum(); k = tempfile.mkdtemp(); g = "2026-01-01"
        os.makedirs(os.path.join(k, "fills_perp", "hyperliquid")); os.makedirs(os.path.join(k, "orderbooks_perps"))
        c = duckdb.connect()
        c.execute(f"""COPY (SELECT * FROM (VALUES (to_timestamp({t0 + 302}), 'BTC', 104.0, 1.0, true), (to_timestamp({t0 + 302}), 'BTC', 104.0, 1.0, false),
                     (to_timestamp({t0 + 340}), 'BTC', 104.6, 0.5, true), (to_timestamp({t0 + 330}), 'ETH', 9.0, 1.0, true))
                     t(timestamp, coin, price, size, crossed)) TO '{k}/fills_perp/hyperliquid/fills_perp_hyperliquid_{g}.parquet' (FORMAT parquet)""")
        c.execute(f"""COPY (SELECT * FROM (VALUES ('BTC', to_timestamp({t0 + 365})), ('BTC', to_timestamp({t0 + 421})), ('ETH', to_timestamp({t0 + 481})))
                     t(coin, time)) TO '{k}/orderbooks_perps/orderbooks_perps_{g}.parquet' (FORMAT parquet)""")
        c.close()
        fl, df, yok = BO.reservoir_oku(k, "BTC", [g, "2026-01-02"])
        self.assertEqual(fl, {t0 + 300: (104.0, 104.6, 104.0, 104.6, 1.5)})        # crossed=false (karşı taraf) sayılmaz
        self.assertEqual(df, {t0 + 360, t0 + 420})
        self.assertEqual(len(yok), 2)                                                 # 2026-01-02 dosyaları yok → raporlanır
        b, _, r = BO.onar(a, fl, df); self.assertEqual((r["fills_perp"], r["islemsiz"], r["kesinti"]), (1, 2, 2))

    @unittest.skipUnless(ML and DUCK, "ML kütüphaneleri / duckdb yok")
    def test_kosucu_bosluk_gunleri_ve_onarim(self):
        import duckdb
        d = tempfile.mkdtemp(); v = os.path.join(d, "veri"); os.makedirs(v); t0 = 1776211200   # 2026-04-15 (dış pencere dışı)
        a = np.array(E.sentetik_1dk(60 * 24 * 20, tohum=4, t0=t0), float)
        bos = np.zeros(len(a), bool); bos[20000:20003] = True                                  # 3 eksik dakika
        b = a[~bos]
        np.savez(os.path.join(v, "SOL.npz"), t=b[:, 0].astype(np.int64), o=b[:, 1], h=b[:, 2], l=b[:, 3], c=b[:, 4], v=b[:, 5])
        with open(os.path.join(v, "lisans.txt"), "w") as f: f.write("TEST")
        with open(os.path.join(v, "hak.json"), "w") as f:
            json.dump(dict(kaynak="hl_info_api", belge="lisans.txt", onaylayan="t", tarih="2026-12-06"), f)
        K = [sys.executable, "-W", "ignore", os.path.join(KOK, "kaggle_egitim.py"), "--veri", v]
        r = subprocess.run(K + ["--cikti", os.path.join(d, "g"), "--bosluk-gunleri"], capture_output=True, text=True, timeout=300)
        bg = json.load(open(os.path.join(d, "g", "bosluk_gunleri.json")))
        self.assertEqual(bg["SOL"]["eksik_dk"], 3, r.stderr[-500:]); gun = bg["SOL"]["gun"][0]
        rs = os.path.join(d, "res"); os.makedirs(os.path.join(rs, "orderbooks_perps"))
        c = duckdb.connect()
        c.execute(f"COPY (SELECT 'SOL' AS coin, to_timestamp(x) AS time FROM (VALUES {','.join(f'({int(x)})' for x in a[bos, 0])}) t(x)) "
                  f"TO '{rs}/orderbooks_perps/ob_{gun}.parquet' (FORMAT parquet)"); c.close()
        r = subprocess.run(K + ["--hak", os.path.join(v, "hak.json"), "--cikti", os.path.join(d, "o"), "--sadece", "SOL:HL_015", "--butce", "2",
                                "--havuzsuz", "--reservoir", rs], capture_output=True, text=True, timeout=600)
        rap = json.load(open(os.path.join(d, "o", "veri", "hl", "SOL", "bosluk_raporu.json")))
        self.assertEqual((rap["eksik_dk"], rap["islemsiz"], rap["kesinti"], rap["parca_sonra"]), (3, 3, 0, 1), r.stdout[-500:])
        self.assertIn("SOL:HL_015:", r.stdout)


class AileKumeleme(unittest.TestCase):
    """v2: ortalama bağlantı (zincirlenmez) + kopya kısıtı (|ρ| ≥ 0,8 asla ayrı aile değil). Eşik ve ≥10 aile/Meff şartı aynı."""
    def _zincir(self, k=40, pencere=4, n=6000, tohum=1):
        r = np.random.RandomState(tohum); z = r.randn(n, k + pencere)
        return np.sign(np.stack([z[:, i:i + pencere].sum(1) for i in range(k)], 1)).astype(np.int8)   # komşu |ρ| ≈ 0,54

    def test_zincir_tek_aileye_cokmez(self):
        from nexora.v8 import aile as AI
        V = self._zincir(); kod = [f"z{i}" for i in range(V.shape[1])]
        a = AI.veri_aileleri(V, kod, 2)
        self.assertEqual(a["tek_baglanti_aile_sayisi"], 1)                     # v1 hatası yeniden üretildi
        self.assertGreaterEqual(a["aile_sayisi"], 5)
        self.assertLess(a["capraz_ortalama_ust"], AI.AILE_KOR)               # aileler arası ortalama |ρ| < 0,5
        self.assertLess(a["capraz_en_buyuk_rho"], AI.KOPYA_KOR)              # aileler arasında kopya yok
        R, _ = AI.ikili_korelasyon(V, 2); lab = np.array([a["harita"][k] for k in kod])
        for f in set(lab):                                                    # aile içi ortalama |ρ| ≥ 0,5
            ix = np.flatnonzero(lab == f)
            if len(ix) > 1: self.assertGreaterEqual(R[np.ix_(ix, ix)][~np.eye(len(ix), dtype=bool)].mean(), AI.AILE_KOR - 1e-9)

    def test_kopya_asla_ayri_aile_degil(self):
        from nexora.v8 import aile as AI
        r = np.random.RandomState(5); n = 6000
        A = np.sign(r.randn(n, 6)).astype(np.int8)                           # 6 bağımsız sinyal
        k = A[:, :1].copy(); cev = r.rand(n) < 0.05; k[cev, 0] = -k[cev, 0]   # A0'ın %95 kopyası (|ρ| ≈ 0,9)
        V = np.concatenate([A, k], 1); kod = [f"s{i}" for i in range(6)] + ["kopya"]
        a = AI.veri_aileleri(V, kod, 2)
        self.assertEqual(a["harita"]["kopya"], a["harita"]["s0"]); self.assertEqual(a["aile_sayisi"], 6)
        # Li & Ji Meff 0,9'luk çifti ≈ 2 test sayar (λ = 1,9 ve 0,1) → Meff kopyaya karşı TEK BAŞINA koruma değil; kopya kısıtı bu yüzden var
        self.assertAlmostEqual(a["meff"], 7.0, delta=0.2)
        self.assertEqual(AI.YONTEM, "veri-korelasyon-ortalama-baglanti-v3")

    def test_verisiz_kart_herkese_yapismaz(self):
        from nexora.v8 import aile as AI, havuz_ozellik as H
        r = np.random.RandomState(2); A = np.sign(r.randn(5000, 12)).astype(np.int8)
        V = np.concatenate([A, np.full((5000, 1), 2, np.int8)], 1); kod = [f"s{i}" for i in range(12)] + ["cvd"]
        a = AI.veri_aileleri(V, kod, 2)
        self.assertEqual((a["aile_sayisi"], a["veri_yok"]), (12, ["cvd"]))           # v1: cvd 12 sinyali tek aileye yapıştırıyordu
        self.assertNotIn("cvd", a["harita"]); self.assertTrue(AI.kabul(a)[0])
        X, adlar = H.aile_ozellikleri(V, kod, a["harita"]); self.assertEqual(X.shape, (5000, 12))



class MaliyetKaniti(unittest.TestCase):
    """Defterden spread + kayma ölçümü; fonlama kaynakta yok → maliyet aşaması kapalı kalır (PAPER yok)."""
    def test_kitap_yurutme(self):
        from nexora.v8 import maliyet_kaniti as MK
        o = MK.kitap_olcumu([99.9, 99.8], [50, 100], [100.1, 100.2], [50, 100], nominaller=(1_000, 10_000, 100_000))
        self.assertAlmostEqual(o["spread_bp"], 20.0, places=6)                         # 0,2 / 100 = 20 bp
        self.assertAlmostEqual(o["kayma_al_bp"][1_000], 10.0, places=6)                # tümü ilk kademede: yarım spread
        q1 = 50; q2 = (10_000 - 50 * 100.1) / 100.2; vw = (q1 * 100.1 + q2 * 100.2) / (q1 + q2)
        self.assertAlmostEqual(o["kayma_al_bp"][10_000], (vw / 100 - 1) * 1e4, places=6)
        self.assertTrue(np.isnan(o["kayma_al_bp"][100_000]))                           # derinlik yetmez → uydurulmaz
        self.assertIsNone(MK.kitap_olcumu([100.2], [1], [100.1], [1]))                  # ters defter

    def test_ozet_gercekci_maliyet_ve_varsayim(self):
        from nexora.v8 import maliyet_kaniti as MK
        olc = [MK.kitap_olcumu([100 - s], [1e6], [100 + s], [1e6]) for s in np.linspace(0.001, 0.01, 50)]
        oz = MK.ozetle(olc, [i % 24 for i in range(50)])
        self.assertEqual(oz["gecerli"], 50); self.assertEqual(len(oz["spread_bp_saat_medyan"]), 24)
        g = MK.gercekci_maliyet_pct(oz, 10_000, 0.045)
        self.assertAlmostEqual(g, 0.09 + 2 * oz["kayma_bp"]["10000"]["taraf_ort"]["p90"] / 100, places=9)
        k = MK.varsayim_karsilastir(oz, "BTC"); self.assertIn(k["muhafazakar"], (True, False))

    @unittest.skipUnless(DUCK, "duckdb yok")
    def test_reservoir_defter_ve_kanit_kapisi(self):
        import duckdb
        from nexora.v8 import maliyet_kaniti as MK
        k = tempfile.mkdtemp(); os.makedirs(os.path.join(k, "orderbooks_perps")); g = "2026-05-01"
        c = duckdb.connect()
        c.execute(f"""COPY (SELECT * FROM (VALUES
              ('BTC', TIMESTAMP '{g} 10:00:00', [{{'px': '99.9', 'sz': '5', 'n': 1}}], [{{'px': '100.1', 'sz': '5', 'n': 2}}]),
              ('BTC', TIMESTAMP '{g} 11:00:00', [{{'px': '99.95', 'sz': '5', 'n': 1}}], [{{'px': '100.05', 'sz': '5', 'n': 2}}]),
              ('ETH', TIMESTAMP '{g} 10:00:00', [{{'px': '9.9', 'sz': '5', 'n': 1}}], [{{'px': '10.1', 'sz': '5', 'n': 2}}]))
              t(coin, time, bids, asks)) TO '{k}/orderbooks_perps/ob_{g}.parquet' (FORMAT parquet)"""); c.close()
        olc, saat, yok = MK.reservoir_defter(k, "BTC", [g, "2026-05-02"])
        self.assertEqual((len(olc), saat, len(yok)), (2, [10, 11], 1))
        self.assertAlmostEqual(olc[0]["spread_bp"], 20.0, places=6)
        d = _klasor(tempfile.mkdtemp(), "scalping", "hyperliquid", "perp")
        MK.kanit_yaz(d, MK.ozetle(olc, saat), "BTC", [g])
        s = VH.scalping_asamalari(d)
        self.assertTrue(s["on_egitim"][0]); self.assertFalse(s["maliyet"][0])
        self.assertEqual(s["maliyet"][1], ["fonlama: yok"])                            # bbo + kayma kanıtlı; fonlama yok → PAPER yok

    def test_maliyet_gunleri_dis_pencereye_girmez(self):
        import importlib; K = importlib.import_module("kaggle_egitim")
        g = K.maliyet_gunleri(30); self.assertEqual(len(g), 30)
        dis = VK.kapsam()["dis_pencereler"]
        self.assertTrue(all(not (a <= x < b) for x in g for a, b, _ in dis)); self.assertGreaterEqual(min(g), "2025-12-15")

    @unittest.skipUnless(ML and DUCK, "ML kütüphaneleri / duckdb yok")
    def test_kosucu_maliyet_olc_ve_scalping_bagla(self):
        import duckdb
        import importlib; K = importlib.import_module("kaggle_egitim")
        d = tempfile.mkdtemp(); v = os.path.join(d, "veri"); os.makedirs(v)
        a = np.array(E.sentetik_1dk(60 * 24 * 20, tohum=4, t0=1776211200), float)
        np.savez(os.path.join(v, "SOL.npz"), t=a[:, 0].astype(np.int64), o=a[:, 1], h=a[:, 2], l=a[:, 3], c=a[:, 4], v=a[:, 5])
        with open(os.path.join(v, "lisans.txt"), "w") as f: f.write("TEST")
        with open(os.path.join(v, "hak.json"), "w") as f:
            json.dump(dict(kaynak="hl_info_api", belge="lisans.txt", onaylayan="t", tarih="2026-12-06"), f)
        rs = os.path.join(d, "res"); os.makedirs(os.path.join(rs, "orderbooks_perps")); c = duckdb.connect()
        for g in K.maliyet_gunleri(3):
            c.execute(f"""COPY (SELECT 'SOL' AS coin, TIMESTAMP '{g} 12:00:00' AS time, [{{'px': 99.99, 'sz': 1000.0, 'n': 3}}] AS bids,
                          [{{'px': 100.01, 'sz': 1000.0, 'n': 3}}] AS asks) TO '{rs}/orderbooks_perps/ob_{g}.parquet' (FORMAT parquet)""")
        c.close()
        o = os.path.join(d, "o"); base = [sys.executable, "-W", "ignore", os.path.join(KOK, "kaggle_egitim.py"), "--veri", v, "--cikti", o]
        r = subprocess.run(base + ["--reservoir", rs, "--maliyet-kaniti", "--maliyet-gun", "3"], capture_output=True, text=True, timeout=300)
        oz = json.load(open(os.path.join(o, "maliyet_ozeti.json")))
        self.assertEqual(oz["SOL"]["durum"], "OLCULDU", r.stderr[-500:]); self.assertEqual(oz["SOL"]["goruntu"], 3)
        self.assertAlmostEqual(oz["SOL"]["spread_bp"]["medyan"], 2.0, places=6)
        r = subprocess.run(base + ["--hak", os.path.join(v, "hak.json"), "--sadece", "SOL:SC_015", "--butce", "2", "--havuzsuz"],
                           capture_output=True, text=True, timeout=600)
        db = __import__("sqlite3").connect(os.path.join(o, "kontrol.sqlite"))
        sonuc = json.loads(db.execute("SELECT sonuc FROM is_ WHERE is_adi='SOL:SC_015'").fetchone()[0] or "{}")
        self.assertIsNotNone(sonuc.get("maliyet"), r.stdout[-800:])
        self.assertFalse(sonuc["maliyet"]["maliyet"][0]); self.assertEqual(sonuc["maliyet"]["maliyet"][1], ["fonlama: yok"])
        self.assertNotEqual(sonuc.get("durum"), "PAPER_APPROVED")


if __name__ == "__main__":
    unittest.main()


class KodSurumuEntegrasyon(unittest.TestCase):
    """Sonuç 3: Dot eski `nexora-kod` paketiyle koştu (bosluk_onarim / maliyet_kaniti yoktu), sürüm dizgesi bunu göstermedi."""

    def setUp(self):
        import kaggle_egitim as KE; self.KE = KE
        import tempfile; self.d = tempfile.mkdtemp()
        kok = os.path.dirname(os.path.dirname(os.path.abspath(KE.__file__)))
        for f in KE._kod_dosyalari(kok):
            hedef = os.path.join(self.d, os.path.relpath(f, kok)); os.makedirs(os.path.dirname(hedef), exist_ok=True)
            shutil.copy(f, hedef)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_surum_dort_adimi_icerir(self):
        from nexora.v8 import aile, bosluk_onarim, maliyet_kaniti
        s = self.KE.kod_surumu()
        for parca in (bosluk_onarim.ONARIM_SURUM, maliyet_kaniti.MALIYET_SURUM, aile.YONTEM, self.KE.KOSUCU_SURUM): self.assertIn(parca, s)

    def test_imza_degisiklikte_degisir_ve_paket_tutmazsa_reddedilir(self):
        i1 = self.KE.kod_imzasi(self.d)
        self.assertEqual(i1, self.KE.kod_imzasi(self.d))
        with open(os.path.join(self.d, self.KE.KOD_SURUMU_AD), "w") as fh:
            json.dump(dict(commit="x" * 40, kod_surumu=self.KE.kod_surumu(), kod_imzasi=i1), fh)
        ok, r = self.KE.surum_denetimi(self.d); self.assertTrue(ok, r["sorunlar"])
        with open(os.path.join(self.d, "backend", "nexora", "v8", "aile.py"), "a") as fh: fh.write("\n# eski\n")
        ok, r = self.KE.surum_denetimi(self.d); self.assertFalse(ok); self.assertIn("imza", r["sorunlar"][0])

    def test_eksik_modul_imzayi_degistirir(self):
        i1 = self.KE.kod_imzasi(self.d)
        os.remove(os.path.join(self.d, "backend", "nexora", "v8", "maliyet_kaniti.py"))
        self.assertNotEqual(i1, self.KE.kod_imzasi(self.d))

    def test_paketsiz_kod_uyari_verir(self):
        ok, r = self.KE.surum_denetimi(self.d)
        self.assertIsNone(r["paket"]); self.assertIn("paketle.sh", r["uyari"])
