"""V27 E4: üretim (V27 kurtarılan) akis_baglanti farkları için izole testler.

G12 testleri (test_akis_baglanti.py) ortak davranışı kapsar; burada yalnız üretim sürümünde eklenenler:
  - arka_baglanti: bağlantı açılışı arka planda, adim() bloklanmaz; açılış hatası sınıflanır ve geri çekilir
  - açılış sürerken ikinci açılış yapılmaz (bağlantı fırtınası yok)
  - kapat(): bekleyen açılış iptal / tamamlanınca kapatılır, thread sızıntısı yok
  - bayat BBO birleştiricinin olay zamanını rezerve etmez (taze A/B kopyası reddedilmez)
  - al(en_cok): işlenen öğe sayısı sınırlı (kuyruk tek çağrıda boşaltılmaz)
Ağ yok (yalnız 127.0.0.1 sahte sunucu), gerçek/paper emir yok.
"""
import os, random, sys, threading, time, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nexora import akis_baglanti as ab
from nexora.ws_scalp_safe import WSClient
from test_akis_baglanti import SahteHL, bekle, bbo, trades, KISA, KAYNAK_OK


def _yonetici(url, baglan=WSClient.connect, **kw):
    return ab.AkisYoneticisi(url, ["BTC"], baglan=baglan, kaynak=KAYNAK_OK,
                             baglanti_ayar=dict(KISA, zaman_asimi=5),
                             geri=lambda: ab.GeriCekilme(taban=30, tavan=30, rng=random.Random(0)),
                             bbo_taze_sn=1.0, **kw)


def _reddet(url, timeout):
    raise ConnectionRefusedError("ret")


class ArkaBaglanti(unittest.TestCase):
    def test_adim_bloklanmaz_sonra_baglanti_acilir(self):
        s = SahteHL(); kapi = threading.Event()

        def yavas(url, timeout):
            kapi.wait(5); return WSClient.connect(url, timeout=timeout)

        y = _yonetici(s.url, baglan=yavas, arka_baglanti=True)
        try:
            t0 = time.monotonic(); olay = y.adim(t0)
            self.assertLess(time.monotonic() - t0, 0.5)              # bağlantı bitmeden döndü
            self.assertNotIn("A", y.b); self.assertIn("A", y.acilan)
            self.assertEqual(olay, [])
            y.adim(t0 + 100); self.assertEqual(y.say["baglanti_denemesi"], 1)   # açılış sürerken yeni deneme yok
            kapi.set()
            self.assertTrue(bekle(lambda: y.acilan["A"][1].done()))
            olay = y.adim(time.monotonic())
            self.assertTrue(any(o[0] == "baglanti_acildi" and o[1] == "A" for o in olay))
            self.assertIn("A", y.b); self.assertNotIn("A", y.acilan)
            self.assertEqual(y.karar("BTC"), "WAIT")                # BBO yokken fail-closed
        finally:
            kapi.set(); y.kapat(); s.kapat()

    def test_arka_acilis_hatasi_siniflanir_ve_geri_cekilir(self):
        y = _yonetici("ws://127.0.0.1:9/ws", baglan=_reddet, arka_baglanti=True)
        try:
            y.adim(100.0)
            self.assertTrue(bekle(lambda: y.acilan["A"][1].done()))
            y.adim(100.1)
            self.assertNotIn("A", y.b); self.assertNotIn("A", y.acilan)
            self.assertEqual(y.kesintiler[-1]["sinif"], "REDDEDILDI")
            self.assertGreaterEqual(y.sonraki["A"], 100.1 + 30 - 1e-9)   # geri çekilme uygulandı
            y.adim(101.0); self.assertEqual(y.say["baglanti_denemesi"], 1)
            self.assertEqual(y.karar("BTC"), "WAIT")
        finally:
            y.kapat()

    def test_kapat_bekleyen_acilisi_kapatir_thread_sizmaz(self):
        s = SahteHL(); kapi = threading.Event()

        def yavas(url, timeout):
            kapi.wait(5); return WSClient.connect(url, timeout=timeout)

        y = _yonetici(s.url, baglan=yavas, arka_baglanti=True)
        try:
            y.adim(time.monotonic())
            bag, fut = y.acilan["A"]
            t0 = time.monotonic(); y.kapat()
            self.assertLess(time.monotonic() - t0, 0.5)              # kapat bloklanmadı
            self.assertEqual(y.acilan, {})
            kapi.set()
            self.assertTrue(bekle(fut.done))
            self.assertTrue(bekle(lambda: bag.dur.is_set() and bag.threadler_kapandi(), sn=5))
        finally:
            kapi.set(); s.kapat()

    def test_varsayilan_eszamanli_davranis_degismedi(self):
        y = _yonetici("ws://127.0.0.1:9/ws", baglan=_reddet)
        try:
            self.assertIsNone(y.havuz)
            y.adim(100.0); self.assertEqual(y.kesintiler[-1]["sinif"], "REDDEDILDI")
        finally:
            y.kapat()


