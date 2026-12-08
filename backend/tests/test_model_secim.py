"""G12-4 model seçimi: SENTETİK manifest ve geçici model dosyaları (gerçek arşiv değil; arşiv sunucuda, salt okunur dışa aktarım gerekir)."""
import hashlib, json, math, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nexora import model_secim as S

H = dict(tur="next_bar_direction", ufuk_bar=1)


class Kurulum(unittest.TestCase):
    def setUp(self):
        self.k = tempfile.mkdtemp(); self.modeller = []
        self.ekle("a.json", dict(tur="logreg", w=[0.5, -0.25], b=0.1), brier=0.240)
        self.ekle("b.json", dict(tur="logreg", w=[0.1, 0.1], b=0.0), brier=0.235)
        self.ekle("c.json", dict(tur="logreg", w=[0.2, 0.2], b=0.0), brier=0.235)          # brier eşit → boyut/sha ile deterministik
        self.ekle("eski.pkl", b"\x80\x04K\x01.", brier=0.20, ham=True)                     # pickle: AÇILMAZ (asla unpickle edilmez)
        self.ekle("v6.json", dict(tur="logreg", w=[1.0], b=0.0), brier=0.10, surum="V6")
        self.ekle("test.json", dict(tur="logreg", w=[1.0], b=0.0), brier=0.10, kaynak="test")
        self.ekle("hedef.json", dict(tur="logreg", w=[1.0], b=0.0), brier=0.10, hedef=dict(tur="fixed_expiry", ufuk_bar=1))
        self.ekle("lgb.txt", b"tree\n", brier=0.21, ham=True)                              # lightgbm yok → ENV_BLOCKED
        self.ekle("eth.json", dict(tur="logreg", w=[1.0], b=0.0), brier=0.10, coin="ETH")
        self.modeller.append(dict(yol="kayip.json", sha256="0" * 64, boyut=10, surum="V9", aile="logreg", coin="BTC", tf_dk=1, hedef=H,
                                  dogrulama=dict(brier=0.15, n=500, kaynak="oof")))
        self.man = dict(modeller=self.modeller, arsiv_uyesi=2583)

    def tearDown(self): shutil.rmtree(self.k, ignore_errors=True)

    def ekle(self, ad, icerik, brier, surum="V9", kaynak="oof", hedef=H, coin="BTC", ham=False):
        b = icerik if ham else json.dumps(icerik).encode()
        with open(os.path.join(self.k, ad), "wb") as f: f.write(b)
        self.modeller.append(dict(yol=ad, sha256=hashlib.sha256(b).hexdigest(), boyut=len(b), surum=surum, aile="logreg", coin=coin, tf_dk=1,
                                  hedef=hedef, ozellik_surumu="v11-14f", dogrulama=dict(brier=brier, n=500, kaynak=kaynak)))


class Secim(Kurulum):
    def test_deterministik_ve_nedenli(self):
        L1 = S.aday_listesi(self.man, "BTC", 1, H, kok=self.k)
        L2 = S.aday_listesi(dict(modeller=list(reversed(self.modeller))), "BTC", 1, H, kok=self.k)
        self.assertEqual([a["sha256"] for a in L1["secilebilir"]], [a["sha256"] for a in L2["secilebilir"]])
        self.assertEqual([a["yol"] for a in L1["secilebilir"]][-1], "a.json")
        self.assertEqual(L1["terfi"], "YOK"); self.assertEqual(L1["durum"], "OK")
        n = {a["yol"]: a["neden"] for a in L1["elenen"]}
        self.assertEqual(n["eski.pkl"], ["GUVENSIZ_BICIM"]); self.assertEqual(n["v6.json"], ["V6_BASLANGIC_PAKETI"])
        self.assertEqual(n["test.json"], ["TEST_KUMESI_SECIMDE"]); self.assertEqual(n["hedef.json"], ["HEDEF_UYUMSUZ"])
        self.assertEqual(n["lgb.txt"], ["ENV_BLOCKED:lightgbm"]); self.assertEqual(n["kayip.json"], ["DATA_BLOCKED:DOSYA_YOK"])
        self.assertNotIn("eth.json", n)                                                      # coin ile sınırlı

    def test_sha_boyut_uyusmazligi_data_blocked(self):
        with open(os.path.join(self.k, "a.json"), "ab") as f: f.write(b" ")
        L = S.aday_listesi(self.man, "BTC", 1, H, kok=self.k)
        self.assertTrue(any(a["yol"] == "a.json" and a["neden"][0].startswith("DATA_BLOCKED:BOYUT") for a in L["elenen"]))

    def test_hepsi_engelliyse_durum(self):
        m = dict(modeller=[x for x in self.modeller if x["yol"] in ("kayip.json", "lgb.txt")])
        self.assertEqual(S.aday_listesi(m, "BTC", 1, H, kok=self.k)["durum"], "DATA_BLOCKED")
        m = dict(modeller=[x for x in self.modeller if x["yol"] == "lgb.txt"])
        self.assertEqual(S.aday_listesi(m, "BTC", 1, H, kok=self.k)["durum"], "ENV_BLOCKED")
        self.assertEqual(S.aday_listesi(m, "BTC", 1, H, ortam={"lightgbm": "4.3"}, kok=self.k)["durum"], "OK")

    def test_envanter(self):
        e = S.envanter_ozet(dict(modeller=self.modeller + [dict(self.modeller[0])], arsiv_uyesi=2583))
        self.assertEqual(e["dosya"], len(self.modeller) + 1)
        self.assertEqual(e["benzersiz_sha"], len({x["sha256"] for x in self.modeller}))
        self.assertGreaterEqual(e["tekrar_sha"], 1)
        self.assertEqual(e["v6_baslangic"], 1); self.assertEqual(e["guvensiz_bicim"], 1); self.assertEqual(e["arsiv_uyesi"], 2583)

    def test_rejim_uydurulmaz(self):
        L = S.aday_listesi(self.man, "BTC", 1, H, kok=self.k)
        self.assertTrue(all(a["rejim_uzmanligi"] is None for a in L["secilebilir"]))


