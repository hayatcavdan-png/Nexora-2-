"""V20 Aşama 13: günlük zarar kapısı bayat fiyatla gizlenemez (Paper.risk_equity)."""
import os, sys, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora.core import Paper, FIYAT_TAZELIK_S       # noqa: E402

TOK = "BAYAT" + "1" * 39


class BayatFiyatTests(unittest.TestCase):
    def setUp(self):
        self.p = Paper()
        self.p._roll_day()
        with self.p.lock:
            self.p.db.execute("INSERT INTO positions(token,qty,cost,last_price,wallet) VALUES(?,?,?,?,?)",
                              (TOK, 100.0, 100.0, 1.0, "W"))       # giriş fiyatı 1.0
            self.p._set("cash", self.p.cash() - 100.0)
            self.p.db.commit()

    def test_taze_fiyat_aynen_kullanilir(self):
        self.p.mark_price(TOK, 1.5)
        self.assertAlmostEqual(self.p.risk_equity(), self.p.equity())

    def test_bayat_yuksek_fiyat_kazanc_saymaz(self):
        self.p.mark_price(TOK, 1.5)
        gelecek = time.time() + FIYAT_TAZELIK_S + 1
        self.assertAlmostEqual(self.p.risk_equity(gelecek), self.p.cash() + 100.0)     # giriş fiyatıyla
        self.assertGreater(self.p.equity(), self.p.risk_equity(gelecek))               # görüntüleme değişmedi

    def test_bayat_dusuk_fiyat_zarari_gizlemez(self):
        self.p.mark_price(TOK, 0.4)
        gelecek = time.time() + FIYAT_TAZELIK_S + 1
        self.assertAlmostEqual(self.p.risk_equity(gelecek), self.p.cash() + 40.0)

    def test_hic_isaretlenmemis_pozisyon_muhafazakar(self):
        with self.p.lock:
            self.p.db.execute("UPDATE positions SET last_price=9.0 WHERE token=?", (TOK,))
        self.assertAlmostEqual(self.p.risk_equity(), self.p.cash() + 100.0)

    def test_gunluk_zarar_kapisi_bayat_fiyati_kullanmaz(self):
        self.p.ayar_degistir({"daily_loss_pct": 0.05})
        with self.p.lock:
            self.p._set("day_start", self.p.cash() + 100.0)
            self.p._set("cash", self.p.cash() - 60.0)                                    # gerçekleşmiş %6 zarar
            self.p.db.execute("UPDATE positions SET last_price=1.7 WHERE token=?", (TOK,))   # sahte kâr...
            self.p._set(f"mark_ts:{TOK}", time.time() - FIYAT_TAZELIK_S - 5)              # ...ama bayat
        r, _ = self.p.precheck("buy", "YENI" + "1" * 40, 0, "W2")
        self.assertEqual(r, "günlük zarar limiti")


if __name__ == "__main__":
    unittest.main()
