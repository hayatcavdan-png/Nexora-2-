"""7.2 Scalper gölge havuzu: liderlik tablosu akış çözücüsü, ön süzgeç, pozisyon turları ve Scalper DNA, kopya maliyeti sonrası karar,
gölge kopya (açılış/kapanış/yön değişimi/bayat/HIP-3/çift dolum), bağlantı kopukken kaçan kapanışın telafisi, süre aşımı,
özet ve servis (keşif + WebSocket oturumu). Ağa çıkılmaz; HL yanıtları sahte nesnelerle verilir. Gerçek emir yolu yoktur."""
import json, os, shutil, sqlite3, tempfile, unittest

from nexora import scalp_havuz as H
import scalp_havuz_takip as T

NOW = 1_796_126_400.0
MS = int(NOW * 1000)


def dolum(t_ms, coin, px, sz, side, sp, cpnl=0.0, fee=0.0, crossed=True, tid=None, liq=False, dr="Open Long"):
    return dict(time=t_ms, coin=coin, px=str(px), sz=str(sz), side=side, startPosition=str(sp), closedPnl=str(cpnl), fee=str(fee),
                crossed=crossed, tid=tid, liquidation=({"method": "market"} if liq else None), dir=dr)


def tur_dolumlari(n, bas_ms, kazanc_bps=40.0, tut_dk=10, coin="BTC", crossed=True, px=100_000.0, sz=0.01):
    """n adet sıfırdan sıfıra tur: uzun aç, tut_dk sonra kapat; her tur notional'ın kazanc_bps'i kadar kâr (ücret %0,045)."""
    out, t, tid = [], bas_ms, 1
    for i in range(n):
        ucret = px * sz * 0.00045
        out.append(dolum(t, coin, px, sz, "B", 0.0, 0.0, ucret, crossed, tid)); tid += 1
        cikis = px * (1 + kazanc_bps / 1e4)
        out.append(dolum(t + tut_dk * 60_000, coin, cikis, sz, "A", sz, (cikis - px) * sz, ucret, crossed, tid, dr="Close Long")); tid += 1
        t += (tut_dk + 20) * 60_000
    return out


class AkisTest(unittest.TestCase):
    def satirlar(self, n=7):
        return [dict(ethAddress=f"0x{i:040x}", accountValue=str(1000 * i), displayName=None,
                     windowPerformances=[["day", dict(pnl="1", roi="0.1", vlm="5")], ["month", dict(pnl=str(i), roi="0.2", vlm="9")]])
                for i in range(n)]

    def test_girintili_ve_sikistirilmis_parca_sinirlarindan_bagimsiz(self):
        s = self.satirlar()
        for metin in (json.dumps({"leaderboardRows": s}, indent=2), json.dumps({"leaderboardRows": s})):
            b = metin.encode()
            for boy in (1, 7, 64, 100_000):
                cikti = list(H.lider_akis(b[i:i + boy] for i in range(0, len(b), boy)))
                self.assertEqual(cikti, s, boy)

    def test_bos_tablo(self):
        self.assertEqual(list(H.lider_akis([b'{"leaderboardRows": []}'])), [])


def satir(w="0xAB", hesap=50_000, ay=(5000, 0.10, 2_000_000), hafta=(1000, 0.02, 500_000), tum=(9000, 0.5, 9e6)):
    p = lambda x: dict(pnl=str(x[0]), roi=str(x[1]), vlm=str(x[2]))
    return dict(ethAddress=w, accountValue=str(hesap), windowPerformances=[["day", p(hafta)], ["week", p(hafta)], ["month", p(ay)],
                                                                         ["allTime", p(tum)]])


class OnSuzgecTest(unittest.TestCase):
    def test_suzgec(self):
        a = H.on_suzgec(satir())
        self.assertEqual((a["wallet"], a["hesap"], a["devir"]), ("0xab", 50_000.0, 40.0))
        self.assertIsNone(H.on_suzgec(satir(hesap=5_000)))                                   # küçük hesap
        self.assertIsNone(H.on_suzgec(satir(ay=(5000, 0.10, 500_000))))                     # seyrek (devir 10)
        self.assertIsNone(H.on_suzgec(satir(hafta=(-1, 0, 1))))                             # bu hafta zararda
        self.assertIsNone(H.on_suzgec(satir(ay=(5000, 0.01, 2_000_000))))                   # aylık getiri < %3
        self.assertIsNone(H.on_suzgec(dict(ethAddress="0x1", accountValue="1e6")))           # eksik pencere

    def test_kesif_sec_iki_siralamayi_harmanlar(self):
        a = [dict(wallet=f"w{i}", ay_getiri=i, ay_kz=-i) for i in range(10)]
        self.assertEqual([x["wallet"] for x in H.kesif_sec(a, 4)], ["w9", "w0", "w8", "w1"])
        self.assertEqual(len(H.kesif_sec(a + a, 100)), 10)                                    # tekrar yok


