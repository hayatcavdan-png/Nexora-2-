"""CONNECTION 05 — üretim hazırlığı: işleme ortasında çökme, başarısız RPC'nin güvenli yeniden değerlendirilmesi,
WS kopunca yoklama kurtarması, eski kodun yeni şemayla uyumu, çok süreçli okuma/yazma stresi (izole; ağ yok)."""
import importlib.util, os, sqlite3, subprocess, sys, tempfile, textwrap, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nexora.core import Paper
from nexora.live_tracker import LiveTracker, BAYAT_SN, YENIDEN_UST
from nexora.helius_client import HeliusRPCError
from tests.test_tracker import swap_tx
from tests.test_solana_baglanti_05 import Saat, Istemci

W = "CuzdanA1111111111111111111111111111111111"


class Karar:
    """decide() taklidi: karar_izi'ne yazar (gerçek Decider gibi finally'de), istenirse sonra/önce 'çöker'."""
    def __init__(self, paper, cok=None):
        self.paper, self.cok, self.cagri = paper, cok, []
    def decide(self, event_id, wallet, token, side, age, kaynak_oran=None):
        self.cagri.append(event_id)
        if self.cok == "once": raise RuntimeError("çökme (karar öncesi)")
        self.paper.karar_izi_yaz(event_id, wallet, token, side, age, "REDDEDILDI", "test", [])
        if self.cok == "sonra": raise RuntimeError("çökme (karar sonrası, sinyal yazılmadan)")
        return dict(decision="REDDEDILDI", reason="test")


def rpc_hata(kod=-32004):
    e = HeliusRPCError(f"RPC {kod}"); e.rpc_code = kod; return e


def kota_hata():
    e = HeliusRPCError("Helius HTTP hatası: 429"); e.kota = True; return e