class Onbellek(Kurulum):
    def test_lru_sinirli_ve_guvensiz_red(self):
        c = S.ModelOnbellek(maks_bayt=10_000, maks_adet=2)
        kay = {x["yol"]: x for x in self.modeller}
        for ad in ("a.json", "b.json", "c.json", "a.json"): c.al(kay[ad], S.json_logreg_yukle, kok=self.k)
        self.assertLessEqual(len(c.d), 2); self.assertEqual(c.say["cikarilan"], 2); self.assertEqual(c.say["kacirma"], 4)
        with self.assertRaises(PermissionError): c.al(kay["eski.pkl"], S.json_logreg_yukle, kok=self.k)
        with self.assertRaises(FileNotFoundError): c.al(kay["kayip.json"], S.json_logreg_yukle, kok=self.k)
        self.assertIsNotNone(c.son_maliyet["yukleme_ms"])

    def test_boyut_siniri_okumadan_reddeder(self):
        kay = {x["yol"]: x for x in self.modeller}
        r = S.dosya_dogrula(os.path.join(self.k, "a.json"), kay["a.json"]["sha256"], None, maks=5)
        self.assertTrue(r[1].startswith("DATA_BLOCKED:BOYUT_SINIRI"))

    def test_logreg_tahmin_referans_esitligi(self):
        m = S.json_logreg_yukle(os.path.join(self.k, "a.json"))
        self.assertAlmostEqual(S.logreg_tahmin(m, [2.0, 4.0]), 1 / (1 + math.exp(-(0.1 + 1.0 - 1.0))), places=12)
        with open(os.path.join(self.k, "bozuk.json"), "w") as f: f.write('{"tur":"logreg","w":[NaN]}')
        with self.assertRaises(ValueError): S.json_logreg_yukle(os.path.join(self.k, "bozuk.json"))


class Istatistik(unittest.TestCase):
    def test_holm(self):
        self.assertEqual(S.holm(dict(a=0.01, b=0.02, c=0.03, d=0.5)), dict(a=True, b=False, c=False, d=False))   # 0.02 > 0.05/3
        self.assertEqual(S.holm(dict(a=0.01, b=0.015, c=0.02, d=0.5)), dict(a=True, b=True, c=True, d=False))
        self.assertEqual(S.holm(dict(a=0.02, b=0.03)), dict(a=True, b=True))
        self.assertEqual(S.holm(dict(a=0.03, b=0.04, c=0.001)), dict(c=True, a=False, b=False))

    def test_hata_korelasyonu_ve_kalibrasyon(self):
        self.assertAlmostEqual(S.hata_korelasyonu([1, 2, 3, 4], [2, 4, 6, 8]), 1.0)
        self.assertIsNone(S.hata_korelasyonu([1, 1, 1], [1, 2, 3]))
        self.assertFalse(S.kalibrasyon_yeterli(161)["yeterli"]); self.assertTrue(S.kalibrasyon_yeterli(400)["yeterli"])


class Kayit(Kurulum):
    def test_terfi_yok_geri_donus_plani_api(self):
        with self.assertRaises(PermissionError): S.terfi_et("x")
        y = os.path.join(self.k, "cc.jsonl")
        for sha in ("s1", "s2"): S.kayit_ekle(y, dict(tur="champion", coin="BTC", tf_dk=1, sha256=sha))
        S.kayit_ekle(y, dict(tur="challenger", coin="BTC", tf_dk=1, sha256="s3"))
        self.assertEqual(S.geri_donus_plani(y, "BTC", 1), dict(simdiki="s2", geri_donus="s1", uygulama="ELLE_ONAY"))
        o = S.api_ozet([S.aday_listesi(self.man, "BTC", 1, H, kok=self.k)] * 100)
        self.assertLessEqual(len(o), S.API_MAKS_KAYIT); self.assertLessEqual(len(json.dumps(o).encode()), S.API_MAKS_BAYT)
        s = json.dumps(o); self.assertNotIn('"w"', s); self.assertNotIn(".json", s)        # ağırlık/yol yok

    def test_arsiv_dosyalari_degismez(self):
        once = {x["yol"]: open(os.path.join(self.k, x["yol"]), "rb").read() for x in self.modeller if os.path.exists(os.path.join(self.k, x["yol"]))}
        S.aday_listesi(self.man, "BTC", 1, H, kok=self.k)
        for ad, b in once.items(): self.assertEqual(open(os.path.join(self.k, ad), "rb").read(), b)


if __name__ == "__main__":
    unittest.main()
