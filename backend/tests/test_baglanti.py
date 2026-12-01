"""5.37.3 bağlantı dayanıklılığı: HTTP/1.1 ile aynı bağlantıda art arda istek, geniş bekleme kuyruğu, yavaş istek kaydı."""
import http.client, json, os, shutil, sys, tempfile, threading, unittest
from unittest import mock


class BaglantiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        cls.env = mock.patch.dict(os.environ, dict(NEXORA_API_KEY="k", NEXORA_DB=os.path.join(cls.d, "p.db"),
                                                   UYELIK_DB=os.path.join(cls.d, "u.db")))
        cls.env.start()
        sys.modules.pop("server", None)
        import server
        cls.server = server
        cls.srv = server.Sunucu(("127.0.0.1", 0), server.H)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.port = cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.env.stop(); sys.modules.pop("server", None)
        shutil.rmtree(cls.d, ignore_errors=True)

    def test_ayni_baglantida_art_arda_istek(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        for yol in ("/durum", "/portfoy", "/islemler"):
            c.request("GET", yol, headers={"X-API-Key": "k"})
            r = c.getresponse(); govde = r.read()
            self.assertEqual(r.status, 200, yol); self.assertEqual(r.version, 11)
            self.assertEqual(int(r.getheader("Content-Length")), len(govde)); json.loads(govde)
        c.request("GET", "/yok", headers={"X-API-Key": "k"}); r = c.getresponse(); r.read()
        self.assertEqual(r.status, 404)                                        # hata yanıtı da bağlantıyı bozmaz
        c.request("POST", "/acil-durdur", body=b"{}", headers={"X-API-Key": "k", "Content-Length": "2"}); r = c.getresponse(); r.read()
        c.request("POST", "/devam", body=b"{}", headers={"X-API-Key": "k", "Content-Length": "2"}); r = c.getresponse(); r.read()
        self.assertEqual(r.status, 200); c.close()

    def test_bekleme_kuyrugu_ve_zaman_asimi(self):
        self.assertGreaterEqual(self.server.Sunucu.request_queue_size, 64)
        self.assertEqual(self.server.H.protocol_version, "HTTP/1.1"); self.assertEqual(self.server.H.timeout, 60)

    def test_yavas_istek_kaydedilir(self):
        self.server._YAVAS.clear()
        with mock.patch.object(self.server, "YAVAS_SN", 0.0):
            c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            c.request("GET", "/durum", headers={"X-API-Key": "k"}); c.getresponse().read(); c.close()
        self.assertEqual(self.server._YAVAS[-1]["yol"], "/durum"); self.assertEqual(self.server._YAVAS[-1]["kod"], 200)


if __name__ == "__main__":
    unittest.main()
