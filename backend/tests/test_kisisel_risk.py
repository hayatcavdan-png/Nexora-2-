"""N30 · Kişisel risk ayarı: üye kendi hesabını yalnızca sıkılaştırabilir; üst sınır ana motorun o anki değeridir.
Kullanıcılar arası izolasyon: bir üyenin ayarı ve işlemleri başka üyeyi ya da ana motoru etkilemez."""
import json, os, shutil, sqlite3, sys, tempfile, threading, unittest, urllib.error, urllib.request
from unittest import mock

from nexora.core import Paper, CFG


class _Ortam(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.ana_yol = os.path.join(self.dir, "ana.db")
        self.env = mock.patch.dict(os.environ, {"NEXORA_DB": self.ana_yol})
        self.env.start()
        self.patch = mock.patch("nexora.hesap.DIZIN", os.path.join(self.dir, "hesap"))
        self.patch.start()
        import nexora.hesap as H
        H._acik.clear(); H._sistem.update(ts=0.0, yol=None, d=None)
        self.H = H
        self.ana = Paper(self.ana_yol, dagit=False)

    def tearDown(self):
        self.patch.stop(); self.env.stop()
        self.H._acik.clear(); self.H._sistem.update(ts=0.0, yol=None, d=None)
        self.ana.db.close()
        shutil.rmtree(self.dir, ignore_errors=True)

    def onbellek_bosalt(self):
        self.H._sistem.update(ts=0.0)


class KisiselRiskTests(_Ortam):
    def test_hesap_yoksa_okunur_ama_degistirilemez(self):
        r = self.H.risk(7)
        self.assertFalse(r["var"]); self.assertEqual(r["ayarlar"], [])
        with self.assertRaises(self.H.HesapHatasi): self.H.risk_degistir(7, {"max_positions": 2})

    def test_sikilastirma_kaydedilir_ve_gecmise_yazilir(self):
        self.H.bot_ac(1, baslangic=100)
        r = self.H.risk_degistir(1, {"max_positions": 2, "daily_loss_pct": 0.02})
        a = {x["ad"]: x for x in r["ayarlar"]}
        self.assertEqual((a["max_positions"]["kendi"], a["max_positions"]["gecerli"]), (2, 2))
        self.assertAlmostEqual(a["daily_loss_pct"]["gecerli"], 0.02)
        self.assertIsNone(a["max_pos_pct"]["kendi"])
        self.assertEqual({g["kaynak"] for g in r["gecmis"]}, {"uye"})
        self.assertEqual({g["ayar"] for g in r["gecmis"]}, {"max_positions", "daily_loss_pct"})

    def test_sistemden_gevsek_olamaz(self):
        self.ana.ayar_degistir({"max_positions": 4, "max_pos_pct": 0.02}); self.onbellek_bosalt()
        self.H.bot_ac(1, baslangic=100)
        with self.assertRaisesRegex(self.H.HesapHatasi, "gevşek olamaz: en fazla 4"):
            self.H.risk_degistir(1, {"max_positions": 5})
        with self.assertRaisesRegex(self.H.HesapHatasi, "gevşek olamaz: en fazla %2"):
            self.H.risk_degistir(1, {"max_pos_pct": 0.03})
        a = {x["ad"]: x for x in self.H.risk(1)["ayarlar"]}
        self.assertEqual(a["max_positions"]["en_yuksek"], 4)
        self.assertEqual(a["max_positions"]["gecerli"], 4)               # varsayılan 8, sistem 4: küçük olan
        self.assertIsNone(a["max_positions"]["kendi"])                   # reddedilen istek hiçbir şey yazmadı

    def test_ya_hepsi_ya_hicbiri_ve_gecersiz_girdiler(self):
        self.H.bot_ac(1, baslangic=100)
        for govde in ({"max_signal_age_s": 5}, {"max_positions": True}, {"max_positions": "2"}, {}, {"sifirla": True, "max_positions": 2},
                      {"max_positions": 2, "max_pos_pct": 0.5}, {"max_positions": 0}):
            with self.assertRaises(self.H.HesapHatasi, msg=str(govde)): self.H.risk_degistir(1, govde)
        self.assertTrue(all(x["kendi"] is None for x in self.H.risk(1)["ayarlar"]))   # hiçbir kısmi yazım yok

    def test_hata_metni_turkce_ayar_adi(self):
        self.H.bot_ac(1, baslangic=100)
        with self.assertRaisesRegex(self.H.HesapHatasi, "^En fazla açık pozisyon: tam sayı olmalı"):
            self.H.risk_degistir(1, {"max_positions": 2.5})

    def test_sistem_sikilasinca_uye_hesabi_da_sikilasir(self):
        self.H.bot_ac(1, baslangic=100)
        p = self.H._hesap(1)
        self.assertAlmostEqual(p.limit("max_pos_pct"), CFG["max_pos_pct"])
        self.ana.ayar_degistir({"max_pos_pct": 0.01}); self.onbellek_bosalt()
        self.assertAlmostEqual(p.limit("max_pos_pct"), 0.01)
        r = p.handle_signal("e1", "w", "TOK", "buy", 1.0, 1e9, 0)
        self.assertEqual(r["decision"], "KOPYALANDI")
        self.assertAlmostEqual(p.portfolio()["positions"][0]["cost"], 1.0, places=6)     # 100 x %1

    def test_sinyal_yasi_ana_motordan_baglanmaz(self):
        # Gecikmeli üyelerde sinyal yaşı ~5 sn büyük: kurucunun sinyal yaşı ayarı üyeyi durdurmamalı
        self.ana.ayar_degistir({"max_signal_age_s": 3}); self.onbellek_bosalt()
        self.H.bot_ac(1, baslangic=100)
        self.assertEqual(self.H._hesap(1).limit("max_signal_age_s"), CFG["max_signal_age_s"])

    def test_sifirla_kendi_kaydini_siler_sistem_siniri_kalir(self):
        self.ana.ayar_degistir({"max_positions": 6}); self.onbellek_bosalt()
        self.H.bot_ac(1, baslangic=100)
        self.H.risk_degistir(1, {"max_positions": 2})
        r = self.H.risk_degistir(1, {"sifirla": True})
        a = {x["ad"]: x for x in r["ayarlar"]}
        self.assertIsNone(a["max_positions"]["kendi"]); self.assertEqual(a["max_positions"]["gecerli"], 6)
        self.assertEqual(r["gecmis"][0]["yeni"], "varsayılan")

    def test_sistem_okunamazsa_son_bilinen_deger_kalir(self):
        self.ana.ayar_degistir({"max_positions": 3}); self.onbellek_bosalt()
        self.assertEqual(self.H.sistem_sinirlari()["max_positions"], 3)
        self.onbellek_bosalt()
        with mock.patch.object(self.H, "kayitli_sinirlar", side_effect=sqlite3.OperationalError("kilitli")):
            self.assertEqual(self.H.sistem_sinirlari()["max_positions"], 3)

    def test_ana_motor_yoksa_varsayilanlar(self):
        os.remove(self.ana_yol)
        self.assertEqual(self.H.sistem_sinirlari()["max_positions"], CFG["max_positions"])


class IzolasyonTests(_Ortam):
    def test_bir_uyenin_ayari_digerini_ve_ana_motoru_etkilemez(self):
        self.H.bot_ac(1, baslangic=100); self.H.bot_ac(2, baslangic=100)
        self.H.risk_degistir(1, {"max_positions": 1})
        a, b = self.H._hesap(1), self.H._hesap(2)
        for ev, tok in (("e1", "T1"), ("e2", "T2")):
            a.handle_signal(f"{ev}|u1", "w", tok, "buy", 1.0, 1e9, 0)
            b.handle_signal(f"{ev}|u2", "w", tok, "buy", 1.0, 1e9, 0)
        self.assertEqual(len(a.portfolio()["positions"]), 1)
        self.assertEqual(len(b.portfolio()["positions"]), 2)
        self.assertEqual(a.trades(5)[0]["reason"], "maks. eşzamanlı pozisyon")
        self.assertEqual(self.H.risk(2)["gecmis"], [])
        self.assertIsNone(self.ana.kendi_ayar("max_positions"))                  # ana motor değişmedi
        self.assertEqual(self.ana.ayarlar()["gecmis"], [])

    def test_her_uyenin_defteri_ayri_dosyada(self):
        self.H.bot_ac(1, baslangic=100); self.H.bot_ac(2, baslangic=300)
        self.assertNotEqual(self.H._hesap(1).path, self.H._hesap(2).path)
        self.H._hesap(1).handle_signal("e1|u1", "w", "T1", "buy", 1.0, 1e9, 0)
        self.assertEqual(self.H.islemler(2), [])
        self.assertEqual(self.H.portfoy(2)["cash"], 300)


class SunucuRiskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.env = mock.patch.dict(os.environ, dict(NEXORA_API_KEY="k", NEXORA_DB=os.path.join(cls.dir, "p.db"),
                                                   UYELIK_DB=os.path.join(cls.dir, "u.db")))
        cls.env.start()
        sys.modules.pop("server", None)
        import server
        import nexora.hesap as H
        cls.H, cls.server = H, server
        cls.dizin = mock.patch("nexora.hesap.DIZIN", os.path.join(cls.dir, "hesap")); cls.dizin.start()
        H._acik.clear(); H._sistem.update(ts=0.0, yol=None, d=None)
        server.paper.ayar_degistir({"max_positions": 5})
        from http.server import ThreadingHTTPServer
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()
        cls.dizin.stop(); cls.env.stop()
        cls.H._acik.clear(); cls.H._sistem.update(ts=0.0, yol=None, d=None)
        sys.modules.pop("server", None)
        shutil.rmtree(cls.dir, ignore_errors=True)

    def call(self, path, body=None, oturum=None):
        h = {"X-Oturum": oturum} if oturum else {}
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(), headers=h,
                                     method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read())

    def test_uye_kendi_riskini_okur_ve_yalnizca_sikilastirir(self):
        self.assertEqual(self.call("/uye/risk")[0], 401)
        a = self.call("/uye/kayit", {"eposta": "risk-a@x.co", "parola": "parola-123"})[1]["oturum"]
        b = self.call("/uye/kayit", {"eposta": "risk-b@x.co", "parola": "parola-123"})[1]["oturum"]
        c, d = self.call("/uye/risk", oturum=a)
        self.assertEqual((c, d["var"]), (200, False))
        self.assertEqual(self.call("/uye/risk", {"max_positions": 2}, oturum=a)[0], 400)     # önce bot/hesap
        for t in (a, b): self.call("/uye/bot", {"ac": True, "baslangic": 100}, oturum=t)
        c, d = self.call("/uye/risk", {"max_positions": 6}, oturum=a)
        self.assertEqual(c, 400); self.assertIn("gevşek olamaz", d["hata"])                  # sistem 5
        c, d = self.call("/uye/risk", {"max_positions": 2}, oturum=a)
        self.assertEqual(c, 200)
        self.assertEqual({x["ad"]: x["gecerli"] for x in d["ayarlar"]}["max_positions"], 2)
        d = self.call("/uye/risk", oturum=b)[1]
        self.assertEqual({x["ad"]: x["gecerli"] for x in d["ayarlar"]}["max_positions"], 5)   # B etkilenmedi
        self.assertEqual(self.server.paper.limit("max_positions"), 5)                         # ana motor etkilenmedi


if __name__ == "__main__":
    unittest.main()
