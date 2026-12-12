"""G12-1 bağlantı katmanı testleri: yerel sahte Hyperliquid WS sunucusu (ağ yok, gerçek emir yok)."""
import unittest.mock
import base64, hashlib, json, os, random, socket, ssl, struct, sys, threading, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nexora.ws_scalp_safe import WSClient, WSClosed, WSEOF, WSKapanis, GUID
from nexora import akis_baglanti as ab
from test_ws import frame, read_client_frame


class SahteHL:
    """Her bağlantıyı ayrı thread'de işler. Davranış bayrakları test başına ayarlanır."""

    def __init__(self, onay=True, pong=True, kapat_sonra=None, kapanis_kodu=None, parcali=False):
        self.srv = socket.socket(); self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", 0)); self.srv.listen(16); self.port = self.srv.getsockname()[1]
        self.onay, self.pong, self.kapat_sonra, self.kapanis_kodu, self.parcali = onay, pong, kapat_sonra, kapanis_kodu, parcali
        self.baglantilar = []; self.gelen = []; self.kilit = threading.Lock(); self.calis = True
        threading.Thread(target=self._kabul, daemon=True).start()

    @property
    def url(self): return f"ws://127.0.0.1:{self.port}/ws"

    def _kabul(self):
        while self.calis:
            try: conn, _ = self.srv.accept()
            except OSError: return
            threading.Thread(target=self._isle, args=(conn,), daemon=True).start()

    def _isle(self, conn):
        req = b""
        while b"\r\n\r\n" not in req:
            c = conn.recv(4096)
            if not c: return
            req += c
        key = [l.split(b":", 1)[1].strip() for l in req.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key")][0]
        acc = base64.b64encode(hashlib.sha1(key + GUID.encode()).digest())
        conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                     b"Sec-WebSocket-Accept: " + acc + b"\r\n\r\n")
        kilit = threading.Lock()
        with self.kilit: self.baglantilar.append((conn, kilit))
        n = 0
        try:
            while True:
                op, d = read_client_frame(conn)
                if op == 8: return
                if op != 1: continue
                m = json.loads(d); n += 1
                with self.kilit: self.gelen.append(m)
                if m.get("method") == "subscribe" and self.onay:
                    self.gonder(conn, kilit, {"channel": "subscriptionResponse", "data": {"method": "subscribe", "subscription": m["subscription"]}})
                elif m.get("method") == "ping" and self.pong:
                    self.gonder(conn, kilit, {"channel": "pong"})
                if self.kapat_sonra is not None and n >= self.kapat_sonra:
                    with kilit:
                        if self.kapanis_kodu is not None: conn.sendall(frame(8, struct.pack(">H", self.kapanis_kodu) + b"bakim"))
                        conn.shutdown(socket.SHUT_RDWR); conn.close()
                    return
        except (EOFError, OSError):
            return

    def gonder(self, conn, kilit, m):
        b = json.dumps(m).encode()
        with kilit:
            if self.parcali and len(b) > 4:
                conn.sendall(frame(1, b[:3], fin=False) + frame(9, b"pp") + frame(0, b[3:]))
            else:
                conn.sendall(frame(1, b))

    def yay(self, m, hepsi=True):
        with self.kilit: hedef = list(self.baglantilar)
        for conn, kilit in (hedef if hepsi else hedef[-1:]):
            try: self.gonder(conn, kilit, m)
            except OSError: pass

    def kapat(self):
        self.calis = False
        try: self.srv.close()
        except OSError: pass
        with self.kilit:
            for conn, _ in self.baglantilar:
                try: conn.close()
                except OSError: pass


def bekle(kosul, sn=3.0):
    t = time.time()
    while time.time() - t < sn:
        if kosul(): return True
        time.sleep(0.01)
    return False


def bbo(coin, t, bid="100", ask="101"):
    return {"channel": "bbo", "data": {"coin": coin, "time": t, "bbo": [{"px": bid, "sz": "1", "n": 1}, {"px": ask, "sz": "1", "n": 1}]}}


def trades(coin, *tidler, px="100"):
    return {"channel": "trades", "data": [dict(coin=coin, side="B", px=px, sz="1", time=1, hash="0x0", **({"tid": t} if t is not None else {}))
                                          for t in tidler]}


