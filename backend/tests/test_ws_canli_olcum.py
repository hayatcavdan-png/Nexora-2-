import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ws_canli_olcum as W


class Sahte:
    def __init__(self, cift): self.cift, self.kapandi, self.adimlar = cift, False, 0
    def adim(self): self.adimlar += 1
    def al(self, timeout=0.5): return [1, 2]
    def ozet(self): return dict(mod="cift" if self.cift else "tek", kapsama={"BTC": True}, kuyruk=0)
    def kapat(self): self.kapandi = True


class CanliOlcum(unittest.TestCase):
    def test_dilim_sure_ve_kapanis(self):
        t = [0.0]; ys = []
        def saat(): return t[0]
        def uyu(_): t[0] += 1.0
        def yap(): ys.append(Sahte(False)); return ys[-1]
        r = W.dilim_olc(yap, 5, saat=saat, uyu=uyu, anlik_sn=2)
        self.assertEqual(r["etiket"], "GERCEK_AG"); self.assertEqual(r["mesaj"], 10); self.assertTrue(ys[0].kapandi)
        self.assertEqual(len(r["anliklar"]), 2)

    def test_azami_sure_ve_plan(self):
        gorulen = []
        def olc(yap, s): y = yap(); gorulen.append((y.cift, s)); return dict(mesaj_sn=0, cpu_sn=0, rss_mb=0)
        r = W.calistir(99999, "ikisi", ["BTC"], yap=Sahte, olc=olc)
        self.assertEqual(r["toplam_sn"], 600); self.assertEqual(gorulen, [(False, 300), (True, 300)])
        self.assertFalse(r["emir"] or r["hesap_erisimi"] or r["db_yazma"])
        self.assertEqual(W.calistir(1, "tek", ["BTC"], yap=Sahte, olc=olc)["toplam_sn"], 10)


if __name__ == "__main__":
    unittest.main()
