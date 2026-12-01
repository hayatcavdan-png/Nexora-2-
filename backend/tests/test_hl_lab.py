"""Hyperliquid Trader Laboratuvarı (5.37): Trader DNA, gölge yarış ve kadro, sosyal nabız, keşif akışı."""
import json, os, shutil, sqlite3, tempfile, unittest
from unittest import mock

from nexora import hl, hl_dna as D, hl_kadro as K, sosyal as S

GUN = 86400
NOW = 1_800_000_000.0
W1, W2, W3 = "0x" + "1" * 40, "0x" + "2" * 40, "0x" + "3" * 40


def islem(coin, yon, giris, cikis, px1, px2, sz=1.0, fee=0.02, tid=[0]):
    tid[0] += 2
    return [dict(coin=coin, side="B" if yon > 0 else "A", sz=str(sz), px=str(px1), startPosition="0", closedPnl="0", fee=str(fee),
                 time=int(giris * 1000), tid=tid[0]),
            dict(coin=coin, side="A" if yon > 0 else "B", sz=str(sz), px=str(px2), startPosition=str(yon * sz),
                 closedPnl=str(yon * (px2 - px1) * sz), fee=str(fee), time=int(cikis * 1000), tid=tid[0] + 1)]


def trader(n=40, kazanan=0.65, tutma=6 * 3600, coinler=("ETH", "BTC", "SOL"), kar=3.0, zarar=-1.5, gun=85):
    out = []
    for i in range(n):
        g = NOW - gun * GUN + i * (gun * GUN / n)
        px2 = 100 + (kar if (i % 100) < kazanan * 100 and i % 20 < kazanan * 20 else zarar)
        out += islem(coinler[i % len(coinler)], 1 if i % 2 else -1, g, g + tutma, 100.0, 100 + (px2 - 100) * (1 if i % 2 else -1))
    return out


class FakeIst:
    def __init__(self, dolum=None, hesap=10_000.0, kaldirac=3.0, lider=None, sayfali=False):
        self.d, self.hesap, self.kaldirac, self.l, self.sayfali, self.cagri = dolum or {}, hesap, kaldirac, lider or [], sayfali, 0

    def dolumlar(self, w, bas_ms):
        self.cagri += 1
        f = [x for x in self.d.get(w, []) if x["time"] >= bas_ms]
        return f[:2000] if self.sayfali else f

    def info(self, g):
        if g["type"] == "clearinghouseState":
            return dict(marginSummary=dict(accountValue=str(self.hesap)),
                        assetPositions=[dict(position=dict(coin="ETH", leverage=dict(value=self.kaldirac)))])
        if g["type"] == "metaAndAssetCtxs":
            return [dict(universe=[dict(name="ETH"), dict(name="SOL")]),
                    [dict(funding="0.0000125", openInterest="1000", markPx="3000", premium="0.0001"), dict(funding="-0.00002", openInterest="10", markPx="150")]]
        raise ValueError(g)

    def lider(self): return self.l


class BolumTests(unittest.TestCase):
    def test_long_kapanis_net_ve_getiri(self):
        k, a = D.bolumler(islem("ETH", 1, NOW, NOW + 3600, 100.0, 110.0, sz=2.0, fee=0.5))
        self.assertEqual((len(k), len(a)), (1, 0))
        self.assertAlmostEqual(k[0]["net"], 20.0 - 1.0); self.assertAlmostEqual(k[0]["getiri_pct"], 19.0 / 200 * 100)

    def test_yon_degisimi_yeni_bolum_acar(self):
        f = [dict(coin="BTC", side="B", sz="1", px="100", startPosition="0", closedPnl="0", fee="0", time=1000, tid=1),
             dict(coin="BTC", side="A", sz="3", px="90", startPosition="1", closedPnl="-10", fee="0", time=2000, tid=2),
             dict(coin="BTC", side="B", sz="2", px="80", startPosition="-2", closedPnl="20", fee="0", time=3000, tid=3)]
        k, a = D.bolumler(f)
        self.assertEqual([b["yon"] for b in k], [1, -1]); self.assertEqual(a, [])
        self.assertAlmostEqual(k[1]["net"], 20.0)

    def test_pencere_oncesi_pozisyon_ve_spot_olculmez(self):
        f = [dict(coin="ETH", side="A", sz="1", px="10", startPosition="5", closedPnl="3", fee="0", time=1, tid=1),
             dict(coin="@107", side="B", sz="1", px="10", startPosition="0", closedPnl="0", fee="0", time=2, tid=2)]
        self.assertEqual(D.bolumler(f), ([], []))

    def test_buyutmede_ortalama_giris(self):
        f = [dict(coin="SOL", side="B", sz="1", px="100", startPosition="0", closedPnl="0", fee="0", time=1, tid=1),
             dict(coin="SOL", side="B", sz="1", px="120", startPosition="1", closedPnl="0", fee="0", time=2, tid=2),
             dict(coin="SOL", side="A", sz="2", px="130", startPosition="2", closedPnl="40", fee="0", time=3, tid=3)]
        b = D.bolumler(f)[0][0]
        self.assertAlmostEqual(b["notional"], 220.0); self.assertAlmostEqual(b["getiri_pct"], 40 / 220 * 100)


