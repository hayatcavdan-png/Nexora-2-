"""7.4 Kripton Gösterge Zekâsı: yeni göstergelerin referans hesapları (bağımsız, saf yazılmış), geleceği görmeme (önek testi:
gelecekteki mumlar değişince geçmiş değerler değişmez), Heikin Ashi yalnızca sinyal, atom / kombinasyon kuralları, Kripton
stratejilerinin kayıtları ve canlı motorla parite. Gerçek ağ yok; gerçek para yok."""
import math, random, unittest

from nexora import scalp_kripton as K
from nexora.scalp_gosterge import GOSTERGELER, Gostergeler
from nexora.scalp_motor import CoinMotor
from nexora.scalp_strateji import KRIPTON, STRATEJI_ACIKLAMA, STRATEJI_AD, STRATEJILER, TEMEL, UZMANLAR, degerlendir, strateji_ad
from test_scalp_master import NOW, seri

from _kripton_ortak import mod


class _AktifArsiv(unittest.TestCase):
    """NATIVE V2: bu dosya Kripton ARŞİVİNİN (aktif mod) davranışını sınar. Ortam her testte kurulur ve geri alınır; modül düzeyinde
    kurulmaz (V1'deki setUpModule pytest altında bir sonraki modüle sızıyordu)."""

    def setUp(self):
        m = mod("aktif"); m.__enter__(); self.addCleanup(m.__exit__, None, None, None)


KR_ALAN = ("ha_renk", "ha_seri", "ha_fitilsiz", "wt1", "wt2", "sqz_val", "sqz_sayi", "qqe_rsima", "qqe_cizgi", "qqe_yon", "qqemod",
           "swma_sinyal", "ssl_yon", "sslh_yon", "rf_durum", "rf_sinyal", "trf_durum", "trf_sinyal", "tsi", "ce_yon", "ce_sinyal",
           "ht_yon", "ht_sinyal", "zlmacd", "zlmacd_sinyal", "crsi", "ema100", "rsi7", "hma_egim")


def anlik(mumlar):
    gs = Gostergeler(); out = []; once = None
    for m in mumlar:
        g = dict(gs.ekle(m)); out.append((g, once, K.atomlar(g, once))); once = g
    return out


