"""G12-3 GENESIS adaptörü: SENTETİK sözleşme ve mumlar (gerçek GENESIS modeli/çıktısı değil; sunucu kaynağı repoda yok)."""
import json, math, os, shutil, sqlite3, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nexora import genesis_adaptor as G
from nexora import scalp_master as M

OZ = [f"f{i:02d}" for i in range(14)]
T0 = 1_796_126_400                      # 900'e bölünür


def soz(coin="BTC", tf=1, **ek):
    d = dict(profil=f"{coin}_{tf}m", coin=coin, tf_dk=tf, ozellikler=list(OZ), normalizasyon={a: dict(ortalama=0.0, std=2.0) for a in OZ},
             hedef=dict(tur="next_bar_direction", ufuk_bar=1), model_sha256="a" * 64, ozellik_surumu="v11-14f", veri_sha256="b" * 64,
             egitim_araligi=dict(bas=T0 - 86400 * 30, bit=T0 - 86400), warmup_bar=5)
    d.update(ek); return d


def mumlar(n, tf=1, bas=T0, eksik=()):
    return [(bas + i * tf * 60, 100.0, 101.0, 99.0, 100.5, 10.0) for i in range(n) if i not in eksik]


class Sozlesme(unittest.TestCase):
    def test_12_profil_ayri_tanimli(self):
        self.assertEqual(len(G.PROFILLER), 12)
        shalar = set()
        for c in G.COINLER:
            for tf in G.TF_DK:
                k, sha = G.sozlesme_dogrula(soz(c, tf)); self.assertEqual(k["profil"], f"{c}_{tf}m"); shalar.add(sha)
        self.assertEqual(len(shalar), 12)

    def test_hatali_sozlesmeler(self):
        for bozuk, kod in [(dict(ozellikler=OZ[:13]), "OZELLIK_LISTESI"), (dict(ozellikler=OZ[:13] + [OZ[0]]), "OZELLIK_LISTESI"),
                           (dict(model_sha256="xyz"), "MODEL_SHA"), (dict(hedef=dict(tur="fixed_expiry", ufuk_bar=1)), "HEDEF_SOZLESMESI"),
                           (dict(profil="BTC_2m"), "PROFIL_AD_UYUMSUZ"), (dict(tf_dk=2, profil="BTC_2m"), "PROFIL_BILINMIYOR"),
                           (dict(normalizasyon={a: dict(ortalama=0.0, std=0.0) for a in OZ}), "NORMALIZASYON_DEGER"),
                           (dict(warmup_bar=0), "WARMUP")]:
            with self.assertRaises(G.SozlesmeHatasi) as cm: G.sozlesme_dogrula(soz(**bozuk))
            self.assertTrue(str(cm.exception).startswith(kod), (bozuk, str(cm.exception)))

    def test_sozlesme_sha_deterministik_ve_hassas(self):
        a = G.sozlesme_dogrula(soz())[1]; self.assertEqual(a, G.sozlesme_dogrula(soz())[1])
        oz2 = list(OZ); oz2[0], oz2[1] = oz2[1], oz2[0]
        self.assertNotEqual(a, G.sozlesme_dogrula(soz(ozellikler=oz2))[1])          # sıra değişimi = farklı sözleşme