KISA = dict(ping_sn=0.05, pong_sn=0.3, sessiz_sn=2.0, onay_sn=0.5)
KAYNAK_OK = lambda mevcut_baglanti=0: (True, None)


class WSClientG12(unittest.TestCase):
    def setUp(self):
        self.a, self.b = socket.socketpair(); self.c = WSClient(self.a)
    def tearDown(self): self.a.close(); self.b.close()

    def test_kapanis_kodu_ve_neden(self):
        self.b.sendall(frame(8, struct.pack(">H", 1012) + b"restart"))
        with self.assertRaises(WSKapanis) as cm: self.c.recv()
        self.assertEqual((cm.exception.kod, cm.exception.neden), (1012, "restart"))
        self.assertEqual(ab.hata_sinifi(cm.exception), "KAPANIS_1012")
        self.assertEqual(read_client_frame(self.b)[0], 8)          # kapanış yankılandı

    def test_kodsuz_kapanis(self):
        self.b.sendall(frame(8, b""))
        with self.assertRaises(WSKapanis) as cm: self.c.recv()
        self.assertEqual(ab.hata_sinifi(cm.exception), "KAPANIS_KODSUZ")

    def test_eof_ayri_sinif(self):
        self.b.close()
        with self.assertRaises(WSEOF) as cm: self.c.recv()
        self.assertEqual(ab.hata_sinifi(cm.exception), "EOF")

    def test_rfc_pong_kaydedilir(self):
        self.b.sendall(frame(0xA, b"nx") + frame(1, b"x"))
        self.assertEqual(self.c.recv(), "x"); self.assertIsNotNone(self.c.son_rfc_pong)

    def test_eszamanli_yazim_cerceveleri_bozmaz(self):
        N = 200; out = []
        def okur():
            for _ in range(2 * N): out.append(read_client_frame(self.b))
        t = threading.Thread(target=okur); t.start()
        ws = [threading.Thread(target=lambda k=k: [self.c.send_text(json.dumps({"k": k, "i": i, "p": "x" * 300})) for i in range(N)]) for k in (1, 2)]
        [w.start() for w in ws]; [w.join() for w in ws]; t.join(5)
        self.assertEqual(len(out), 2 * N)
        for op, d in out: self.assertEqual(op, 1); json.loads(d)     # her çerçeve bütün ve geçerli


class HataSinifi(unittest.TestCase):
    def test_siniflar(self):
        self.assertEqual(ab.hata_sinifi(socket.gaierror(-2, "x")), "DNS")
        self.assertEqual(ab.hata_sinifi(ssl.SSLCertVerificationError("x")), "TLS_SERTIFIKA")
        self.assertEqual(ab.hata_sinifi(ssl.SSLError("x")), "TLS")
        self.assertEqual(ab.hata_sinifi(ConnectionRefusedError()), "REDDEDILDI")
        self.assertEqual(ab.hata_sinifi(ConnectionResetError()), "SIFIRLANDI")
        self.assertEqual(ab.hata_sinifi(socket.timeout()), "ZAMAN_ASIMI")
        self.assertEqual(ab.hata_sinifi(WSClosed("Handshake başarısız: HTTP/1.1 429 Too Many")), "HTTP_429")
        self.assertEqual(ab.hata_sinifi(WSClosed("WebSocket reddedildi: HTTP 503")), "HTTP_503")     # ws_client'ın gerçek biçimi
        self.assertEqual(ab.hata_sinifi(WSClosed("Handshake başarısız: HTTP")), "HTTP_?")
        self.assertEqual(ab.hata_sinifi(ab.KuyrukTasmasi()), "KUYRUK_TASMASI")
        self.assertEqual(ab.hata_sinifi(OSError()), "AG")
        self.assertEqual(ab.hata_sinifi(RuntimeError()), "DIGER")

    def test_tls_dogrulama_zorunlu(self):
        import inspect
        src = inspect.getsource(WSClient.connect)
        self.assertIn("CERT_REQUIRED", src); self.assertIn("check_hostname = True", src); self.assertNotIn("CERT_NONE", src)