class AnalizTests(unittest.TestCase):
    def test_iyi_swing_trader_kopyalanabilir(self):
        r = D.analiz(trader(), NOW, hesap_degeri=10_000.0, kaldirac=3.0)
        self.assertEqual(r["karar"], "kopyalanabilir", r); self.assertGreaterEqual(r["puan"], 70)
        self.assertEqual(r["stil"], "Swing"); self.assertIn("Kopyalanabilir hız", r["rozetler"]); self.assertIn("Düşük kaldıraç", r["rozetler"])
        self.assertEqual(r["ozet"]["n"], 40); self.assertGreater(r["ozet"]["korunan_pct"], 80)

    def test_kesin_elemeler(self):
        self.assertIn("çok hızlı", D.analiz(trader(tutma=120), NOW)["gerekce"])
        self.assertIn("yetersiz geçmiş", D.analiz(trader(n=10), NOW)["gerekce"])
        r = D.analiz(trader(kazanan=0.3, kar=1.0, zarar=-3.0), NOW)
        self.assertEqual(r["karar"], "kopyalanamaz"); self.assertIn("zararda", r["gerekce"])
        self.assertEqual(D.analiz([], NOW)["karar"], "kopyalanamaz")

    def test_yogunluk_ve_kaldirac_puan_dusurur(self):
        iyi = D.analiz(trader(), NOW, kaldirac=3.0)
        tek = D.analiz(trader(coinler=("HYPE",)), NOW, kaldirac=3.0)
        self.assertTrue(any("Tek coin" in u for u in tek["uyarilar"])); self.assertLess(tek["puan"], iyi["puan"])
        yuksek = D.analiz(trader(), NOW, kaldirac=25.0)
        self.assertTrue(any("kaldıraç" in u for u in yuksek["uyarilar"])); self.assertEqual(yuksek["puan"], iyi["puan"] - 10)

    def test_gecikme_maliyeti_korunani_azaltir(self):
        az, cok = D.analiz(trader(kar=0.5, zarar=-0.2), NOW, gecikme_pct=0.01), D.analiz(trader(kar=0.5, zarar=-0.2), NOW, gecikme_pct=0.2)
        self.assertGreater(az["ozet"]["korunan_pct"], cok["ozet"]["korunan_pct"])


class DnaServisTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = sqlite3.connect(os.path.join(self.d, "h.db")); self.db.row_factory = sqlite3.Row
        hl.Olcer(os.path.join(self.d, "h.db"), FakeIst()).db.close()

    def tearDown(self): self.db.close(); shutil.rmtree(self.d, ignore_errors=True)

    def test_sayfali_dolum_ve_tekrar_ayiklama(self):
        f = []
        for i in range(1300): f += islem("ETH", 1, NOW - 80 * GUN + i * 60, NOW - 80 * GUN + i * 60 + 30, 100, 101)
        ist = FakeIst({W1: f}, sayfali=True)
        out = D.dolumlar(ist, W1, NOW)
        self.assertEqual(len(out), 2600); self.assertEqual(ist.cagri, 2)

    def test_analiz_tara_ve_liste(self):
        ist = FakeIst({W1: trader(), W2: trader(tutma=60)})
        d = D.Dna(self.db, ist, saat=lambda: NOW)
        self.assertEqual(d.tara([W1, W2, "yanlis"], limit=5, now=NOW), 2)
        self.assertEqual(d.tara([W1, W2], limit=5, now=NOW + GUN), 0)              # 7 gün içinde yeniden analiz yok
        l = D.liste(self.db)
        self.assertEqual(l[0]["wallet"], W1); self.assertEqual(l[0]["karar"], "kopyalanabilir"); self.assertIn("rozetler", l[0])
        self.assertEqual({r["wallet"]: r["karar"] for r in l}[W2], "kopyalanamaz")

    def test_hata_kaydedilir_ve_yeniden_denenir(self):
        class Bozuk(FakeIst):
            def dolumlar(self, w, b): raise OSError("ağ")
        d = D.Dna(self.db, Bozuk(), saat=lambda: NOW)
        d.tara([W1], now=NOW)
        self.assertEqual(self.db.execute("SELECT karar FROM hl_dna").fetchone()[0], "hata")
        self.assertEqual(D.Dna(self.db, FakeIst({W1: trader()})).tara([W1], now=NOW + 60), 1)

    def test_canli_gecikme(self):
        self.assertIsNone(D.canli_gecikme(self.db, now=NOW))
        for i in range(25):
            self.db.execute("INSERT INTO hl_sinyal(wallet, coin, yon, kaynak_px, giris_ts, giris_px, durum) VALUES(?,?,?,?,?,?,'acik')",
                            (W1, "ETH", 1, 100.0, NOW - 100, 100.1))
        self.assertAlmostEqual(D.canli_gecikme(self.db, now=NOW), 0.1, places=6)


