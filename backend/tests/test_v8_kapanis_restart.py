"""Kapanış görevi 1: restart/ısınma paritesi (AUDIT-07, P0-1) ve NPZ–manifest süreç ölümü kurtarma."""
import os, random, sys, tempfile, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np

from nexora import gosterge_havuzu as GH
from nexora import havuz_golge as HG
from nexora.scalp_gosterge import Gostergeler
from nexora.v8 import manifest as MAN, zaman as Z


def _seri(n, tf=60, tohum=1027, kayma=37):
    rng = random.Random(tohum); t0 = (1795996800 // (tf * Z.CAPA_R)) * tf * Z.CAPA_R + kayma * tf
    out = []; c = 100.0
    for i in range(n):
        o = c; c = o * (1 + rng.uniform(-.006, .006)); v = rng.uniform(1, 15)
        out.append((t0 + i * tf, o, max(o, c) + .1, min(o, c) - .1, c, v, v * .4))
    return out


class RestartParitesi(unittest.TestCase):
    def test_bulgu_yeniden_uretilir_capasiz(self):
        """Denetimdeki bulgu: düz (çapasız) durum 250 mumluk ısınmayla sürekli akıştan farklı oy verir."""
        ms = _seri(360)
        def uret(rows):
            g = Gostergeler("8.0.2"); return [GH.oylar(g.ekle(r)) for r in rows]
        p = Z.yeniden_baslatma_paritesi(ms, uret, 250, [250, 300, 350])
        self.assertEqual(p["karsilastirilan"], 180)
        self.assertGreater(p["farkli"], 0)                         # 8.0.1 tarzı ısınma eşliği garanti etmez

    def test_capali_kafes_sifir_fark(self):
        ms = _seri(3400)
        def uret(rows):
            return [None if g is None else GH.oylar(g) for _, g in Z.capali_seri(rows, 60, lambda: Gostergeler("8.0.2"))]
        tam = uret(ms); gecerli = sum(x is not None for x in tam)
        self.assertGreater(gecerli, 2000)
        kars = fark = 0
        for bas in (1000, 1500, 1777, 2400, 3000):
            parca = uret(ms[bas - (Z.CAPA_R + 1):])
            for j, v in enumerate(parca):
                i = bas - (Z.CAPA_R + 1) + j
                if v is None: continue                             # yetersiz geçmiş: ABSTAIN (asla farklı değer değil)
                kars += 1; fark += v != tam[i]
            self.assertTrue(all(v is not None for v in parca[Z.CAPA_R + 1:]))
        self.assertGreater(kars, 5000); self.assertEqual(fark, 0)

    def test_skor_ve_karar_paritesi_canli_okumalar(self):
        """havuz_golge.okumalar (canlı) ile lab çapalı serisi aynı mum için aynı göstergeleri verir."""
        ms = _seri(2600, tf=900)
        tam = dict(Z.capali_seri(ms, 900, lambda: Gostergeler("8.0.2")))
        for bit in (1500, 2000, 2599):
            canli = HG.okumalar(ms[bit - 1000:bit + 1], 1, "8.0.2")[0]
            self.assertEqual(GH.oylar(canli[1]), GH.oylar(tam[canli[0]]))

    def test_bosluk_tekrar_sirasiz_abstain(self):
        ms = _seri(2200)
        c = Z.CapaliOzellik(60, lambda: Gostergeler("8.0.2"))
        for m in ms[:2000]: c.ekle(m)
        with self.assertRaises(ValueError): c.ekle(ms[1999])         # tekrar
        with self.assertRaises(ValueError): c.ekle(ms[1500])         # sırasız
        g, bilgi = c.ekle(ms[2100])                                  # boşluk: bütün kafesler geçersiz → karar yok
        self.assertIsNone(g); self.assertIsNone(bilgi["kafes"])
        g, _ = c.ekle(ms[2101], tam=False)                           # eksik mum da kafesleri geçersiz kılar
        self.assertIsNone(g)
        self.assertIsNone(HG.karar_kaydi(None, None)["yon"])         # canlı: g None → yön yok

    def test_gelecek_degisince_gecmis_karar_degismez(self):
        ms = _seri(2500)
        a = Z.capali_seri(ms, 60, lambda: Gostergeler("8.0.2"))
        b = Z.capali_seri(ms[:2000] + [(t, o * 2, h * 2, l * 2, c_ * 2, v, vb) for t, o, h, l, c_, v, vb in ms[2000:]], 60,
                          lambda: Gostergeler("8.0.2"))
        self.assertEqual([GH.oylar(g) if g else None for _, g in a[:2000]], [GH.oylar(g) if g else None for _, g in b[:2000]])


class ManifestSurecOlumu(unittest.TestCase):
    def test_npz_yayimlandi_manifest_yazilmadan_olum(self):
        import havuz_lab as L
        with tempfile.TemporaryDirectory() as d:
            yol = os.path.join(d, "BTC_14400.npz")
            pid = os.fork()
            if pid == 0:                                             # çocuk: NPZ bağlandıktan hemen sonra, manifestten önce ölür
                MAN.kaydet = lambda *a, **k: os._exit(9)
                try: L._kaydet(yol, [1, 2], [0] * 2 * L.K, [1, 1], [True, True], [1, -1], [0.1, -0.1])
                finally: os._exit(0)
            _, st = os.waitpid(pid, 0); self.assertEqual(os.WEXITSTATUS(st), 9)
            self.assertTrue(os.path.exists(yol))
            with self.assertRaises(ValueError): MAN.dogrula(d, ["BTC_14400.npz"], "btc", 14400)   # manifestsiz: reddedilir
            k = MAN.kurtar(d); self.assertEqual(k["yetim"], ["BTC_14400.npz"])
            self.assertTrue(os.path.exists(os.path.join(d, "_yetim", "BTC_14400.npz")))
            L._kaydet(yol, [1, 2], [0] * 2 * L.K, [1, 1], [True, True], [1, -1], [0.1, -0.1])   # yeniden üretim çalışır
            MAN.dogrula(d, ["BTC_14400.npz"], "btc", 14400)
            self.assertEqual(MAN.kurtar(d), dict(yetim=[], kayip=[]))


if __name__ == "__main__":
    unittest.main()
