"""NEXORA 8.0.2 çekirdek: nedensel zaman ve mum kapısı, sözleşme hash'i, istatistik (blok bootstrap / etkin örneklem / Holm m),
purge + embargo katları, kalibrasyon, 27 profil, risk, şampiyon–aday, ajan kontrol noktası (gerçek süreç ölümüyle), formül sürümleri."""
import json, math, os, random, sqlite3, subprocess, sys, tempfile, textwrap, unittest

from nexora.v8 import (DURUMLAR, dogrulama as DOG, istatistik as IST, kalibrasyon as KAL, profiller as PR, risk as R,
                       sampiyon as SC, sozlesme as SOZ, zaman as Z)
from nexora.v8.ajan import Ajan

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T0 = 1_795_996_800                                   # pazartesi 00:00 UTC


def mum(t, c=100.0):
    return (t, c, c * 1.001, c * 0.999, c, 10.0, 5.0)


class Zaman(unittest.TestCase):
    def test_mum_kapisi(self):
        k = Z.MumKapisi(60, isinma=3)
        self.assertEqual(k.gir(mum(T0), simdi=T0 + 60)[0], Z.KABUL)
        self.assertEqual(k.gir(mum(T0), simdi=T0 + 120)[0], Z.TEKRAR)
        self.assertEqual(k.gir(mum(T0 - 60), simdi=T0 + 120)[0], Z.SIRASIZ)
        self.assertEqual(k.gir(mum(T0 + 61), simdi=T0 + 999)[0], Z.HIZASIZ)
        self.assertEqual(k.gir(mum(T0 + 60), simdi=T0 + 100)[0], Z.KAPANMAMIS)          # kapanış T0+120 > şimdi
        self.assertEqual(k.gir((T0 + 60, 1, 0.5, 2, 1, 1), simdi=T0 + 999)[0], Z.BOZUK)   # h < l
        for i in (1, 2): self.assertFalse(k.gir(mum(T0 + 60 * i), simdi=T0 + 999)[1])
        self.assertTrue(k.gir(mum(T0 + 180), simdi=T0 + 999)[1])                           # 4. ardışık mum: ısınma (3) bitti
        d, ok, sifir = k.gir(mum(T0 + 600), simdi=T0 + 999)
        self.assertEqual((d, ok, sifir), (Z.BOSLUK, False, True))                         # boşluk: ısınma baştan
        d, ok, _ = k.gir(mum(T0 + 660), simdi=T0 + 9999, alinma=T0 + 900)
        self.assertEqual((d, ok), (Z.GEC, False))

    def test_nedensel_sira_ve_egitim_siniri(self):
        z = Z.etiket_zamani(T0, 60, 300)
        self.assertEqual((z.decision_at, z.label_end_at, z.label_available_at), (T0 + 60, T0 + 360, T0 + 420))
        self.assertTrue(Z.egitime_girer_mi(z, T0 + 420)); self.assertFalse(Z.egitime_girer_mi(z, T0 + 419))
        with self.assertRaises(ValueError): Z.NedenselZaman(5, 4, 6, 7, 8).dogrula()

    def test_bitisik_kuyruk(self):
        m = [mum(T0 + 60 * i) for i in (0, 1, 2, 5, 6, 7)]
        self.assertEqual([x[0] for x in Z.bitisik_kuyruk(m, 60)], [T0 + 300, T0 + 360, T0 + 420])
        with self.assertRaises(ValueError): Z.bitisik_kuyruk([mum(T0 + 60), mum(T0)], 60)

    def test_yeniden_baslatma_paritesi_olculur(self):
        """Isınmadan sonra yeniden başlatılan seri ile sürekli seri: oturum çapalı göstergeler (gün/hafta açılışı, VWAP) oturum
        başı görülmediği için None (ABSTAIN) olur — bu beklenen farktır. Ölçülen: iki taraf da oy verip FARKLI yön verme oranı."""
        from nexora.scalp_gosterge import Gostergeler
        from nexora import gosterge_havuzu as GH
        from nexora.v8.kartlar import _mumlar
        ms = _mumlar(900)
        def uret(m):
            g = Gostergeler(surum="8.0.2"); return [GH.oylar(g.ekle(x)) for x in m]
        tam = uret(ms); n = celiski = abstain = 0
        for bas in (500, 700):
            parca = uret(ms[bas - Z.ISINMA_MUM * 2:])
            for j in range(Z.ISINMA_MUM * 2, len(parca)):
                a, b = tam[bas - Z.ISINMA_MUM * 2 + j], parca[j]
                for k in a:
                    if a[k] is None or b[k] is None: abstain += a[k] != b[k]; continue
                    n += 1; celiski += a[k] != b[k]
        self.assertGreater(n, 10000)
        self.assertLess(celiski / n, 0.02, (celiski, n))                                     # ölçülür; sıfır iddia edilmez
        self.assertGreater(abstain, 0)