class Ortam(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = os.path.join(self.d, "t.db")
        self.saat, self.c, self.p = Saat(1005), Istemci(), Paper()
        self.c.txs["s1"] = swap_tx("s1", W, t=1000)

    def yeni(self, karar=None):
        tr = LiveTracker(self.c, self.p, self.db, [W], clock=self.saat, sleep=lambda s: None, decider=karar)
        tr._rate_ok = lambda w: True
        return tr

    def say(self, tablo, kosul="1=1"):
        return sqlite3.connect(self.db).execute(f"SELECT COUNT(*) FROM {tablo} WHERE {kosul}").fetchone()[0]


class CokmeGuvenligi(Ortam):
    def test_karar_sonrasi_cokme_kurtarilir_karar_yinelenmez(self):
        k = Karar(self.p, cok="sonra"); tr = self.yeni(k)
        with self.assertRaises(RuntimeError): tr.handle_signature(W, "s1", retries=1)
        self.assertEqual((self.say("tracker_signals"), self.say("tracker_bekleyen")), (0, 1))
        tr2 = self.yeni(Karar(self.p))                      # yeniden başlatma
        self.assertEqual(tr2.kurtarma, dict(karardan=1, yeniden=0))
        self.assertEqual(self.say("tracker_signals", "source='kurtarma' AND decision='REDDEDILDI'"), 1)
        self.assertEqual(self.say("tracker_bekleyen"), 0)
        self.assertIsNone(tr2.handle_signature(W, "s1"))     # görüldü: ikinci karar/sinyal yok
        self.assertEqual(self.say("tracker_signals"), 1)

    def test_karar_oncesi_cokme_yeniden_islenir_tek_sinyal(self):
        tr = self.yeni(Karar(self.p, cok="once"))
        with self.assertRaises(RuntimeError): tr.handle_signature(W, "s1", retries=1)
        k2 = Karar(self.p); tr2 = self.yeni(k2)
        self.assertEqual(tr2.kurtarma, dict(karardan=0, yeniden=1))
        self.assertEqual(self.say("tracker_failed", "error='yarida_kesildi'"), 1)
        self.assertEqual(self.say("tracker_seen"), 0)
        self.assertEqual(tr2.yeniden_degerlendir()["basarili"], 1)
        self.assertEqual((self.say("tracker_signals"), self.say("tracker_failed"), len(k2.cagri)), (1, 0, 1))
        self.assertEqual(tr2.yeniden_degerlendir()["denendi"], 0)    # tekrar yok
        self.assertEqual(self.say("tracker_signals"), 1)

    def test_swap_olmayan_islem_bekleyen_birakmaz(self):
        self.c.txs["s2"] = dict(swap_tx("s2", W, t=1000), meta=dict(err=None, fee=5000, logMessages=[], preBalances=[1, 0],
                                                                       postBalances=[1, 0], preTokenBalances=[], postTokenBalances=[]))
        tr = self.yeni(); tr.handle_signature(W, "s2", retries=1)
        self.assertEqual(self.say("tracker_bekleyen"), 0)


class GuvenliYenidenDegerlendirme(Ortam):
    def test_gecici_red_sonra_basari_tek_sinyal(self):
        tr, n = self.yeni(), {"i": 0}
        gercek = tr._get_tx
        def tx(sig):
            n["i"] += 1
            if n["i"] <= 2: raise rpc_hata()
            return gercek(sig)
        tr._get_tx = tx
        tr.handle_signature(W, "s1", retries=1)
        self.assertEqual(self.say("tracker_failed"), 1)
        self.assertEqual(tr.yeniden_degerlendir()["basarili"], 0)            # ikinci red -> '#1'
        self.assertEqual(self.say("tracker_failed", "error LIKE '% #1'"), 1)
        self.assertEqual(tr.yeniden_degerlendir()["basarili"], 1)
        self.assertEqual((self.say("tracker_signals"), self.say("tracker_failed")), (1, 0))

    def test_deneme_siniri_kontrolsuz_tekrar_yok(self):
        tr = self.yeni(); cagri = []
        def tx(sig): cagri.append(sig); raise rpc_hata()
        tr._get_tx = tx
        tr.handle_signature(W, "s1", retries=1)
        for _ in range(6): tr.yeniden_degerlendir()
        self.assertEqual(len(cagri), 1 + YENIDEN_UST)
        self.assertEqual(self.say("tracker_signals"), 0)

    def test_bayat_basarisiz_yeniden_denenmez(self):
        tr = self.yeni(); tr._get_tx = lambda s: (_ for _ in ()).throw(rpc_hata())
        tr.handle_signature(W, "s1", retries=1)
        self.saat.t += BAYAT_SN + 1
        self.assertEqual(tr.yeniden_degerlendir()["denendi"], 0)

    def test_kota_hatasinda_durur_ve_kayit_korunur(self):
        self.c.txs["s3"] = swap_tx("s3", W, t=1000)
        tr = self.yeni(); tr._get_tx = lambda s: (_ for _ in ()).throw(rpc_hata())
        tr.handle_signature(W, "s1", retries=1); tr.handle_signature(W, "s3", retries=1)
        cagri = []
        def kota(sig): cagri.append(sig); raise kota_hata()
        tr._get_tx = kota
        tr.yeniden_degerlendir()
        self.assertEqual(len(cagri), 1)                                       # ilk kota hatasında durdu
        self.assertEqual(self.say("tracker_failed"), 2)                       # kayıp yok
        self.assertEqual(self.say("tracker_seen"), 2)
        self.assertEqual(self.say("tracker_wallets", "quarantined=0"), 1)      # kota karantina yapmaz


class YoklamaKurtarmasi(Ortam):
    def test_ws_kopunca_yoklama_hemen_kurtarir(self):
        tr = self.yeni(); self.c.sigs[W] = ["s0"]; self.c.bt["s0"] = 1000
        tr.poll_all()                                                         # işaret
        self.c.txs["s5"] = swap_tx("s5", W, t=1004); self.c.sigs[W] = ["s5", "s0"]; self.c.bt["s5"] = 1004
        tr.poll_all(min_aralik=120)                                           # WS bağlı: yakın zamanda yoklandı -> atla
        self.assertEqual(self.say("tracker_signals"), 0)
        tr.poll_all(min_aralik=0)                                             # WS koptu -> hemen yokla
        self.assertEqual(self.say("tracker_signals", "sig='s5' AND source='poll'"), 1)


class SemaGeriUyum(Ortam):
    def test_eski_kod_yeni_semayi_ve_wal_db_yi_acar(self):
        tr = self.yeni(); self.c.sigs[W] = ["s0"]; self.c.bt["s0"] = 1000; tr.poll_all()
        tr.handle_signature(W, "s1", retries=1); tr.db.close()
        yol = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eski_live_tracker_318164c.py")
        spec = importlib.util.spec_from_file_location("eski_live_tracker", yol); m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        eski = m.LiveTracker(self.c, self.p, self.db, [W], clock=self.saat, sleep=lambda s: None)
        eski._rate_ok = lambda w: True
        self.c.txs["s6"] = swap_tx("s6", W, t=1004)
        self.assertIsNotNone(eski.handle_signature(W, "s6", retries=1))
        self.assertIsNone(eski.handle_signature(W, "s1", retries=1))          # yeni kodun 'görüldü'sü eskide de geçerli
        self.assertEqual(self.say("tracker_signals"), 2); eski.db.close()
        tr2 = self.yeni()                                                      # tekrar yeni kod
        self.assertEqual(tr2.gunluk_kipi, "wal"); self.assertEqual(self.say("tracker_signals"), 2)


class EsZamanliStres(Ortam):
    def test_cok_surecli_okuyucular_yaziciyi_kilitlemez(self):
        tr = self.yeni(); N = 300
        for i in range(N): self.c.txs[f"x{i}"] = swap_tx(f"x{i}", W, t=1000)
        okuyucu = textwrap.dedent("""
            import sqlite3, sys, time
            hata = n = 0; bitis = time.time() + float(sys.argv[2])
            while time.time() < bitis:
                try:
                    c = sqlite3.connect("file:" + sys.argv[1] + "?mode=ro", uri=True, timeout=5)
                    c.execute("BEGIN"); c.execute("SELECT COUNT(*), MAX(id) FROM tracker_signals").fetchone()
                    c.execute("SELECT wallet, last_sig FROM tracker_wallets").fetchall(); time.sleep(0.002); c.close(); n += 1
                except sqlite3.Error:
                    hata += 1
            print(n, hata)""")
        ps = [subprocess.Popen([sys.executable, "-c", okuyucu, self.db, "4"], stdout=subprocess.PIPE, text=True) for _ in range(4)]
        t0 = time.time()
        for i in range(N): tr.handle_signature(W, f"x{i}", retries=1)
        sure = time.time() - t0
        sonuc = [tuple(map(int, p.communicate()[0].split())) for p in ps]
        self.assertEqual(self.say("tracker_signals"), N)
        self.assertEqual(tr.sayac["db_mesgul"], 0)
        self.assertTrue(all(h == 0 for _, h in sonuc), sonuc)
        self.assertTrue(all(n > 10 for n, _ in sonuc), sonuc)
        print(f"\n  stres: {N} sinyal {sure:.2f} sn; 4 okuyucu süreç okuma sayısı={[n for n, _ in sonuc]}, okuyucu hatası=0, db_mesgul=0")


class AndroidApiSozlesmesi(unittest.TestCase):
    def test_saglik_yaniti_alan_kumesi_degismez(self):
        """05 nabız sağlığına takip05/kota/ws_kesinti ekledi; panel.saglik (Android /saglik) yalnız bilinen alanları seçer."""
        import json
        from nexora import panel
        d = tempfile.mkdtemp(); pdb, tdb = os.path.join(d, "p.db"), os.path.join(d, "t.db")
        p = Paper(pdb); LiveTracker(Istemci(), p, tdb, [W]).db.close()
        temel = dict(baslangic=1.0, ws="bağlı", ws_kopma=0, ws_son_mesaj=2.0, okunamayan=0, cuzdan=1, bot=0, gecikme={})
        p.nabiz(ts=100.0, saglik=temel); once = panel.saglik(pdb, tdb, yedek_dizin=d, now=110.0)
        p.nabiz(ts=105.0, saglik=dict(temel, takip05=dict(db_mesgul=0), kota=dict(soguma=0), ws_kesinti=dict(n=0)))
        sonra = panel.saglik(pdb, tdb, yedek_dizin=d, now=110.0)
        self.assertEqual(sorted(once), sorted(sonra))
        self.assertNotIn("takip05", json.dumps(sonra, default=str))


if __name__ == "__main__":
    unittest.main()
