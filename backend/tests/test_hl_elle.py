"""6.0.1 · Hyperliquid kopyalanabilir trader'ları yönetici onayıyla PAPER kopyaya alma (gölge yarış beklenmeden)."""
import json, os, shutil, sqlite3, sys, tempfile, threading, unittest, urllib.error, urllib.request
from unittest import mock

from nexora import hl, hl_kadro as KD, hl_paper as P
from tests import test_hl_paper as THP

NOW = 1_000_000.0
IYI, IZLE, KOTU, ELENMIS = ("0x" + c * 40 for c in "abcd")


def dna(db, w, puan, karar, ozet=None):
    db.execute("INSERT OR REPLACE INTO hl_dna(wallet, ts, puan, karar, stil, ozet, gerekce) VALUES(?,?,?,?,?,?,?)",
               (w, NOW, puan, karar, "Swing", json.dumps(ozet or dict(n=40, kazanma_pct=61.0, kar_faktoru=2.3, dusus_pct=9.0, coinler=["ETH"])), "test"))
    db.commit()


class ElleTest(unittest.TestCase):
    def setUp(self):
        self.yol, self.db = THP.kur(kopya=())
        KD.kur(self.db)
        dna(self.db, IYI, 78, "kopyalanabilir"); dna(self.db, IZLE, 62, "izle"); dna(self.db, KOTU, 80, "kopyalanamaz")
        dna(self.db, ELENMIS, 75, "kopyalanabilir")
        KD.guncelle(self.db, NOW)                                         # IYI ve ELENMIS deneniyor'a girer
        self.db.execute("UPDATE hl_kadro SET durum='elendi' WHERE wallet=?", (ELENMIS,)); self.db.commit()

    def test_adaylar_ve_kopyaya_al(self):
        a = {x["wallet"]: x for x in KD.adaylar(self.db, NOW)["adaylar"]}
        self.assertTrue(a[IYI]["kopyalanabilir"]); self.assertEqual(a[IYI]["durum"], "deneniyor"); self.assertEqual(a[IYI]["kar_faktoru"], 2.3)
        self.assertFalse(a[ELENMIS]["kopyalanabilir"]); self.assertNotIn(IZLE, a); self.assertNotIn(KOTU, a)
        r = KD.elle_ata(self.db, IYI.upper(), True, NOW + 10)
        self.assertEqual((r["eski"], r["yeni"]), ("deneniyor", "kopya")); self.assertTrue(r["neden"].startswith("yönetici onayı (DNA 78"))
        self.assertEqual(KD.durum(self.db, IYI), "kopya")
        g = self.db.execute("SELECT eski, yeni FROM hl_kadro_gecmis ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual(tuple(g), ("deneniyor", "kopya"))
        self.assertEqual(KD.guncelle(self.db, NOW + 3600)["sayim"].get("kopya"), 1)  # saatlik güncelleme elle kararı geri almaz
        self.assertTrue(KD.adaylar(self.db, NOW)["adaylar"][0]["elle"])

    def test_uygun_olmayan_reddedilir(self):
        for w in (IZLE, KOTU, ELENMIS, "0x" + "e" * 40):
            with self.assertRaises(ValueError): KD.elle_ata(self.db, w, True, NOW)
        with self.assertRaises(ValueError): KD.elle_ata(self.db, IYI, False, NOW)        # kopyada değil
        with self.assertRaises(ValueError): KD.elle_ata(self.db, "", True, NOW)

    def test_hepsi_ve_cikar(self):
        r = KD.elle_hepsi(self.db, NOW)
        self.assertEqual([x["wallet"] for x in r], [IYI])
        self.assertEqual(KD.elle_ata(self.db, IYI, True, NOW)["neden"], "zaten kopyada")
        self.assertEqual(KD.elle_ata(self.db, IYI, False, NOW)["yeni"], "deneniyor")

    def test_eleme_kurali_elle_alinana_da_isler(self):
        KD.elle_ata(self.db, IYI, True, NOW)
        dna(self.db, IYI, 50, "zayif")                                    # DNA 55'in altına düştü
        k = KD.guncelle(self.db, NOW + 3600)
        self.assertEqual(KD.durum(self.db, IYI), "elendi"); self.assertEqual(k["degisen"][0][1:3], ("kopya", "elendi"))

    def test_kopyaya_alinanin_sinyali_paper_da_kopyalanir(self):
        p = P.HlPaper(self.db, saat=lambda: NOW)
        THP.sinyal(self.db, IYI, "BTC", 1, 100.0, NOW, defter=100.0)
        self.assertEqual(p.adim({"BTC": 100.0}, now=NOW + 5)["acilan"], 0)          # deneniyor: kopyalanmaz
        KD.elle_ata(self.db, IYI, True, NOW + 6)
        THP.sinyal(self.db, IYI, "ETH", 1, 10.0, NOW + 7, defter=10.0)
        self.assertEqual(p.adim({"ETH": 10.0}, now=NOW + 8)["acilan"], 1)           # kopya: sonraki sinyal kopyalanır
        poz = self.db.execute("SELECT teminat, kaldirac FROM hlp_poz").fetchone()
        self.assertAlmostEqual(poz["teminat"], 5.0); self.assertEqual(poz["kaldirac"], 3.0)  # sınırlar değişmedi (%5, 3x)


class GolgeKanitTest(unittest.TestCase):
    """7.1: DNA 55–69 ('izle') trader gölgede ≥ 30 işlemle artıda ve düşüşü %8'den küçükse aday olur (yalnız yönetici onayıyla kopya)."""
    def setUp(self):
        self.yol, self.db = THP.kur(kopya=()); KD.kur(self.db)
        dna(self.db, IZLE, 62, "izle")

    def test_kanitlanan_aday_olur_ve_elle_alinir(self):
        THP.gecmis(self.db, IZLE, 0.5, n=30)
        a = {x["wallet"]: x for x in KD.adaylar(self.db, NOW)["adaylar"]}
        self.assertTrue(a[IZLE]["kopyalanabilir"]); self.assertEqual(a[IZLE]["yol"], "golge"); self.assertEqual(a[IZLE]["golge_islem"], 30)
        self.assertEqual(a[IZLE]["yol_ad"], "gölgede kanıtlandı")
        self.assertEqual(KD.guncelle(self.db, NOW)["degisen"], [])                         # otomatik terfi kuralı değişmedi
        r = KD.elle_ata(self.db, IZLE, True, NOW)
        self.assertEqual(r["yeni"], "kopya"); self.assertIn("gölgede kanıtlandı", r["neden"])
        self.assertEqual(KD.guncelle(self.db, NOW + 3600)["sayim"], {"kopya": 1})          # saatlik güncelleme geri almaz
        self.assertEqual(KD.adaylar(self.db, NOW)["kurallar"]["kanit_islem"], 30)

    def test_kosullar(self):
        THP.gecmis(self.db, IZLE, 0.5, n=29)                                               # 29 işlem: yetmez
        self.assertNotIn(IZLE, [x["wallet"] for x in KD.adaylar(self.db, NOW)["adaylar"]])
        with self.assertRaises(ValueError): KD.elle_ata(self.db, IZLE, True, NOW)
        THP.gecmis(self.db, IZLE, -40.0, n=1, ts=990_100.0)                                  # 30. işlem büyük kayıp: düşüş > %8
        self.assertFalse(KD.golgede_kanitlandi(dict(puan=62, karar="izle"), KD.yaris(self.db, NOW)[IZLE]))
        y = dict(n=40, getiri_pct=3.0, dusus_pct=-2.0)
        self.assertTrue(KD.golgede_kanitlandi(dict(puan=62, karar="izle"), y))
        self.assertFalse(KD.golgede_kanitlandi(dict(puan=50, karar="zayif"), y))           # DNA 55 altı
        self.assertFalse(KD.golgede_kanitlandi(dict(puan=66, karar="kopyalanamaz"), y))   # eleme bayrağı
        self.assertFalse(KD.golgede_kanitlandi(dict(puan=62, karar="izle"), dict(y, getiri_pct=-0.1)))
        self.assertFalse(KD.golgede_kanitlandi(dict(puan=62, karar="izle"), dict(y, dusus_pct=-8.0)))
        self.assertFalse(KD.golgede_kanitlandi(dict(puan=62, karar="izle"), None))

    def test_eleme_kurali_gecerli(self):
        THP.gecmis(self.db, IZLE, 0.5, n=30); KD.elle_ata(self.db, IZLE, True, NOW)
        dna(self.db, IZLE, 52, "zayif")
        KD.guncelle(self.db, NOW + 3600)
        self.assertEqual(KD.durum(self.db, IZLE), "elendi")


class SunucuTest(unittest.TestCase):
    def test_uclar_ve_yetki(self):
        yol, db = THP.kur(kopya=()); KD.kur(db); dna(db, IYI, 78, "kopyalanabilir"); KD.guncelle(db, NOW); db.close()
        d = tempfile.mkdtemp()
        env = mock.patch.dict(os.environ, dict(NEXORA_API_KEY="k", NEXORA_DB=os.path.join(d, "p.db"), UYELIK_DB=os.path.join(d, "u.db"), HL_DB=yol))
        env.start(); dizin = mock.patch("nexora.hesap.DIZIN", os.path.join(d, "hesap")); dizin.start()
        try:
            sys.modules.pop("server", None)
            import server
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
            K = {"X-API-Key": "k"}
            try:
                c, a = call("/hl/aday", **K)
                self.assertEqual(c, 200); self.assertEqual(a["adaylar"][0]["wallet"], IYI); self.assertTrue(a["adaylar"][0]["kopyalanabilir"])
                c, r = call("/hl/kadro", {"wallet": IYI, "kopya": True}, **K)
                self.assertEqual(c, 200); self.assertTrue(r["ok"]); self.assertEqual(r["durum"], {IYI: "kopya"})
                self.assertEqual(call("/hl/kadro", {"wallet": "0x" + "9" * 40, "kopya": True}, **K)[0], 400)
                c, r = call("/hl/kadro", {"wallet": IYI, "kopya": False}, **K)
                self.assertEqual(r["durum"], {IYI: "deneniyor"})
                c, r = call("/hl/kadro", {"wallet": "hepsi", "kopya": True}, **K)
                self.assertEqual(r["durum"], {IYI: "kopya"})
                tok = call("/uye/kayit", {"eposta": "hl@x.co", "parola": "parola-123"})[1]["oturum"]
                self.assertEqual(call("/hl/aday", **{"X-Oturum": tok})[0], 403)
                self.assertEqual(call("/hl/kadro", {"wallet": IYI, "kopya": False}, **{"X-Oturum": tok})[0], 403)
                self.assertEqual(call("/hl/kadro", {"wallet": IYI})[0], 401)
            finally:
                srv.shutdown(); srv.server_close()
        finally:
            dizin.stop(); env.stop(); sys.modules.pop("server", None); shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
