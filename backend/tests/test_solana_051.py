"""CONNECTION 05.1 — hata enjeksiyonu (izole; ağ yok, gerçek API/emir yok).
Kök neden (49 FAIL): eski kodda imza 'görüldü' yazıldıktan ve karar_izi'ne karar düştükten SONRA sinyal satırı yazılamazsa
(database is locked / çökme / liste değişince daemon WS iş parçacığının kesilmesi) sinyal kalıcı kayboluyordu.
05 bunu yalnız AÇILIŞTA kurtarıyordu; 05.1 çalışırken de (bekleyen_tara) ve yarışa karşı korumalı kurtarır."""
import os, signal, sqlite3, subprocess, sys, tempfile, textwrap, threading, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import nexora.live_tracker as LT
from nexora.core import Paper
from nexora.live_tracker import LiveTracker, DBMesgul, BEKLEYEN_YAS_SN
from tests.test_tracker import swap_tx
from tests.test_solana_baglanti_05 import Saat, Istemci
from tests.test_solana_guvenilirlik_05 import Karar, W

KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


class Ortam(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = os.path.join(self.d, "t.db")
        self.saat, self.c = Saat(1005), Istemci()
        self.p = Paper(os.path.join(self.d, "p.db"))
        for s in ("s1", "s2"): self.c.txs[s] = swap_tx(s, W, t=1000)

    def yeni(self, karar=None):
        tr = LiveTracker(self.c, self.p, self.db, [W], clock=self.saat, sleep=lambda s: None, decider=karar)
        tr._rate_ok = lambda w: True
        return tr

    def say(self, tablo, kosul="1=1"):
        return sqlite3.connect(self.db).execute(f"SELECT COUNT(*) FROM {tablo} WHERE {kosul}").fetchone()[0]

    def karar_sayisi(self):
        return self.p.db.execute("SELECT COUNT(*) FROM karar_izi").fetchone()[0]


class CalisirkenKurtarma(Ortam):
    def test_sinyal_yazimi_kilitte_kalirsa_calisirken_karardan_kurtarilir(self):
        """Karar yazıldı, sinyal DBMesgul: yeniden başlatma olmadan bekleyen_tara sinyali karardan yazar; karar yinelenmez."""
        k = Karar(self.p); tr = self.yeni(k)
        asil = tr._yaz; n = [0]
        def yaz(fn):
            n[0] += 1
            if n[0] == 2: raise DBMesgul("database is locked (enjeksiyon)")   # 1: görüldü+bekleyen, 2: sinyal
            return asil(fn)
        tr._yaz = yaz
        with self.assertRaises(DBMesgul): tr.handle_signature(W, "s1", retries=1)
        tr._yaz = asil
        self.assertEqual((self.say("tracker_signals"), self.say("tracker_bekleyen"), self.karar_sayisi()), (0, 1, 1))
        self.assertEqual(tr.bekleyen_tara(), dict(karardan=0, yeniden=0))      # henüz genç: dokunulmaz
        self.saat.t += BEKLEYEN_YAS_SN + 1
        self.assertEqual(tr.bekleyen_tara(), dict(karardan=1, yeniden=0))
        self.assertEqual((self.say("tracker_signals", "source='kurtarma'"), self.say("tracker_bekleyen"), len(k.cagri)), (1, 0, 1))
        self.assertEqual(tr.bekleyen_tara(), dict(karardan=0, yeniden=0))      # tekrar yok
        self.assertIsNone(tr.handle_signature(W, "s1"))
        self.assertEqual(self.say("tracker_signals"), 1)
        self.assertEqual(tr.ozet_05()["bekleyen_karardan"], 1)

    def test_karar_istisnasi_calisirken_yeniden_degerlendirilir_tek_sinyal(self):
        tr = self.yeni(Karar(self.p, cok="once"))
        with self.assertRaises(RuntimeError): tr.handle_signature(W, "s1", retries=1)
        tr.decider = k2 = Karar(self.p)
        self.saat.t += BEKLEYEN_YAS_SN + 1
        self.assertEqual(tr.bekleyen_tara(), dict(karardan=0, yeniden=1))
        self.assertEqual(tr.yeniden_degerlendir()["basarili"], 1)
        self.assertEqual((self.say("tracker_signals"), self.say("tracker_failed"), len(k2.cagri), self.karar_sayisi()), (1, 0, 1, 1))

    def test_islenmekte_olan_imza_kurtarilmaz(self):
        """Karar uzun sürerken (ağ) tarama aynı imzaya dokunmaz: çift sinyal/karar yok."""
        tr = self.yeni(); giris, devam = threading.Event(), threading.Event()
        class Yavas(Karar):
            def decide(s, *a, **kw):
                giris.set(); devam.wait(5); return Karar.decide(s, *a, **kw)
        tr.decider = Yavas(self.p)
        t = threading.Thread(target=tr.handle_signature, args=(W, "s1"), kwargs=dict(retries=1)); t.start()
        self.assertTrue(giris.wait(5))
        self.saat.t += BEKLEYEN_YAS_SN + 100
        self.assertEqual(tr.bekleyen_tara(), dict(karardan=0, yeniden=0))
        devam.set(); t.join(5)
        self.assertEqual((self.say("tracker_signals"), self.say("tracker_bekleyen"), self.karar_sayisi()), (1, 0, 1))

    def test_okuma_ile_yazma_arasinda_tamamlanan_kayit_cift_yazilmaz(self):
        """Yarış: tarama satırı okudu, asıl iş parçacığı o arada sinyali yazıp bekleyeni sildi -> kurtarma yazmaz."""
        tr = self.yeni(Karar(self.p))
        tr._yaz(lambda: (tr.db.execute("INSERT INTO tracker_seen VALUES('s1',?)", (W,)),
                         tr.db.execute("INSERT INTO tracker_bekleyen VALUES('s1',?,1000)", (W,))))
        self.p.karar_izi_yaz(f"{W}:s1", W, "T", "buy", 1.0, "REDDEDILDI", "t", [])
        asil = self.p.karar_izi
        def tamamlanmis(e):
            tr._yaz(lambda: (tr.db.execute("INSERT INTO tracker_signals(ts,wallet,sig,side,source) VALUES(1,?, 's1','BUY','ws')", (W,)),
                             tr.db.execute("DELETE FROM tracker_bekleyen")))
            return asil(e)
        self.p.karar_izi = tamamlanmis
        self.saat.t += BEKLEYEN_YAS_SN + 1
        self.assertEqual(tr.bekleyen_tara(), dict(karardan=0, yeniden=0))
        self.assertEqual(self.say("tracker_signals"), 1)


class GercekKilit(Ortam):
    def test_baska_baglanti_yazma_kilidi_tutarken_servis_cokmez_sonra_kurtarir(self):
        """Gerçek SQLite RESERVED kilidi (WAL'da da tek yazıcı): sinyal yazımı DBMesgul, kilit bırakılınca tarama kurtarır."""
        eski = LT.BUSY_MS; LT.BUSY_MS = 30
        try:
            tr = self.yeni(Karar(self.p))
        finally:
            LT.BUSY_MS = eski
        self.assertEqual(tr.gunluk_kipi, "wal")
        dis = sqlite3.connect(self.db, timeout=0, isolation_level=None)
        asil = tr._yaz; n = [0]
        def yaz(fn):
            n[0] += 1
            if n[0] == 2: dis.execute("BEGIN IMMEDIATE")      # karar verildi, sinyal yazılmadan önce kilit
            return asil(fn)
        tr._yaz = yaz
        with self.assertRaises(DBMesgul): tr.handle_signature(W, "s1", retries=1)
        self.assertGreaterEqual(tr.sayac["db_mesgul"], 1)
        dis.execute("ROLLBACK"); tr._yaz = asil
        self.saat.t += BEKLEYEN_YAS_SN + 1
        self.assertEqual(tr.bekleyen_tara()["karardan"], 1)
        self.assertEqual(sqlite3.connect(self.db).execute("PRAGMA quick_check").fetchone()[0], "ok")

    def test_eski_kod_wal_dbsini_okur_ve_bekleyen_tablosunu_bozmaz(self):
        """Eski (318164c) kod 05.1 şemasını açar, kendi yolunda yazar; yeni kod geri dönünce bekleyeni işler."""
        from tests.eski_live_tracker_318164c import LiveTracker as Eski
        tr = self.yeni(Karar(self.p, cok="sonra"))
        with self.assertRaises(RuntimeError): tr.handle_signature(W, "s1", retries=1)
        tr.db.close()
        e = Eski(self.c, self.p, self.db, [W], clock=self.saat, sleep=lambda s: None)
        e._rate_ok = lambda w: True
        e.handle_signature(W, "s2", retries=1); e.db.close()
        tr2 = self.yeni(Karar(self.p))
        self.assertEqual(tr2.kurtarma, dict(karardan=1, yeniden=0))
        self.assertEqual(self.say("tracker_signals", "sig='s1'"), 1)
        self.assertEqual(self.say("tracker_signals", "sig='s2'"), 1)


class SigkillGuvenligi(Ortam):
    def _cocuk(self, an):
        kod = textwrap.dedent(f"""
            import os, signal, sys
            sys.path.insert(0, {KOK!r})
            from nexora.core import Paper
            from nexora.live_tracker import LiveTracker
            from tests.test_tracker import swap_tx
            from tests.test_solana_baglanti_05 import Saat, Istemci
            W = {W!r}; p = Paper({os.path.join(self.d, "p.db")!r}); c = Istemci(); c.txs["s1"] = swap_tx("s1", W, t=1000)
            class K:
                def decide(s, e, w, t, side, age, kaynak_oran=None):
                    if {an!r} == "karar_oncesi": os.kill(os.getpid(), signal.SIGKILL)
                    p.karar_izi_yaz(e, w, t, side, age, "REDDEDILDI", "t", [])
                    if {an!r} == "karar_sonrasi": os.kill(os.getpid(), signal.SIGKILL)
                    return dict(decision="REDDEDILDI", reason="t")
            tr = LiveTracker(c, p, {self.db!r}, [W], clock=Saat(1005), sleep=lambda s: None, decider=K())
            tr._rate_ok = lambda w: True
            tr.handle_signature(W, "s1", retries=1)
        """)
        r = subprocess.run([sys.executable, "-c", kod], cwd=KOK, capture_output=True, timeout=60)
        self.assertEqual(r.returncode, -signal.SIGKILL, r.stderr.decode()[-500:])

    def test_karar_sonrasi_sigkill_tek_sinyal_tek_karar(self):
        self._cocuk("karar_sonrasi")
        self.p = Paper(os.path.join(self.d, "p.db"))
        self.assertEqual((self.say("tracker_signals"), self.say("tracker_bekleyen"), self.karar_sayisi()), (0, 1, 1))
        k = Karar(self.p); tr = self.yeni(k)
        self.assertEqual(tr.kurtarma, dict(karardan=1, yeniden=0))
        self.assertEqual((self.say("tracker_signals"), len(k.cagri), self.karar_sayisi()), (1, 0, 1))
        self.assertEqual(sqlite3.connect(self.db).execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_karar_oncesi_sigkill_yeniden_islenir(self):
        self._cocuk("karar_oncesi")
        self.p = Paper(os.path.join(self.d, "p.db"))
        k = Karar(self.p); tr = self.yeni(k)
        self.assertEqual(tr.kurtarma, dict(karardan=0, yeniden=1))
        self.assertEqual(tr.yeniden_degerlendir()["basarili"], 1)
        self.assertEqual((self.say("tracker_signals"), len(k.cagri), self.karar_sayisi()), (1, 1, 1))


if __name__ == "__main__":
    unittest.main()
