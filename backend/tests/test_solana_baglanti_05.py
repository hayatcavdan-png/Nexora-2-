"""CONNECTION 05: SQLite kilidi, Helius kota, yoklama adilliği, WS kesinti kaydı (izole; ağ ve üretim yok)."""
import os, sys, sqlite3, tempfile, threading, time, unittest
from unittest.mock import Mock, patch
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nexora.core import Paper
from nexora.live_tracker import LiveTracker, QUARANTINE_AFTER, POLL_TX_BUTCE, BAYAT_SN
from nexora.rpc_kota import KotaYoneticisi, KotaBekliyor, SOGUMA_UST_SN
from nexora.helius_client import HeliusClient, HeliusRPCError
from tests.test_tracker import swap_tx

URL = "https://mainnet.helius-rpc.com/?api-key=test"


class Saat:
    def __init__(self, t=1000.0): self.t = t
    def __call__(self): return self.t
    def uyu(self, s): self.t += s


class Istemci:
    """getSignaturesForAddress (blockTime'lı) + getTransaction; çağrı sayar; isteğe bağlı kota hatası."""
    def __init__(self):
        self.sigs, self.txs, self.bt, self.cagri = {}, {}, {}, []
        self.kota_hata_cuzdan = set()
        self._k = threading.Lock()
    def call(self, method, params):
        with self._k: self.cagri.append((method, params[0]))
        if method == "getSignaturesForAddress":
            w = params[0]
            if w in self.kota_hata_cuzdan:
                e = HeliusRPCError("Helius HTTP hatası: 429"); e.kota = True; raise e
            until, before, out = params[1].get("until"), params[1].get("before"), []
            liste = list(self.sigs.get(w, []))
            if before in liste: liste = liste[liste.index(before) + 1:]
            for s in liste:
                if s == until: break
                out.append({"signature": s, "err": None, "blockTime": self.bt.get(s)})
                if len(out) >= params[1]["limit"]: break
            return out
        if method == "getTransaction":
            time.sleep(0.001)
            return self.txs.get(params[0])
        return None
    def tx_sayisi(self, sig=None):
        return sum(1 for m, p in self.cagri if m == "getTransaction" and (sig is None or p == sig))


