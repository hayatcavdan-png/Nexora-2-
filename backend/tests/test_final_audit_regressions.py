"""Offline, temporary SQLite/NPZ fixtures only. No account or exchange connection."""
import tempfile
import unittest
from pathlib import Path
import numpy as np
import havuz_lab as lab
from nexora import hl_paper as paper
from test_hl_paper import kur, IYI, sinyal, kapat

class ArchiveClock(unittest.TestCase):
    def test_exact_labels_resume_after_a_missing_minute(self):
        with tempfile.TemporaryDirectory() as td:
            a = Path(td)
            t = np.delete(np.arange(120, dtype=np.int64) * 60, 7)
            p = np.arange(len(t), dtype=float) + 100
            price = a / "BTCUSDT.npz"
            np.savez(price, t=t, o=p, h=p+1, l=p-1, c=p+.1, v=p*0+1, vb=p*0+.5)
            lab.uret(str(price), td)
            with np.load(a / "BTC_60.npz") as result:
                self.assertIn(60*90, result["t"].tolist())
                self.assertNotIn(60*7, result["t"].tolist())
                self.assertEqual(len(result["t"]), 117)
    def test_gap_inside_outcome_horizon_cannot_be_bridged(self):
        t = np.array([0,60,120,240,300,360,420])
        self.assertIsNone(lab._etiket_indeksleri(t,120,180))
        self.assertEqual(lab._etiket_indeksleri(t,240,180),(3,5))
    def test_reject_duplicate_minute(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "BTCUSDT.npz"
            p = np.array([10.,11.,12.])
            np.savez(f,t=[0,60,60],o=p,h=p+1,l=p-1,c=p,v=p,vb=p)
            with self.assertRaisesRegex(ValueError,"tekrarlı"):
                lab.uret(str(f),td)
    def test_btc_loader_rejects_mixed_asset_and_invalid_profile(self):
        with tempfile.TemporaryDirectory() as td:
            for asset in ("BTC","ETH"):
                Path(td,asset+"_14400.npz").touch()
            with self.assertRaisesRegex(ValueError,"karışık"):
                lab.yukle(td,"btc",14400)
            with self.assertRaisesRegex(ValueError,"Desteklenmeyen"):
                lab.yukle(td,"btc",60)

class LedgerIdentity(unittest.TestCase):
    def test_open_equity_and_summary_do_not_count_entry_fee_twice(self):
        path, db = kur()
        p = paper.HlPaper(db, saat=lambda: 1_000_000.)
        try:
            sinyal(db,IYI,"BTC",1,100.,1_000_000.,defter=100.)
            p.adim({"BTC":100.},now=1_000_001.)
            fee=15*paper.TAKER_PCT/100
            self.assertAlmostEqual(p.varlik(),100-fee,places=6)
            self.assertEqual(paper.ozet(path,now=1_000_002.)["varlik"],round(100-fee,2))
            p.adim({"BTC":100.},now=1_000_002.)
            self.assertAlmostEqual(p.varlik(),100-fee,places=6)
        finally:
            db.close()
    def test_short_exit_fee_is_based_on_smaller_exit_notional(self):
        path, db = kur()
        p = paper.HlPaper(db,saat=lambda:1_000_000.)
        try:
            sid=sinyal(db,IYI,"ETH",-1,100.,1_000_000.,defter=100.)
            p.adim({"ETH":100.},now=1_000_001.)
            kapat(db,sid,90.)
            p.adim({"ETH":90.},now=1_000_002.)
            row=db.execute("SELECT * FROM hlp_poz").fetchone()
            fee=(15+13.5)*paper.TAKER_PCT/100
            self.assertAlmostEqual(row["ucret"],fee,places=7)
            self.assertAlmostEqual(row["pnl"],1.5-fee,places=6)
            self.assertAlmostEqual(p.varlik(),100+1.5-fee,places=6)
        finally:
            db.close()

class EntryDeadline(unittest.TestCase):
    def test_late_quote_cannot_beat_the_expiry_timer_or_seed_training(self):
        import sqlite3
        from nexora import scalp_master as master
        from test_scalp_master import NOW, karar
        db = sqlite3.connect(":memory:")
        try:
            m=master.Master(db, saat=lambda:NOW, karne={})
            m.karar([karar()],{"BTC":{"ok":True}},NOW)
            self.assertEqual(db.execute("SELECT durum FROM sm_islem").fetchone()[0],"bekliyor")
            m.gozlemler["BTC"]=[[60,NOW,[0.]*20,None,None,None]]
            m.fiyat("BTC",NOW+master.GIRIS_BEKLE_SN+1,100.)
            self.assertEqual(db.execute("SELECT durum FROM sm_islem").fetchone()[0],"gecersiz")
            self.assertEqual(m.gozlemler["BTC"],[])
        finally:
            db.close()
