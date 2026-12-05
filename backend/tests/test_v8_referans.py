"""Madde 3: 8.0.2 gösterge formülleri için BAĞIMSIZ referans uygulamaları (yayımlanmış tanımlardan, motor kodu kullanılmadan)
ve motorun oyu ile işaret eşitliği. Kayan nokta eşiğine çok yakın (|fark| ≤ 1e-7·fiyat) satırlar karşılaştırılmaz. Ayrıca düz
fiyat / sıfır hacim, UTC oturum ve 8.0.1 birebir koruma (oy dizisi parmak izi). Sentetik veri."""
import hashlib, json, math, os, random, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nexora import gosterge_havuzu as GH  # noqa: E402
from nexora.scalp_gosterge import Gostergeler  # noqa: E402

T0 = 1_795_996_800                                   # pazartesi 00:00 UTC


def mumlar(n, tohum=7, tf=60, t0=T0, sifir_hacim=0.0):
    r = random.Random(tohum); c = 100.0; out = []
    for i in range(n):
        o = c; c = max(1.0, c * (1 + r.gauss(0, 0.003))); h = max(o, c) * (1 + abs(r.gauss(0, 0.001)))
        l = min(o, c) * (1 - abs(r.gauss(0, 0.001))); v = 0.0 if r.random() < sifir_hacim else r.uniform(1, 40)
        out.append((t0 + i * tf, o, h, l, c, v, v * 0.5))
    return out


def ema_tv(xs, n):
    """TradingView ta.ema: ilk n geçerli değerin SMA'sıyla tohumlanır."""
    k = 2 / (n + 1); out = []; v = None; pen = []
    for x in xs:
        if x is None: out.append(None); continue
        if v is None:
            pen.append(x)
            if len(pen) == n: v = sum(pen) / n
        else:
            v += k * (x - v)
        out.append(v)
    return out


def sma(xs, n):
    return [None if i + 1 < n else sum(xs[i + 1 - n:i + 1]) / n for i in range(len(xs))]


def sgn(x): return (x > 0) - (x < 0)


class Referans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = mumlar(1500)
        g = Gostergeler("8.0.2"); cls.oy = [GH.oylar(g.ekle(x)) for x in cls.m]
        cls.c = [x[4] for x in cls.m]; cls.h = [x[2] for x in cls.m]; cls.l = [x[3] for x in cls.m]; cls.v = [x[5] for x in cls.m]

    def esle(self, kod, ref, bas=300, en_az=500, tol=1e-7):
        n = uyum = 0; ilk = None
        for i in range(bas, len(self.m)):
            r = ref[i]; o = self.oy[i][kod]
            if r is None or o is None or abs(r) <= tol * self.c[i]: continue
            n += 1; uyum += o == sgn(r)
            if o != sgn(r) and ilk is None: ilk = (i, o, r)
        self.assertGreater(n, en_az, kod); self.assertEqual(uyum, n, f"{kod}: {uyum}/{n} ilk fark {ilk}")

    def test_trix_hutson(self):
        e1 = ema_tv(self.c, 15); e2 = ema_tv(e1, 15); e3 = ema_tv(e2, 15)
        ref = [None] + [None if a is None or b is None else 100 * (b / a - 1) for a, b in zip(e3, e3[1:])]
        self.esle("trix", ref)

    def test_dpo_yer_degistirmeli(self):
        s = sma(self.c, 20)                                          # DPO(20): fiyat − SMA20, 20/2+1 = 11 mum önce
        self.esle("dpo", [None if i < 11 or s[i - 11] is None else self.c[i] - s[i - 11] for i in range(len(self.c))])

    def test_rwi_poulos(self):
        tr = [self.h[0] - self.l[0]] + [max(h, c1) - min(l, c1) for h, l, c1 in zip(self.h[1:], self.l[1:], self.c)]
        ref = [None] * len(self.c)
        for i in range(15, len(self.c)):
            rh = rl = 0.0
            for n in range(2, 15):
                k = sum(tr[i - n + 1:i + 1]) / n * math.sqrt(n)
                rh = max(rh, (self.h[i] - self.l[i - n]) / k); rl = max(rl, (self.h[i - n] - self.l[i]) / k)
            ref[i] = rh - rl
        self.esle("rwi", ref)

    def test_klinger_stockcharts(self):
        vf = [None]; tr_ = cm = dm_ = None
        for i in range(1, len(self.c)):
            a = (self.h[i] + self.l[i] + self.c[i]) / 3; b = (self.h[i - 1] + self.l[i - 1] + self.c[i - 1]) / 3
            T = 1 if a > b else -1 if a < b else (tr_ or 0); dm = self.h[i] - self.l[i]
            cm = dm if cm is None else (cm + dm if T == tr_ else dm_ + dm)
            vf.append(self.v[i] * 2 * (dm / cm - 1) * T * 100 if cm > 0 else 0.0); tr_, dm_ = T, dm
        f, s_ = ema_tv(vf, 34), ema_tv(vf, 55)
        kvo = [None if a is None or b is None else a - b for a, b in zip(f, s_)]
        sig = ema_tv(kvo, 13)
        self.esle("kvo", [None if a is None or b is None else a - b for a, b in zip(kvo, sig)])

    def test_mcginley(self):
        e = ema_tv(self.c, 14); md = None; ref = []
        for c, ei in zip(self.c, e):
            if md is None: md = ei
            elif md > 0: md += (c - md) / max(1.0, 14 * (c / md) ** 4)
            ref.append(None if md is None else c - md)
        self.esle("mcginley", ref)

    def test_utc_gun_acilisi_ve_vwap_oturumu(self):
        acilis = None; pv = vv = 0.0; ref_a = []; ref_v = []
        for t, o, h, l, c, v, _ in self.m:
            if t % 86400 == 0: acilis = o; pv = vv = 0.0
            tp = (h + l + c) / 3; pv += tp * v; vv += v
            ref_a.append(None if acilis is None else c - acilis); ref_v.append(c - pv / vv if vv else None)
        self.esle("gun_acilis", ref_a, bas=1)
        self.esle("vwap", ref_v, bas=30, en_az=400)

    def test_oturum_ortasindan_baslayinca_oy_yok(self):
        g = Gostergeler("8.0.2"); o = [GH.oylar(g.ekle(x)) for x in mumlar(300, t0=T0 + 3600)]
        self.assertTrue(all(x["gun_acilis"] is None and x["vwap"] is None for x in o))   # gün başı görülmedi


