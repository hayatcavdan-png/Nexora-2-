import math, os, random, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nexora import model_envanter as E, model_birlesim as MB, model_secim as MS


def kayit():
    m = [dict(path="archives/V4/a.zip!/BTC_15_model.json", sha256="a" * 64, bytes=500, version="V4", activation=False, financial_approval=False,
              load_policy="ARCHIVE_ONLY_REQUIRES_PARITY"),
         dict(path="archives/V8/b.zip!/x.joblib", sha256="b" * 64, bytes=900, version="V8", activation=False, financial_approval=False,
              load_policy="BLOCKED_UNTRUSTED_SERIALIZATION"),
         dict(path="archives/V10/c.zip!/BTC/1m_student.json", sha256="c" * 64, bytes=800, version="V10", activation=False, financial_approval=False,
              load_policy="ARCHIVE_ONLY_REQUIRES_PARITY")]
    a = [dict(path=x["path"], sha256=x["sha256"], bytes=x["bytes"], version=x["version"]) for x in m] + [dict(path="y.md", sha256="d" * 64, bytes=1, version="V6_START")]
    o = dict(model_files=3, unique_model_sha256=3, model_versions={"V4": 1, "V8": 1, "V10": 1}, indexed_archive_members=4,
             activation=False, financial_approval=False, v6="START_ONLY")
    return m, a, o


class Envanter(unittest.TestCase):
    def test_tum_kontroller_ve_beyan_farki(self):
        m, a, o = kayit(); r = E.kayit_dogrula(m, a, o, beyan_engelli=0)
        self.assertEqual(r["gecti"], r["toplam"]); self.assertEqual(r["engelli_kayit"], 1); self.assertEqual(r["engelli_farki"], 1)

    def test_tutarsizlik_yakalanir(self):
        m, a, o = kayit(); m[1] = dict(m[1], load_policy="ARCHIVE_ONLY_REQUIRES_PARITY"); m[0] = dict(m[0], activation=True)
        r = {k["ad"]: k["ok"] for k in E.kayit_dogrula(m, a[1:], o)["kontroller"]}
        self.assertFalse(r["BICIM_POLITIKA_TUTARLI"]); self.assertFalse(r["AKTIVASYON_KAPALI"]); self.assertFalse(r["MODEL_ARSIV_DIZININDE"])

    def test_stage1_eslesmesi(self):
        m, _, _ = kayit()
        r = E.stage1_eslesme(m, {("BTC", 1): ({}, "c" * 64), ("ETH", 1): ({}, "e" * 64)})
        self.assertEqual((r["eslesen"], r["toplam"]), (1, 2))

    def test_secim_manifesti_uydurma_metrik_yok_fail_closed(self):
        m, _, _ = kayit(); man = E.secim_manifesti(m)
        r = MS.aday_listesi(man, "BTC", 1, "next_bar_direction", ortam={}, kok="/yok")
        self.assertIsNone(r["challenger"]); self.assertEqual(r["terfi"], "YOK")
        self.assertTrue(all("HEDEF_UYUMSUZ" in x["neden"] and "DOGRULAMA_OLCUTU_YOK" in x["neden"] for x in r["elenen"]))
        j = [x for x in man["modeller"] if x["yol"].endswith(".joblib")][0]; self.assertFalse(j["guvenli_yukleme"])


def veri(n=1500, tohum=1):
    r = random.Random(tohum); X, y = [], []
    for i in range(n):
        a, b, c = r.gauss(0, 1), r.gauss(0, 1), r.gauss(0, 1)
        p = 1 / (1 + math.exp(-(1.2 * a + 0.8 * b)))
        X.append([a, b, c]); y.append(1 if r.random() < p else 0)
    return X, y


def taban(sutunlar):
    def egit(X, y):
        m = MB.lojistik_egit([[x[j] for j in sutunlar] for x in X], y, tur=150)
        return lambda Z: MB.lojistik_tahmin(m, [[z[j] for j in sutunlar] for z in Z])
    return egit


class Birlesim(unittest.TestCase):
    def test_katlar_kronolojik_purge_embargo(self):
        for e, d in MB.kronolojik_katlar(1000, k=4, purge=10, embargo=5):
            self.assertLess(max(e), min(d) - 10 + 1); self.assertEqual(max(e), min(d) - 11)
        k = MB.kronolojik_katlar(1000, k=4, purge=0, embargo=5)
        self.assertEqual(k[1][1][0] - k[0][1][-1], 6)                                  # embargo boşluğu

    def test_oof_secim_ve_test_ayri_birlesim_tekilden_iyi(self):
        X, y = veri()
        r = MB.birlesim_arastir({"a": taban([0]), "b": taban([1]), "c": taban([2])}, X, y, secim_bas=900, test_bas=1200, k=3, purge=2, embargo=2)
        self.assertIn(r["secilen"], ("agirlikli", "stacking"))
        self.assertLess(r["secim_brier"][r["secilen"]], r["secim_brier"]["tek:a"])
        self.assertLess(r["agirliklar"]["c"], 0.2)                                       # gürültü modeli düşük ağırlık
        self.assertLess(r["oof_n"], 900); self.assertIsNotNone(r["test_brier_tek_sefer"]); self.assertEqual(r["terfi"], "YOK")

    def test_fail_closed_kucuk_farkta_tekil_kalir(self):
        X, y = veri()
        r = MB.birlesim_arastir({"a": taban([0, 1]), "b": taban([0, 1])}, X, y, secim_bas=900, test_bas=1200, k=3, esik=0.05)
        self.assertTrue(r["secilen"].startswith("tek:"))

    def test_maliyet_cezasi_ve_blok_sirasi(self):
        X, y = veri()
        r = MB.birlesim_arastir({"a": taban([0]), "b": taban([1])}, X, y, 900, 1200, k=3, maliyet={"a": 1, "b": 100}, ceza=1.0)
        self.assertEqual(r["secilen"], "tek:a")
        with self.assertRaises(ValueError): MB.birlesim_arastir({"a": taban([0])}, X, y, 1200, 900)

    def test_kalibrasyon_ece(self):
        self.assertEqual(MB.kalibrasyon([0.5] * 4, [0, 1, 0, 1])["ece"], 0.0)
        self.assertAlmostEqual(MB.kalibrasyon([0.9] * 4, [0, 0, 0, 0])["ece"], 0.9)


if __name__ == "__main__":
    unittest.main()
