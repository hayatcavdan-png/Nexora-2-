"""CONNECTION 05 üretim hazırlığı: WAL geçişi, bekleyen işlem, okuyucu uyumluluğu, sayfalama/işaret sürekliliği,
yeniden başlatma sonrası çift sinyal, kota durumunun kalıcılığı. İzole; ağ yok, üretim yok."""
import json, os, re, sqlite3, subprocess, sys, tempfile, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nexora.core import Paper
from nexora.live_tracker import LiveTracker, SCHEMA, POLL_TX_BUTCE, SAYFA, SAYFA_UST
from nexora.rpc_kota import KotaYoneticisi, KotaBekliyor, SOGUMA_UST_SN, ortamdan
from tests.test_tracker import swap_tx
from tests.test_solana_baglanti_05 import Istemci, Saat

BACKEND = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def kip(yol):
    c = sqlite3.connect(yol); k = c.execute("PRAGMA journal_mode").fetchone()[0]; c.close(); return k


class WALGecisi(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = os.path.join(self.d, "t.db")
        c = sqlite3.connect(self.db); c.executescript(SCHEMA)          # eski (DELETE) üretim veritabanı benzeri
        c.execute("ALTER TABLE tracker_signals ADD COLUMN source TEXT DEFAULT 'poll'")
        c.execute("ALTER TABLE tracker_signals ADD COLUMN kesinlik TEXT"); c.execute("ALTER TABLE tracker_signals ADD COLUMN kesinlik_ts REAL")
        c.execute("ALTER TABLE tracker_signals ADD COLUMN ekosistem TEXT DEFAULT 'solana'")
        c.execute("INSERT INTO tracker_wallets(wallet, last_sig) VALUES('A', 'o')")
        for i in range(500):
            c.execute("INSERT INTO tracker_seen VALUES(?, 'A')", (f"s{i}",))
            c.execute("INSERT INTO tracker_signals(ts, wallet, sig, side, latency_s, decision, source) "
                      "VALUES(?, 'A', ?, 'BUY', 1, 'REDDEDİLDİ', 'ws')", (1000 + i, f"s{i}"))
        c.commit(); c.close()
        self.assertEqual(kip(self.db), "delete")

    def sayim(self):
        c = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        r = tuple(c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("tracker_wallets", "tracker_seen", "tracker_signals"))
        ok = c.execute("PRAGMA integrity_check").fetchone()[0]; c.close(); return r, ok

    def test_gecis_satirlari_korur_ve_kalicidir(self):
        once, _ = self.sayim()
        tr = LiveTracker(Istemci(), Paper(), self.db, ["A"], clock=lambda: 2000)
        self.assertEqual(tr.gunluk_kipi, "wal")
        tr.db.close()
        sonra, ok = self.sayim()
        self.assertEqual(once, sonra); self.assertEqual(ok, "ok"); self.assertEqual(kip(self.db), "wal")

    def test_bekleyen_islem_sicak_gunluk(self):
        """Yarıda kalmış (commit edilmemiş) yazma: sıcak günlük. Geçişte geri alınır, commit edilmiş hiçbir satır kaybolmaz."""
        kod = ("import sqlite3,os,sys; c=sqlite3.connect(sys.argv[1]); c.execute('BEGIN IMMEDIATE');"
               "c.execute(\"INSERT INTO tracker_seen VALUES('YARIM','A')\");"
               "c.execute('UPDATE tracker_signals SET decision=NULL WHERE id<100'); c.execute('PRAGMA cache_size=1');"
               "[c.execute(\"INSERT INTO tracker_seen VALUES(?, 'B')\", (str(i),)) for i in range(3000)]; os._exit(0)")
        subprocess.run([sys.executable, "-I", "-c", kod, self.db], check=True)
        self.assertTrue(os.path.exists(self.db + "-journal"))                   # sıcak günlük bırakıldı
        tr = LiveTracker(Istemci(), Paper(), self.db, ["A"], clock=lambda: 2000)
        self.assertEqual(tr.gunluk_kipi, "wal"); tr.db.close()
        (w, seen, sig), ok = self.sayim()
        self.assertEqual((w, seen, sig, ok), (1, 500, 500, "ok"))               # yarım işlem uygulanmadı, veri tam
        c = sqlite3.connect(self.db)
        self.assertEqual(c.execute("SELECT COUNT(*) FROM tracker_signals WHERE decision IS NULL").fetchone()[0], 0)

    def test_baska_baglanti_kilit_tutarken_cokmez(self):
        """Başlangıçta DELETE kipinde bir okuyucu busy süresinden uzun kilit tutar: başlangıç çökmez, bekleyip tamamlar."""
        import threading
        from nexora import live_tracker as LT
        eski = LT.BUSY_MS; LT.BUSY_MS = 200
        hazir = threading.Event()
        def okuyucu():
            dis = sqlite3.connect(self.db); dis.execute("BEGIN"); dis.execute("SELECT COUNT(*) FROM tracker_seen").fetchone()
            hazir.set(); time.sleep(1.5); dis.rollback(); dis.close()
        t = threading.Thread(target=okuyucu); t.start(); hazir.wait()
        try:
            tr = LiveTracker(Istemci(), Paper(), self.db, ["A", "YENI"], clock=lambda: 2000, sleep=time.sleep)
        finally:
            LT.BUSY_MS = eski; t.join()
        self.assertGreater(tr.sayac["db_tekrar"], 0)                            # gerçekten kilide takıldı ve yeniden denedi
        self.assertEqual(tr.gunluk_kipi, "wal")
        self.assertEqual({s["wallet"] for s in tr.status()}, {"A", "YENI"})
        tr.db.close(); self.assertEqual(self.sayim(), ((2, 500, 500), "ok"))


class OkuyucuUyumu(unittest.TestCase):
    """Tracker DB'yi okuyan gerçek üretim fonksiyonları WAL'da doğru veri döndürür: yazıcı açıkken (commit'li ama
    checkpoint edilmemiş satırlar -wal dosyasında) ve yazıcı kapandıktan sonra (-wal silinmiş)."""
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.t = os.path.join(self.d, "t.db"); self.p = os.path.join(self.d, "p.db")
        self.paper = Paper(self.p); self.c = Istemci(); self.now = time.time()
        self.tr = LiveTracker(self.c, self.paper, self.t, ["A", "B"], clock=lambda: self.now)
        self.c.sigs["A"] = ["o"]; self.tr.poll_all()
        self.c.sigs["A"] = ["n", "o"]; self.c.txs["n"] = swap_tx("n", "A", t=int(self.now) - 2); self.c.bt["n"] = int(self.now) - 2
        self.tr.poll_all()
        self.assertEqual(len(self.tr.signals()), 1)

    def okuyucular(self):
        from nexora import panel, rapor, kadro, kesif_api, uye_ekran, saglik
        import cuzdan_kesif
        cwd = os.getcwd(); os.chdir(self.d)
        try:
            return dict(
                son_ts=saglik._son_ts(self.t, "SELECT MAX(ts) FROM tracker_signals"),
                alim_yapanlar=kadro.alim_yapanlar(self.t, now=self.now),
                kaynak_alimlar=cuzdan_kesif.kaynak_alimlar(self.t, 5),
                radar=kesif_api.radar(self.t, lambda ms: {}, now=self.now),
                panel_cuzdan=panel.cuzdanlar(self.p, self.t),
                panel_olay=panel.olaylar(self.p, self.t, now=self.now),
                panel_saglik=panel.saglik(self.p, self.t, now=self.now),
                rapor=rapor.build_report(self.p, self.t, now=self.now),
                uye=uye_ekran.kopya_ozet(self.p, self.t, now=self.now))
        finally:
            os.chdir(cwd)

    def dogrula(self, r):
        self.assertAlmostEqual(r["son_ts"], self.now, delta=1)
        self.assertIn("A", r["alim_yapanlar"])
        self.assertTrue(r["kaynak_alimlar"])
        for k in ("radar", "panel_cuzdan", "panel_olay", "panel_saglik", "rapor", "uye"):
            self.assertIsNotNone(r[k], k)

    def test_yazici_acikken(self):
        self.assertTrue(os.path.exists(self.t + "-wal"))
        self.dogrula(self.okuyucular())

    def test_yazici_kapandiktan_sonra(self):
        self.tr.db.close()
        self.assertFalse(os.path.exists(self.t + "-wal"))                    # son bağlantı checkpoint edip sildi
        self.dogrula(self.okuyucular())

    def test_tek_yazici_live_tracker(self):
        """Tracker DB yolunu kullanan modüllerdeki salt okunur olmayan bağlantıların hedefleri bilinen başka DB'lerdir."""
        izinli = {"live_tracker.py", "bildirim.py", "kesif_api.py", "pilot_olcum.py", "server.py"}
        bulunan = set()
        for kok, _, dosyalar in os.walk(BACKEND):
            if "tests" in kok or "__pycache__" in kok: continue
            for f in dosyalar:
                if not f.endswith(".py"): continue
                s = open(os.path.join(kok, f), encoding="utf-8").read()
                if not re.search(r"TRACKER_DB|tracker_db|tracker_path", s): continue
                for m in re.finditer(r"sqlite3\.connect\(([^)]*)\)", s):
                    if "mode=ro" not in m.group(1): bulunan.add(f)
        self.assertTrue(bulunan <= izinli, bulunan - izinli)


class SayfalamaSureklilik(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = os.path.join(self.d, "t.db")
        self.c, self.saat = Istemci(), Saat(100_000)
        self.c.sigs["A"] = ["A0"]

    def yeni(self, n, yas=5):
        y = [f"A{i}" for i in range(n, 0, -1)]
        for s in y: self.c.txs[s] = swap_tx(s, "A", t=int(self.saat.t - yas)); self.c.bt[s] = int(self.saat.t - yas)
        self.c.sigs["A"] = y + self.c.sigs["A"]

    def tr(self):
        t = LiveTracker(self.c, Paper(), self.db, ["A"], clock=self.saat, sleep=lambda s: None)
        t._rate_ok = lambda w: True                       # bot sınırı (30/10 dk) bu testin konusu değil
        return t

    def sinyaller(self, tr):
        return [r[0] for r in tr.db.execute("SELECT sig FROM tracker_signals ORDER BY id")]

    def test_25ten_fazla_birikim_bosluksuz(self):
        t = self.tr(); t.poll_all(); self.yeni(60)
        for _ in range(10): t.poll_all()
        s = self.sinyaller(t)
        self.assertEqual(sorted(s), sorted(f"A{i}" for i in range(1, 61)))      # 60/60, boşluk yok
        self.assertEqual(len(s), len(set(s)))
        self.assertEqual(s[0], "A1")                                            # eskiden yeniye işlendi
        self.assertEqual(t.sayac["sayfa_tasma"], 0)

    def test_sinir_asilinca_sayilir(self):
        t = self.tr(); t.poll_all(); self.yeni(SAYFA * (1 + SAYFA_UST) + 10)
        t.poll_all()
        self.assertEqual(t.sayac["sayfa_tasma"], 1)

    def test_yeniden_baslatma_butce_ortasinda(self):
        t1 = self.tr(); t1.poll_all(); self.yeni(20)
        self.assertEqual(t1.poll_all()["A"], POLL_TX_BUTCE); t1.db.close()
        t2 = self.tr()                                                          # yeniden başlatma
        toplam = POLL_TX_BUTCE
        for _ in range(4): toplam += t2.poll_all().get("A", 0)
        self.assertEqual(toplam, 20)
        s = self.sinyaller(t2); self.assertEqual(len(s), len(set(s)))

    def test_ws_sinyali_yeniden_baslatma_sonrasi_ciftlenmez(self):
        t1 = self.tr(); t1.poll_all(); self.yeni(3)
        for s in ("A1", "A2", "A3"): t1.handle_signature("A", s, source="ws")
        t1.db.close()
        t2 = self.tr(); t2.poll_all(); t2.poll_all()
        self.assertEqual(sorted(self.sinyaller(t2)), ["A1", "A2", "A3"])
        self.assertEqual(self.c.tx_sayisi(), 3)                                 # yoklama aynı işlemi yeniden çekmedi


class KotaKalicilik(unittest.TestCase):
    def test_soguma_yeniden_baslatmada_korunur(self):
        yol = os.path.join(tempfile.mkdtemp(), "kota.json"); s = Saat(time.time())
        k1 = KotaYoneticisi(rps=8, durum_dosyasi=yol, saat=s, uyu=s.uyu)
        k1.hiz_siniri("30"); del k1                                             # süreç öldü
        k2 = KotaYoneticisi(rps=8, durum_dosyasi=yol, saat=s, uyu=s.uyu)
        with self.assertRaises(KotaBekliyor): k2.al("arka")
        s.t += 31; k2.al("arka")

    def test_tracker_varsayilan_dosya_ve_kapatma(self):
        eski = os.environ.pop("RPC_KOTA_DOSYA", None)
        try:
            self.assertEqual(ortamdan(varsayilan_dosya="x.json").dosya, "x.json")
            os.environ["RPC_KOTA_DOSYA"] = ""
            self.assertIsNone(ortamdan(varsayilan_dosya="x.json").dosya)
        finally:
            os.environ.pop("RPC_KOTA_DOSYA", None)
            if eski is not None: os.environ["RPC_KOTA_DOSYA"] = eski

    def test_saat_atlamasi_kilitlemez(self):
        yol = os.path.join(tempfile.mkdtemp(), "kota.json"); s = Saat(10_000)
        k = KotaYoneticisi(rps=8, durum_dosyasi=yol, saat=s, uyu=s.uyu)
        k.hiz_siniri(None)
        d = json.load(open(yol)); d["son"] = s.t + 86400; d["soguma_bitis"] = s.t + 86400
        with open(yol, "w") as f: json.dump(d, f)                               # ileri saatli/bozuk kayıt
        with self.assertRaises(KotaBekliyor): k.al("arka")                      # soğuma üst sınıra kırpıldı
        s.t += SOGUMA_UST_SN + 1
        k.al("arka")                                                            # en çok üst sınır kadar sürdü


if __name__ == "__main__":
    unittest.main()
