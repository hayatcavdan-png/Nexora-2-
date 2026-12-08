import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import scalp_kanit as K
from nexora import scalp_master as M
import sqlite3


def sema():
    c = sqlite3.connect(":memory:"); c.executescript(M.SEMA)
    return {t: [list(r) for r in c.execute(f"PRAGMA table_info({t})")] for t in ("sm_islem", "sm_strateji", "sm_mum", "sm_durum")}


def kanit():
    return dict(source_hashes={"scalp_takip.py": "a" * 64}, activation=False, open_accounts=[["golge", "acik", 2]], schemas=sema(),
                strategy_states=[["izlemede", 1], ["karantina", 2]],
                strategies=[["s1", 60, "karantina", "x", 1.0], ["s2", 180, "karantina", "y", 1.0], ["s3", 60, "izlemede", "z", 2.0]],
                ws_errors={"1440": {"bağlantı hatası": 24, "WSClosed": 23, "429": 1}, "10080": {"bağlantı hatası": 100}},
                periods={"1440": dict(accounts=[["golge", "kazandi", 60], ["golge", "kaybetti", 40], ["golge", "gecersiz", 50], ["golge", "acik", 2]],
                                      invalid=[["vade fiyatı doğrulanamadı (işlem süresince fiyat akışı kesildi): iade", 45], ["giriş fiyatı alınamadı: iade", 5]],
                                      profiles=[["BTC", 60, "golge", "kazandi", 60], ["BTC", 60, "golge", "kaybetti", 40]]),
                         "10080": dict(accounts=[["golge", "kazandi", 360], ["golge", "kaybetti", 340], ["golge", "gecersiz", 80], ["golge", "berabere", 3]],
                                       invalid=[["vade fiyatı doğrulanamadı (vade fiyatı bayat (35 sn)): iade", 30],
                                                ["vade fiyatı doğrulanamadı (vade fiyatı bayat (44 sn)): iade", 20],
                                                ["vade fiyatı doğrulanamadı (işlem süresince fiyat akışı kesildi): iade", 25], ["giriş fiyatı alınamadı: iade", 5]],
                                       profiles=[["BTC", 60, "golge", "kazandi", 300], ["BTC", 60, "golge", "kaybetti", 200], ["BTC", 60, "golge", "gecersiz", 50],
                                                 ["ETH", 180, "golge", "kazandi", 60], ["ETH", 180, "golge", "kaybetti", 140], ["ETH", 180, "golge", "gecersiz", 30],
                                                 ["SOL", 300, "golge", "kazandi", 5], ["SOL", 300, "golge", "kaybetti", 5]])})


class KanitTest(unittest.TestCase):
    def test_pencere_payda_gecersiz_ve_beraberlik_haric(self):
        p = K.pencereler(kanit())["10080"]
        self.assertEqual(p["n"], 700); self.assertAlmostEqual(p["kazanma"], 360 / 700, places=4)
        self.assertEqual(p["gecersiz"], 80); self.assertEqual(p["sonuclanan"], 783)

    def test_ortusmeyen_dilim_ve_saat_basina_ws_hatasi(self):
        d = K.dilimler(kanit())
        self.assertEqual((d[0]["bas_dk"], d[0]["son_dk"], d[0]["ws_hata_saat"]), (0, 1440, 1.0))
        self.assertEqual((d[1]["bas_dk"], d[1]["son_dk"], d[1]["n"], d[1]["kaz"], d[1]["ws"]), (1440, 10080, 600, 300, 76))

    def test_esit_donem_gun_basina(self):
        e = K.esit_donem(kanit())
        self.assertEqual(e["onceki_6g_gunluk"]["n"], 100); self.assertEqual(e["son_24s"]["n"], 100)
        self.assertAlmostEqual(e["onceki_6g_gunluk"]["kazanma"], 0.5)

    def test_gecersiz_gruplari_ve_baglanti_payi(self):
        g = K.gecersiz_gruplari(kanit())
        self.assertEqual(g["gruplar"]["vade fiyatı doğrulanamadı / vade fiyatı bayat"], 50)   # sayılar gruplanır
        self.assertEqual(g["baglanti_kaynakli"], 75); self.assertEqual(g["giris_alinamadi"], 5)

    def test_holm_ve_min_n(self):
        pr, m = K.profiller(kanit())
        self.assertEqual(m, 2)                                                          # SOL n=10 < 30 test dışı
        b = [p for p in pr if p["coin"] == "BTC"][0]; e = [p for p in pr if p["coin"] == "ETH"][0]
        self.assertTrue(b["basabas_ustu_anlamli"]); self.assertFalse(e["basabas_ustu_anlamli"])
        self.assertGreaterEqual(b["holm_p"], b["p_basabas_ustu"])
        h = K.holm([("a", 0.01), ("b", 0.04), ("c", 0.03)])
        self.assertTrue(h["a"][1]); self.assertFalse(h["c"][1]); self.assertFalse(h["b"][1])

    def test_sema_strateji_engel_ve_bayraklar(self):
        r = K.coz(kanit())
        self.assertTrue(all(v["ok"] for v in r["sema"].values()))
        self.assertEqual(r["stratejiler"]["durum_sayilari"], {"karantina": 2, "izlemede": 1})
        self.assertIn("KARANTINA:2", r["paper_engelleri"]); self.assertIn("BAGIMSIZ_DIS_TEST_YOK", r["paper_engelleri"])
        self.assertIn("GENEL_GOLGE_BASABAS_ALTI", r["paper_engelleri"])
        self.assertEqual((r["karar"], r["olcum_turu"], r["perpetual"]), ("WAIT", "SABIT_VADE_PROXY", "OLCULMEDI"))
        self.assertFalse(any(r["bayraklar"].values()))

    def test_sema_sapmasi_yakalanir(self):
        k = kanit(); k["schemas"]["sm_strateji"] = k["schemas"]["sm_strateji"][:-1]
        self.assertEqual(K.sema_kontrol(k)["sm_strateji"]["eksik"], ["ts"])

    def test_cli_dosya_yazar(self):
        d = tempfile.mkdtemp(); g = os.path.join(d, "k.json"); c = os.path.join(d, "o.json")
        json.dump(kanit(), open(g, "w")); self.assertEqual(K.main([g, "--out", c]), 0)
        self.assertEqual(json.load(open(c))["karar"], "WAIT")


if __name__ == "__main__":
    unittest.main()