class ReferansTest(_AktifArsiv):
    @classmethod
    def setUpClass(cls):
        cls.m = seri(1500)
        with mod("aktif"): cls.s = anlik(cls.m)
        cls.g = [x[0] for x in cls.s]

    def test_heikin_ashi(self):
        ha_o, ha_c = (self.m[0][1] + self.m[0][4]) / 2, sum(self.m[0][1:5]) / 4
        for i, (t, o, h, l, c, v, vb) in enumerate(self.m[:400]):
            if i:
                ha_o, ha_c = (ha_o + ha_c) / 2, (o + h + l + c) / 4
            renk = 1 if ha_c > ha_o else -1 if ha_c < ha_o else 0
            self.assertEqual(self.g[i]["ha_renk"], renk)

    def test_wma_hma_linreg_sinus(self):
        r = random.Random(3); xs = [r.uniform(90, 110) for _ in range(3000)]
        w = K._Wma(30); hm = K._Hma(60)
        for i, x in enumerate(xs):
            a = w.ekle(x); b = hm.ekle(x)
            if i >= 29:
                p = xs[i - 29:i + 1]
                self.assertAlmostEqual(a, sum(j * y for j, y in enumerate(p, 1)) / (30 * 31 / 2), places=8)
        def wma(seq, n): return sum(j * y for j, y in enumerate(seq[-n:], 1)) / (n * (n + 1) / 2)
        ham = [2 * wma(xs[:i + 1], 30) - wma(xs[:i + 1], 60) for i in range(59, 3000)]
        self.assertAlmostEqual(b, wma(ham, 7), places=7)
        ys = [r.uniform(-1, 1) for _ in range(20)]
        n = 20; mx = sum(range(n)) / n; my = sum(ys) / n
        egim = sum((i - mx) * (y - my) for i, y in enumerate(ys)) / sum((i - mx) ** 2 for i in range(n))
        self.assertAlmostEqual(K._linreg_son(ys), my + egim * (n - 1 - mx), places=10)
        sw = K.sinus_agirliklari(20)
        self.assertAlmostEqual(sum(sw), 1.0, places=12); self.assertAlmostEqual(sw[-1], 0.0, places=12)   # sin(π) = 0

    def test_wavetrend_ssl_tsi_ema100(self):
        h = [m[2] for m in self.m]; l = [m[3] for m in self.m]; c = [m[4] for m in self.m]
        ap = [(a + b + d) / 3 for a, b, d in zip(h, l, c)]
        def ema(x, n):
            out = [None] * len(x); k = 2 / (n + 1); v = None; bas = next(i for i, a in enumerate(x) if a is not None)
            for i in range(bas, len(x)):
                if i == bas + n - 1: v = sum(x[bas:bas + n]) / n
                elif i >= bas + n: v += k * (x[i] - v)
                out[i] = v
            return out
        esa = ema(ap, 10)
        d = ema([None if e is None else abs(a - e) for a, e in zip(ap, esa)], 10)
        ci = [None if e is None or dd is None else (0.0 if dd == 0 else (a - e) / (0.015 * dd)) for a, e, dd in zip(ap, esa, d)]
        wt1 = ema(ci, 21)
        for i in (100, 700, 1499):
            self.assertAlmostEqual(self.g[i]["wt1"], wt1[i], places=8)
            self.assertAlmostEqual(self.g[i]["wt2"], sum(wt1[i - 3:i + 1]) / 4, places=8)
        e100 = ema(c, 100)
        self.assertAlmostEqual(self.g[1200]["ema100"], e100[1200], places=8)
        # SSL (10): durum sürer; Trend Strength Index = Pearson(kapanış, sıra, 14)
        yon = 0
        for i in range(9, 1500):
            if c[i] > sum(h[i - 9:i + 1]) / 10: yon = 1
            elif c[i] < sum(l[i - 9:i + 1]) / 10: yon = -1
            self.assertEqual(self.g[i]["ssl_yon"], yon or None)
        p = c[986:1000]; mx = 6.5; my = sum(p) / 14
        r = sum((i - mx) * (y - my) for i, y in enumerate(p)) / math.sqrt(sum((i - mx) ** 2 for i in range(14)) * sum((y - my) ** 2 for y in p))
        self.assertAlmostEqual(self.g[999]["tsi"], r, places=9)

    def test_squeeze_ve_chandelier(self):
        h = [m[2] for m in self.m]; l = [m[3] for m in self.m]; c = [m[4] for m in self.m]
        tr = [h[0] - l[0]] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, 1500)]
        i = 1000
        ys = []
        for j in range(i - 19, i + 1):
            ort = sum(c[j - 19:j + 1]) / 20
            ys.append(c[j] - ((max(h[j - 19:j + 1]) + min(l[j - 19:j + 1])) / 2 + ort) / 2)
        self.assertAlmostEqual(self.g[i]["sqz_val"], K._linreg_son(ys), places=9)
        ort = sum(c[i - 19:i + 1]) / 20; sd = math.sqrt(sum((x - ort) ** 2 for x in c[i - 19:i + 1]) / 20)
        self.assertEqual(self.g[i]["sqz_sayi"] > 0, 1.5 * sd < 1.5 * sum(tr[i - 19:i + 1]) / 20)
        self.assertIn(self.g[i]["ce_yon"], (1, -1)); self.assertIn(self.g[i]["ht_yon"], (1, -1))

    def test_sinyal_alanlari_gecerli(self):
        son = self.g[-1]
        for k in KR_ALAN: self.assertIn(k, son)
        for k in ("rf_sinyal", "trf_sinyal", "ce_sinyal", "ht_sinyal"):
            self.assertTrue(all(g[k] in (None, -1, 0, 1) for g in self.g))
            self.assertTrue(any(g[k] for g in self.g), k)               # en az bir sinyal üretilmiş
        self.assertTrue(all(g["qqemod"] in (None, -1, 0, 1) for g in self.g))
        self.assertTrue(0 <= son["crsi"] <= 100); self.assertTrue(-1 <= son["tsi"] <= 1)