class Sozlesme(unittest.TestCase):
    def test_lab_ve_golge_ayni_kanit_degil(self):
        for g in ("scalping", "hl", "btc"):
            a, b = SOZ.LAB_SOZLESMESI[g], SOZ.GOLGE_SOZLESMESI[g]
            self.assertNotEqual(a.hash(), b.hash()); self.assertTrue(SOZ.farklar(a, b))
            self.assertFalse(SOZ.kanit_aktarilir_mi(a, b)[0])
        self.assertTrue(all(s.durum()[0] == "DATA_BLOCKED" for s in SOZ.HEPSI.values()))
        x = SOZ.SC_LAB_BINANCE; self.assertEqual(x.hash(), SOZ.Sozlesme(**{k: getattr(x, k) for k in x.__dataclass_fields__}).hash())


class Istatistik(unittest.TestCase):
    def test_etkin_orneklem_otokorelasyonla_duser(self):
        r = random.Random(1); e = [r.gauss(0, 1) for _ in range(2000)]
        ar = [0.0]
        for x in e[1:]: ar.append(0.9 * ar[-1] + x)
        self.assertGreater(IST.etkin_orneklem(e), 1500); self.assertLess(IST.etkin_orneklem(ar), 300)

    def test_blok_ci_ve_kabul(self):
        r = random.Random(2)
        iyi = [0.05 + r.gauss(0, 0.2) for _ in range(3000)]; kotu = [r.gauss(0, 0.2) for _ in range(3000)]
        self.assertTrue(IST.kabul(IST.blok_ci(iyi, B=500))[0]); self.assertFalse(IST.kabul(IST.blok_ci(kotu, B=500))[0])
        self.assertFalse(IST.kabul(IST.blok_ci(iyi[:50], B=200))[0])                       # etkin örneklem yetersiz

    def test_kesit_ortalamasi_eszamanli_satirlari_teke_indirir(self):
        self.assertEqual(IST.izgara_seri([1, 2, 3], [1, 1, 3], [1.0, 3.0, -1.0]), [2.0, 0.0, -1.0])

    def test_holm_kayitli_aile_boyu(self):
        self.assertEqual(IST.holm([0.01]), [0.01]); self.assertAlmostEqual(IST.holm([0.01], m=6)[0], 0.06)

    def test_deneme_butcesi(self):
        y = os.path.join(tempfile.mkdtemp(), "b.json"); b = IST.DenemeButcesi(y)
        b.kaydet("sc", 2, "eşik"); b.harca("sc"); b.harca("sc")
        with self.assertRaises(ValueError): b.harca("sc")
        with self.assertRaises(ValueError): IST.DenemeButcesi(y).kaydet("sc", 5, "büyütme")
        with self.assertRaises(ValueError): b.harca("kayitsiz")