class GeriCekilmeTest(unittest.TestCase):
    def test_jitter_ve_tavan(self):
        g = ab.GeriCekilme(taban=1, tavan=8, rng=random.Random(1), pencere_maks=1000)
        v = [g.sonraki(0) for _ in range(10)]
        self.assertTrue(all(1 <= x <= 8 for x in v)); self.assertGreater(len(set(round(x, 6) for x in v)), 5)

    def test_kararsiz_baglantida_sifirlanmaz(self):
        g = ab.GeriCekilme(taban=1, tavan=300, kararli_sn=120, rng=random.Random(0))
        for _ in range(5): g.sonraki(0)
        g.kapandi(acik_kalma_sn=3, veri_aldi=True); self.assertEqual(g.n, 5)       # bağlandı ama hemen koptu
        g.kapandi(acik_kalma_sn=500, veri_aldi=False); self.assertEqual(g.n, 5)    # veri yok
        g.kapandi(acik_kalma_sn=500, veri_aldi=True); self.assertEqual(g.n, 0)

    def test_firtina_siniri(self):
        g = ab.GeriCekilme(taban=0.001, tavan=0.001, pencere_sn=60, pencere_maks=6, rng=random.Random(0))
        for i in range(6): g.deneme(i)
        self.assertGreaterEqual(g.sonraki(6), 54 - 1e-9)                            # en eski (t=0) pencereden çıkana kadar
        self.assertLess(g.sonraki(61), 1)


class Birlestirme(unittest.TestCase):
    def test_bbo_olay_zamani(self):
        b = ab.AkisBirlestirici("A")
        self.assertIsNotNone(b.kabul("A", bbo("BTC", 10)))
        self.assertIsNone(b.kabul("B", bbo("BTC", 10)))     # tekrar
        self.assertIsNone(b.kabul("B", bbo("BTC", 9)))      # sıra dışı
        self.assertIsNotNone(b.kabul("B", bbo("BTC", 11)))  # yedek daha yeni → kabul
        self.assertIsNone(b.kabul("A", bbo("BTC", None)))   # zamansız reddedilir
        self.assertEqual(b.say["bbo_tekrar"], 1); self.assertEqual(b.say["bbo_sira_disi"], 1); self.assertEqual(b.say["bbo_zamansiz"], 1)

    def test_trade_tid(self):
        b = ab.AkisBirlestirici("A")
        self.assertEqual(len(b.kabul("A", trades("BTC", 1, 2))["data"]), 2)
        r = b.kabul("B", trades("BTC", 2, 3)); self.assertEqual([x["tid"] for x in r["data"]], [3])
        self.assertIsNone(b.kabul("B", trades("BTC", 1)))
        self.assertIsNotNone(b.kabul("A", trades("ETH", 1)))   # coin ayrı anahtar

    def test_kimliksiz_trade_fiyat_esitligiyle_tekillestirilmez(self):
        b = ab.AkisBirlestirici("A")
        self.assertEqual(len(b.kabul("A", trades("BTC", None, None))["data"]), 2)  # aynı fiyat, ikisi de kabul (birincil)
        self.assertIsNone(b.kabul("B", trades("BTC", None)))                         # ikincilden kimliksiz → alınmaz
        self.assertEqual(b.say["kimliksiz_ikincil"], 1)

    def test_pencere_sinirli(self):
        b = ab.AkisBirlestirici("A", pencere=10)
        for i in range(100): b.kabul("A", trades("BTC", i))
        self.assertLessEqual(len(b.tid), 10)


class Kaynak(unittest.TestCase):
    def test_ram_ve_butce(self):
        self.assertEqual(ab.kaynak_kontrol(ram=lambda: None)[1], "RAM_OLCULEMEDI")
        self.assertTrue(ab.kaynak_kontrol(ram=lambda: 100)[1].startswith("BOS_RAM_YETERSIZ"))
        self.assertTrue(ab.kaynak_kontrol(ram=lambda: 400, mevcut_baglanti=1)[0])
        self.assertEqual(ab.kaynak_kontrol(ram=lambda: 400, mevcut_baglanti=7)[1], "IP_BAGLANTI_BUTCESI")

    def test_cift_engellenirse_tek_kalir(self):
        y = ab.AkisYoneticisi("ws://x", ["BTC"], cift=True, kaynak=lambda mevcut_baglanti=0: (False, "BOS_RAM_YETERSIZ(90MB<150MB)"))
        self.assertEqual(y.adlar, ["A"]); self.assertIn("BOS_RAM", y.ozet(0)["cift_engel"])