class GelecegiGormemeTest(_AktifArsiv):
    def test_onek_degismezligi(self):
        """Gelecekteki mumlar tamamen değiştirilse de geçmişteki gösterge değerleri ve atomlar AYNI kalır (lookahead / repaint yok)."""
        a = seri(1200, tohum=11); b = a[:800] + seri(400, tohum=99, bas=a[800][0])
        sa, sb = anlik(a), anlik(b)
        for i in range(800):
            ga, gb = sa[i][0], sb[i][0]
            for k in KR_ALAN: self.assertEqual(ga.get(k), gb.get(k), (i, k))
            self.assertEqual(sa[i][2], sb[i][2], i)
        self.assertNotEqual([x[2] for x in sa[800:]], [x[2] for x in sb[800:]])

    def test_heikin_ashi_islem_fiyati_degil(self):
        """Heikin Ashi değerleri anlık görüntüde yalnızca sinyal alanıdır: ana kapanış (c) gerçek kapanıştır."""
        m = seri(50)
        for g, _, _ in anlik(m): pass
        self.assertEqual(g["c"], m[-1][4])
        self.assertNotIn("ha_c", g)

    def test_canli_motor_paritesi(self):
        """Canlı motor (1 dk → 3/5 dk birleştirme) ile ayrı Gostergeler zinciri aynı atomları üretir."""
        m = seri(600, tohum=5)
        cm = CoinMotor("BTC"); canli = {tf: [] for tf in (60, 180, 300)}
        for x in m:
            for k in cm.mum(x): canli[k.tf].append(k.av)
        self.assertEqual(canli[60], [x[2] for x in anlik(m)])
        self.assertEqual(len(canli[300]), 120)