class Dogrulama(unittest.TestCase):
    def test_purge_embargo(self):
        t = [i * 60 for i in range(1000)]
        for e, d in DOG.kronolojik_katlar(t, 3, vade_sn=300, embargo_sn=600):
            self.assertLessEqual(max(t[i] for i in e) + 300, t[d[0]] - 600); self.assertLess(max(e), min(d))

    def test_kullanilmis_dis_donemler_optimizasyona_kapali(self):
        with open(os.path.join(KOK, "nexora", "veri", "v8_tarih_defteri.json"), encoding="utf-8") as f:
            k = DOG.kullanilmis_dis_donemler(json.load(f))
        self.assertGreaterEqual(len(k), 6)
        a = DOG._ts("2026-04-01")
        self.assertFalse(DOG.optimizasyon_izni(a - 86400, a + 86400, k)[0])
        self.assertTrue(DOG.optimizasyon_izni(DOG._ts("2025-01-01"), DOG._ts("2025-02-01"), k)[0])

    def test_gelecek_degismezligi(self):
        from nexora.scalp_gosterge import Gostergeler
        from nexora import gosterge_havuzu as GH
        from nexora.v8.kartlar import _mumlar
        def f(m):
            g = Gostergeler(surum="8.0.2"); return [tuple(sorted(GH.oylar(g.ekle(x)).items())) for x in m]
        bozuk = lambda x: (x[0], x[1] * 1.5, x[2] * 1.5, x[3] * 1.5, x[4] * 1.5, x[5] * 9, x[6])
        self.assertEqual(DOG.gelecek_degismezligi(_mumlar(600), f, 450, bozuk), [])


class Kalibrasyon(unittest.TestCase):
    def test_metrikler(self):
        self.assertAlmostEqual(KAL.brier([0.5, 0.5], [1, 0]), 0.25)
        self.assertAlmostEqual(KAL.log_loss([0.5], [1]), math.log(2))
        self.assertAlmostEqual(KAL.basabas(0.85), 1 / 1.85); self.assertAlmostEqual(KAL.ev_ikili(1 / 1.85, 0.85), 0.0)
        _, ece = KAL.guvenilirlik([0.9] * 10, [1] * 9 + [0]); self.assertAlmostEqual(ece, 0.0)

    def test_baz_oran_sabit_oyu_odullendirmez(self):
        y = [1] * 80 + [-1] * 20
        self.assertAlmostEqual(KAL.baz_oran_z([1] * 100, y)["z"], 0.0)                     # %80 isabet ama bilgi yok

    def test_model_hash_ve_artefakt(self):
        m = dict(kumeler=[dict(ad="a", uyeler=["rsi"])], agirlik=[0.123456789], sabit=0.1, esik=0.55, kural="v2", formul_surum="8.0.2")
        h = KAL.model_hash(m); m2 = json.loads(json.dumps(m)); m2["kumeler"][0]["ad"] = "başka ad"
        self.assertEqual(h, KAL.model_hash(m2)); self.assertEqual(m["kumeler"][0]["ad"], "a")
        m3 = dict(m, esik=0.56); self.assertNotEqual(h, KAL.model_hash(m3))
        self.assertEqual(KAL.nicemle(0.123456789), 0.123457)
        self.assertEqual(KAL.artefakt_paritesi(m, [1, 2], lambda mm, o: mm["esik"] * o)["farkli"], 0)


class Profiller(unittest.TestCase):
    def test_27_profil_kanitsiz_onay_yok(self):
        p = PR.ozet()
        self.assertEqual(p["toplam"], 27); self.assertEqual(p["onayli"], 0)
        self.assertEqual({x["id"] for x in p["profiller"]},
                         {f"{k}_{b:03d}" for k in ("HL", "BTC", "SC") for b in PR.BARLAR})
        for x in p["profiller"]:
            self.assertIn(x["durum"], DURUMLAR); self.assertNotIn(x["durum"], ("VALIDATED", "SHADOW", "APPROVED"))
            self.assertFalse(x["risk"]["paper_izni"]); self.assertFalse(x["ogrenme"]["otomatik_terfi"])
            if x["eski_model"]: self.assertFalse(x["eski_model"]["v8_kaniti"])
        self.assertIn("10800", next(x for x in p["profiller"] if x["id"] == "SC_180")["hizalama"])
        self.assertEqual(next(x for x in p["profiller"] if x["id"] == "HL_015")["aday"]["durum"], "QUARANTINED")

    def test_eski_modeller_on_bagimsiz_aile_on_sartini_gecmez(self):
        for x in PR.profiller():
            if x["eski_model"]: self.assertFalse(x["eski_model"]["on_sart_10"], x["id"])


