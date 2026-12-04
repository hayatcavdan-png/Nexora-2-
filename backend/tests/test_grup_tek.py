"""7.1.2: /grup detayı yalnızca istenen grubu hesaplar. Önceden her istekte dört grup (Solana, HL, BTC, Scalping) birden
hesaplanıyordu; yavaş sunucuda Scalping detayı uygulamanın 20 sn sınırını aşıp 'zaman aşımı' veriyordu."""
import json, os, shutil, sqlite3, sys, tempfile, time, unittest
from unittest import mock

from nexora import operasyon as O, scalp as S, scalp_havuz as H, scalp_master as M, scalp_robot as R


class GrupTekTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); y = lambda ad: os.path.join(self.d, ad)
        self.env = mock.patch.dict(os.environ, dict(NEXORA_API_KEY="k", NEXORA_DB=y("p.db"), UYELIK_DB=y("u.db"), HL_DB=y("h.db"),
                                                    BTC_V2_DB=y("v2.db"), BTC_V2_SINAMA=y("s.json"), TRACKER_DB=y("t.db"),
                                                    BTC_TREND_DB=y("tr.db"), SCALP_DB=y("sc.db"), SCALP="1",
                                                    SCALP_MASTER_DB=y("scm.db"),
                                                    SCALP_HAVUZ_DB=y("havuz.db")))
        self.env.start()
        self.dizin = mock.patch("nexora.hesap.DIZIN", y("hesap")); self.dizin.start()
        sys.modules.pop("server", None)
        import server; self.server = server

    def tearDown(self):
        self.dizin.stop(); self.env.stop(); sys.modules.pop("server", None); shutil.rmtree(self.d, ignore_errors=True)

    def master(self, now):
        db = sqlite3.connect(os.environ["SCALP_MASTER_DB"]); M.Master(db, saat=lambda: now, karne={}).nabiz(now); db.close()

    def test_yalniz_istenen_grup_hesaplanir(self):
        now = time.time(); self.master(now)
        db = sqlite3.connect(os.environ["SCALP_DB"]); S.Scalp(db, saat=lambda: now).nabiz(now)
        with mock.patch.object(R, "ARSIV", False): R.Robot(db, saat=lambda: now).basla("r60", "BTC", 1, 100.0, now)
        db.close()
        baska = mock.Mock(side_effect=AssertionError("istenmeyen grup hesaplandı"))
        with mock.patch.object(O, "grup_solana", baska), mock.patch.object(O, "grup_hl", baska), mock.patch.object(O, "grup_btc", baska), \
             mock.patch.object(self.server, "_btc_canli_fiyat", baska):
            d = self.server._grup_detay("scalp")
        baska.assert_not_called()
        self.assertEqual((d["kod"], d["durum"]), ("scalp", "calisiyor"))
        self.assertEqual([h["kod"] for h in d["robot"]["hesaplar"]], ["r5", "r60"]); self.assertEqual(len(d["stratejiler"]), 3)
        self.assertIn("TUM", d["seriler"]); self.assertTrue(d["kontrol"])
        self.assertFalse(any(k.startswith("_") for k in d))
        self.assertIsNone(d["havuz"])                                                         # gölge havuzu henüz kurulmadı
        self.assertEqual(d["scalp"]["surum"], "7.4"); self.assertEqual(d["arsiv"]["robot"], d["robot"])   # 7.1 arşivi detayda

    def test_scalp_detayinda_golge_havuzu(self):
        now = time.time(); self.master(now)
        db = sqlite3.connect(os.environ["SCALP_DB"]); S.Scalp(db, saat=lambda: now).nabiz(now); db.close()
        hdb = sqlite3.connect(os.environ["SCALP_HAVUZ_DB"]); h = H.Havuz(hdb, saat=lambda: now)
        h.kesif_yaz([dict(wallet="0xa", hesap=1e4, tip="az veri", tur=3)], now); h.nabiz(now); hdb.close()
        d = self.server._grup_detay("scalp")
        self.assertEqual((d["havuz"]["durum"], d["havuz"]["kesif_aday"], d["havuz"]["elenen"]), ("calisiyor", 1, 1))
        self.assertEqual(d["havuz"]["elenme_nedenleri"], [["az veri", 1]])
        json.dumps(d)

    def test_bilinmeyen_ve_veritabani_olmayan_grup(self):
        self.assertEqual(self.server._grup_detay("xyz"), dict(kod="xyz", veri_yok=True))
        self.assertEqual(self.server._grup_detay("scalp"), dict(kod="scalp", veri_yok=True))        # Master veritabanı henüz yok

    def test_gruplar_sirasi_degismedi(self):
        sahte = lambda kod: mock.Mock(return_value=dict(kod=kod))
        with mock.patch.object(O, "grup_solana", sahte("solana")), mock.patch.object(O, "grup_hl", sahte("hl")), \
             mock.patch.object(O, "grup_btc", sahte("btc")), mock.patch.object(O, "grup_scalp", sahte("scalp")), \
             mock.patch.object(self.server, "_btc_canli_fiyat", lambda: None):
            gruplar, ayar = self.server._gruplar()
        self.assertEqual([g["kod"] for g in gruplar], list(self.server.GRUP_KODLARI)); self.assertIsInstance(ayar, dict)


if __name__ == "__main__":
    unittest.main()
