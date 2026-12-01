"""N17 · Özellik önemlerinin haftalık izlenmesi: kayıt, haftalık karşılaştırma, kayma bildirimi (haftada bir kez)."""
import io, json, os, tempfile, unittest
from contextlib import redirect_stdout
from unittest import mock

from nexora import onem_izle as O, panel

H48_PZT, H48_PAZ, H49_PZT, H49_SAL = 1795435200.0, 1795953600.0, 1796040000.0, 1796126400.0   # 23.11, 29.11, 30.11, 01.12 (UTC öğle)
TEMEL = dict(c_kazanma=0.41, log_yas_saat=0.22, log_sahip=-0.18, log_likidite=0.12, log_mcap=0.09, organik=0.03, saat_sin=-0.01)


def sonuc(agirlik, n=600, karar="avantaj bulunamadı"):
    a = sorted(agirlik.items(), key=lambda x: -abs(x[1]))
    return dict(n=n, karar=karar, agirliklar=a[:10], tum_agirliklar=a)


class KayitTests(unittest.TestCase):
    def setUp(self):
        self.yol = os.path.join(tempfile.mkdtemp(), O.GECMIS)

    def test_kaydet_ve_oku(self):
        k = O.kaydet(sonuc(TEMEL), self.yol, now=H48_PZT)
        self.assertEqual(k["agirliklar"]["c_kazanma"], 0.41)
        self.assertEqual(len(O.oku(self.yol)), 1)
        self.assertIsNone(O.kaydet(dict(karar="yetersiz veri", n=100, gerekli=500), self.yol))     # ağırlık yok: yazılmaz
        self.assertEqual(len(O.oku(self.yol)), 1)

    def test_bozuk_satir_atlanir_ve_dosya_sinirli(self):
        O.kaydet(sonuc(TEMEL), self.yol, now=H48_PZT)
        with open(self.yol, "a") as f: f.write("bozuk{\n" + json.dumps(dict(ts=1, agirliklar=[1, 2])) + "\n")
        self.assertEqual(len(O.oku(self.yol)), 1)
        with mock.patch.object(O, "EN_FAZLA_KAYIT", 3):
            for i in range(5): O.kaydet(sonuc(TEMEL), self.yol, now=H48_PZT + i)
        self.assertEqual([k["ts"] for k in O.oku(self.yol)], [H48_PZT + 2, H48_PZT + 3, H48_PZT + 4])
        self.assertEqual(O.oku(os.path.join(os.path.dirname(self.yol), "yok.jsonl")), [])

    def test_hafta(self):
        self.assertEqual((O.hafta(H48_PAZ), O.hafta(H49_PZT)), ("2026-H48", "2026-H49"))


class KarsilastirmaTests(unittest.TestCase):
    def setUp(self):
        self.yol = os.path.join(tempfile.mkdtemp(), O.GECMIS)

    def test_tek_hafta_karsilastirma_yok(self):
        O.kaydet(sonuc(TEMEL), self.yol, now=H48_PZT)
        r = O.haftalik(self.yol)
        self.assertEqual((r["hafta_sayisi"], r["karsilastirma"], r["kayma"]), (1, None, None))
        self.assertIn("en az iki haftalık", "\n".join(O.satirlar(r)))

    def test_kararli_hafta(self):
        O.kaydet(sonuc(TEMEL), self.yol, now=H48_PZT)
        O.kaydet(sonuc({**TEMEL, "c_kazanma": 0.9}), self.yol, now=H48_PAZ)    # haftanın SON kaydı esas alınır
        O.kaydet(sonuc({**TEMEL, "c_kazanma": 0.38}), self.yol, now=H49_PZT)
        r = O.haftalik(self.yol)
        k = r["karsilastirma"]
        self.assertEqual((r["onceki_hafta"], r["son_hafta"], r["kayma"]), ("2026-H48", "2026-H49", False))
        self.assertEqual((k["ust_ortak"], k["isaret_degisen"]), (5, []))
        self.assertEqual(k["en_buyuk_degisim"][0], ("c_kazanma", -0.52))
        self.assertEqual(k["sira_uyumu"], 1.0)
        self.assertIn("kararlı", O.satirlar(r)[-1])

    def test_guclu_ozellik_isaret_donerse_kayma(self):
        O.kaydet(sonuc(TEMEL), self.yol, now=H48_PAZ)
        O.kaydet(sonuc({**TEMEL, "log_sahip": 0.2}), self.yol, now=H49_SAL)
        r = O.haftalik(self.yol)
        self.assertTrue(r["kayma"]); self.assertEqual(r["karsilastirma"]["isaret_degisen"], ["log_sahip"])
        self.assertIn("KAYMA VAR", "\n".join(O.satirlar(r)))

    def test_zayif_ozellik_isareti_gurultu(self):
        O.kaydet(sonuc(TEMEL), self.yol, now=H48_PAZ)
        O.kaydet(sonuc({**TEMEL, "saat_sin": 0.02}), self.yol, now=H49_SAL)
        self.assertFalse(O.haftalik(self.yol)["kayma"])

    def test_en_etkililer_degisirse_kayma(self):
        yeni = dict(c_kazanma=0.01, log_yas_saat=0.02, log_sahip=-0.01, log_likidite=0.3, log_mcap=0.01,
                    organik=0.4, saat_sin=-0.35, c_dusus=0.33, top_pay=0.31)
        O.kaydet(sonuc(TEMEL), self.yol, now=H48_PAZ)
        O.kaydet(sonuc(yeni), self.yol, now=H49_SAL)
        k = O.haftalik(self.yol)["karsilastirma"]
        self.assertTrue(k["kayma"]); self.assertEqual(k["ust_ortak"], 1)
        self.assertIn("yalnızca 1'i aynı", k["neden"])
        self.assertEqual(set(k["cikan_ust"]), {"c_kazanma", "log_yas_saat", "log_sahip", "log_mcap"})

    def test_sira_uyumu(self):
        a = dict(x=1.0, y=2.0, z=3.0, t=4.0)
        self.assertEqual(O.sira_uyumu(a, a), 1.0)
        self.assertEqual(O.sira_uyumu(a, {k: -v for k, v in a.items()}), -1.0)
        self.assertIsNone(O.sira_uyumu(dict(x=1.0), dict(x=2.0)))
        self.assertIsNone(O.sira_uyumu(dict(x=1.0, y=1.0, z=1.0), a))

    def test_bos_gecmis_metni(self):
        self.assertIn("Henüz kayıt yok", "\n".join(O.satirlar(O.haftalik(self.yol))))


