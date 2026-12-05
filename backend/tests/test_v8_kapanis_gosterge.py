"""Kapanış görevi 3: 8.0.2 gösterge varyantlarının BAĞIMSIZ referans uygulamalarıyla karşılaştırılması (RWI, KVO, McGinley, DPO,
UTC oturum VWAP tamlığı, sıfır hacim) ve kart alanları. Referanslar burada yayımlanmış tanımlardan ayrıca yazıldı; motor kodu
kullanılmaz (yalnız çıktısı karşılaştırılır)."""
import math, os, random, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora.scalp_gosterge import Gostergeler
from nexora.v8 import kartlar as KR

T0 = 1796083200                     # Pazartesi 00:00 UTC (hafta ve gün başı)


def seri(n, tf=900, tohum=7, hacim=True):
    rng = random.Random(tohum); c = 100.0; out = []
    for i in range(n):
        o = c; c = o * math.exp(rng.gauss(0, 0.004)); h = max(o, c) * (1 + abs(rng.gauss(0, .002))); l = min(o, c) * (1 - abs(rng.gauss(0, .002)))
        v = rng.uniform(5, 50) if hacim else 0.0
        out.append((T0 + i * tf, o, h, l, c, v, v * .4))
    return out


def calis(ms, surum="8.0.2"):
    g = Gostergeler(surum); return [dict(g.ekle(m)) for m in ms]


def isaret(x, tol=0.0):
    return 0 if abs(x) <= tol else (1 if x > 0 else -1)


def ema_seri(xs, n):
    out = []; v = None; buf = []
    for x in xs:
        if v is None:
            buf.append(x); v = sum(buf) / n if len(buf) == n else None
        else: v += 2 / (n + 1) * (x - v)
        out.append(v)
    return out


class Referans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ms = seri(900); cls.g = calis(cls.ms)

    def test_rwi_poulos(self):
        ms = self.ms; tr = [None] + [max(ms[i][2] - ms[i][3], abs(ms[i][2] - ms[i - 1][4]), abs(ms[i][3] - ms[i - 1][4])) for i in range(1, len(ms))]
        kars = 0
        for i in range(30, len(ms)):
            rh = rl = 0.0
            for n in range(2, 15):
                atr = sum(tr[i - n + 1:i + 1]) / n; k = atr * math.sqrt(n)
                rh = max(rh, (ms[i][2] - ms[i - n][3]) / k); rl = max(rl, (ms[i - n][2] - ms[i][3]) / k)
            self.assertEqual(self.g[i]["x_rwi"], isaret(rh - rl, 1e-9 * ms[i][4]), i); kars += 1
        self.assertGreater(kars, 800)

    def test_kvo_stockcharts(self):
        ms = self.ms; vf = []; trend = cm = dm_once = None
        for i in range(1, len(ms)):
            h, l, c, v = ms[i][2], ms[i][3], ms[i][4], ms[i][5]
            a, b = sum(ms[i][2:5]) / 3, sum(ms[i - 1][2:5]) / 3
            T = 1 if a > b else -1 if a < b else (trend or 0); dm = h - l
            cm = dm if cm is None else (cm + dm if T == trend else dm_once + dm)
            vf.append(v * 2 * (dm / cm - 1) * T * 100 if cm > 0 else 0.0); trend, dm_once = T, dm
        k1, k2 = ema_seri(vf, 34), ema_seri(vf, 55)
        kvo = [None if b is None else a - b for a, b in zip(k1, k2)]
        sig = ema_seri([x for x in kvo if x is not None], 13); sig = [None] * (len(kvo) - len(sig)) + sig
        esit = 0
        for j in range(120, len(kvo)):
            i = j + 1; r = self.g[i]["x_kvo"]
            if sig[j] is None: continue
            self.assertEqual(r, isaret(kvo[j] - sig[j], 1e-9 * max(1.0, ms[i][4])), i); esit += 1
        self.assertGreater(esit, 600)

    def test_mcginley_asiri_dusus_sonlu_pozitif(self):
        ms = seri(80); ms += [(ms[-1][0] + 900 * (k + 1), 1.0, 1.01, 0.99, 1.0, 10.0, 4.0) for k in range(40)]   # %99 çöküş
        g = calis(ms); gs = Gostergeler("8.0.2")
        for m in ms: gs.ekle(m)
        md = gs.ek.mg
        self.assertTrue(md is not None and math.isfinite(md) and 0 < md <= 200)
        self.assertTrue(all(x["x_mcginley"] in (-1, 0, 1, None) for x in g))

    def test_dpo_ortalanmamis_varyant_ve_gelecek_yok(self):
        c = [m[4] for m in self.ms]
        for i in range(40, len(c)):
            sma_eski = sum(c[i - 11 - 19:i - 11 + 1]) / 20                  # 11 mum önceki SMA 20 (ortalanmış DPO geleceği ister)
            self.assertEqual(self.g[i]["x_dpo"], isaret(c[i] - sma_eski, 1e-9 * c[i]))
        k = {x["kod"]: x for x in KR.kartlar()}["dpo"]
        self.assertIn("ortalanmamış", str(k)); self.assertIn("available_at", str(k))

    def test_gunluk_vwap_oturum_basi_gorulmeden_yok(self):
        ms = seri(300, tf=900)[40:]                                          # gün ortasından başlayan servis
        g = calis(ms)
        gun2 = next(i for i, m in enumerate(ms) if m[0] % 86400 == 0)
        self.assertTrue(all(x["vwap"] is None for x in g[:gun2]))
        self.assertIsNotNone(g[gun2 + 5]["vwap"])
        delik = ms[:gun2 + 10] + ms[gun2 + 12:]                              # oturum içinde boşluk → o oturumda VWAP yok
        g2 = calis(delik)
        self.assertTrue(all(x["vwap"] is None for x in g2[gun2 + 10:gun2 + 40]))

    def test_sifir_hacim_yon_uretmez(self):
        g = calis(seri(400, hacim=False))[-1]
        for k in ("x_kvo", "x_vwma20", "x_efi", "x_pvt"):
            self.assertIn(g.get(k), (0, None), k)

    def test_kart_alanlari(self):
        kart = KR.kartlar()
        self.assertGreaterEqual(len(kart), 124)
        for k in kart:
            for alan in ("kod", "tip", "lisans", "kaynak", "formul", "parametre", "veri", "isinma_mum"):
                self.assertIn(alan, k, (k.get("kod"), alan))


if __name__ == "__main__":
    unittest.main()