class Entegrasyon(unittest.TestCase):
    def tearDown(self):
        if getattr(self, "y", None): self.y.kapat()
        if getattr(self, "s", None): self.s.kapat()

    def kur(self, cift=False, pong_sn=0.3, **sahte):
        self.s = SahteHL(**sahte)
        self.y = ab.AkisYoneticisi(self.s.url, ["BTC", "ETH"], cift=cift, kaynak=KAYNAK_OK, baglanti_ayar=dict(KISA, zaman_asimi=5, pong_sn=pong_sn),
                                   geri=lambda: ab.GeriCekilme(taban=0.05, tavan=0.1, rng=random.Random(0)), bbo_taze_sn=1.0)
        return self.s, self.y

    def test_abonelik_onayi_ping_pong_ve_kapsama(self):
        s, y = self.kur(cift=True)
        y.adim(time.monotonic())
        self.assertTrue(bekle(lambda: all(all(v is not None for v in b.abonelik.values()) for b in y.b.values())))
        self.assertEqual(len([m for m in s.gelen if m.get("method") == "subscribe"]), 8)   # 2 bağlantı × 2 coin × 2 kanal
        self.assertEqual(y.karar("BTC"), "WAIT")                                           # BBO yok → fail closed
        s.yay(bbo("BTC", 1)); s.yay(bbo("ETH", 1))
        self.assertTrue(bekle(lambda: all(b.coin_son.get("BTC", {}).get("bbo") and b.coin_son.get("ETH", {}).get("bbo") for b in y.b.values())))
        y.adim(time.monotonic()); self.assertEqual(y.karar("BTC"), "OK")
        self.assertTrue(bekle(lambda: all(b.son_pong for b in y.b.values())))           # ping thread bağımsız çalışıyor
        out = []
        bekle(lambda: out.extend(y.al(timeout=0.05)) or (y.birlestir.say["bbo_tekrar"] >= 2))
        self.assertEqual(sorted(m["data"]["coin"] for _, m, _, _ in out), ["BTC", "ETH"])  # tekrar süzüldü
        self.assertEqual(y.birlestir.say["bbo_tekrar"], 2)

    def test_parcali_cerceve_ve_arada_ping(self):
        s, y = self.kur(parcali=True)
        y.adim(time.monotonic())
        self.assertTrue(bekle(lambda: "A" in y.b and all(v is not None for v in y.b["A"].abonelik.values())))
        s.yay(trades("BTC", 7)); out = []
        self.assertTrue(bekle(lambda: out.extend(y.al(timeout=0.05)) or out))
        self.assertEqual(out[0][1]["data"][0]["tid"], 7)

    def test_onaysiz_abonelik_sagliksiz(self):
        s, y = self.kur(onay=False)
        y.adim(time.monotonic()); time.sleep(0.6)
        ok, neden = y.b["A"].saglik(); self.assertFalse(ok); self.assertEqual(neden, "ABONELIK_ONAYSIZ")

    def test_pong_yoksa_sagliksiz(self):
        s, y = self.kur(pong=False)
        y.adim(time.monotonic())
        self.assertTrue(bekle(lambda: y.b["A"].saglik()[1] == "PONG_YOK", 2))

    def test_kopma_kesinti_wait_ve_yeni_nesil(self):
        s, y = self.kur(kapat_sonra=6, kapanis_kodu=1012)          # 4 abonelik + 2 ping sonra sunucu 1012 ile kapatır
        y.adim(time.monotonic()); n1 = y.b["A"].nesil
        s.yay(bbo("BTC", 1)); bekle(lambda: y.b["A"].coin_son.get("BTC"))
        y.adim(time.monotonic())
        self.assertTrue(bekle(lambda: y.b["A"].hata is not None, 3))
        self.assertEqual(ab.hata_sinifi(y.b["A"].hata), "KAPANIS_1012")
        olay = y.adim(time.monotonic())
        self.assertIn(("baglanti_kapandi", "A", "KAPANIS_1012"), olay)
        self.assertEqual(y.karar("BTC"), "WAIT")
        self.assertTrue(y.kesintiler[-1]["threadler_kapandi"])
        self.assertTrue(bekle(lambda: (y.adim(time.monotonic()), "A" in y.b)[1], 3))
        self.assertNotEqual(y.b["A"].nesil, n1)

    def test_eski_nesil_mesaji_islenmez(self):
        s, y = self.kur()
        y.adim(time.monotonic())
        y.q.put(("A-eski", "A", bbo("BTC", 99), time.time()))
        self.assertEqual(y.al(timeout=0.2), []); self.assertEqual(y.say["eski_nesil"], 1)

    def test_yavas_tuketici_tasma_sessiz_degil(self):
        s = self.s = SahteHL()
        y = self.y = ab.AkisYoneticisi(s.url, ["BTC"], kuyruk=5, kaynak=KAYNAK_OK, baglanti_ayar=dict(KISA, zaman_asimi=5),
                                       geri=lambda: ab.GeriCekilme(taban=5, tavan=5, rng=random.Random(0)))
        y.adim(time.monotonic()); bekle(lambda: all(v is not None for v in y.b["A"].abonelik.values()))
        for i in range(20): s.yay(trades("BTC", i))
        self.assertTrue(bekle(lambda: y.b["A"].hata is not None))
        self.assertEqual(y.b["A"].say["tasma"], 1)
        olay = y.adim(time.monotonic()); self.assertIn(("baglanti_kapandi", "A", "KUYRUK_TASMASI"), olay)
        self.assertEqual(y.kesintiler[-1]["sinif"], "KUYRUK_TASMASI")

    def test_bayat_mesaj_isaretlenir(self):
        s, y = self.kur()
        y.adim(time.monotonic())
        y.q.put((y.b["A"].nesil, "A", bbo("BTC", 5), time.time() - 10))
        out = y.al(timeout=0.2); self.assertTrue(out[0][3]); self.assertEqual(y.say["bayat"], 1)

    def test_cift_birinde_kopma_digeri_kapsar(self):
        s, y = self.kur(cift=True)
        y.adim(time.monotonic())
        bekle(lambda: all(all(v is not None for v in b.abonelik.values()) for b in y.b.values()))
        s.yay(bbo("BTC", 1)); s.yay(bbo("ETH", 1)); bekle(lambda: all(b.coin_son.get("BTC") for b in y.b.values()))
        y.adim(time.monotonic()); self.assertEqual(y.karar("BTC"), "OK")
        y.b["A"].kapat(1.0); y.b["A"].hata = WSEOF("test")       # A düşer
        olay = y.adim(time.monotonic())
        self.assertIn(("baglanti_kapandi", "A", "EOF"), olay)
        self.assertEqual(y.karar("BTC"), "OK")                   # B kapsıyor; kesinti yok
        self.assertFalse(any(o[0] == "kesinti" and o[1] == "BTC" for o in olay))

    def test_iki_akis_da_duserse_wait(self):
        s, y = self.kur(cift=True)
        y.adim(time.monotonic())
        bekle(lambda: all(all(v is not None for v in b.abonelik.values()) for b in y.b.values()))
        s.yay(bbo("BTC", 1)); bekle(lambda: all(b.coin_son.get("BTC") for b in y.b.values()))
        y.adim(time.monotonic()); self.assertEqual(y.karar("BTC"), "OK")
        for b in list(y.b.values()): b.kapat(1.0); b.hata = WSEOF("test")
        y.sonraki = {k: time.monotonic() + 60 for k in y.sonraki}; y.geri = {k: ab.GeriCekilme(taban=60, tavan=60) for k in y.geri}
        olay = y.adim(time.monotonic())
        self.assertIn("kesinti", [o[0] for o in olay if o[1] == "BTC"])
        self.assertEqual(y.karar("BTC"), "WAIT")

    def test_bbo_bayatlarsa_kesinti(self):
        s, y = self.kur(pong_sn=5)
        y.adim(time.monotonic()); bekle(lambda: all(v is not None for v in y.b["A"].abonelik.values()))
        s.yay(bbo("BTC", 1)); bekle(lambda: y.b["A"].coin_son.get("BTC")); y.adim(time.monotonic())
        self.assertEqual(y.karar("BTC"), "OK")
        olay = y.adim(time.monotonic() + 1.5)
        self.assertIn(("kesinti", "BTC", "BBO_BAYAT"), olay); self.assertEqual(y.karar("BTC"), "WAIT")

    def test_baglanamayinca_siniflanir_ve_geri_cekilir(self):
        p = socket.socket(); p.bind(("127.0.0.1", 0)); port = p.getsockname()[1]; p.close()
        y = self.y = ab.AkisYoneticisi(f"ws://127.0.0.1:{port}/ws", ["BTC"], kaynak=KAYNAK_OK,
                                       geri=lambda: ab.GeriCekilme(taban=10, tavan=10, rng=random.Random(0)))
        y.adim(100.0); self.assertEqual(y.kesintiler[-1]["sinif"], "REDDEDILDI")
        y.adim(101.0); self.assertEqual(y.say["baglanti_denemesi"], 1)          # geri çekilme sürüyor
        self.assertEqual(y.karar("BTC"), "WAIT")


