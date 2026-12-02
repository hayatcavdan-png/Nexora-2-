"""Ana ekran Canlı Komuta + Haftanın nabzı (/komuta, 5.37)."""
import json, os, shutil, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
from unittest import mock

from nexora import btc_v2, hl, komuta as K
from nexora.core import Paper

NOW = 1_796_126_400.0                       # 01.12.2026 12:00 UTC (15:00 Türkiye)
BUGUN = K.gun_bas(NOW)
W1, W2 = "Wa11et1111111111111111111111111111111111111", "0x" + "2" * 40
TOK = "Tok3n1111111111111111111111111111111111111"


class Ortam(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.sol = os.path.join(self.d, "p.db"); self.hl = os.path.join(self.d, "h.db"); self.v2 = os.path.join(self.d, "v2.db")
        p = Paper(self.sol, dagit=False); self.p = p
        p._set("day_start", 100.0); p._set("cash", 96.0)
        p._set("day", time.strftime("%Y-%m-%d", time.localtime(NOW)))
        p._set("takip_nabiz", NOW - 30)
        ek = lambda ts, side, pnl, fee, dec="KOPYALANDI", reason="ok", w=W1, tok=TOK: p.db.execute(
            "INSERT INTO trades(ts,event_id,wallet,token,side,qty,price,fee,pnl,decision,reason) VALUES(?,?,?,?,?,1,1,?,?,?,?)",
            (ts, f"e{ts}{side}{reason}", w, tok, side, fee, pnl, dec, reason))
        ek(BUGUN + 3600, "buy", 0, 0.01); ek(BUGUN + 7200, "sell", 1.5, 0)                       # bugün +1,49
        ek(BUGUN - 86400 + 100, "sell", 0.5, 0); ek(BUGUN - 2 * 86400 + 100, "sell", 0.2, 0)      # dün, önceki gün artı
        ek(BUGUN - 3 * 86400 + 100, "sell", -0.4, 0)                                            # 3 gün önce eksi
        ek(BUGUN + 100, "buy", 0, 0, "REDDEDİLDİ", "token RİSKLİ: mint yetkisi")
        ek(BUGUN + 200, "buy", 0, 0, "REDDEDİLDİ", "maks. eşzamanlı pozisyon")
        ek(BUGUN + 300, "buy", 0, 0, "REDDEDİLDİ", "cüzdan yalnızca izleniyor")
        p.db.execute("INSERT INTO positions(token, qty, cost, last_price, wallet) VALUES(?,?,?,?,?)", ("Kotu" + "1" * 39, 10, 5.0, 0.4, W1))
        p.db.execute("INSERT INTO pos_iz(token, wallet, opened_ts, cost, status, closed_ts, pnl) VALUES(?,?,?,?,?,?,?)",
                     (TOK, W1, BUGUN, 5.0, "closed", BUGUN + 7200, 1.5))
        p.db.commit()
        o = hl.Olcer(self.hl, object())
        from nexora import hl_paper
        hl_paper.HlPaper(o.db, saat=lambda: NOW)
        o.db.execute("INSERT INTO hlp_durum VALUES('olcum_ts', ?)", (NOW - 60,))
        o.db.execute("""INSERT INTO hlp_poz(sinyal_id, wallet, coin, yon, acilis_ts, giris_px, teminat, buyukluk, kaldirac, durum,
                        kapanis_ts, pnl, anlik_pnl) VALUES(1,?,?,-1,?,100,5,15,3,'kapandi',?,0.6,0.6)""", (W2, "ETH", BUGUN + 600, BUGUN + 5000))
        o.db.execute("""INSERT INTO hlp_poz(sinyal_id, wallet, coin, yon, acilis_ts, giris_px, teminat, buyukluk, kaldirac, durum,
                        anlik_pnl) VALUES(2,?,?,1,?,100,5,15,3,'acik',-0.2)""", (W2, "SOL", BUGUN + 9000))
        o.db.execute("INSERT INTO hl_kadro VALUES(?, 'kopya', 0, 'x')", (W2,)); o.db.commit(); o.db.close()
        db = btc_v2.baglan(self.v2)
        for k, v in (("nakit", 50), ("adet", 0.0005), ("maliyet", 49)): btc_v2._yaz(db, k, v)
        db.execute("INSERT INTO v2_gun(gun,ts,kapanis,oylar,oy,hedef,onceki,sonra,karar,neden,fiyat,varlik) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                   ("2026-12-01", BUGUN + 1000, 100000, "{}", 4, 0.67, 0.6, 0.6, "bekle", "bant", 100000, 100))
        db.commit(); db.close()

    def tearDown(self):
        self.p.db.close(); shutil.rmtree(self.d, ignore_errors=True)


class KomutaTests(Ortam):
    def ozet(self, **kw):
        with mock.patch("nexora.hl_paper.acik_mi", return_value=True):
            return K.ozet(self.sol, self.hl, self.v2, btc=dict(ana="v2", maruziyet=0.6, kz_pct=1.0, tut_pct=2.0), now=NOW,
                          gunluk_limit=0.05, maks_poz=8, **kw)

    def test_bugun_seri_zarar_siniri_motorlar(self):
        o = self.ozet()
        self.assertAlmostEqual(o["bugun"]["hesaplar"]["solana"], 1.49); self.assertAlmostEqual(o["bugun"]["hesaplar"]["hl"], 0.6)
        self.assertAlmostEqual(o["bugun"]["kz"], 2.09); self.assertEqual(o["seri"], 3)
        self.assertEqual(o["zarar_siniri"]["kayip_pct"], 0.0); self.assertEqual(o["zarar_siniri"]["uzaklik_pct"], 100)
        self.assertEqual([m["kod"] for m in o["motorlar"]], ["solana", "hl", "btc"]); self.assertEqual(o["calisan"], 3)
        self.assertEqual(o["motorlar"][1]["kopya"], 1); self.assertEqual(o["motorlar"][0]["kapasite"], 8)
        self.assertAlmostEqual(o["motorlar"][0]["varlik"], 96.0 + 4.0)                     # nakit + açık değer
        self.assertAlmostEqual(o["motorlar"][1]["varlik"], 100.0 + 5 - 0.2)                 # HL nakit + teminat + anlık K/Z
        for m in o["motorlar"]:
            self.assertAlmostEqual(o["toplam"]["gruplar"][m["kod"]][-1][1], m["varlik"])
        self.assertAlmostEqual(o["bugun"]["acik_kz"], (4.0 - 5.0) + (-0.2) + (0.0005 * 100000 - 49), places=6)

    def test_akis_haftalik_ve_huni(self):
        o = self.ozet(sembol_bul=lambda ms: {TOK: "WIF"})
        self.assertEqual(o["akis"][0]["metin"], "SOL long açıldı")                 # en yeni önce
        self.assertTrue(any(a["metin"] == "WIF satıldı" and a["kz"] == 1.5 for a in o["akis"]))
        self.assertTrue(any(a["hesap"] == "BTC" and "korundu" in a["metin"] for a in o["akis"]))
        h = o["hafta"]
        self.assertEqual(len(h["gunler"]), 7); self.assertEqual(h["gunler"][-1]["gun"], "Bugün")
        self.assertEqual(h["gunler"][-2]["kz"], 0.5); self.assertEqual(h["arti_gun"], 3)
        self.assertEqual(h["en_iyi_islem"], dict(ad="WIF", hesap="SOL", pct=30.0))
        self.assertEqual(h["en_iyi_trader"]["hesap"], "SOL"); self.assertEqual(h["en_iyi_trader"]["ad"], "Wa11…1111")
        self.assertEqual(h["dikkat"]["hesap"], "SOL"); self.assertAlmostEqual(h["dikkat"]["pct"], -20.0)
        self.assertEqual(o["huni"], dict(gelen=3, guvenlik=2, kopyalanan=1))         # izlenen sayılmaz, token reddi erken eleme

    def test_nexo_yorumu(self):
        n = self.ozet()["nexo"]
        self.assertEqual(n["ifade"], "SEVINC"); self.assertIn("+2.09$", n["metin"]); self.assertIn("%60", n["metin"])
        self.assertEqual(K.nexo_yorum(0, 0, [], [], None, True)["ifade"], "UYKU")
        self.assertEqual(K.nexo_yorum(0.1, 0, [], [], dict(uzaklik_pct=20), False)["metin"].count("yaklaştık"), 1)
        self.assertEqual(K.nexo_yorum(-1, 0, [], [], None, False)["ifade"], "ENDISE")

    def test_uye_yalnizca_kendi_solana_hesabi_takma_adla(self):
        o = K.ozet(self.sol, self.hl, self.v2, now=NOW, uye=True, gunluk_limit=0.05)
        self.assertEqual([m["kod"] for m in o["motorlar"]], ["solana"]); self.assertNotIn("hl", o["bugun"]["hesaplar"])
        self.assertNotIn(W1, json.dumps(o)); self.assertNotIn(W2, json.dumps(o))
        bos = K.ozet(None, uye=True, now=NOW)
        self.assertIsNone(bos["bugun"]["kz"]); self.assertIsNone(bos["huni"])
        self.assertIsNone(bos["toplam"]["deger"])

    def test_sma100_secilince_v2_bakiyesi_ve_hareketleri_disarida(self):
        o = K.ozet(self.sol, self.hl, self.v2, btc=dict(ana="sma100", etkin=False), now=NOW)
        self.assertAlmostEqual(o["toplam"]["deger"], 204.8)
        self.assertIn("btc", o["toplam"]["eksik"])
        self.assertNotIn("btc", o["bugun"]["hesaplar"])
        self.assertFalse(any(a["hesap"] == "BTC" for a in o["akis"]))

    def test_eski_gun_baslangici_risk_gostergesine_girmez(self):
        self.p._set("day", "2026-11-30"); self.p.db.commit()
        self.assertIsNone(self.ozet()["zarar_siniri"])

    def test_acil_durdurma_motoru_durdurur(self):
        self.p.set_kill(True)
        o = self.ozet()
        self.assertEqual(o["motorlar"][0]["durum"], "durduruldu"); self.assertEqual(o["nexo"]["ifade"], "UYKU"); self.assertEqual(o["calisan"], 2)

    def test_gun_siniri_turkiye_saati(self):
        self.assertEqual(K.gun_bas(BUGUN + 86399), BUGUN); self.assertEqual(K.gun_bas(BUGUN - 1), BUGUN - 86400)
        self.assertEqual((BUGUN + K.TZ_SN) % 86400, 0)


class SunucuTests(unittest.TestCase):
    def test_komuta_kurucu_ve_uye(self):
        d = tempfile.mkdtemp()
        env = mock.patch.dict(os.environ, dict(NEXORA_API_KEY="k", NEXORA_DB=os.path.join(d, "p.db"), UYELIK_DB=os.path.join(d, "u.db"),
                                               HL_DB=os.path.join(d, "h.db"), BTC_V2_DB=os.path.join(d, "v2.db"),
                                               BTC_V2_SINAMA=os.path.join(d, "s.json"), BTC_TREND_DB=os.path.join(d, "t.db")))
        env.start()
        dizin = mock.patch("nexora.hesap.DIZIN", os.path.join(d, "hesap")); dizin.start()
        try:
            sys.modules.pop("server", None)
            import server
            with mock.patch.object(btc_v2, "DB", os.path.join(d, "v2.db")), mock.patch.object(btc_v2, "SINAMA_YOLU", os.path.join(d, "s.json")):
                from http.server import ThreadingHTTPServer
                srv = ThreadingHTTPServer(("127.0.0.1", 0), server.H)
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                base = f"http://127.0.0.1:{srv.server_address[1]}"
                def call(path, body=None, **h):
                    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers=h,
                                                 method="GET" if body is None else "POST")
                    try:
                        with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read())
                    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
                try:
                    c, o = call("/komuta", **{"X-API-Key": "k"})
                    self.assertEqual(c, 200); self.assertEqual([m["kod"] for m in o["motorlar"]], ["solana", "btc"])
                    self.assertEqual(o["motorlar"][1]["ana"], "sma100")
                    tok = call("/uye/kayit", {"eposta": "komuta@x.co", "parola": "parola-123"})[1]["oturum"]
                    c, o = call("/komuta", **{"X-Oturum": tok})
                    self.assertEqual(c, 200); self.assertTrue(o["uye"]); self.assertEqual([m["kod"] for m in o["motorlar"]], ["solana"])
                    self.assertEqual(call("/komuta")[0], 401)
                finally:
                    srv.shutdown(); srv.server_close()
        finally:
            dizin.stop(); env.stop(); sys.modules.pop("server", None)
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