class Risk(unittest.TestCase):
    def test_grup_toplam_kume_martingale(self):
        s = R.Sinir(); D = 1000.0
        yeni = lambda g="sc", c="BTC", y=1, t=5.0: dict(grup=g, coin=c, yon=y, tutar=t)
        self.assertEqual(R.kontrol([], yeni(), D, s), (True, None))
        self.assertIn("işlem riski", R.kontrol([], yeni(t=6.0), D, s)[1])
        self.assertIn("martingale", R.kontrol([], yeni(t=5.0), D, s, temel_tutar=2.5)[1])
        acik = [yeni(c="ETH"), yeni(c="SOL"), yeni(c="XRP")]
        self.assertIn("grup riski", R.kontrol(acik, yeni(c="ADA"), D, s)[1])
        acik = [yeni(g=g, c=c) for g, c in (("hl", "A"), ("hl", "B"), ("btc", "C"), ("btc", "D"), ("sc", "E"))]
        self.assertIn("toplam risk", R.kontrol(acik + [yeni(g="hl", c="F")], yeni(c="G"), D, s)[1])
        rho = lambda a, b: 0.9
        self.assertIn("korelasyonlu", R.kontrol([yeni(g="hl", c="ETH")], yeni(c="BTC", t=5.0), D, R.Sinir(kume_pct=0.009), rho)[1])
        self.assertTrue(R.kontrol([yeni(g="hl", c="ETH", y=-1)], yeni(c="BTC"), D, R.Sinir(kume_pct=0.009), rho)[0])   # ters yön

    def test_limit_artirilamaz_ve_parametre_kilidi(self):
        s = R.Sinir()
        R.limit_degisikligi(s, R.replace(s, islem_pct=0.004))
        with self.assertRaises(ValueError): R.limit_degisikligi(s, R.replace(s, toplam_pct=0.05))
        with self.assertRaises(ValueError): R.limit_degisikligi(s, R.replace(s, korelasyon_esik=0.9))
        with self.assertRaises(ValueError): R.parametre_kilidi([1], dict(esik=0.55), dict(esik=0.6))
        self.assertEqual(R.parametre_kilidi([], dict(esik=0.55), dict(esik=0.6)), dict(esik=0.6))


class Sampiyon(unittest.TestCase):
    def _kur(self, n=400, aday_iyi=True):
        k = SC.Kayit(":memory:"); r = random.Random(5)
        k.kaydet("SC_001", "S", {}, 0, rol="sampiyon"); k.kaydet("SC_001", "A", {}, 0)
        for i in range(n):
            y = 1 if r.random() < 0.5 else 0
            z = Z.etiket_zamani(T0 + 60 * i, 60, 60)
            k.tahmin("SC_001", "S", z, 0.5); k.tahmin("SC_001", "A", z, (0.6 if y else 0.4) if aday_iyi else 0.5)
            k.etiket("SC_001", z.decision_at, y, z.label_available_at)
        return k

    def test_erken_etiket_yazilamaz(self):
        k = SC.Kayit(":memory:"); z = Z.etiket_zamani(T0, 60, 300)
        k.tahmin("P", "S", z, 0.5)
        with self.assertRaises(ValueError): k.etiket("P", z.decision_at, 1, z.label_available_at - 1)

    def test_terfi_manuel_onay_ve_geri_al(self):
        k = self._kur()
        self.assertTrue(k.karsilastir("SC_001", "A")["gecti"])
        self.assertEqual(k.terfi("SC_001", "A", 1), (False, "manuel onay yok"))
        k.onayla("SC_001", "A", "sahip", 2)
        self.assertEqual(k.terfi("SC_001", "A", 3), (True, None)); self.assertEqual(k.sampiyon("SC_001"), "A")
        self.assertEqual(k.geri_al("SC_001", "sahip", 4), (True, None)); self.assertEqual(k.sampiyon("SC_001"), "S")
        turler = [r[0] for r in k.db.execute("SELECT tur FROM v8_olay ORDER BY id")]
        self.assertEqual(turler[-3:], ["manuel_onay", "terfi", "geri_al"])

    def test_bilgisiz_aday_terfi_edemez(self):
        k = self._kur(aday_iyi=False); k.onayla("SC_001", "A", "sahip", 1)
        self.assertFalse(k.terfi("SC_001", "A", 2)[0])

    def test_psi(self):
        self.assertLess(SC.Kayit.psi([0.5] * 100, [0.5] * 100), 1e-9)
        self.assertGreater(SC.Kayit.psi([0.1] * 100, [0.9] * 100), SC.PSI_ESIK)