class GeceIsiTests(unittest.TestCase):
    """otomatik_kesif kaymayı haftada bir kez kesif_son.json'a yazar; panel bunu uygulama olayına çevirir."""
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.eski = os.getcwd(); os.chdir(self.d)
        open("wallets.txt", "w").write("9" * 43 + "\n")

    def tearDown(self): os.chdir(self.eski)

    def calis(self, now):
        import otomatik_kesif as K
        with redirect_stdout(io.StringIO()):
            return K.calistir(kesif=lambda: [], now=now, denetim=lambda: dict(denetlenen=0, bozulan=[]), liste=lambda: {},
                              evm=lambda z: dict(iyi=[], eklenen=[]), kadro=lambda w: dict(degisti=False))

    def test_kayma_haftada_bir_kez_bildirilir(self):
        O.kaydet(sonuc(TEMEL), O.GECMIS, now=H48_PAZ)
        self.assertNotIn("onem_kayma", self.calis(H48_PAZ + 60))                     # tek hafta: karşılaştırma yok
        O.kaydet(sonuc({**TEMEL, "log_sahip": 0.2}), O.GECMIS, now=H49_PZT)
        s = self.calis(H49_PZT + 60)
        self.assertEqual((s["onem_kayma"]["hafta"], s["onem_kayma"]["onceki"]), ("2026-H49", "2026-H48"))
        e = [x for x in panel.gece_olaylari("kesif_son.json", 0) if x["id"].startswith("o")]
        self.assertEqual(len(e), 1); self.assertIn("log_sahip", e[0]["metin"])
        s2 = self.calis(H49_SAL + 60)                                                # aynı hafta: yeniden bildirilmez
        self.assertNotIn("onem_kayma", s2); self.assertEqual(s2["onem_hafta"], "2026-H49")

    def test_yz_model_raporuna_ve_gecmise_yazar(self):
        import yz_model
        from tests.test_yz import doldur
        d = tempfile.mkdtemp(); p = os.path.join(d, "e.db"); doldur(p, 600)
        out = yz_model.calistir(p, yol=os.path.join(d, "m.json"))
        self.assertIn("Özellik önemi · haftalık izleme (N17)", out)
        k = O.oku(os.path.join(d, O.GECMIS))                                          # geçmiş modelin yanında
        self.assertEqual(len(k), 1); self.assertGreaterEqual(len(k[0]["agirliklar"]), 20)
        self.assertFalse(os.path.exists(O.GECMIS))                                    # çalışma klasörü kirlenmedi
        yz_model.calistir(p, zorla=True, yol=os.path.join(d, "m.json"))               # deneme çalıştırması kaydedilmez
        self.assertEqual(len(O.oku(os.path.join(d, O.GECMIS))), 1)


if __name__ == "__main__":
    unittest.main()