def olcum(db, w, getiri, ts, durum="kapandi", anlik=None):
    db.execute("""INSERT INTO hl_sinyal(wallet, coin, yon, kaynak_px, giris_ts, giris_px, cikis_ts, durum, getiri_pct, getiri_net_pct, anlik_pct)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (w, "ETH", 1, 1.0, ts, 1.0, ts + 60 if durum == "kapandi" else None, durum,
                                                   getiri if durum == "kapandi" else None, getiri if durum == "kapandi" else None, anlik))


class KadroTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "h.db")
        self.db = hl.Olcer(self.yol, FakeIst()).db

    def tearDown(self): self.db.close(); shutil.rmtree(self.d, ignore_errors=True)

    def dna(self, w, puan, karar="kopyalanabilir"):
        self.db.execute("INSERT OR REPLACE INTO hl_dna VALUES(?,?,?,?,?,?,?,NULL)", (w, NOW, puan, karar, "Swing", "{}", "x"))

    def test_yaris_bilesik_ve_dusus(self):
        olcum(self.db, W1, 10.0, NOW - 3000); olcum(self.db, W1, -10.0, NOW - 2000)
        olcum(self.db, W1, 0, NOW - 1000, durum="acik", anlik=-5.0)
        y = K.yaris(self.db, NOW)[W1]
        self.assertEqual((y["n"], y["acik"]), (2, 1))
        self.assertAlmostEqual(y["getiri_pct"], (1.06 * 0.94 * (1 - 0.03) - 1) * 100, places=2)
        self.assertLess(y["dusus_pct"], -5)

    def test_kayip_teminatla_sinirli(self):
        olcum(self.db, W1, -60.0, NOW - 100)                     # 3x ile -%180 → teminat (-%100) sınırı
        self.assertAlmostEqual(K.yaris(self.db, NOW)[W1]["getiri_pct"], -20.0, places=4)

    def test_kural_gecisleri(self):
        iyi, y_iyi = dict(puan=80, karar="kopyalanabilir"), dict(n=12, getiri_pct=3.0, dusus_pct=-4.0)
        self.assertEqual(K.yeni_durum(None, None, iyi, None, NOW)[0], "deneniyor")
        self.assertEqual(K.yeni_durum("deneniyor", NOW, iyi, dict(n=5, getiri_pct=3.0, dusus_pct=-1.0), NOW)[0], "deneniyor")
        self.assertEqual(K.yeni_durum("deneniyor", NOW, iyi, y_iyi, NOW)[0], "kopya")
        self.assertEqual(K.yeni_durum("deneniyor", NOW, iyi, dict(n=12, getiri_pct=3.0, dusus_pct=-9.0), NOW)[0], "deneniyor")
        self.assertEqual(K.yeni_durum("kopya", NOW, iyi, dict(n=20, getiri_pct=-1.0, dusus_pct=-12.5), NOW)[0], "elendi")
        self.assertEqual(K.yeni_durum("kopya", NOW, dict(puan=50, karar="zayif"), y_iyi, NOW)[0], "elendi")
        self.assertEqual(K.yeni_durum("kopya", NOW, dict(puan=60, karar="izle"), y_iyi, NOW)[0], "kopya")      # 55–70 arası kalır
        self.assertEqual(K.yeni_durum("elendi", NOW - 5 * GUN, iyi, None, NOW)[0], "elendi")                 # bekleme sürüyor
        self.assertEqual(K.yeni_durum("elendi", NOW - 15 * GUN, iyi, None, NOW)[0], "deneniyor")
        self.assertEqual(K.yeni_durum(None, None, dict(puan=90, karar="kopyalanamaz"), y_iyi, NOW), (None, None))

    def test_guncelle_secim_lab_ve_gecmis(self):
        self.dna(W1, 82); self.dna(W2, 75); self.dna(W3, 60, "izle")
        for i in range(12): olcum(self.db, W1, 1.0, NOW - 5000 + i)
        self.db.commit()
        r = K.guncelle(self.db, NOW)
        self.assertEqual(K.durum(self.db, W1), "kopya"); self.assertEqual(K.durum(self.db, W2), "deneniyor"); self.assertIsNone(K.durum(self.db, W3))
        self.assertEqual(r["sayim"], dict(kopya=1, deneniyor=1)); self.assertEqual(len(r["degisen"]), 2)
        self.assertEqual(K.secim(self.db, n=40), [W1, W2, W3])
        self.assertEqual(K.guncelle(self.db, NOW + 60)["degisen"], [])                    # değişiklik yoksa geçmiş yazılmaz
        l = K.lab(self.db, NOW)
        self.assertEqual((l["analiz"], l["kopyalanabilir"], l["kopya"], l["deneniyor"]), (3, 2, 1, 1))
        self.assertEqual(l["yaris"][0]["wallet"], W1); self.assertEqual(l["dna"][0]["durum"], "kopya")
        self.assertEqual(len(l["gecmis"]), 2)

    def test_ekran_lab_ve_sosyal_icerir(self):
        olcum(self.db, W1, 1.0, NOW - 100); self.dna(W1, 80); self.db.commit()
        e = hl.ekran(self.yol, "/yok.txt", now=NOW)
        self.assertEqual(e["lab"]["analiz"], 1); self.assertIn("katki", e["sosyal"])

    def test_paper_ozet_kadroyu_gosterir(self):
        from nexora import hl_paper
        hl_paper.HlPaper(self.db, saat=lambda: NOW)
        self.db.execute("INSERT INTO hl_kadro VALUES(?, 'kopya', ?, 'x')", (W1, NOW)); self.db.commit()
        self.assertEqual([u["wallet"] for u in hl_paper.ozet(self.yol, NOW)["uygun"]], [W1])


def gemini(duygu=1, ozet="ETF girişleri"):
    return dict(candidates=[dict(content=dict(parts=[dict(text=json.dumps(dict(duygu=duygu, ozet=ozet, olaylar=["a"])))]),
                                 groundingMetadata=dict(groundingChunks=[dict(web=dict(uri="https://x", title="t"))]))])


class SosyalTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "h.db")
        self.o = hl.Olcer(self.yol, FakeIst(), saat=lambda: NOW); self.db = self.o.db

    def tearDown(self): self.db.close(); shutil.rmtree(self.d, ignore_errors=True)

    def test_onbellek_butce_ve_geri_cekilme(self):
        cagri = []
        post = lambda g: cagri.append(json.loads(g)) or gemini()
        r = S.yenile(self.db, ["ETH", "kPEPE"], NOW, post=post)
        self.assertEqual(r["cagri"], 2); self.assertIn("PEPE kripto", cagri[1]["contents"][0]["parts"][0]["text"])
        self.assertNotIn("kPEPE", cagri[1]["contents"][0]["parts"][0]["text"])
        self.assertEqual(S.yenile(self.db, ["ETH"], NOW + 600, post=post)["atlanan"], 1)        # 3 saat önbellek
        self.assertEqual(S.son(self.db, "ETH", NOW)["duygu"], 1)
        with mock.patch.object(S, "GUNLUK", 2):
            self.assertIn("günlük sınır", S.yenile(self.db, ["SOL"], NOW + 4 * 3600, post=post)["hata"])
        def kota(g): raise OSError("HTTP Error 429: Too Many Requests")
        r = S.yenile(self.db, ["SOL"], NOW + 2 * GUN, post=kota)
        self.assertIn("429", r["hata"])
        self.assertEqual(S.yenile(self.db, ["BTC"], NOW + 2 * GUN + 60, post=post)["hata"], "kota geri çekilmesi")
        self.assertIsNone(S.son(self.db, "SOL", NOW + 2 * GUN))                               # hatalı okuma kullanılmaz

    def test_olcum_sosyal_ve_kalabaligi_kaydeder(self):
        S.yenile(self.db, ["ETH"], NOW - 100, post=lambda g: gemini(duygu=-1))
        self.o.kalabalik = S.kalabalik(self.o.ist)
        self.assertAlmostEqual(self.o.kalabalik["ETH"]["fonlama_pct"], 0.00125); self.assertEqual(self.o.kalabalik["ETH"]["oi_usd"], 3_000_000)
        self.o._ac(W1, "ETH", 1, dict(time=NOW * 1000, px="3000"), 3000.0, NOW)
        r = self.db.execute("SELECT sosyal_duygu, fonlama_acilis, oi_acilis FROM hl_sinyal").fetchone()
        self.assertEqual(tuple(r), (-1, 0.00125, 3_000_000))

    def test_katki_gruplari(self):
        for i in range(31):
            self.db.execute("""INSERT INTO hl_sinyal(wallet, coin, yon, giris_ts, giris_px, durum, getiri_pct, sosyal_duygu, fonlama_acilis)
                               VALUES(?,?,?,?,?,'kapandi',?,?,?)""", (W1, "ETH", 1, NOW - 100, 1.0, 2.0 if i % 2 else -1.0, 1 if i % 2 else -1, 0.001))
        k = S.katki(self.db, now=NOW)
        self.assertTrue(k["olculdu"]); self.assertEqual(k["uyumlu"]["ort"], 2.0); self.assertEqual(k["ters"]["ort"], -1.0)
        self.assertEqual(k["kalabalikla"]["n"], 31)

    def test_kapali_iken_cagri_yok(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "HL_SOSYAL": "1"}):
            self.assertFalse(S.acik()); self.assertEqual(S.yenile(self.db, ["ETH"], NOW)["hata"], "kapalı")


class KesifTests(unittest.TestCase):
    def test_kesif_dna_kadro_ve_liste(self):
        d = tempfile.mkdtemp(); eski = os.getcwd(); os.chdir(d)
        try:
            import hl_takip
            lider = [dict(ethAddress=w, accountValue="100000", windowPerformances=[["month", dict(pnl="5000", roi="0.1", vlm="100000")],
                                                                                    ["allTime", dict(pnl="9000", roi="0.5", vlm="1")]])
                     for w in (W1, W2)]
            ist = FakeIst({W1: trader(), W2: trader(tutma=60)}, lider=lider)
            r = hl_takip.kesif(ist, db_yol=os.path.join(d, "h.db"), now=NOW)
            self.assertEqual(r["analiz"], 2); self.assertEqual(r["secilen"], [W1])
            self.assertEqual(hl.liste_oku("hl_cuzdanlar.txt"), [W1])
            self.assertEqual(r["kadro"]["sayim"], dict(deneniyor=1))
        finally:
            os.chdir(eski); shutil.rmtree(d, ignore_errors=True)

    def test_aday_havuzu(self):
        satir = lambda w, hesap, ay, tum, vlm="1000": dict(ethAddress=w, accountValue=str(hesap), windowPerformances=[
            ["month", dict(pnl=str(ay), roi="0.1", vlm=vlm)], ["allTime", dict(pnl=str(tum), roi="0.1", vlm="1")]])
        h = hl.aday_havuzu([satir(W1, 50_000, 100, 100), satir(W2, 10_000, 100, 100), satir(W3, 50_000, -5, 100),
                            satir("0x" + "4" * 40, 50_000, 100, 100, vlm=str(50_000 * 200))])
        self.assertEqual(h, [W1])


if __name__ == "__main__":
    unittest.main()