URETIM_SCALP_TAKIP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uretim_referans", "scalp_takip.py")
URETIM_SCALP_TAKIP_SHA256 = "2ac44050773a977f9e1f988dd11ee82fad7a8a57deb68866e288c26e8aec1ca9"   # V26 kurtarılan üretim kaynağı


def _uretim_scalp_takip():
    """V28: akış modu olan GERÇEK üretim scalp_takip. Önce depo modülü (akış fonksiyonları varsa), yoksa bayt-özdeş üretim referansı
    (uretim_referans/scalp_takip.py, SHA256 sabit). Hiçbiri yoksa None → sınıf görünür biçimde BLOCKED atlanır."""
    try:
        import scalp_takip as T
        if hasattr(T, "akis_adimi") and hasattr(T, "akis_mesajlari"): return T
    except Exception:
        pass
    if not os.path.exists(URETIM_SCALP_TAKIP): return None
    import hashlib, importlib.util
    with open(URETIM_SCALP_TAKIP, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != URETIM_SCALP_TAKIP_SHA256: return None
    spec = importlib.util.spec_from_file_location("uretim_scalp_takip", URETIM_SCALP_TAKIP)
    T = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(T)
    except Exception:
        return None
    return T


_URETIM_T = _uretim_scalp_takip()


class UretimReferansButunlugu(unittest.TestCase):
    def test_referans_varsa_hash_sabit(self):
        """Hash uyuşmazlığı (değiştirilmiş referans) 'kaynak yok' atlamasına karışmasın: dosya varsa hash tutmak ZORUNDA."""
        if not os.path.exists(URETIM_SCALP_TAKIP): self.skipTest("BLOCKED (V28): uretim_referans/scalp_takip.py yok")
        import hashlib
        with open(URETIM_SCALP_TAKIP, "rb") as f: self.assertEqual(hashlib.sha256(f.read()).hexdigest(), URETIM_SCALP_TAKIP_SHA256)


@unittest.skipUnless(_URETIM_T is not None,
                     "BLOCKED (V28): üretim scalp_takip akış modu kaynağı (akis_adimi/akis_mesajlari) yok ya da "
                     "uretim_referans/scalp_takip.py SHA256 eşleşmiyor; kaynak gelmeden bu sınıf koşturulamaz")
class ScalpTakipEntegrasyon(unittest.TestCase):
    """scalp_takip akış modu: kesinti coin başına, iki akış da düşerse WAIT, bayat BBO fiyat olarak kullanılmaz, geçersiz mod başlamaz."""

    class SahteServis:
        """V28: üretim scalp_takip.Servis arayüzü (saat, saat_ok, coin, mesaj(isleme=)); motor/DB yok, emir yok."""
        def __init__(self):
            self.uygun = ["BTC", "ETH"]; self.kesilen = []; self.baglandi_n = 0; self.mesajlar = []; self.coin = {}
            self.m = type("M", (), {"akis_kesildi": lambda _s, c, now=None: self.kesilen.append(c)})()
        def saat(self): return time.time()
        def saat_ok(self): return True
        def baglandi(self, now): self.baglandi_n += 1
        def mesaj(self, m, t, *, isleme=None): self.mesajlar.append(m)

    def setUp(self):
        self.T = T = _URETIM_T
        self.s = SahteHL(); self.sv = self.SahteServis()
        self.y = ab.AkisYoneticisi(self.s.url, ["BTC", "ETH"], kaynak=KAYNAK_OK, baglanti_ayar=dict(KISA, zaman_asimi=5, pong_sn=5),
                                   geri=lambda: ab.GeriCekilme(taban=30, tavan=30, rng=random.Random(0)), bbo_taze_sn=1.0)

    def tearDown(self): self.y.kapat(); self.s.kapat()

    def test_ilk_baglanti_mumlari_kurar_kesinti_coin_basina(self):
        T, y, sv = self.T, self.y, self.sv
        T.akis_adimi(sv, y, time.time()); self.assertEqual(sv.baglandi_n, 1)
        bekle(lambda: all(v is not None for v in y.b["A"].abonelik.values()))
        self.s.yay(bbo("BTC", 1)); self.s.yay(bbo("ETH", 1)); bekle(lambda: len(y.b["A"].coin_son) == 2)
        T.akis_adimi(sv, y, time.time()); self.assertEqual(sv.kesilen, [])
        time.sleep(0.3); self.s.yay(bbo("ETH", 2))
        self.assertTrue(bekle(lambda: y.b["A"].coin_son["ETH"]["bbo"] > y.b["A"].coin_son["BTC"]["bbo"] + 0.2))
        olay = T.akis_adimi(sv, y, time.time(), y.b["A"].coin_son["BTC"]["bbo"] + 1.01)     # yalnız BTC bayat (monotonik)
        self.assertIn(("kesinti", "BTC", "BBO_BAYAT"), olay); self.assertEqual(sv.kesilen, ["BTC"])

    def test_tum_baglantilar_duserse_tum_coinler_kesinti(self):
        T, y, sv = self.T, self.y, self.sv
        T.akis_adimi(sv, y, time.time()); y.b["A"].kapat(1.0); y.b["A"].hata = WSEOF("t")
        T.akis_adimi(sv, y, time.time())
        self.assertEqual(sorted(set(sv.kesilen)), ["BTC", "ETH"]); self.assertEqual(y.karar("BTC"), "WAIT")

    def test_bayat_bbo_fiyat_olarak_kullanilmaz(self):
        T, y, sv = self.T, self.y, self.sv
        T.akis_adimi(sv, y, time.time()); n = y.b["A"].nesil
        y.q.put((n, "A", bbo("BTC", 5), time.time() - 10)); y.q.put((n, "A", trades("BTC", 1), time.time() - 10))
        T.akis_mesajlari(sv, y, timeout=0.2)
        self.assertEqual([m["channel"] for m in sv.mesajlar], ["trades"])

    def test_gecersiz_mod_baslamaz(self):
        with unittest.mock.patch.dict(os.environ, {"SCALP_AKIS_MODU": "turbo"}):
            with self.assertRaises(SystemExit) as cm: self.T.main([])
        self.assertEqual(cm.exception.code, 2)

    def test_varsayilan_mod_eski(self):
        import inspect
        self.assertIn('os.environ.get("SCALP_AKIS_MODU", "eski")', inspect.getsource(self.T.main))



class G121(unittest.TestCase):
    """G12.1: monotonik süreler, giden mesaj hız sınırı, üretim ws_scalp_safe korumaları, kuyruk zaman aşımı, boşluk."""

    def test_ws_scalp_safe_keepalive_ve_kilit_korunur(self):
        s = SahteHL(); ws = WSClient.connect(s.url, timeout=5)
        try:
            self.assertEqual(ws.sock.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE), 1)
            if hasattr(socket, "TCP_KEEPIDLE"): self.assertEqual(ws.sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPIDLE), 30)
            self.assertIsInstance(ws._send_lock, type(threading.RLock()))
        finally: ws.close(); s.kapat()

    def test_kapanis_mesaji_uretim_bicimiyle_ayni(self):
        e = WSKapanis(1001, "x"); self.assertIsInstance(e, WSClosed); self.assertEqual(str(e), "Sunucu bağlantıyı kapattı; kod=1001")

    def test_duvar_saati_sicramasi_baglantiyi_dusurmez(self):
        s = SahteHL(); duvar = [time.time()]
        y = ab.AkisYoneticisi(s.url, ["BTC"], kaynak=KAYNAK_OK, saat=lambda: duvar[0], mono=time.monotonic,
                              baglanti_ayar=dict(KISA, zaman_asimi=5), bbo_taze_sn=5.0)
        try:
            y.adim(); self.assertTrue(bekle(lambda: all(v is not None for v in y.b["A"].abonelik.values())))
            s.yay(bbo("BTC", 1)); self.assertTrue(bekle(lambda: y.b["A"].coin_son.get("BTC")))
            y.adim(); self.assertEqual(y.karar("BTC"), "OK")
            duvar[0] += 3600                                   # NTP / elle saat sıçraması (+1 saat)
            olay = y.adim(); self.assertEqual(y.karar("BTC"), "OK"); self.assertEqual(olay, [])
            self.assertEqual(y.b["A"].saglik(), (True, None))
            duvar[0] -= 7200                                   # geri sıçrama
            y.adim(); self.assertEqual(y.karar("BTC"), "OK")
        finally: y.kapat(); s.kapat()

    def test_jeton_kovasi_dakika_siniri(self):
        t = [0.0]; k = ab.JetonKovasi(60, mono=lambda: t[0])
        self.assertEqual(sum(k.al() for _ in range(100)), 60); self.assertEqual(k.reddedilen, 40)
        t[0] += 1.0; self.assertTrue(k.al()); self.assertFalse(k.al())       # saniyede 1 jeton dolar
        t[0] += 1000; self.assertEqual(sum(k.al() for _ in range(100)), 60)  # kapasiteyi aşmaz

    def test_abonelik_butcesi_yoksa_hiz_siniri(self):
        s = SahteHL()
        y = ab.AkisYoneticisi(s.url, ["BTC", "ETH", "SOL"], kaynak=KAYNAK_OK, giden_dk=3,
                              baglanti_ayar=dict(KISA, zaman_asimi=5))
        try:
            ab.ABONE_BEKLE_SN, eski = 0.2, ab.ABONE_BEKLE_SN
            try: y.adim()
            finally: ab.ABONE_BEKLE_SN = eski
            self.assertNotIn("A", y.b)
            self.assertEqual(y.kesintiler[-1]["sinif"], "HIZ_SINIRI"); self.assertEqual(y.karar("BTC"), "WAIT")
            self.assertLessEqual(len([m for m in s.gelen if m.get("method") == "subscribe"]), 3)
        finally: y.kapat(); s.kapat()

    def test_kuyruk_zaman_asimi_uretimdeki_gibi_bekler_sonra_tasar(self):
        s = SahteHL()
        y = ab.AkisYoneticisi(s.url, ["BTC"], kaynak=KAYNAK_OK, kuyruk=1,
                              baglanti_ayar=dict(KISA, zaman_asimi=5, kuyruk_bekle_sn=0.3))
        try:
            y.adim(); bekle(lambda: all(v is not None for v in y.b["A"].abonelik.values()))
            s.yay(bbo("BTC", 1)); s.yay(bbo("BTC", 2)); t0 = time.monotonic()
            self.assertTrue(bekle(lambda: y.b["A"].say["tasma"] == 1, 3)); self.assertGreaterEqual(time.monotonic() - t0, 0.25)
            self.assertIn(("baglanti_kapandi", "A", "KUYRUK_TASMASI"), y.adim())
        finally: y.kapat(); s.kapat()

    def test_bosluk_sonrasi_kapsama_yeni_bbo_olmadan_donmez(self):
        s = SahteHL()
        y = ab.AkisYoneticisi(s.url, ["BTC"], kaynak=KAYNAK_OK, baglanti_ayar=dict(KISA, zaman_asimi=5, pong_sn=30, sessiz_sn=30),
                              bbo_taze_sn=0.3)
        try:
            y.adim(); bekle(lambda: all(v is not None for v in y.b["A"].abonelik.values()))
            s.yay(bbo("BTC", 1)); bekle(lambda: y.b["A"].coin_son.get("BTC")); y.adim(); self.assertEqual(y.karar("BTC"), "OK")
            time.sleep(0.4); olay = y.adim(); self.assertIn(("kesinti", "BTC", "BBO_BAYAT"), olay)
            s.yay(trades("BTC", 7)); time.sleep(0.05); y.adim(); self.assertEqual(y.karar("BTC"), "WAIT")   # trade BBO devamlılığı değil
            s.yay(bbo("BTC", 2)); bekle(lambda: time.monotonic() - y.b["A"].coin_son["BTC"]["bbo"] < 0.2)
            self.assertIn(("kapsama", "BTC", None), y.adim())
        finally: y.kapat(); s.kapat()


if __name__ == "__main__":
    unittest.main()