class DnaTest(unittest.TestCase):
    def test_turlar_yon_degisimi_ve_pencere_oncesi(self):
        f = [dolum(MS, "ETH", 3000, 1, "A", 2.0, 10.0, 1.0),                                   # pencereden önce açılmış: tur sayılmaz
             dolum(MS + 1, "ETH", 3000, 1, "A", 1.0, 10.0, 1.0),
             dolum(MS + 60_000, "ETH", 3000, 2, "B", 0.0, 0.0, 1.0),                            # tur 1: 0 → +2
             dolum(MS + 120_000, "ETH", 3030, 3, "A", 2.0, 60.0, 1.0),                          # +2 → −1: kapanış + yeni tur
             dolum(MS + 180_000, "ETH", 3000, 1, "B", -1.0, 30.0, 1.0),                         # tur 2 kapanır
             dolum(MS + 200_000, "@107", 1, 5, "B", 0.0, 0.0, 0.0, dr="Buy")]                   # spot: yok sayılır
        rt, top, (bas, son) = H.turlar(f)
        self.assertEqual([(r["ac"], r["kapa"]) for r in rt], [(MS + 60_000, MS + 120_000), (MS + 120_000, MS + 180_000)])
        self.assertAlmostEqual(rt[0]["notional"], 6000.0); self.assertAlmostEqual(rt[1]["notional"], 3030.0)
        self.assertEqual((top["n"], top["pnl"]), (5, 110.0)); self.assertEqual((bas, son), (MS, MS + 200_000))

    def test_kopyalanabilir_scalper_uygun(self):
        d = H.dna(tur_dolumlari(60, MS, kazanc_bps=40, tut_dk=10), 10_000)
        self.assertEqual((d["tip"], d["tur"], d["tut_med_dk"], d["taker_pct"], d["liq"]), ("scalper", 60, 10.0, 100.0, 0))
        self.assertAlmostEqual(d["biz_bps"], 40 - H.KOPYA_MALIYET_BPS, places=1)
        k, g, p = H.karar(d)
        self.assertEqual(k, "uygun"); self.assertGreater(p, 50); self.assertTrue(g.startswith("uygun:"))

    def test_eleme_nedenleri(self):
        mm = H.dna(tur_dolumlari(60, MS, crossed=False), 10_000)                               # hep maker
        self.assertEqual(mm["tip"], "piyasa yapıcı"); self.assertTrue(H.karar(mm)[1].startswith("piyasa yapıcı:"))
        ince = H.dna(tur_dolumlari(60, MS, kazanc_bps=8), 10_000)                              # brüt 8 bps < 13 bps kopya maliyeti
        self.assertEqual(ince["tip"], "scalper")
        self.assertTrue(H.karar(ince)[1].startswith("maliyet sonrası zayıf:"), H.karar(ince))
        self.assertTrue(H.karar(H.dna(tur_dolumlari(10, MS), 10_000))[1].startswith("az veri:"))
        uzun = H.dna(tur_dolumlari(30, MS, tut_dk=600), 10_000)
        self.assertTrue(H.karar(uzun)[1].startswith("uzun tutma:"))
        hisse = H.dna(tur_dolumlari(40, MS, coin="xyz:NVDA", kazanc_bps=200) + tur_dolumlari(25, MS + 10**9, kazanc_bps=8), 10_000)
        self.assertEqual((hisse["tur"], hisse["tur_tum"], hisse["hip3_pct"]), (25, 65, 61.5))     # kâr ölçüleri yalnızca BTC turlarından
        self.assertAlmostEqual(hisse["biz_bps"], 8 - H.KOPYA_MALIYET_BPS, places=1)
        self.assertTrue(H.karar(hisse)[1].startswith("HIP-3"))
        self.assertEqual(H.dna(tur_dolumlari(40, MS, coin="xyz:NVDA"), 10_000)["tip"], "az veri")
        f = tur_dolumlari(40, MS); f[-1]["liquidation"] = {"liquidatedUser": "0xBASKA", "method": "market"}
        self.assertEqual(H.dna(f, 10_000, "0xaa")["liq"], 0)                                     # karşı tarafın likidasyonu sayılmaz
        self.assertEqual(H.dna(f, 10_000)["liq"], 1)                                              # cüzdan bilinmiyorsa temkinli
        f[-1]["liquidation"]["liquidatedUser"] = "0xAA"
        self.assertTrue(H.karar(H.dna(f, 10_000, "0xaa"))[1].startswith("likidasyon: kendisi 1 kez"))
        hizli = H.dna(tur_dolumlari(40, MS, kazanc_bps=40, tut_dk=0), 10_000)                    # saniyelik al-sat
        self.assertEqual(hizli["dk1_alti_pct"], 100.0); self.assertTrue(H.karar(hizli)[1].startswith("çok hızlı:"))
        kayip = tur_dolumlari(40, MS, kazanc_bps=60, px=100_000, sz=1.0)
        for x in kayip[1:12:2]: x["closedPnl"] = "-250"                                        # art arda 6 zarar: −2040 $, hesap 5 bin $
        self.assertTrue(H.karar(H.dna(kayip, 5_000))[1].startswith("yüksek düşüş:"), H.karar(H.dna(kayip, 5_000)))

    def test_az_veri(self):
        self.assertEqual(H.dna([], 1000)["tip"], "az veri")
        self.assertEqual(H.karar(dict(tip="az veri", tur=3))[0], "uygun_degil")


class GolgeTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "h.db")
        self.h = H.Havuz(sqlite3.connect(self.yol), saat=lambda: NOW)

    def tearDown(self):
        self.h.db.close(); shutil.rmtree(self.d, ignore_errors=True)

    def poz(self):
        return [dict(r) for r in self.h.db.execute("SELECT * FROM sh_poz ORDER BY id")]

    def test_ac_kapat_maliyet_ve_gecikme(self):
        w = "0xAA"
        self.assertEqual(self.h.dolum(w, dolum(MS - 1500, "BTC", 100_000, 0.1, "B", 0, tid=1), {"BTC": 100_010.0}, NOW), "acildi")
        p = self.poz()[0]
        self.assertEqual((p["wallet"], p["yon"], p["gecikme_ms"], p["durum"]), ("0xaa", 1, 1500, "acik"))
        self.assertAlmostEqual(p["giris_px"], 100_010 * (1 + H.KAYMA))
        self.assertIsNone(self.h.dolum(w, dolum(MS, "BTC", 100_000, 0.1, "B", 0.1, tid=2), {"BTC": 100_020.0}, NOW))   # büyütme: kopyalanmaz
        self.assertIsNone(self.h.dolum(w, dolum(MS, "BTC", 100_000, 0.1, "B", 0.1, tid=2), {"BTC": 100_020.0}, NOW))   # aynı tid: yok sayılır
        self.assertEqual(self.h.dolum(w, dolum(MS + 60_000, "BTC", 100_500, 0.2, "A", 0.2, tid=3), {"BTC": 100_400.0}, NOW + 61), "kapandi")
        p = self.poz()[0]
        brut = (100_400 * (1 - H.KAYMA) - p["giris_px"]) / p["giris_px"]
        self.assertAlmostEqual(p["kz"], round(100 * brut - 100 * 2 * H.TAKER, 6))
        self.assertAlmostEqual(p["kaynak_bps"], 50.0); self.assertEqual(p["neden"], "kaynak kapattı")
        self.assertAlmostEqual(self.h._al("nakit"), H.BASLANGIC + p["kz"])

    def test_defter_fiyati_ve_okuma_suresi(self):
        saat = iter([NOW + 0.4, NOW + 2.3])                                                    # defter okumasından sonraki anlar
        istek = []
        def fiyat(coin, alis):
            istek.append((coin, alis))
            if coin == "SOL": raise OSError("ağ")
            return 100_050.0 if alis else 99_950.0
        h = H.Havuz(self.h.db, saat=lambda: next(saat), fiyat=fiyat)
        self.assertEqual(h.dolum("0xa", dolum(MS, "BTC", 100_000, 1, "B", 0, tid=1), {"BTC": 100_000.0}, NOW), "acildi")
        self.assertEqual(h.dolum("0xa", dolum(MS + 2000, "BTC", 100_100, 1, "A", 1, tid=2), {}, NOW + 2), "kapandi")   # WS fiyatı yoksa da
        p = self.poz()[0]
        self.assertEqual((p["giris_px"], p["cikis_px"], p["gecikme_ms"], p["cikis_ts"]), (100_050.0, 99_950.0, 400, NOW + 2.3))
        self.assertEqual(istek, [("BTC", True), ("BTC", False)])                               # uzun: alışta satış tarafı, kapanışta alış tarafı
        h.saat = lambda: NOW
        self.assertEqual(h.dolum("0xa", dolum(MS, "SOL", 150, 1, "A", 0, tid=3), {"SOL": 150.0}, NOW), "acildi")       # defter yoksa orta ± kayma
        self.assertAlmostEqual(self.poz()[1]["giris_px"], 150 * (1 - H.KAYMA))

    def test_yon_degisimi_bayat_hip3_ve_fiyatsiz(self):
        w, m = "0xbb", {"ETH": 3000.0}
        self.assertEqual(self.h.dolum(w, dolum(MS, "ETH", 3000, 1, "A", 0, tid=1), m, NOW), "acildi")
        self.assertEqual(self.h.dolum(w, dolum(MS, "ETH", 3000, 3, "B", -1, tid=2), m, NOW + 5), "dondu")       # −1 → +2
        self.assertEqual([(p["yon"], p["durum"]) for p in self.poz()], [(-1, "kapandi"), (1, "acik")])
        self.assertIsNone(self.h.dolum(w, dolum(MS - 31_000, "SOL", 150, 1, "B", 0, tid=3), {"SOL": 150.0}, NOW))  # bayat açılış
        self.assertIsNone(self.h.dolum(w, dolum(MS, "xyz:NVDA", 150, 1, "B", 0, tid=4), {"xyz:NVDA": 150.0}, NOW))  # HIP-3
        self.assertIsNone(self.h.dolum(w, dolum(MS, "DOGE", 0.2, 10, "B", 0, tid=5), {}, NOW))                    # fiyat yok
        self.assertEqual(len(self.poz()), 2)

    def test_telafi_zaman_asimi_takipten_cikan(self):
        m = {"BTC": 100_000.0, "ETH": 3000.0}
        self.h.dolum("0xa", dolum(MS, "BTC", 100_000, 1, "B", 0, tid=1), m, NOW)
        self.h.dolum("0xb", dolum(MS, "ETH", 3000, 1, "B", 0, tid=2), m, NOW)
        anlik = [dolum(MS - 5000, "BTC", 99_000, 1, "A", 1, tid=9),                          # kopyadan önceki: dikkate alınmaz
                 dolum(MS + 30_000, "BTC", 100_100, 1, "A", 1, tid=10),                       # bağlantı kopukken kapatmış
                 dolum(MS + 40_000, "BTC", 100_100, 1, "B", 0, tid=11)]                        # yeniden açmış: AÇILMAZ (bayat)
        self.assertEqual(self.h.telafi("0xA", anlik, m, NOW + 120), 1)
        self.assertEqual([(p["wallet"], p["durum"], p["neden"]) for p in self.poz()],
                         [("0xa", "kapandi", "kaynak kapattı (bağlantı kopukken)"), ("0xb", "acik", None)])
        self.assertIsNone(self.h.dolum("0xa", anlik[2], m, NOW + 121))                       # anlık görüntüdeki dolum tekrar işlenmez
        self.assertEqual(self.h.zaman_asimi(m, NOW + 100), 0)
        self.assertEqual(self.h.takipten_cikan(["0xc"], m, NOW + 200), 1)
        self.assertEqual(self.poz()[1]["neden"], "takipten çıktı")
        self.h.dolum("0xc", dolum(MS, "ETH", 3000, 1, "B", 0, tid=12), m, NOW)
        self.assertEqual(self.h.zaman_asimi(m, NOW + H.MAKS_SURE_SN + 1), 1)

    def test_mesaj_isle(self):
        m = {}
        self.assertEqual(H.mesaj_isle(self.h, dict(channel="allMids", data=dict(mids={"BTC": "100000.5", "X": "?"})), m, NOW), 0)
        self.assertEqual(m, {"BTC": 100_000.5})
        f = dolum(MS, "BTC", 100_000, 1, "B", 0, tid=1)
        self.assertEqual(H.mesaj_isle(self.h, dict(channel="userFills", data=dict(user="0xA", isSnapshot=True, fills=[f])), m, NOW), 0)
        self.assertEqual(H.mesaj_isle(self.h, dict(channel="userFills", data=dict(user="0xA", fills=[f])), m, NOW), 1)
        self.assertEqual(H.mesaj_isle(self.h, dict(channel="pong"), m, NOW), 0)

    def test_kesif_yaz_takip_listesi_ve_ozet(self):
        iyi = H.dna(tur_dolumlari(60, MS, kazanc_bps=40), 10_000)
        kotu = H.dna(tur_dolumlari(60, MS, kazanc_bps=8), 10_000)
        satirlar = [dict(iyi, wallet=f"0x{i}", hesap=10_000, ay_getiri=0.1, ay_kz=1000) for i in range(H.MAKS_TAKIP + 2)]
        satirlar[0]["biz_bps"] = 30.0                                                           # en yüksek puan
        satirlar.append(dict(kotu, wallet="0xkotu", hesap=10_000, ay_getiri=0.2, ay_kz=2000))
        takip = self.h.kesif_yaz(satirlar, NOW)
        self.assertEqual(len(takip), H.MAKS_TAKIP); self.assertEqual(takip[0], "0x0"); self.assertEqual(self.h.takip_listesi(), takip)
        self.h.dolum("0x0", dolum(MS, "BTC", 100_000, 1, "B", 0, tid=1), {"BTC": 100_000.0}, NOW)
        self.h.dolum("0x0", dolum(MS + 60_000, "BTC", 100_300, 1, "A", 1, tid=2), {"BTC": 100_200.0}, NOW + 60)
        self.h.dolum("0xeski", dolum(MS, "ETH", 3000, 1, "B", 0, tid=3), {"ETH": 3000.0}, NOW)   # son keşifte listede olmayan
        self.h.nabiz(NOW + 60)
        o = H.ozet(self.yol, NOW + 90)
        self.assertEqual((o["durum"], o["kesif_aday"], o["takip_sayisi"], o["uygun_sayisi"], o["elenen"], o["acik"]),
                         ("calisiyor", 13, H.MAKS_TAKIP, 12, 1, 1))
        self.assertEqual(o["elenme_nedenleri"], [["maliyet sonrası zayıf", 1]])
        t0 = o["takip"][0]
        self.assertEqual((t0["wallet"], t0["islem"], t0["kaynak_ort_bps"], t0["yargi"]), ("0x0", 1, 30.0, "veri az"))
        self.assertAlmostEqual(t0["ort_bps"], round((100_200 * (1 - H.KAYMA) / (100_000 * (1 + H.KAYMA)) - 1 - 2 * H.TAKER) * 1e4, 1), places=1)
        self.assertEqual(t0["verim_pct"], round(100 * t0["ort_bps"] / 30.0))
        eski = [t for t in o["takip"] if t["wallet"] == "0xeski"][0]
        self.assertEqual((eski["karar"], eski["acik"], eski["islem"]), ("eski", 1, 0))
        self.assertEqual(o["genel_islem"], 1); self.assertEqual(len(o["egri"]), 1)
        self.assertEqual(H.ozet(self.yol, NOW + 1000)["durum"], "baglanti_yok")
        self.assertIsNone(H.ozet(os.path.join(self.d, "yok.db")))


