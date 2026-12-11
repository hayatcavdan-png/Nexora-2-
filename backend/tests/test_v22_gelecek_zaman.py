"""V22-08: gelecek tarihli fiyat/dolum/sinyal zaman damgası reddedilir (risk özsermayesi + PAPER motorları).
Ağa çıkılmaz, emir yolu yoktur; yalnız mevcut PAPER ölçüm motorlarının kabul koşulu sınanır."""
import os, sqlite3, sys, tempfile, time, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora import hl, hl_paper as P, scalp_havuz as H          # noqa: E402
from nexora.core import Paper, GELECEK_TOLERANS_S                # noqa: E402

TOK = "GELECEK" + "1" * 37
W = "0xabc0000000000000000000000000000000000001"


class RiskEquityGelecek(unittest.TestCase):
    def setUp(self):
        self.p = Paper(); self.p._roll_day()
        with self.p.lock:
            self.p.db.execute("INSERT INTO positions(token,qty,cost,last_price,wallet) VALUES(?,?,?,?,?)", (TOK, 100.0, 100.0, 1.0, "W"))
            self.p._set("cash", self.p.cash() - 100.0); self.p.db.commit()

    def test_gelecek_tarihli_yuksek_fiyat_kazanc_saymaz(self):
        self.p.mark_price(TOK, 1.5)
        simdi = time.time()
        with self.p.lock:
            self.p._set(f"mark_ts:{TOK}", simdi + 3600)                                   # saat kayması / bozuk veri
        self.assertAlmostEqual(self.p.risk_equity(simdi), self.p.cash() + 100.0)          # giriş fiyatıyla
        with self.p.lock:
            self.p._set(f"mark_ts:{TOK}", simdi + GELECEK_TOLERANS_S - 1)                 # tolerans içi: taze
        self.assertAlmostEqual(self.p.risk_equity(simdi), self.p.cash() + 150.0)


class Ist:
    def __init__(self): self.mids, self.fills = {"BTC": 100.0}, {}
    def ortalar(self): return dict(self.mids)
    def dolumlar(self, w, bas_ms): return [f for f in self.fills.get(w, []) if f["time"] >= bas_ms]
    def lider(self): return []


def d(tid, t, coin="BTC", side="B", sz=1, bas=0, px=99.0):
    return dict(tid=tid, time=int(t * 1000), coin=coin, side=side, sz=str(sz), startPosition=str(bas), px=str(px))


class HlOlcerGelecek(unittest.TestCase):
    def test_gelecek_dolum_olcum_acmaz_tolerans_ici_acar(self):
        ist = Ist(); o = hl.Olcer(os.path.join(tempfile.mkdtemp(), "h.db"), ist, saat=lambda: 10_000.0)
        ist.fills[W] = [d(1, 10_000 + 3600)]
        self.assertEqual(o.tur([W])["acilan"], 0)
        ist2 = Ist(); o2 = hl.Olcer(os.path.join(tempfile.mkdtemp(), "h.db"), ist2, saat=lambda: 10_000.0)
        ist2.fills[W] = [d(1, 10_000 + hl.GELECEK_TOLERANS_SN - 1)]
        self.assertEqual(o2.tur([W])["acilan"], 1)


class ScalpHavuzGelecek(unittest.TestCase):
    def test_gelecek_dolum_kopyalanmaz(self):
        now = 1_796_126_400.0
        h = H.Havuz(sqlite3.connect(os.path.join(tempfile.mkdtemp(), "h.db")), saat=lambda: now)
        f = dict(time=int((now + 3600) * 1000), coin="BTC", px="100000", sz="1", side="B", startPosition="0", closedPnl="0",
                 fee="0", crossed=True, tid=1, liquidation=None, dir="Open Long")
        self.assertIsNone(h.dolum("0xa", f, {"BTC": 100_000.0}, now))
        self.assertEqual(h.db.execute("SELECT COUNT(*) FROM sh_poz").fetchone()[0], 0)


class HlPaperGelecek(unittest.TestCase):
    def test_gelecek_sinyal_atlanir(self):
        yol = os.path.join(tempfile.mkdtemp(), "h.db")
        class Bos:
            def ortalar(self): return {}
        o = hl.Olcer(yol, Bos(), saat=lambda: 1_000_000.0); db = o.db
        db.execute("INSERT INTO hl_kadro VALUES(?, 'kopya', 0, 'test')", (W,))
        for i in range(30):
            db.execute("""INSERT INTO hl_sinyal(wallet, coin, yon, kaynak_px, giris_ts, giris_px, durum, getiri_pct, getiri_net_pct)
                          VALUES(?,?,?,?,?,?,'kapandi',?,?)""", (W, "OLD", 1, 1.0, 990_000.0 + i, 1.0, 0.5, 0.5))
        db.commit()
        p = P.HlPaper(db, saat=lambda: 1_000_000.0)
        db.execute("""INSERT INTO hl_sinyal(wallet, coin, yon, kaynak_px, giris_ts, giris_px, giris_defter, durum)
                      VALUES(?,?,?,?,?,?,?,'acik')""", (W, "BTC", 1, 100.0, 1_000_010.0 + 3600, 100.0, 100.0)); db.commit()
        self.assertEqual(p.adim({"BTC": 100.0}, now=1_000_010.0)["acilan"], 0)
        neden = [x[0] for x in db.execute("SELECT neden FROM hlp_atla")]
        self.assertTrue(any("gelecek tarihli" in n for n in neden))


if __name__ == "__main__":
    unittest.main()