class MumOzellik(unittest.TestCase):
    def test_tamamlanmamis_mum_kullanilmaz_ve_bosluk_isaretlenir(self):
        m = mumlar(10, eksik=(4,))
        k, b = G.kapali_mumlar(m, 1, now=T0 + 9 * 60 + 30)                          # son mum (t=9) henüz kapanmadı
        self.assertEqual(k[-1][0], T0 + 8 * 60); self.assertEqual(b, [(T0 + 3 * 60, T0 + 5 * 60)])

    def test_mum_sira_ve_hizalama(self):
        with self.assertRaises(G.SozlesmeHatasi): G.kapali_mumlar([(T0 + 60, 1, 1, 1, 1, 1), (T0, 1, 1, 1, 1, 1)], 1, T0 + 999)
        with self.assertRaises(G.SozlesmeHatasi): G.kapali_mumlar([(T0 + 7, 1, 1, 1, 1, 1)], 1, T0 + 999)
        with self.assertRaises(G.SozlesmeHatasi): G.kapali_mumlar([(T0, 1, float("nan"), 1, 1, 1)], 1, T0 + 999)

    def test_ust_zaman_dilimi_eksik_alt_mumla_uretilmez(self):
        m = mumlar(15, eksik=(7,))
        u = G.ust_zaman_dilimi(m, 5, now=T0 + 15 * 60)
        self.assertEqual([x[0] for x in u], [T0, T0 + 600])                          # ortadaki 5 dk mumda eksik alt mum var
        self.assertEqual(G.ust_zaman_dilimi(mumlar(4), 5, now=T0 + 4 * 60 + 59), [])  # tamamlanmamış

    def test_profil_durumu(self):
        s = G.sozlesme_dogrula(soz())[0]
        self.assertEqual(G.profil_durumu(s, mumlar(3), T0 + 180)[1], ["GECMIS_YETERSIZ:3/5"])
        self.assertEqual(G.profil_durumu(s, mumlar(8), T0 + 480)[0], "HAZIR")
        self.assertIn("WARMUP_PENCERESINDE_BOSLUK", G.profil_durumu(s, mumlar(8, eksik=(6,)), T0 + 480)[1])
        self.assertIn("MUM_BAYAT", G.profil_durumu(s, mumlar(8), T0 + 480 + 300)[1])

    def test_ozellik_eksik_sifirla_doldurulmaz_nan_bloke_sizinti(self):
        s = G.sozlesme_dogrula(soz())[0]; tam = {a: 1.0 for a in OZ}
        v, n = G.ozellik_vektoru(s, tam, T0); self.assertEqual(n, []); self.assertEqual(v, [0.5] * 14)   # (1-0)/2
        v, n = G.ozellik_vektoru(s, {a: 1.0 for a in OZ[:-1]}, T0); self.assertIsNone(v); self.assertTrue(n[0].startswith("EKSIK_OZELLIK"))
        v, n = G.ozellik_vektoru(s, dict(tam, f03=float("inf")), T0); self.assertIsNone(v); self.assertEqual(n, ["NAN_INF:f03"])
        v, n = G.ozellik_vektoru(s, dict(tam, f05=float("nan")), T0); self.assertIsNone(v)
        v, n = G.ozellik_vektoru(s, tam, T0, ozellik_ts={a: T0 for a in OZ} | {"f07": T0 + 1}); self.assertEqual(n, ["SIZINTI_ZAMAN:f07"])
        v, n = G.ozellik_vektoru(s, dict(tam, ekstra=1.0), T0); self.assertTrue(n[0].startswith("BILINMEYEN_OZELLIK"))

    def test_ozellik_sirasi_sozlesmeye_gore(self):
        s = G.sozlesme_dogrula(soz(normalizasyon=None))[0]
        d = {a: float(i) for i, a in enumerate(OZ)}
        self.assertEqual(G.ozellik_vektoru(s, dict(reversed(list(d.items()))), T0)[0], [float(i) for i in range(14)])


class Hedef(unittest.TestCase):
    def test_hedef_uyumu_hicbir_zaman_karar_icin_kullanilamaz(self):
        for tf in G.TF_DK:
            s = G.sozlesme_dogrula(soz(tf=tf))[0]
            for v in G.SCALP_VADE_SN:
                h = G.hedef_uyumu(s, v); self.assertFalse(h["karar_icin_kullanilabilir"])
                self.assertEqual(h["durum"], "KISMI" if tf * 60 == v else "UYUMSUZ")
        self.assertEqual(G.hedef_uyumu(G.sozlesme_dogrula(soz(tf=15))[0], 300)["durum"], "UYUMSUZ")   # 15 dk'nın scalping karşılığı yok

    def test_olasilik_gosterimi_ve_aile_tekil(self):
        g = G.olasilik_gosterimi(0.71); self.assertEqual(g["karar"], "WAIT"); self.assertIn("işlem sinyali değil", g["not_"])
        self.assertFalse(G.olasilik_gosterimi(float("nan"))["gecerli"])
        self.assertEqual(G.aile_tekil([("a", "trend", 1), ("b", "trend", 1), ("c", "momentum", -1)]), {"trend": 1, "momentum": -1})
        self.assertEqual(G.aile_tekil([("a", "trend", 1), ("b", "trend", -1)]), {"trend": 0})

    def test_guvenli_hata_yukseltmez(self):
        r = G.guvenli(lambda: 1 / 0); self.assertEqual(r["durum"], "BLOCKED"); self.assertIn("ZeroDivisionError", r["neden"])