class SahteYanit:
    def __init__(self, govde): self.govde = govde
    def raise_for_status(self): pass
    def iter_content(self, n): return (self.govde[i:i + n] for i in range(0, len(self.govde), n))
    def close(self): pass


class SahteIstemci:
    def __init__(self, satirlar, dolumlar):
        self.dolumlar, self.istekler = dolumlar, []
        govde = json.dumps({"leaderboardRows": satirlar}, indent=2).encode()
        self.s = type("S", (), {"get": lambda _s, url, **k: SahteYanit(govde)})()

    def info(self, g):
        self.istekler.append(g)
        if g["user"] == "0xhata": raise OSError("ağ")
        return self.dolumlar.get(g["user"], [])


class ServisTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "h.db")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_kesif_hiz_siniri_ve_hata(self):
        satirlar = [satir("0xIYI"), satir("0xkotu", ay=(9000, 0.2, 3e6)), satir("0xhata", ay=(100, 0.05, 2e6)), satir("0xkucuk", hesap=10)]
        ist = SahteIstemci(satirlar, {"0xiyi": tur_dolumlari(60, MS, 40), "0xkotu": tur_dolumlari(60, MS, 8)})
        beklemeler = []
        takip = T.kesif(self.yol, ist, bekle=beklemeler.append, log=lambda *a, **k: None, now=NOW)
        self.assertEqual(takip, ["0xiyi"])
        self.assertEqual(sorted(x["user"] for x in ist.istekler), ["0xhata"] * 3 + ["0xiyi", "0xkotu"])
        self.assertTrue(all(x["type"] == "userFills" for x in ist.istekler))
        self.assertEqual(beklemeler.count(T.ISTEK_ARA_SN), 2)                                  # istekler arası bekleme
        o = H.ozet(self.yol, NOW)
        self.assertEqual((o["kesif_aday"], o["takip_sayisi"]), (2, 1))

    def test_oturum_dolum_isler_ve_liste_degisince_doner(self):
        db = sqlite3.connect(self.yol); h = H.Havuz(db, saat=lambda: NOW)
        h.kesif_yaz([dict(H.dna(tur_dolumlari(60, MS, 40), 10_000), wallet="0xa", hesap=10_000)], NOW)
        saat = iter([NOW, NOW, NOW + 1, NOW + 2, NOW + 70, NOW + 71])
        mesajlar = [dict(channel="subscriptionResponse"), dict(channel="allMids", data=dict(mids={"BTC": "100000"})),
                    dict(channel="userFills", data=dict(user="0xa", fills=[dolum(MS, "BTC", 100_000, 1, "B", 0, tid=1)])),
                    dict(channel="pong")]

        class WS:
            gonderilen = []
            def send_text(s, t): s.gonderilen.append(json.loads(t))
            def recv(s): return json.dumps(mesajlar.pop(0))

        ws = WS()
        h.db.execute("UPDATE sh_aday SET karar='uygun_degil'"); h.db.commit()                 # 60 sn bakımda liste boş görülür
        T.oturum(h, ws, ["0xa"], {}, saat=lambda: next(saat))
        self.assertEqual(ws.gonderilen[:2], [{"method": "subscribe", "subscription": {"type": "allMids"}},
                                             {"method": "subscribe", "subscription": {"type": "userFills", "user": "0xa"}}])
        self.assertIn({"method": "ping"}, ws.gonderilen)
        p = h.db.execute("SELECT durum, neden FROM sh_poz").fetchall()
        self.assertEqual([tuple(x) for x in p], [("kapandi", "takipten çıktı")])                # açıldı, liste değişince kapandı
        self.assertIsNotNone(h._al("nabiz")); db.close()

    def test_defter_fiyati(self):
        ist = type("I", (), {"defter": lambda _s, coin: ([(99.0, 1.0), (98.0, 2.0)], [(101.0, 1.0)]) if coin == "BTC" else ([], [])})()
        f = T.defter_fiyati(ist)
        self.assertEqual((f("BTC", True), f("BTC", False), f("YOK", True)), (101.0, 99.0, None))

    def test_kesif_zamanlamasi(self):
        h = H.Havuz(sqlite3.connect(self.yol), saat=lambda: NOW)
        self.assertTrue(T._kesif_gerekli(h, NOW))                                               # hiç keşif yok
        h._yaz("son_kesif_deneme_ts", NOW)
        self.assertFalse(T._kesif_gerekli(h, NOW + 600))                                        # başarısız denemeden sonra 1 saat bekle
        self.assertTrue(T._kesif_gerekli(h, NOW + T.KESIF_TEKRAR_SN))
        h._yaz("son_kesif_ts", NOW + T.KESIF_TEKRAR_SN)
        self.assertFalse(T._kesif_gerekli(h, NOW + 2 * T.KESIF_TEKRAR_SN))                      # 24 saat dolmadı
        self.assertTrue(T._kesif_gerekli(h, NOW + T.KESIF_TEKRAR_SN + T.KESIF_ARALIK_SN)); h.db.close()

    def test_gercek_emir_yolu_yok(self):
        for yol in ("nexora/scalp_havuz.py", "scalp_havuz_takip.py"):
            kaynak = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), yol), encoding="utf-8").read()
            for yasak in ("/exchange", "private_key", "sign_l1", "\"order\""):
                self.assertNotIn(yasak, kaynak, (yol, yasak))


if __name__ == "__main__":
    unittest.main()
