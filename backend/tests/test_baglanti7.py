"""7.0 bağlantı: gzip sıkıştırma, ETag/304 (değişmeyen veri tekrar gönderilmez), kimliksiz /ping, tek hafif istek /canli
(kurucu ve üye ayrımı), /gecmis seyreltme, arka plan önbelleğini kontrol komutundan sonra boşaltma."""
import gzip, json, os, shutil, sys, tempfile, threading, unittest, urllib.error, urllib.request
from unittest import mock

from nexora import arka_onbellek, panel


class SeyreltTest(unittest.TestCase):
    def test_ilk_son_korunur_en_cok_n(self):
        pts = [dict(ts=i, deger=float(i)) for i in range(1000)]
        s = panel.seyrelt(pts, 300)
        self.assertEqual(len(s), 300); self.assertEqual(s[0], pts[0]); self.assertEqual(s[-1], pts[-1])
        self.assertEqual(panel.seyrelt(pts[:50], 300), pts[:50])

    def test_onbellek_sil(self):
        arka_onbellek.temizle()
        arka_onbellek.al(("komuta", None, "x"), 60, lambda: 1); arka_onbellek.al("baska", 60, lambda: 2)
        arka_onbellek.sil(lambda k: isinstance(k, tuple) and k[0] == "komuta")
        self.assertEqual(arka_onbellek.al("baska", 60, lambda: 3)[0], 2)
        self.assertEqual(arka_onbellek.al(("komuta", None, "x"), 60, lambda: 9)[0], 9)
        arka_onbellek.temizle()


class SunucuTest(unittest.TestCase):
    def setUp(self):
        self.d = d = tempfile.mkdtemp()
        self.env = mock.patch.dict(os.environ, dict(NEXORA_API_KEY="k", NEXORA_DB=os.path.join(d, "p.db"), UYELIK_DB=os.path.join(d, "u.db"),
                                                    HL_DB=os.path.join(d, "h.db"), BTC_V2_DB=os.path.join(d, "v2.db"),
                                                    BTC_V2_SINAMA=os.path.join(d, "s.json"), BTC_TREND_DB=os.path.join(d, "t.db")))
        self.env.start(); self.dizin = mock.patch("nexora.hesap.DIZIN", os.path.join(d, "hesap")); self.dizin.start()
        arka_onbellek.temizle(); sys.modules.pop("server", None)
        import server; self.server = server
        from http.server import ThreadingHTTPServer
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); self.dizin.stop(); self.env.stop(); sys.modules.pop("server", None)
        arka_onbellek.temizle(); shutil.rmtree(self.d, ignore_errors=True)

    def ham(self, path, body=None, **h):
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(), headers=h,
                                     method="GET" if body is None else "POST")
        try:
            with urllib.request.urlopen(req) as r: return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e: return e.code, dict(e.headers), e.read()

    def test_ping_kimliksiz_ve_veri_yok(self):
        c, h, b = self.ham("/ping")
        self.assertEqual(c, 200); o = json.loads(b); self.assertEqual(set(o), {"ok", "ts"})

    def test_canli_kurucu_ve_uye(self):
        c, h, b = self.ham("/canli", **{"X-API-Key": "k"})
        self.assertEqual(c, 200); o = json.loads(b)
        for alan in ("durum", "portfoy", "komuta", "operasyon"): self.assertIn(alan, o)
        self.assertEqual(o["durum"]["mod"], "PAPER")
        tok = json.loads(self.ham("/uye/kayit", {"eposta": "c@x.co", "parola": "parola-123"})[2])["oturum"]
        c, h, b = self.ham("/canli", **{"X-Oturum": tok})
        self.assertEqual(c, 200); o = json.loads(b)
        self.assertNotIn("operasyon", o); self.assertEqual(o["durum"]["rol"], "uye"); self.assertEqual([m["kod"] for m in o["komuta"]["motorlar"]], ["solana"])
        self.assertEqual(self.ham("/canli")[0], 401)

    def test_canli_soguk_onbellekte_telefon_zaman_asimindan_once_doner(self):
        """8.0.1: ağır parçalar yetişmezse /canli 15 sn'lik telefon zaman aşımına takılmamalı (önceden 2 + 8 + 8 = 18 sn)."""
        import time
        olay = threading.Event()
        def yavas(*a): olay.wait(30)
        with mock.patch.object(self.server, "_komuta", yavas), mock.patch.object(self.server, "_operasyon", yavas), \
             mock.patch.object(self.server, "_durum_agir", yavas):
            t = time.time(); o = self.server._canli(); sure = time.time() - t
        olay.set()
        self.assertLess(sure, 8.0)
        self.assertTrue(o["komuta"]["hazirlaniyor"]); self.assertTrue(o["operasyon"]["hazirlaniyor"])
        self.assertEqual(o["durum"]["mod"], "PAPER")

    def test_gzip_ve_etag_304(self):
        K = {"X-API-Key": "k"}
        c, h, b = self.ham("/canli", **K, **{"Accept-Encoding": "gzip"})
        self.assertEqual(h.get("Content-Encoding"), "gzip")
        acik = gzip.decompress(b); self.assertGreater(len(acik), len(b)); json.loads(acik)
        c2, h2, b2 = self.ham("/ayarlar", **K)
        etag = h2.get("ETag"); self.assertTrue(etag)
        c3, h3, b3 = self.ham("/ayarlar", **K, **{"If-None-Match": etag})
        self.assertEqual(c3, 304); self.assertEqual(b3, b"")
        c4, _, b4 = self.ham("/ayarlar", **K, **{"If-None-Match": '"eski"'})
        self.assertEqual(c4, 200); self.assertEqual(json.loads(b4), json.loads(b2))
        c5, h5, _ = self.ham("/ping")
        self.assertNotIn("Content-Encoding", h5)                          # küçük yanıt sıkıştırılmaz

    def test_kontrol_komutu_onbellegi_bosaltir(self):
        K = {"X-API-Key": "k"}
        o1 = json.loads(self.ham("/operasyon", **K)[2])
        self.assertEqual(o1["gruplar"][0]["durum"], "baglanti_yok")      # takip nabzı yok
        self.ham("/grup/durdur", {"kod": "solana"}, **K)
        o2 = json.loads(self.ham("/operasyon", **K)[2])
        self.assertEqual(o2["gruplar"][0]["durum"], "durduruldu")         # önbellek bayat durum göstermez