class SQLiteKilit(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = os.path.join(self.d, "t.db")
        self.c, self.saat = Istemci(), Saat(1005)
        self.tr = LiveTracker(self.c, Paper(), self.db, ["A", "B"], clock=self.saat, sleep=lambda s: None)

    def test_wal_kipi_acik(self):
        self.assertEqual(sqlite3.connect(self.db).execute("PRAGMA journal_mode").fetchone()[0], "wal")

    def test_okuyucu_yazari_bloke_etmez(self):
        self.c.sigs["A"] = ["o"]; self.tr.poll_all()
        ro = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        ro.execute("BEGIN"); ro.execute("SELECT COUNT(*) FROM tracker_signals").fetchone()   # SHARED tutuluyor
        self.c.sigs["A"] = ["n", "o"]; self.c.txs["n"] = swap_tx("n", "A")
        t0 = time.monotonic(); rep = self.tr.poll_all(); dt = time.monotonic() - t0
        ro.rollback(); ro.close()
        self.assertEqual(rep["A"], 1); self.assertLess(dt, 2.0)

    def test_yazma_kilidi_servisi_dusurmez_ve_karantina_saymaz(self):
        self.c.sigs["A"] = ["o"]; self.c.sigs["B"] = ["p"]; self.tr.poll_all()
        self.tr.db.execute("PRAGMA busy_timeout=50")
        dis = sqlite3.connect(self.db, timeout=0.05); dis.execute("BEGIN IMMEDIATE")        # başka süreç yazıyor
        self.c.sigs["A"] = ["n", "o"]; self.c.txs["n"] = swap_tx("n", "A")
        for _ in range(QUARANTINE_AFTER + 2):
            rep = self.tr.poll_all()                                                         # istisna yok
            self.assertEqual(rep["A"], "db_mesgul")
        dis.rollback(); dis.close()
        st = {s["wallet"]: s for s in self.tr.status()}
        self.assertEqual(st["A"]["quarantined"], 0); self.assertEqual(st["A"]["errors"], 0)
        self.assertGreater(self.tr.sayac["db_mesgul"], 0)
        self.assertEqual(self.tr.poll_all()["A"], 1)                                         # kilit kalkınca toparlanır
        self.assertEqual(len(self.tr.signals()), 1)

    def test_hata_kaydi_da_yazilamazsa_cokmez(self):
        self.c.sigs["A"] = ["o"]; self.tr.poll_all()
        orj = self.tr.poll_wallet
        def bozuk(w): raise RuntimeError("ağ")
        self.tr.poll_wallet = bozuk
        self.tr.db.execute("PRAGMA busy_timeout=50")
        dis = sqlite3.connect(self.db, timeout=0.05); dis.execute("BEGIN IMMEDIATE")
        rep = self.tr.poll_all()
        dis.rollback(); dis.close(); self.tr.poll_wallet = orj
        self.assertEqual(set(rep.values()), {"hata"})


class Kota(unittest.TestCase):
    def test_oncelik_rezervi(self):
        s = Saat(); k = KotaYoneticisi(rps=10, saat=s, uyu=s.uyu, bekle_sn=dict(normal=0, arka=0, tarama=0))
        for _ in range(5): k.al("tarama")                           # kovanın yarısı
        with self.assertRaises(KotaBekliyor): k.al("tarama")        # tarama rezerve dokunamaz
        k.al("arka"); k.al("arka")                                  # arka %30'a kadar
        with self.assertRaises(KotaBekliyor): k.al("arka")
        k.al("normal"); k.al("normal"); k.al("canli")               # canlı son jetonu da kullanır

    def test_429_ortak_soguma_retry_after_ve_jitter(self):
        s = Saat(); k = KotaYoneticisi(rps=10, saat=s, uyu=s.uyu, rastgele=lambda: 0.0)
        self.assertAlmostEqual(k.hiz_siniri(None), 1.0)             # taban 2 sn * (0.5 + 0.5*0)
        self.assertAlmostEqual(k.hiz_siniri("7"), 7.0)              # Retry-After uyulur
        with self.assertRaises(KotaBekliyor): k.al("normal")        # soğumada kimse göndermez
        self.assertLessEqual(k.hiz_siniri("9999"), SOGUMA_UST_SN)   # üst sınır
        k2 = KotaYoneticisi(rps=10, saat=s, rastgele=lambda: 1.0)
        for _ in range(12): son = k2.hiz_siniri(None)
        self.assertEqual(son, SOGUMA_UST_SN)                        # üstel büyür ama sınırlı

    def test_arka_hizini_ayarlar_soguma_beklemez(self):
        s = Saat(); k = KotaYoneticisi(rps=10, saat=s, uyu=s.uyu, rastgele=lambda: 0.0)
        for _ in range(40): k.al("arka")                               # 40 istek ~rps hızında (beklemeli) geçer
        self.assertGreaterEqual(s.t - 1000, (40 - 7) / 10 - 0.01)      # kova dolu başlar, sonra 10/sn
        k.hiz_siniri("30"); t0 = s.t
        with self.assertRaises(KotaBekliyor): k.al("arka")
        self.assertEqual(s.t, t0)                                      # soğumada beklemeden vazgeçti

    def test_canli_kisa_bekler(self):
        s = Saat(); k = KotaYoneticisi(rps=10, saat=s, uyu=s.uyu, canli_bekle_sn=3, rastgele=lambda: 0.0)
        k.hiz_siniri("2")
        k.al("canli"); self.assertGreaterEqual(s.t, 1002.0)          # soğuma bitince geçti
        k.hiz_siniri("10")
        with self.assertRaises(KotaBekliyor): k.al("canli")          # 3 sn'den uzun beklemez

    def test_surecler_arasi_paylasimli_durum(self):
        yol = os.path.join(tempfile.mkdtemp(), "kota.json"); s = Saat()
        a = KotaYoneticisi(rps=4, durum_dosyasi=yol, saat=s, uyu=s.uyu, bekle_sn=dict(normal=0))
        b = KotaYoneticisi(rps=4, durum_dosyasi=yol, saat=s, uyu=s.uyu, bekle_sn=dict(normal=0))
        for i in range(4): (a if i % 2 else b).al("canli")
        with self.assertRaises(KotaBekliyor): a.al("normal")          # b'nin harcadığı a'da da yok
        a.hiz_siniri("5")
        with self.assertRaises(KotaBekliyor): b.al("normal")          # a'nın 429'u b'yi de durdurur
        with open(yol, "w") as f: f.write("bozuk")
        b.al("canli")                                                 # bozuk durum dosyası çökertmez

    @patch("nexora.helius_client.time.sleep")
    @patch("nexora.helius_client.requests.Session.post")
    def test_istemci_429_kontrolsuz_tekrar_yok(self, post, sleep):
        post.return_value = Mock(status_code=429, headers={"Retry-After": "5"})
        s = Saat(); k = KotaYoneticisi(rps=10, saat=s, uyu=s.uyu, rastgele=lambda: 0.0)
        c = HeliusClient(rpc_url=URL, max_retries=2, kota=k)
        with c.oncelik("arka"):
            with self.assertRaises(KotaBekliyor): c.call("getHealth")
        self.assertEqual(post.call_count, 1)                          # ilk 429 sonrası ikinci istek GÖNDERİLMEDİ
        for _ in range(50):
            with self.assertRaises(KotaBekliyor): c.call("getSlot")
        self.assertEqual(post.call_count, 1)                          # soğumada sıfır istek
        sleep.assert_not_called()                                     # yerel uyku yok
        s.t += 6
        ok = Mock(status_code=200); ok.json.return_value = {"jsonrpc": "2.0", "id": 52, "result": 1}
        post.return_value = ok
        self.assertEqual(c.call("getSlot"), 1)

    @patch("nexora.helius_client.requests.Session.post")
    def test_son_429_kota_hatasi_olarak_isaretli(self, post):
        post.return_value = Mock(status_code=429, headers={})
        s = Saat(); k = KotaYoneticisi(rps=10, saat=s, uyu=s.uyu, canli_bekle_sn=100, rastgele=lambda: 0.0)
        c = HeliusClient(rpc_url=URL, max_retries=1, kota=k)
        with c.oncelik("canli"):
            with self.assertRaises(HeliusRPCError) as cm: c.call("getHealth")
        self.assertTrue(cm.exception.kota); self.assertEqual(post.call_count, 2)


class Yoklama(unittest.TestCase):
    def setUp(self):
        self.c, self.saat = Istemci(), Saat(10_000)
        self.tr = LiveTracker(self.c, Paper(), ":memory:", ["A", "B", "C"], clock=self.saat, sleep=lambda s: None)
        for w in "ABC": self.c.sigs[w] = [w + "0"]
        self.tr.poll_all()

    def _yeni(self, w, n, yas):
        yeni = [f"{w}{i}" for i in range(n, 0, -1)]
        for s in yeni:
            self.c.txs[s] = swap_tx(s, w, t=int(self.saat.t - yas)); self.c.bt[s] = int(self.saat.t - yas)
        self.c.sigs[w] = yeni + self.c.sigs[w]
        return yeni

    def test_bayat_imza_rpc_harcamaz_sinyal_uretmez(self):
        self._yeni("A", 5, yas=BAYAT_SN + 3000)
        rep = self.tr.poll_all()
        self.assertEqual(rep["A"], 0); self.assertEqual(self.c.tx_sayisi(), 0)
        self.assertEqual(self.tr.db.execute("SELECT COUNT(*) FROM tracker_bayat").fetchone()[0], 5)
        self.assertEqual(self.tr.signals(), [])
        self.assertEqual(self.tr.poll_all()["A"], 0)                  # işaret ilerledi, tekrar yok

    def test_birikmis_cuzdan_digerlerini_geciktirmez(self):
        self._yeni("A", 20, yas=5); self._yeni("B", 1, yas=5)
        rep = self.tr.poll_all()
        self.assertEqual(rep["A"], POLL_TX_BUTCE); self.assertEqual(rep["B"], 1)
        self.assertEqual(self.c.tx_sayisi(), POLL_TX_BUTCE + 1)
        toplam = rep["A"]
        for _ in range(5): toplam += self.tr.poll_all().get("A", 0)
        self.assertEqual(toplam, 20)                                  # kayıp yok
        sig = [r[0] for r in self.tr.db.execute("SELECT sig FROM tracker_signals WHERE wallet='A'")]
        self.assertEqual(len(sig), len(set(sig)))                     # çift sinyal yok

    def test_kota_hatasi_karantina_saymaz_ve_tur_doner(self):
        self.c.kota_hata_cuzdan.add("A")
        for _ in range(QUARANTINE_AFTER + 3):
            rep = self.tr.poll_all()
        st = {s["wallet"]: s for s in self.tr.status()}
        self.assertEqual(st["A"]["errors"], 0); self.assertEqual(st["A"]["quarantined"], 0)
        self.assertIn("kota", rep.values())
        goruldu = set()
        self.c.kota_hata_cuzdan.clear()
        for _ in range(3): goruldu |= {w for w, v in self.tr.poll_all().items() if isinstance(v, int)}
        self.assertEqual(goruldu, {"A", "B", "C"})

    def test_min_aralik_rpc_tasarrufu(self):
        n0 = len(self.c.cagri)
        self.tr.poll_all(min_aralik=120)
        self.assertEqual(len(self.c.cagri), n0)                       # az önce yoklandı: istek yok
        self.saat.t += 121
        self.tr.poll_all(min_aralik=120)
        self.assertEqual(len(self.c.cagri), n0 + 3)

    def test_ayni_imza_eszamanli_tek_rpc(self):
        s = self._yeni("A", 1, yas=1)[0]
        bariyer = threading.Barrier(8)
        sonuc = []
        def is_():
            bariyer.wait(); sonuc.append(self.tr.handle_signature("A", s, source="ws"))
        ts = [threading.Thread(target=is_) for _ in range(8)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(sum(1 for r in sonuc if r), 1)
        self.assertEqual(self.c.tx_sayisi(s), 1)


class YukTesti(unittest.TestCase):
    def test_eszamanli_ws_yoklama_okuyucu_yazici(self):
        d = tempfile.mkdtemp(); db = os.path.join(d, "t.db")
        c, saat = Istemci(), Saat(50_000)
        cuz = [f"W{i}" for i in range(12)]
        tr = LiveTracker(c, Paper(), db, cuz, clock=saat, sleep=time.sleep)
        for w in cuz: c.sigs[w] = [w + "_0"]
        tr.poll_all()
        hatalar, dur = [], threading.Event()
        def uret():
            for k in range(1, 26):
                for w in cuz:
                    s = f"{w}_{k}"; c.txs[s] = swap_tx(s, w, t=int(saat.t) - 1); c.bt[s] = int(saat.t) - 1
                    c.sigs[w] = [s] + c.sigs[w]
                time.sleep(0.01)
        def ws():
            try:
                while not dur.is_set():
                    for w in cuz:
                        tr.handle_signature(w, c.sigs[w][0], source="ws")
            except Exception as e: hatalar.append(("ws", repr(e)))
        def yokla():
            try:
                while not dur.is_set(): tr.poll_all()
            except Exception as e: hatalar.append(("poll", repr(e)))
        def okuyucu():
            try:
                while not dur.is_set():
                    r = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=5)
                    r.execute("BEGIN"); r.execute("SELECT COUNT(*), MAX(ts) FROM tracker_signals").fetchone()
                    time.sleep(0.02); r.rollback(); r.close()
            except Exception as e: hatalar.append(("okuyucu", repr(e)))
        def yazici():                                                 # başka süreç kısa yazma işlemleri
            try:
                while not dur.is_set():
                    w = sqlite3.connect(db, timeout=5)
                    w.execute("BEGIN IMMEDIATE"); w.execute("CREATE TABLE IF NOT EXISTS dis(x)")
                    w.execute("INSERT INTO dis VALUES(1)"); time.sleep(0.01); w.commit(); w.close()
            except Exception as e: hatalar.append(("yazici", repr(e)))
        isler = [threading.Thread(target=f) for f in (ws, ws, yokla, okuyucu, okuyucu, yazici)]
        [t.start() for t in isler]
        uret(); time.sleep(0.5); dur.set(); [t.join(10) for t in isler]
        for _ in range(5): tr.poll_all()
        self.assertEqual(hatalar, [])
        cift = tr.db.execute("SELECT wallet, sig, COUNT(*) FROM tracker_signals GROUP BY 1, 2 HAVING COUNT(*) > 1").fetchall()
        self.assertEqual(cift, [])                                    # çift sinyal yok
        self.assertEqual(tr.db.execute("SELECT COUNT(*) FROM tracker_signals").fetchone()[0], 12 * 25)   # kayıp yok


class WSKesinti(unittest.TestCase):
    def test_kesinti_suresi_ve_nedeni_kaydedilir(self):
        from nexora.ws_listener import WSListener
        from nexora.ws_client import WSClosed
        s = Saat(); sira = iter([WSClosed("HTTP 429"), OSError("ağ")])
        class Dur:
            n = 0
            def is_set(self): return Dur.n >= 3
            def wait(self, d): s.uyu(d); Dur.n += 1
        class WS:
            def send_text(self, t): pass
            def recv(self): Dur.n = 3; raise WSClosed("son")
            def close(self): pass
        def baglan(url, timeout):
            try: raise next(sira)
            except StopIteration: return WS()
        l = WSListener("wss://x", ["W"], lambda w, sg: None, connect=baglan, log=lambda m: None, saat=s)
        l.run_forever(Dur())
        self.assertEqual(len(l.kesintiler), 1)
        k = l.kesintiler[0]
        self.assertIn("429", k["neden"]); self.assertGreater(k["sure_s"], 59)

    def test_sessiz_baglanti_yeniden_baglanir(self):
        import socket
        from nexora.ws_listener import WSListener
        from nexora.ws_client import WSClosed
        s = Saat()
        class WS:
            ilk = True
            def send_text(self, t): pass
            def recv(self):
                if WS.ilk: WS.ilk = False; return '{"jsonrpc": "2.0", "id": 1, "result": 7}'
                s.uyu(30); raise socket.timeout()
            def ping(self): pass
            def close(self): pass
        l = WSListener("wss://x", ["W"], lambda w, sg: None, connect=lambda u, timeout: WS(), log=lambda m: None,
                       sessiz_sn=120, saat=s)
        with self.assertRaises(WSClosed): l.run_once()


if __name__ == "__main__":
    unittest.main()