class Defter(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "genesis_arastirma.sqlite3")
        self.df = G.ArastirmaDefteri(self.yol, saat=lambda: T0 + 61)
        self.s, self.sha = G.sozlesme_dogrula(soz())

    def tearDown(self): self.df.kapat(); shutil.rmtree(self.d, ignore_errors=True)

    def test_uretim_db_reddedilir(self):
        p = os.path.join(self.d, "x.db"); c = sqlite3.connect(p); c.executescript(M.SEMA); c.close()
        with self.assertRaises(G.SozlesmeHatasi): G.ArastirmaDefteri(p)
        with self.assertRaises(G.SozlesmeHatasi): G.ArastirmaDefteri(os.path.join(self.d, "nexora_scalp_master.db"))
        self.assertNotIn("sm_islem", {r[0] for r in self.df.db.execute("SELECT name FROM sqlite_master")})

    def test_oneri_wait_kilidi_ve_degismezlik(self):
        i, bag = self.df.oneri_yaz(self.s, self.sha, 0.62, T0 + 60, strateji_ref_yon=-1, rejim="trend", uretim_ts=T0 + 60.4)
        self.assertEqual(bag, "gecikmeli_teshis")                                   # üretim kapanıştan 0,4 sn sonra = hedef başladı
        i2, bag2 = self.df.oneri_yaz(self.s, self.sha, 0.62, T0 + 120, uretim_ts=T0 + 120); self.assertEqual(bag2, "on_kayit")
        r = self.df.db.execute("SELECT * FROM ga_oneri WHERE id=?", (i,)).fetchone()
        self.assertEqual((r["icra_karar"], r["oneri_yon"], r["uyum"], r["hedef_bit_ts"]), ("WAIT", 1, "celiski", T0 + 120))
        self.assertAlmostEqual(r["gecikme_ms"], 400.0, places=3)
        with self.assertRaises(sqlite3.IntegrityError): self.df.db.execute("UPDATE ga_oneri SET icra_karar='BUY' WHERE id=?", (i,))
        with self.assertRaises(sqlite3.IntegrityError): self.df.db.execute("UPDATE ga_oneri SET olasilik=0.9 WHERE id=?", (i,))
        with self.assertRaises(sqlite3.IntegrityError): self.df.db.execute("UPDATE ga_oneri SET uretim_ts=0 WHERE id=?", (i,))
        with self.assertRaises(sqlite3.IntegrityError): self.df.db.execute("DELETE FROM ga_oneri WHERE id=?", (i,))
        self.assertEqual(self.df.oneri_yaz(self.s, self.sha, 0.62, T0 + 60, uretim_ts=T0 + 61)[1], "TEKRAR")

    def test_gecikmeli_teshis_etiketi_ve_sonuc_kurallari(self):
        i, bag = self.df.oneri_yaz(self.s, self.sha, 0.4, T0 + 60, uretim_ts=T0 + 75)    # hedef başladıktan sonra
        self.assertEqual(bag, "gecikmeli_teshis")
        self.assertFalse(self.df.sonuc_yaz(i, 1, T0 + 100)[0])                             # hedef bitmeden sonuç yok
        self.assertTrue(self.df.sonuc_yaz(i, 1, T0 + 120)[0])
        self.assertFalse(self.df.sonuc_yaz(i, -1, T0 + 130)[0])                            # ikinci kez yazılmaz
        self.assertIsNone(self.df.oneri_yaz(self.s, self.sha, 0.5, T0 + 600, uretim_ts=T0 + 599)[0])   # kapanıştan önce üretim
        self.assertEqual(self.df.oneri_yaz(self.s, self.sha, 1.2, T0 + 660)[1], "OLASILIK_GECERSIZ")

    def test_olcum_brier_logloss_referans_beraberlik(self):
        veri = [(0.8, 1), (0.7, 1), (0.3, -1), (0.6, -1), (0.5, 0)]
        for k, (p, y) in enumerate(veri):
            kap = T0 + 60 * (k + 1); i, _ = self.df.oneri_yaz(self.s, self.sha, p, kap, uretim_ts=kap)
            self.df.sonuc_yaz(i, y, kap + 60)
        o = self.df.olcum("BTC_1m")
        self.assertEqual((o["n"], o["berabere"], o["bagimsiz_n"]), (4, 1, 4))
        self.assertAlmostEqual(o["brier"], (0.04 + 0.09 + 0.09 + 0.36) / 4, places=6)
        ll = -(math.log(0.8) + math.log(0.7) + math.log(0.7) + math.log(0.4)) / 4
        self.assertAlmostEqual(o["log_loss"], ll, places=5); self.assertEqual(o["yon_dogrulugu"], 0.75)
        self.assertEqual(o["sabit_05_brier"], 0.25); self.assertEqual(o["taban_oran"], 0.5)
        self.assertEqual(self.df.ornek_sayilari()["BTC_1m"], dict(toplam=5, sonuclu=5))

    def test_logloss_kirpma(self):
        i, _ = self.df.oneri_yaz(self.s, self.sha, 0.0, T0 + 60, uretim_ts=T0 + 60); self.df.sonuc_yaz(i, 1, T0 + 120)
        self.assertAlmostEqual(self.df.olcum()["log_loss"], -math.log(G.LOG_KIRP), places=3)

    def test_12_profil_entegrasyon(self):
        for c in G.COINLER:
            for tf in G.TF_DK:
                s, sha = G.sozlesme_dogrula(soz(c, tf))
                now = T0 + 40 * tf * 60
                durum, neden, kap = G.profil_durumu(s, mumlar(40, tf=tf), now)
                self.assertEqual(durum, "HAZIR", (c, tf, neden))
                v, n = G.ozellik_vektoru(s, {a: 0.1 for a in OZ}, kap); self.assertEqual(len(v), 14)
                i, bag = self.df.oneri_yaz(s, sha, 0.55, kap, uretim_ts=kap); self.assertEqual(bag, "on_kayit")
        self.assertEqual(len(self.df.ornek_sayilari()), 12)


class Api(unittest.TestCase):
    ESKI = dict(schema=1, mode="RESEARCH_ONLY", activation=False, financial_approval=False, independent_validation=False, stale=False,
                research=dict(profiles=[dict(coin="BTC", tf=1, probability_diagnostic=0.52, model_sha256="a" * 64)]),
                memory=dict(predictions=172, metrics=[], states=dict(RESOLVED=161, PENDING=9)), archive=dict(unique_model_sha256=528),
                ages=dict(research=12.0))

    def test_geriye_uyumlu_yalniz_g12_eklenir(self):
        y = G.api_ek(self.ESKI, dict(n=0))
        self.assertEqual({k: v for k, v in y.items() if k != "g12"}, self.ESKI)
        self.assertEqual(y["g12"]["schema_version"], G.SEMA_SURUM); self.assertEqual(y["g12"]["karar"], "WAIT")

    def test_guvenlik_alani_bozuksa_reddeder(self):
        for k, v in [("activation", True), ("mode", "LIVE"), ("schema", 2), ("financial_approval", True)]:
            with self.assertRaises(G.SozlesmeHatasi): G.api_ek(dict(self.ESKI, **{k: v}), {})


if __name__ == "__main__":
    unittest.main()