if __name__ == "__main__":
    unittest.main()


class HizliDurumTest(unittest.TestCase):
    """7.0.2: /durum ve /canli'nin ağır kısmı (model dosyası, etiket sayımı) her istekte yeniden hesaplanmaz."""
    def test_agir_kisim_onbellekten(self):
        import time as _t
        d = tempfile.mkdtemp()
        env = mock.patch.dict(os.environ, dict(NEXORA_API_KEY="k", NEXORA_DB=os.path.join(d, "p.db"), UYELIK_DB=os.path.join(d, "u.db"),
                                               ETIKET_DB=os.path.join(d, "e.db")))
        env.start(); arka_onbellek.temizle(); sys.modules.pop("server", None)
        try:
            import server
            sayac = {"n": 0}
            def yavas():
                sayac["n"] += 1; _t.sleep(0.4); return dict(model_filtre=dict(acik=False), yz=dict(etiketli=5))
            with mock.patch.object(server, "_durum_agir", yavas):
                d1 = server._durum_kurucu()
                self.assertEqual(d1["yz"], dict(etiketli=5)); self.assertEqual(d1["mod"], "PAPER")
                t0 = _t.time()
                for _ in range(5): server._durum_kurucu()
                self.assertLess(_t.time() - t0, 0.3)                       # sonraki çağrılar beklemez
                self.assertEqual(sayac["n"], 1)
                server.paper.set_kill(True)
                self.assertTrue(server._durum_kurucu()["acil_durdurma"])  # hızlı alanlar canlı
        finally:
            env.stop(); sys.modules.pop("server", None); arka_onbellek.temizle(); shutil.rmtree(d, ignore_errors=True)
