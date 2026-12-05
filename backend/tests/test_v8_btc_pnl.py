"""NEW-BTC-PNL: core.Paper kayıtlı satış K/Z'si alış ücretini içermez; ücret dahil atıf nakitle mutabık olur. Kayıt değişmez."""
import os, tempfile, unittest

from nexora import core
from nexora.v8 import btc_pnl as B


class Atif(unittest.TestCase):
    def test_gercek_motorla_mutabakat_ve_kayit_degismez(self):
        yol = os.path.join(tempfile.mkdtemp(), "p.db")
        p = core.Paper(yol, dagit=False)
        fee = core.CFG["net_fee_usd"]
        p.record_buy("b1", "w", "BTC", 20.0, 2_000_000, 8)              # 0,02 BTC
        p.record_sell("s1", "w", "BTC", 22.0)
        p.record_buy("b2", "w", "ETH", 10.0, 5_000_000, 8)               # açık kalır
        kayit = [tuple(r) for r in p.db.execute("SELECT event_id, pnl FROM trades ORDER BY id")]
        satir, nakit = B.oku(yol)
        a = B.atif(satir, p.start_cash, nakit)
        self.assertAlmostEqual(a["kayitli_pnl"], 22.0 - fee - 20.0)            # kayıtlı tanım değişmedi (denetim kimliği)
        self.assertAlmostEqual(a["ucret_dahil_pnl"], 22.0 - 2 * fee - 20.0)    # kaynak: trades.pnl_ucretli (yeni sütun)
        self.assertAlmostEqual(a["alis_ucreti_farki"], fee)
        self.assertAlmostEqual(p.db.execute("SELECT pnl_ucretli FROM trades WHERE event_id='s1'").fetchone()[0], 22.0 - 2 * fee - 20.0)
        self.assertTrue(a["mutabik"], a)
        self.assertAlmostEqual(a["acik_maliyet"], 10.0); self.assertAlmostEqual(a["acik_alis_ucreti"], fee)
        self.assertEqual(kayit, [tuple(r) for r in p.db.execute("SELECT event_id, pnl FROM trades ORDER BY id")])
        self.assertFalse(a["yazma"])

    def test_eski_pozisyon_eski_kural_gecmis_yazilmaz(self):
        """Göç öncesi açılmış pozisyon (alis_ucreti NULL): satış eski kuralla kaydedilir, atıf alış ücretini ayrıca düşer."""
        yol = os.path.join(tempfile.mkdtemp(), "p.db")
        p = core.Paper(yol, dagit=False); fee = core.CFG["net_fee_usd"]
        p.record_buy("b1", "w", "BTC", 20.0, 2_000_000, 8)
        p.db.execute("UPDATE positions SET alis_ucreti=NULL"); p.db.commit()     # eski şema satırını taklit
        p.record_sell("s1", "w", "BTC", 22.0)
        r = p.db.execute("SELECT pnl, pnl_ucretli FROM trades WHERE event_id='s1'").fetchone()
        self.assertAlmostEqual(r[0], 22.0 - fee - 20.0); self.assertIsNone(r[1])
        satir, nakit = B.oku(yol); a = B.atif(satir, p.start_cash, nakit)
        self.assertAlmostEqual(a["ucret_dahil_pnl"], 22.0 - 2 * fee - 20.0); self.assertTrue(a["mutabik"], a)

    def test_dis_nakit_hareketi_fark_olarak_raporlanir(self):
        satir = [dict(id=1, ts=1, token="X", side="buy", qty=1.0, price=10.0, fee=0.5, pnl=0, decision="KOPYALANDI"),
                 dict(id=2, ts=2, token="X", side="sell", qty=1.0, price=12.0, fee=0.5, pnl=1.5, decision="KOPYALANDI"),
                 dict(id=3, ts=3, token="Y", side="buy", qty=0, price=1.0, fee=0, pnl=0, decision="REDDEDİLDİ")]
        a = B.atif(satir, 100.0, 105.0)
        self.assertAlmostEqual(a["ucret_dahil_pnl"], 1.0); self.assertAlmostEqual(a["mutabakat_farki"], 4.0)
        self.assertFalse(a["mutabik"])


if __name__ == "__main__":
    unittest.main()