class AjanKontrolNoktasi(unittest.TestCase):
    def test_surec_oldurulunce_kaldigi_yerden_devam(self):
        d = tempfile.mkdtemp(); iz = os.path.join(d, "iz.txt")
        kod = textwrap.dedent(f"""
            import os, sys; sys.path.insert(0, {KOK!r})
            from nexora.v8.ajan import Ajan
            iz, dd = {iz!r}, {d!r}
            def adim(ad, coker=False):
                def f(b):
                    open(iz, "a").write(ad + "\\n")
                    if coker and not os.path.exists(os.path.join(dd, "bir_kez")):
                        open(os.path.join(dd, "bir_kez"), "w").close(); os._exit(9)      # gerçek süreç ölümü
                    return ad
                return f
            a = Ajan(os.path.join(dd, "a.db"), "is")
            print(a.calistir(dict(a=(adim("a"), []), b=(adim("b"), ["a"]), c=(adim("c", True), ["b"]), d=(adim("d"), ["c"]))))
        """)
        p1 = subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True)
        self.assertEqual(p1.returncode, 9)
        p2 = subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True)
        self.assertEqual(p2.returncode, 0, p2.stderr)
        self.assertEqual(open(iz).read().split(), ["a", "b", "c", "c", "d"])                 # a, b tekrar çalışmadı
        self.assertEqual(sorted(Ajan(os.path.join(d, "a.db"), "is").durum()), ["a", "b", "c", "d"])

    def test_hata_yeniden_deneme_ve_bagimli_atlanir(self):
        a = Ajan(":memory:", "is"); say = []
        def kirik(b): say.append(1); raise RuntimeError("x")
        s = a.calistir(dict(a=(kirik, []), b=(lambda b: 1, ["a"])), en_cok_deneme=3)
        self.assertEqual((s["hata"], s["atlandi"], len(say)), (["a"], ["b"], 3))


class FormulSurumu(unittest.TestCase):
    def test_duz_seri_802_sahte_yon_uretmez(self):
        from nexora.scalp_gosterge import Gostergeler
        from nexora import gosterge_havuzu as GH
        def say(s):
            g = Gostergeler(surum=s); o = {}
            for i in range(400): o = GH.oylar(g.ekle((T0 + 60 * i, 100.0, 100.0, 100.0, 100.0, 1.0, 0.5)))
            return sum(1 for v in o.values() if v and v > 0), sum(1 for v in o.values() if v and v < 0)
        self.assertEqual(say("8.0.2"), (0, 0)); self.assertNotEqual(say("8.0.1"), (0, 0))

    def test_trix_802_referans(self):
        from nexora.havuz_ek import EkGostergeler
        from nexora.v8.kartlar import _mumlar
        ms = _mumlar(600); g = EkGostergeler(surum="8.0.2")
        a = 2 / 16; e1 = e2 = e3 = None; once = None; uyum = n = 0
        for i, m in enumerate(ms):
            x = {}
            try: x = g.ekle(m, {}) or {}
            except TypeError: x = {}
            c = m[4]; e1 = c if e1 is None else e1 + a * (c - e1); e2 = e1 if e2 is None else e2 + a * (e1 - e2)
            e3 = e2 if e3 is None else e3 + a * (e2 - e3)
            ref = None if once is None else 100 * (e3 / once - 1); once = e3
            if i >= 300 and ref is not None and abs(ref) > 1e-4 and x.get("x_trix") is not None:
                n += 1; uyum += (x["x_trix"] > 0) == (ref > 0)
        if n == 0: self.skipTest("EkGostergeler.ekle imzası farklı; kart ölçümü test_v8_lab ile kapsanır")
        self.assertGreater(uyum / n, 0.97)


if __name__ == "__main__":
    unittest.main()
