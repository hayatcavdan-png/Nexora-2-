"""G12.1 GENESIS: Stage1/Stage2 doğrulanmış kaynaklarına (tests/fixtures/genesis, SHA kontrollü) karşı BİREBİR eşitlik."""
import contextlib, hashlib, importlib.util, io, math, os, random, shutil, sys, tempfile, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nexora import genesis_ozellik as G

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "genesis")
S1 = os.path.join(FIX, "NEXORA_GENESIS_V11_STAGE1.py"); S2 = os.path.join(FIX, "NEXORA_GENESIS_V11_STAGE2.py")


def yukle_modul(yol, ad):
    spec = importlib.util.spec_from_file_location(ad, yol); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def satirlar(n=1200, bas=1_796_000_040 // 60 * 60, px=100.0, tohum=1, eksik=()):
    r = random.Random(tohum); out = []
    for i in range(n):
        t = bas + 60 * i
        o = px; c = o * (1 + r.gauss(0, 0.002)); h = max(o, c) * (1 + abs(r.gauss(0, 0.001))); l = min(o, c) * (1 - abs(r.gauss(0, 0.001)))
        v = abs(r.gauss(50, 20)) + (0 if i % 37 else 300); px = c
        if i not in eksik: out.append((t, o, h, l, c, v))
    return out


class Referans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for yol, sha in ((S1, G.STAGE1_SHA), (S2, G.STAGE2_SHA)):
            assert hashlib.sha256(open(yol, "rb").read()).hexdigest() == sha
        cls.s1 = yukle_modul(S1, "stage1_ref"); cls.s2 = yukle_modul(S2, "stage2_ref"); cls.M = G.modelleri_yukle(S1)

    def test_12_model_stage1_load_ile_ayni(self):
        ref = self.s1.load()
        self.assertEqual(set(ref), set(self.M)); self.assertEqual(len(self.M), 12)
        for k in ref: self.assertEqual(ref[k][1], self.M[k][1]); self.assertEqual(ref[k][0], self.M[k][0])
        self.assertEqual(G.FEATURES, self.s2.FEATURES)

    def test_stage1_selftest_fixture_korunur(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): self.s1.selftest()
        self.assertIn('"fixture_tests": "PASS"', out.getvalue()); self.assertEqual(out.getvalue().count("FIXTURE_OK decision=WAIT"), 12)

    def test_olasilik_birebir(self):
        r = random.Random(3)
        for (coin, tf), (m, h) in self.M.items():
            for _ in range(50):
                v = {k: u + s * r.gauss(0, 4) for k, u, s in zip(m["feature_names"], m["feature_mean"], m["feature_std"])}
                self.assertEqual(G.olasilik(m, v), self.s1.probability(m, v))
            with self.assertRaises(ValueError): G.olasilik(m, {})
            with self.assertRaises(ValueError): G.olasilik(m, dict(v, r1=float("nan")))

    def test_ozellik_ve_bar_birebir_tum_tf(self):
        for tohum in (1, 2, 3):
            rows = satirlar(tohum=tohum); now = rows[-1][0] + 60 + 7
            for tf in G.TFS:
                b1, b2 = G.kapali_bar(rows, tf, now), self.s2.bars(rows, tf, now)
                self.assertEqual(b1, b2)
                if len(b1) >= 60: self.assertEqual(G.ozellikler(b1), self.s2.features(b2))

    def test_bosluk_kopruleme_yok_ve_warmup_engeli(self):
        rows = satirlar(eksik=(1100,)); now = rows[-1][0] + 67
        b = G.kapali_bar(rows, 1, now); self.assertEqual(b, self.s2.bars(rows, 1, now))
        self.assertEqual(b[0][0], rows[0][0] + 1101 * 60)                       # yalnız boşluk sonrası dilim
        self.assertEqual(len(b), 99); self.assertEqual(G.ozellikler(b), self.s2.features(b))
        b15 = G.kapali_bar(rows, 15, now); self.assertEqual(b15, self.s2.bars(rows, 15, now))      # 15 dk: < 60 bar
        with self.assertRaises(G.GenesisHatasi): G.ozellikler(b15)
        with self.assertRaises(ValueError): self.s2.features(b15)

    def test_tamamlanmamis_ust_tf_bari_kullanilmaz_ve_gelecek_sizmaz(self):
        rows = satirlar(); bitis = rows[-1][0] + 60
        now = bitis - 7 * 60 + 5                                                  # 15 dk bar ortasında
        b = G.kapali_bar([r for r in rows if r[0] + 60 <= now], 15, now)
        self.assertTrue(all(x[0] + 900 <= now for x in b))
        f1 = G.ozellikler(G.kapali_bar([r for r in rows if r[0] + 60 <= now], 5, now))
        f2 = G.ozellikler(G.kapali_bar(rows, 5, now))                              # sonraki mumlar eklendi ama now aynı
        self.assertEqual(f1, f2)

    def test_12_profil_entegrasyon_karar_wait(self):
        now = None; on = G.OzellikOnbellegi(); sonuc = []
        for i, coin in enumerate(G.COINS):
            rows = satirlar(tohum=10 + i); now = rows[-1][0] + 67
            for tf in G.TFS: sonuc.append(G.profil_tani(self.M, coin, tf, rows, now, on))
        self.assertEqual(len(sonuc), 12); self.assertTrue(all(s["decision"] == "WAIT" for s in sonuc))
        ok = [s for s in sonuc if "probability_diagnostic" in s]
        self.assertEqual(len(ok), 12)
        self.assertTrue(all(s["hedef"] == "HEDEF_DOGRULANAMADI" and s["bagimsiz_dogrulama"] is False for s in ok))

    def test_bozuk_veri_ve_bayat_fail_closed(self):
        rows = satirlar(); now = rows[-1][0] + 67
        bozuk = rows[:-1] + [(rows[-1][0], math.nan, 1, 1, 1, 1)]
        self.assertEqual(G.profil_tani(self.M, "BTC", 1, bozuk, now)["detail"], "OHLCV_SOZLESMESI")
        self.assertEqual(G.profil_tani(self.M, "BTC", 1, rows, now + 3600)["detail"], "BAYAT_KAPALI_MUM")

    def test_stage1_degistirilmis_kopya_reddedilir(self):
        d = tempfile.mkdtemp(); y = os.path.join(d, "s1.py")
        try:
            open(y, "wb").write(open(S1, "rb").read() + b"\n# degisti\n")
            with self.assertRaises(G.GenesisHatasi): G.modelleri_yukle(y)
        finally: shutil.rmtree(d)


class Onbellek(unittest.TestCase):
    def test_degismeyen_mum_icin_hesap_yok_revizyonda_gecersiz(self):
        rows = satirlar(); now = rows[-1][0] + 67; on = G.OzellikOnbellegi(kapasite=4)
        b = G.kapali_bar(rows, 1, now)
        f1, k1 = on.al("BTC", 1, b, "m"); f2, k2 = on.al("BTC", 1, b, "m")
        self.assertIs(f1, f2); self.assertEqual(on.say, dict(isabet=1, hesap=1, gecersiz_kilinan=0))
        rev = b[:-1] + [(b[-1][0], b[-1][1], b[-1][2], b[-1][3], b[-1][4] * 1.001, b[-1][5])]       # geç gelen revizyon
        f3, k3 = on.al("BTC", 1, rev, "m")
        self.assertNotEqual(k1, k3); self.assertEqual(on.say["gecersiz_kilinan"], 1); self.assertEqual(f3, G.ozellikler(rev))
        f4, _ = on.al("BTC", 1, b, "m2"); self.assertEqual(on.say["hesap"], 3)                     # model sürümü anahtarda
        for i in range(6): on.al("ETH", 1, b[: len(b) - i], "m")
        self.assertLessEqual(len(on.d), 4)

    def test_eksik_mumda_anahtar_degisir_sonuc_referansa_esit(self):
        rows = satirlar(); now = rows[-1][0] + 67; on = G.OzellikOnbellegi()
        tam = G.kapali_bar(rows, 1, now); on.al("BTC", 1, tam, "m")
        eksik = G.kapali_bar(rows[:900] + rows[901:], 1, now); self.assertEqual(len(eksik), 299)
        f, _ = on.al("BTC", 1, eksik, "m"); self.assertEqual(f, G.ozellikler(eksik)); self.assertEqual(on.say["hesap"], 2)


class Olcum(unittest.TestCase):
    def test_warmup_farki_olculur(self):
        rows = satirlar(n=8000); b = G.kapali_bar(rows, 1, rows[-1][0] + 67)
        w = G.warmup_farki(b[-1000:], (60, 120, 480))
        self.assertGreater(w["farklar"][60]["adx14"]["mutlak"], w["farklar"][480]["adx14"]["mutlak"])   # geçmiş uzadıkça yakınsar
        self.assertEqual(w["farklar"][60]["r1"]["mutlak"], 0.0)                                       # EMA'sız özellik etkilenmez

    def test_maliyet(self):
        m, _ = G.modelleri_yukle(S1)[("BTC", 1)]
        self.assertEqual(G.model_maliyeti(m)["parametre"], 43)


if __name__ == "__main__":
    unittest.main()