class BayatBBO(unittest.TestCase):
    def test_bayat_kopya_taze_kopyayi_engellemez(self):
        s = SahteHL(); y = _yonetici(s.url)
        try:
            y.adim(time.monotonic()); self.assertTrue(bekle(lambda: "A" in y.b))
            n = y.b["A"].nesil; simdi = time.time()
            y.q.put((n, "A", bbo("BTC", 50), simdi - 10))              # bayat kopya önce gelir
            y.q.put((n, "A", bbo("BTC", 50), simdi))                   # aynı olay, taze kopya
            out = y.al(timeout=0.5)
            self.assertEqual([b for _, _, _, b in out], [True, False])  # taze kopya düşürülmedi
            self.assertEqual(y.birlestir.say["bbo_tekrar"], 0)
            y.q.put((n, "A", bbo("BTC", 50), time.time()))             # gerçek tekrar yine süzülür
            self.assertEqual(y.al(timeout=0.2), [])
            self.assertEqual(y.birlestir.say["bbo_tekrar"], 1)
        finally:
            y.kapat(); s.kapat()

    def test_bayat_trade_hala_tekillestirilir(self):
        s = SahteHL(); y = _yonetici(s.url)
        try:
            y.adim(time.monotonic()); self.assertTrue(bekle(lambda: "A" in y.b))
            n = y.b["A"].nesil
            y.q.put((n, "A", trades("BTC", 9), time.time() - 10))
            y.q.put((n, "A", trades("BTC", 9), time.time()))
            out = y.al(timeout=0.5)
            self.assertEqual(len(out), 1); self.assertTrue(out[0][3])
            self.assertEqual(y.birlestir.say["trade_tekrar"], 1)
        finally:
            y.kapat(); s.kapat()


class SinirliAl(unittest.TestCase):
    def test_en_cok_islenen_ogeyi_sinirlar(self):
        s = SahteHL(); y = _yonetici(s.url)
        try:
            y.adim(time.monotonic()); self.assertTrue(bekle(lambda: "A" in y.b))
            n = y.b["A"].nesil
            for i in range(10):
                y.q.put((n, "A", trades("BTC", 1000 + i), time.time()))
            out = y.al(timeout=0.2, en_cok=3)
            self.assertEqual(len(out), 3); self.assertEqual(y.q.qsize(), 7)
            for i in range(5):                                         # eski nesil mesajı da bütçeye dahil
                y.q.put(("eski", "A", trades("BTC", 2000 + i), time.time()))
            out = y.al(timeout=0.2, en_cok=7)
            self.assertEqual(len(out), 7); self.assertEqual(y.q.qsize(), 5)
            out = y.al(timeout=0.2, en_cok=10)
            self.assertEqual(out, []); self.assertEqual(y.say["eski_nesil"], 5)
        finally:
            y.kapat(); s.kapat()


if __name__ == "__main__":
    unittest.main()