class AtomKomboTest(_AktifArsiv):
    def test_atom_sirasi_ve_degerler(self):
        self.assertEqual(len(K.ATOM_SIRA), len(K.OLAYLAR) + len(K.DURUMLAR) + len(K.KALITELER))
        for g, o, av in anlik(seri(900)):
            self.assertEqual(len(av), len(K.ATOM_SIRA))
            for a, x in zip(K.ATOM_SIRA, av):
                self.assertIn(x, (0, 1) if a.startswith("k:") else (-1, 0, 1), a)

    def test_kombo_kurali(self):
        av = [0] * len(K.ATOM_SIRA); I = K.ATOM_I
        av[I["o:srsi"]] = 1; av[I["d:ema50"]] = 1; av[I["k:atr"]] = 1
        self.assertEqual(K.kombo_yon(av, "o:srsi", ["d:ema50", "k:atr"]), 1)
        av[I["d:ema50"]] = -1
        self.assertEqual(K.kombo_yon(av, "o:srsi", ["d:ema50", "k:atr"]), 0)         # süzgeç ters yönde
        av[I["d:ema50"]] = 1; av[I["k:atr"]] = 0
        self.assertEqual(K.kombo_yon(av, "o:srsi", ["d:ema50", "k:atr"]), 0)         # kalite süzgeci geçmedi
        av[I["o:srsi"]] = -1; av[I["d:ema50"]] = -1; av[I["k:atr"]] = 1
        self.assertEqual(K.kombo_yon(av, "o:srsi", ["d:ema50", "k:atr"]), -1)
        kod = K.kombo_kod("o:srsi", ["d:ema50", "k:atr"])
        self.assertEqual(K.kombo_coz(kod), ("o:srsi", ["d:ema50", "k:atr"]))
        self.assertTrue(strateji_ad(kod).startswith("Kombinasyon: Stokastik RSI"))

    def test_ters_olay(self):
        """Ters olay ("t:"): olayın tersi yönde işlem; süzgeçler ters yönle aynı olmalı. Kod gidiş-dönüş ve ad."""
        av = [0] * len(K.ATOM_SIRA); I = K.ATOM_I
        av[I["o:st"]] = 1; av[I["d:rsi_dip"]] = -1; av[I["k:adx"]] = 1
        self.assertEqual(K.kombo_yon(av, "t:st", ["d:rsi_dip", "k:adx"]), -1)
        self.assertEqual(K.kombo_yon(av, "o:st", ["d:rsi_dip", "k:adx"]), 0)
        av[I["d:rsi_dip"]] = 1
        self.assertEqual(K.kombo_yon(av, "t:st", ["d:rsi_dip", "k:adx"]), 0)
        kod = K.kombo_kod("t:st", ["d:rsi_dip", "k:adx"])
        self.assertEqual(kod, "kk:~st+d:rsi_dip+k:adx")
        self.assertEqual(K.kombo_coz(kod), ("t:st", ["d:rsi_dip", "k:adx"]))
        self.assertTrue(strateji_ad(kod).startswith("Kombinasyon: Ters: "))
        self.assertEqual(K.atom_gostergeler("t:st"), K.atom_gostergeler("o:st"))

    def test_canli_kombo_lab_kurali_ile_ayni(self):
        """Canlı motorun kombinasyon sinyali (degerlendir) ile laboratuvarın kullandığı kural (atom dizisi üzerinde) aynı sonucu verir."""
        m = seri(900); gs = Gostergeler(); kombolar = ["kk:~st+d:rsi_dip", "kk:cci+d:bb_bolge+k:adx", "kk:wr+d:rsi_dip+k:atr"]
        for x in m:
            g = gs.ekle(x)
            oylar, b, xv, av = degerlendir(g, gs.once, None, kombolar)
            for kod in kombolar:
                olay, suz = K.kombo_coz(kod)
                y = -av[K.ATOM_I["o:" + olay[2:]]] if olay.startswith("t:") else av[K.ATOM_I[olay]]
                for s in suz:
                    v = av[K.ATOM_I[s]]
                    if (s.startswith("k:") and not v) or (s.startswith("d:") and v != y): y = 0
                self.assertEqual(oylar[kod].yon if oylar[kod] else 0, y, kod)

    def test_kripton_stratejileri_kayitli(self):
        self.assertEqual(STRATEJILER, TEMEL + KRIPTON)
        self.assertEqual(len(KRIPTON), len(K.KRIPTON_STRATEJILER))
        kodlar = {k for k, *_ in GOSTERGELER}
        for s, d in K.KRIPTON_STRATEJILER.items():
            self.assertIn(s, UZMANLAR); self.assertTrue(STRATEJI_AD[s].startswith("Kripton · "))
            self.assertTrue(d["videolar"]); self.assertIn(d["videolar"][0], STRATEJI_ACIKLAMA[s])
            for a in [d["olay"]] + d["suzgec"]:
                for gk in K.atom_gostergeler(a): self.assertIn(gk, kodlar, (s, gk))

    def test_degerlendir_kombo_ve_strateji(self):
        m = seri(900); gs = Gostergeler(); bulundu = 0
        kombo = K.kombo_kod("o:ha", ["d:st"])
        for x in m:
            g = gs.ekle(x)
            oylar, b, xv, av = degerlendir(g, gs.once, None, [kombo])
            self.assertIn(kombo, oylar)
            s = oylar[kombo]
            if s:
                bulundu += 1
                self.assertEqual(s.yon, K.kombo_yon(av, "o:ha", ["d:st"]))
                self.assertEqual(set(s.gostergeler), {"heikin_ashi", "supertrend"})
            for k in KRIPTON:
                if oylar[k]:
                    d = K.KRIPTON_STRATEJILER[k]
                    self.assertEqual(oylar[k].yon, K.kombo_yon(av, d["olay"], d["suzgec"]))
        self.assertGreater(bulundu, 0)


if __name__ == "__main__":
    unittest.main()