class SinirDurumlari(unittest.TestCase):
    def test_duz_fiyat_ve_sifir_hacim_sahte_yon_yok(self):
        g = Gostergeler("8.0.2"); son = {}
        for i in range(500): son = GH.oylar(g.ekle((T0 + 60 * i, 50.0, 50.0, 50.0, 50.0, 0.0, 0.0)))
        self.assertFalse([k for k, v in son.items() if v not in (None, 0)])

    def test_sifir_hacimli_mumlar_sonlu_kalir(self):
        g = Gostergeler("8.0.2"); s = {}
        for x in mumlar(800, tohum=3, sifir_hacim=0.4):
            s = g.ekle(x)
            for k, v in s.items():
                if isinstance(v, float): self.assertTrue(math.isfinite(v), k)
        self.assertTrue(all(v in (None, -1, 0, 1) for v in GH.oylar(s).values()))

    def test_8_0_1_birebir_korunur(self):
        """8.0.1 oy dizisi parmak izi: v8 değişiklikleri 8.0.1 varyantını değiştirmez (değer 131bc821'de ölçüldü)."""
        g = Gostergeler("8.0.1"); h = hashlib.sha256()
        for x in mumlar(800, tohum=21): h.update(json.dumps(GH.oylar(g.ekle(x)), sort_keys=True).encode())
        self.assertEqual(h.hexdigest()[:16], PARMAK_IZI_801)


class Kartlar(unittest.TestCase):
    def test_124_kart_kimlikleri_korunur_ve_alanlar_tam(self):
        from nexora.v8 import kartlar as K
        k = K.kartlar(olc=False)
        self.assertEqual(len(k), 124)
        self.assertEqual(hashlib.sha256(",".join(x["kod"] for x in k).encode()).hexdigest()[:16], "e0e35ddc32bf0d12")   # 131bc821 sırası
        for x in k:
            for a in ("tip", "lisans", "lisans_durumu", "kaynak", "formul_metni", "parametre", "veri_uygunlugu", "kart_surum",
                      "formul", "restart_hazir_mum"):
                self.assertIn(a, x, (x["kod"], a))
        kvo = next(x for x in k if x["kod"] == "kvo")
        self.assertEqual(kvo["parametre"], [34, 55, 13]); self.assertFalse(next(x for x in k if x["kod"] == "cvd")["veri_uygunlugu"]["hl"])
        self.assertTrue(all(x["lisans_durumu"] == "UNVERIFIED" for x in k if "Kripton" in x["kaynak"]))


PARMAK_IZI_801 = "b263af013b468d80"

if __name__ == "__main__":
    unittest.main()
