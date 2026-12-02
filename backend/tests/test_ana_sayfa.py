"""5.38 yeni ana sayfa verisi: canlı piyasa şeridi (arka plan), toplam değer serileri, Hyperliquid radar, BTC sonraki karar."""
import json, os, shutil, sqlite3, tempfile, unittest
from unittest import mock

from nexora import btc_v2, hl, komuta as K, piyasa_canli as P
from nexora.core import Paper

NOW = 1_796_126_400.0
BUGUN = K.gun_bas(NOW)


class PiyasaTests(unittest.TestCase):
    def setUp(self):
        P._durum.update(ts=0.0, fiyatlar=[], btc_mum=[], mum_ts=0.0, hata=None)

    def test_cozumle_ve_yenile(self):
        class Ist:
            def __init__(s): s.n = 0
            def info(s, g):
                s.n += 1
                if g["type"] == "metaAndAssetCtxs":
                    return [dict(universe=[dict(name="SOL"), dict(name="BTC"), dict(name="DOGE")]),
                            [dict(markPx="214.8", prevDayPx="208.34"), dict(markPx="97420", prevDayPx="96227"), dict(markPx="0.4")]]
                return [dict(t=str(int((NOW - 3600 * i) * 1000)), c=str(97000 + i)) for i in range(30)]
        ist = Ist()
        P.yenile(ist, NOW)
        o = P.oku(NOW + 5)
        self.assertEqual([f["coin"] for f in o["fiyatlar"]], ["BTC", "SOL"])          # COINLER sırası, olmayan atlanır
        self.assertAlmostEqual(o["fiyatlar"][0]["degisim_pct"], 1.24, places=2)
        self.assertEqual(len(o["btc_mum"]), 25); self.assertEqual(o["yas_sn"], 5)
        self.assertEqual(o["btc_mum"][-1], 97000.0)                                   # zamana göre sıralı, en yeni sonda
        P.yenile(ist, NOW + 30); self.assertEqual(ist.n, 3)                           # mumlar 5 dk'da bir

    def test_ag_hatasi_onceki_degeri_korur(self):
        P._durum.update(fiyatlar=[dict(coin="BTC", fiyat=1.0, degisim_pct=0.0)], ts=NOW)
        class Bozuk:
            def info(s, g): raise OSError("ağ yok")
        P.yenile(Bozuk(), NOW + 60)
        self.assertEqual(P.oku(NOW + 60)["fiyatlar"][0]["fiyat"], 1.0); self.assertEqual(P._durum["hata"], "OSError")

    def test_veri_yoksa_bos(self):
        self.assertEqual(P.oku(NOW), dict(fiyatlar=[], btc_mum=[], yas_sn=None))


class SeriVeRadarTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.sol, self.hl_, self.v2 = (os.path.join(self.d, x) for x in ("p.db", "h.db", "v2.db"))
        p = Paper(self.sol, dagit=False); self.p = p
        p._set("cash", 104.0); p._set("day_start", 100.0)
        for ts, side, pnl, fee in ((NOW - 10 * 86400, "buy", 0, 0.01), (NOW - 5 * 86400, "sell", 2.0, 0), (NOW - 3600, "sell", 2.01, 0)):
            p.db.execute("INSERT INTO trades(ts,event_id,wallet,token,side,qty,price,fee,pnl,decision,reason) VALUES(?,?,?,?,?,1,1,?,?,'KOPYALANDI','ok')",
                         (ts, f"e{ts}", "W", "T", side, fee, pnl))
        p.db.commit()
        o = hl.Olcer(self.hl_, object())
        from nexora import hl_paper
        hl_paper.HlPaper(o.db, saat=lambda: NOW)
        o.db.execute("""INSERT INTO hlp_poz(sinyal_id, wallet, coin, yon, acilis_ts, giris_px, teminat, buyukluk, kaldirac, durum,
                        kapanis_ts, pnl, anlik_pnl) VALUES(1,'0xaaaa000000000000000000000000000000000001','ETH',1,?,100,5,15,3,'kapandi',?,1.0,1.0)""",
                     (NOW - 7200, NOW - 1800))
        o.db.execute("UPDATE hlp_durum SET v=101 WHERE k='nakit'")
        o.db.execute("INSERT INTO hl_dna VALUES('0xaaaa000000000000000000000000000000000001', ?, 81, 'kopyalanabilir', 'Swing', '{}', 'x', NULL)", (NOW,))
        o.db.execute("INSERT INTO hl_kadro VALUES('0xaaaa000000000000000000000000000000000001', 'deneniyor', ?, 'x')", (NOW,))
        o.db.execute("""INSERT INTO hl_sinyal(wallet, coin, yon, kaynak_px, giris_ts, giris_px, durum)
                        VALUES('0xaaaa000000000000000000000000000000000001','ETH',1,100,?,100,'acik')""", (NOW - 240,))
        o.db.commit(); o.db.close()
        db = btc_v2.baglan(self.v2)
        for i, v in enumerate((100.0, 101.0, 103.0)):
            db.execute("INSERT INTO v2_gun(gun, ts, kapanis, oylar, oy, hedef, onceki, sonra, karar, neden, fiyat, varlik) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                       (f"2026-11-{28 + i}", NOW - (2 - i) * 86400, 1, "{}", 4, .6, .6, .6, "bekle", "x", 1, v))
        db.commit(); db.close()

    def tearDown(self):
        self.p.db.close(); shutil.rmtree(self.d, ignore_errors=True)

    def test_toplam_ve_seriler(self):
        o = K.ozet(self.sol, self.hl_, self.v2, btc=dict(ana="v2", maruziyet=.6), now=NOW, gunluk_limit=.05, maks_poz=8)
        t = o["toplam"]
        self.assertAlmostEqual(t["deger"], 104.0 + 101.0 + 103.0)
        for ad, n in (("1G", 25), ("7G", 29), ("30G", 31)):
            self.assertEqual(len(t["seriler"][ad]), n, ad); self.assertAlmostEqual(t["seriler"][ad][-1][1], t["deger"])
        ilk = t["seriler"]["30G"][0][1]
        self.assertAlmostEqual(ilk, (104.0 - 2.0 - 2.01 + 0.01) + (101.0 - 1.0), places=3)   # BTC'nin ilk ölçümünden önce
        bir_saat_once = [v for ts, v in t["seriler"]["1G"] if ts <= NOW - 3600][-1]
        # tam o anda gerçekleşen satış dahil; HL'nin sonraki kapanışı hariç; BTC o saatte bir önceki günün değerinde
        self.assertAlmostEqual(bir_saat_once, 104.0 + (101.0 - 1.0) + 101.0, places=3)


    def test_hl_radar(self):
        r = K.ozet(self.sol, self.hl_, self.v2, now=NOW)["hl_radar"]
        self.assertEqual((r["analiz"], r["kopyalanabilir"], r["deneniyor"], r["kopya"]), (1, 1, 1, 0))
        self.assertEqual(r["hareketler"][0]["coin"], "ETH"); self.assertEqual(r["hareketler"][0]["yon"], "LONG")
        self.assertEqual(r["hareketler"][0]["puan"], 81); self.assertNotIn("0xaaaa000000000000", json.dumps(r))
        self.assertIsNone(K.ozet(self.sol, uye=True, now=NOW)["hl_radar"])

    def test_sonraki_karar(self):
        import server
        bugun_utc = 1796126400.0                                   # 01.12.2026 12:00 UTC
        self.assertEqual(server.sonraki_karar("2026-11-30", bugun_utc), 1796170740.0)      # karar verildi: 02.12 00:19
        self.assertEqual(server.sonraki_karar("2026-11-29", bugun_utc), 1796127540.0)      # verilmedi: sıradaki deneme 12:19
        self.assertEqual(server.sonraki_karar(None, 1796104800.0), 1796104800.0 + 1140)   # 06:00 → 06:19
        self.assertEqual(server.sonraki_karar(None, 1796104800.0, dakika=13), 1796104800.0 + 780)


if __name__ == "__main__":
    unittest.main()
