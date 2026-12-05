"""8.0.1 havuz ek göstergeleri (77) testleri: geleceği görmeme (önek), bağımsız referans formüllerle eşitlik, gün / hafta başı kuralı,
havuz seçimi (yalnız eğitim; doğrulama / test verisi seçimi değiştirmez) ve 'en az 10' sayımının havuz üzerinden yapılması.
Referans hesaplar burada AYRI yazılmıştır (toplu, her mum için yalnız o ana kadarki veriyle); motor kodu kullanılmaz."""
import math, random, unittest, unittest.mock

from nexora import gosterge_havuzu as GH
from nexora.havuz_ek import EK_GOSTERGELER, EkGostergeler
from nexora.scalp_gosterge import Gostergeler

try:
    import numpy as np
except ImportError:
    np = None

GUN, HAFTA = 86400, 7 * 86400
T0 = 1789650000 + 13 * 3600                    # bir Çarşamba öğleden sonra (UTC): gün ve hafta ortasından başlar


def seri(n=1500, tf=3600, t0=T0, tohum=21):
    r = random.Random(tohum); c = 100.0; out = []
    for i in range(n):
        o = c * (1 + r.gauss(0, 0.001)); c = max(1.0, o * (1 + r.gauss(0, 0.006)))
        h = max(o, c) * (1 + abs(r.gauss(0, 0.002))); l = min(o, c) * (1 - abs(r.gauss(0, 0.002)))
        out.append((t0 + i * tf, o, h, l, c, r.uniform(5, 50), None))
    return out


def hesapla(m):
    gs = Gostergeler(); return [dict(gs.ekle(x)) for x in m]


def sma(xs, n, i): return None if i < n - 1 else sum(xs[i - n + 1:i + 1]) / n


def ema_seri(xs, n, wilder=False):
    k = 1 / n if wilder else 2 / (n + 1); out = []; v = None
    for i, x in enumerate(xs):
        if x is None: out.append(None); continue
        if v is None:
            gecerli = [z for z in xs[:i + 1] if z is not None]
            if len(gecerli) == n: v = sum(gecerli) / n
        else:
            v = v + k * (x - v)
        out.append(v)
    return out


def isaret(x): return (x > 0) - (x < 0)


class Referans(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = seri(); cls.g = hesapla(cls.m)
        cls.o = [x[1] for x in cls.m]; cls.h = [x[2] for x in cls.m]; cls.l = [x[3] for x in cls.m]
        cls.c = [x[4] for x in cls.m]; cls.v = [x[5] for x in cls.m]; cls.t = [x[0] for x in cls.m]

    def esit(self, kod, beklenen, fark=None, tol=1e-9):
        """beklenen[i]: −1/0/+1 ya da None; fark[i] sürekli değer (eşiğe çok yakınsa kayan nokta yüzünden karşılaştırılmaz)."""
        sayilan = 0
        for i, b in enumerate(beklenen):
            if b is None: continue
            if fark is not None and fark[i] is not None and abs(fark[i]) < tol * max(1.0, abs(self.c[i])): continue
            self.assertEqual(self.g[i]["x_" + kod], b, f"{kod} mum {i}"); sayilan += 1
        self.assertGreater(sayilan, 300, kod)

    def test_hareketli_ortalamalar(self):
        c = self.c
        for n in (20, 50, 100, 200):
            f = [None if sma(c, n, i) is None else c[i] - sma(c, n, i) for i in range(len(c))]
            self.esit(f"sma{n}", [None if x is None else isaret(x) for x in f], f)
        e = ema_seri(c, 20); f = [None if x is None else c[i] - x for i, x in enumerate(e)]
        self.esit("ema20", [None if x is None else isaret(x) for x in f], f)
        w = [None if i < 19 else sum((j + 1) * c[i - 19 + j] for j in range(20)) / 210 for i in range(len(c))]
        f = [None if x is None else c[i] - x for i, x in enumerate(w)]
        self.esit("wma20", [None if x is None else isaret(x) for x in f], f)
        e2 = ema_seri(e, 20); e3 = ema_seri(e2, 20)
        f = [None if e2[i] is None else c[i] - (2 * e[i] - e2[i]) for i in range(len(c))]
        self.esit("dema20", [None if x is None else isaret(x) for x in f], f)
        f = [None if e3[i] is None else c[i] - (3 * e[i] - 3 * e2[i] + e3[i]) for i in range(len(c))]
        self.esit("tema20", [None if x is None else isaret(x) for x in f], f)
        f = [None if i < 49 else sma(c, 20, i) - sma(c, 50, i) for i in range(len(c))]
        self.esit("sma20_50", [None if x is None else isaret(x) for x in f], f)

    def test_alma_kama_lsma(self):
        c = self.c; m_ = 0.85 * 8; s_ = 9 / 6
        w = [math.exp(-((i - m_) ** 2) / (2 * s_ * s_)) for i in range(9)]
        f = [None if i < 8 else c[i] - sum(w[j] * c[i - 8 + j] for j in range(9)) / sum(w) for i in range(len(c))]
        self.esit("alma", [None if x is None else isaret(x) for x in f], f)
        kama = [None] * len(c); k = None
        for i in range(10, len(c)):
            yol = sum(abs(c[j] - c[j - 1]) for j in range(i - 9, i + 1)); er = abs(c[i] - c[i - 10]) / yol if yol else 0
            sc = (er * (2 / 3 - 2 / 31) + 2 / 31) ** 2; k = c[i] if k is None else k + sc * (c[i] - k); kama[i] = k
        f = [None if i < 20 else c[i] - kama[i] for i in range(len(c))]
        self.esit("kama", [None if x is None else isaret(x) for x in f], f)
        f = []
        for i in range(len(c)):
            if i < 24: f.append(None); continue
            ys = c[i - 24:i + 1]; xs = list(range(25)); mx, my = 12, sum(ys) / 25
            b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
            f.append(c[i] - (my + b * (24 - mx)))
        self.esit("lsma25", [None if x is None else isaret(x) for x in f], f, tol=1e-7)

    def test_aroon_vortex_cmo_uo(self):
        h, l, c = self.h, self.l, self.c
        b = []
        for i in range(len(c)):
            if i < 25: b.append(None); continue
            yy, dd = h[i - 25:i + 1], l[i - 25:i + 1]
            ust = max(j for j in range(26) if yy[j] == max(yy)); alt = max(j for j in range(26) if dd[j] == min(dd))
            b.append(isaret(ust - alt))
        self.esit("aroon", b)
        f = [None] * len(c)
        for i in range(14, len(c)):
            vp = sum(abs(h[j] - l[j - 1]) for j in range(i - 13, i + 1)); vm = sum(abs(l[j] - h[j - 1]) for j in range(i - 13, i + 1))
            f[i] = vp - vm
        self.esit("vortex", [None if x is None else isaret(x) for x in f], f)
        f = [None] * len(c)
        for i in range(9, len(c)):
            d = [c[j] - c[j - 1] for j in range(i - 8, i + 1)]; f[i] = sum(max(x, 0) for x in d) - sum(max(-x, 0) for x in d)
        self.esit("cmo", [None if x is None else isaret(x) for x in f], f)
        f = [None] * len(c)
        for i in range(28, len(c)):
            bp = lambda j: c[j] - min(l[j], c[j - 1]); tr = lambda j: max(h[j], c[j - 1]) - min(l[j], c[j - 1])
            ort = [sum(bp(j) for j in range(i - n + 1, i + 1)) / sum(tr(j) for j in range(i - n + 1, i + 1)) for n in (7, 14, 28)]
            f[i] = 100 * (4 * ort[0] + 2 * ort[1] + ort[2]) / 7 - 50
        self.esit("uo", [None if x is None else isaret(x) for x in f], f)

    def test_ao_ac_bop_qstick_psy(self):
        h, l, c, o = self.h, self.l, self.c, self.o
        med = [(a + b) / 2 for a, b in zip(h, l)]
        ao = [None if i < 33 else sma(med, 5, i) - sma(med, 34, i) for i in range(len(c))]
        self.esit("ao", [None if x is None else isaret(x) for x in ao], ao)
        ac = [None if i < 37 else ao[i] - sum(ao[i - 4:i + 1]) / 5 for i in range(len(c))]
        self.esit("ac", [None if x is None else isaret(x) for x in ac], ac)
        bop = [(c[i] - o[i]) / (h[i] - l[i]) if h[i] > l[i] else 0.0 for i in range(len(c))]
        f = [sma(bop, 14, i) for i in range(len(c))]
        self.esit("bop", [None if x is None else isaret(x) for x in f], f)
        g = [c[i] - o[i] for i in range(len(c))]; f = [sma(g, 8, i) for i in range(len(c))]
        self.esit("qstick", [None if x is None else isaret(x) for x in f], f)
        b = [None if i < 12 else isaret(sum(1 for j in range(i - 11, i + 1) if c[j] > c[j - 1]) - 6) for i in range(len(c))]
        self.esit("psy", b)

    def test_kanal_ve_formasyon_durumlari(self):
        h, l, c, o = self.h, self.l, self.c, self.o
        for n, kod in ((55, "donchian55"), (10, "donchian10")):
            d = 0; b = []
            for i in range(len(c)):
                if i < n: b.append(None); continue
                if c[i] > max(h[i - n:i]): d = 1
                elif c[i] < min(l[i - n:i]): d = -1
                b.append(d)
            self.esit(kod, b)
        ust, alt, d, b = [], [], 0, []
        for i in range(len(c)):
            if i >= 4:
                j = i - 2
                if all(h[j] > h[k] for k in (j - 2, j - 1, j + 1, j + 2)): ust.append(h[j])
                if all(l[j] < l[k] for k in (j - 2, j - 1, j + 1, j + 2)): alt.append(l[j])
            if ust and c[i] > ust[-1]: d = 1
            elif alt and c[i] < alt[-1]: d = -1
            b.append(d if ust and alt else None)
        self.esit("fraktal", b)
        b = [None] + [1 if c[i - 1] < o[i - 1] and c[i] > o[i] and c[i] >= o[i - 1] and o[i] <= c[i - 1] else
                      -1 if c[i - 1] > o[i - 1] and c[i] < o[i] and c[i] <= o[i - 1] and o[i] >= c[i - 1] else 0 for i in range(1, len(c))]
        self.esit("yutan", b)
        self.esit("mum_yonu", [isaret(c[i] - o[i]) for i in range(len(c))])

    def test_hacim_cizgileri(self):
        h, l, c, v = self.h, self.l, self.c, self.v
        adl, s = [], 0.0
        for i in range(len(c)):
            s += (((c[i] - l[i]) - (h[i] - c[i])) / (h[i] - l[i]) if h[i] > l[i] else 0.0) * v[i]; adl.append(s)
        e = ema_seri(adl, 20); f = [None if x is None else adl[i] - x for i, x in enumerate(e)]
        self.esit("adl", [None if x is None else isaret(x) for x in f], f, tol=1e-7)
        pvt, s = [0.0], 0.0
        for i in range(1, len(c)): s += (c[i] - c[i - 1]) / c[i - 1] * v[i]; pvt.append(s)
        e = ema_seri(pvt[1:], 20); f = [None] + [None if x is None else pvt[i + 1] - x for i, x in enumerate(e)]
        self.esit("pvt", [None if x is None else isaret(x) for x in f], f, tol=1e-7)

    def test_gun_ve_hafta_basi_kurali(self):
        """Seri gün ve hafta ortasında başlar: başını görmediği gün / hafta için değer None; sonrakiler referansla aynı."""
        t, o, h, l, c, v = self.t, self.o, self.h, self.l, self.c, self.v
        ilk_gun = next(i for i in range(len(t)) if t[i] % GUN == 0)
        ilk_hafta = next(i for i in range(len(t)) if (t[i] + 3 * GUN) % HAFTA == 0)
        self.assertGreater(ilk_gun, 0); self.assertGreater(ilk_hafta, ilk_gun)
        for i in range(ilk_gun): self.assertIsNone(self.g[i]["x_gun_acilis"])
        for i in range(ilk_hafta):
            self.assertIsNone(self.g[i]["x_hafta_acilis"]); self.assertIsNone(self.g[i]["x_vwap_hafta"])
        for i in range(ilk_gun + GUN // 3600): self.assertIsNone(self.g[i]["x_pivot"])      # önceki TAM gün yok
        b_ga, b_ha, b_vw, b_pv, b_og = [], [], [], [], []
        for i in range(len(t)):
            gb = i - (t[i] % GUN) // 3600; hb = i - ((t[i] + 3 * GUN) % HAFTA) // 3600
            b_ga.append(isaret(c[i] - o[gb]) if gb >= 0 else None)
            b_ha.append(isaret(c[i] - o[hb]) if hb >= 0 else None)
            if hb >= 0:
                pv = sum((h[j] + l[j] + c[j]) / 3 * v[j] for j in range(hb, i + 1)) / sum(v[j] for j in range(hb, i + 1))
                b_vw.append(isaret(c[i] - pv))
            else: b_vw.append(None)
            ob = gb - 24
            if ob >= 0:
                ph, pl, pc = max(h[ob:gb]), min(l[ob:gb]), c[gb - 1]
                b_pv.append(isaret(c[i] - (ph + pl + pc) / 3)); b_og.append(1 if c[i] > ph else -1 if c[i] < pl else 0)
            else: b_pv.append(None); b_og.append(None)
        self.esit("gun_acilis", b_ga); self.esit("hafta_acilis", b_ha); self.esit("vwap_hafta", b_vw)
        self.esit("pivot", b_pv); self.esit("onceki_gun", b_og)


class Kurallar(unittest.TestCase):
    def test_gelecegi_gormez_onek_degismezligi_bes_dakika_ve_dort_saat(self):
        for tf, n in ((300, 900), (14400, 700)):
            m = seri(n, tf=tf, tohum=tf); tam = hesapla(m)
            for k in (n // 3, n // 2, n - 1):
                gp = Gostergeler(); g = None
                for x in m[:k + 1]: g = gp.ekle(x)
                for kod, *_ in EK_GOSTERGELER:
                    self.assertEqual(g["x_" + kod], tam[k]["x_" + kod], f"{kod} tf={tf} mum {k}")

    def test_degerler_yalniz_eksi_bir_sifir_artı_bir_ya_da_none_ve_cogu_okunur(self):
        g = hesapla(seri(1200))[-1]
        oy = [g["x_" + k] for k, *_ in EK_GOSTERGELER]
        self.assertTrue(all(x in (-1, 0, 1, None) for x in oy))
        self.assertGreaterEqual(sum(x is not None for x in oy), 75)                # 1200 saatlik mumda hepsi ısınır
        self.assertEqual(len(EK_GOSTERGELER), 77)
        anahtar = set(EkGostergeler().ekle(seri(2)[0], {}))
        self.assertEqual(anahtar, {"x_" + k for k, *_ in EK_GOSTERGELER})            # her gösterge tek anahtar, x_ önekli

    def test_ek_gosterge_mevcut_degerleri_degistirmez(self):
        """7.3 / 7.4 değerleri ek göstergeler eklendikten sonra aynı kalır (ek sınıf yalnız x_ anahtarı yazar)."""
        m = seri(400, tf=60, tohum=4)
        gs = Gostergeler(); gs.ek.ekle = lambda mum, g: {}                       # ek göstergeler kapalı
        eski = [dict(gs.ekle(x)) for x in m]
        yeni = hesapla(m)
        for a, b in zip(eski, yeni):
            self.assertEqual(a, {k: v for k, v in b.items() if not k.startswith("x_")})

    def test_en_az_on_sayimi_havuz_uzerinden(self):
        g = hesapla(seri(400))[-1]
        md = dict(kumeler=[dict(ad="SMA", uyeler=["sma20"])], agirlik=[1.0], sabit=0.0, esik=0.0)
        self.assertIsNotNone(GH.HavuzModeli(md).karar(g))                          # havuz yok: bütün adaylar sayılır
        dokuz = [k for k in GH.YON_SIRA if GH.oylar(g)[k] is not None][:9]
        self.assertIsNone(GH.HavuzModeli(dict(md, havuz=dokuz)).karar(g))           # havuzda yalnız 9 okunan → karar yok
        on = [k for k in GH.YON_SIRA if GH.oylar(g)[k] is not None][:10]
        k = GH.HavuzModeli(dict(md, havuz=on)).karar(g)
        self.assertEqual(k["okunan"], 10); self.assertEqual(set(k["oylar"]), set(on))
        self.assertEqual(GH.okunan_sayisi(g, on), 10)

    def test_golge_kaydi_havuz_uzerinden_sayar(self):
        """8.0.2: gölge kaydının okunan sayısı ve oyları yalnız havuzdan; karar aynı; eski (121 adaylı) kayıt raporda havuza göre sayılır."""
        import json, os, sqlite3, tempfile
        from nexora import havuz_golge as HG
        g = hesapla(seri(400))[-1]
        okunanlar = [k for k in GH.YON_SIRA if GH.oylar(g)[k] is not None]
        havuz = okunanlar[:12]
        md = dict(kumeler=[dict(ad="SMA", uyeler=["sma20"])], agirlik=[1.0], sabit=0.0, esik=0.0, havuz=havuz)
        model = GH.HavuzModeli(md)
        k = HG.karar_kaydi(g, model)
        self.assertEqual(k["okunan"], 12); self.assertEqual(set(k["oylar"]), set(havuz))
        self.assertEqual((k["yon"], k["p"]), (model.karar(g)["yon"], model.karar(g)["p"]))   # karar değişmez
        karne = dict(secim=dict(secilen=havuz))
        self.assertEqual(HG.karar_kaydi(g, None, HG.secili_havuz(karne))["okunan"], 12)        # modelsiz vade de havuzla sayılır
        self.assertGreater(HG.karar_kaydi(g, None)["okunan"], 12)                               # havuz bilinmiyorsa hepsi
        with tempfile.TemporaryDirectory() as d:
            db = HG.db_ac(os.path.join(d, "h.db"))
            hepsi = {a: b for a, b in GH.oylar(g).items() if b is not None}                    # 8.0.1 biçimi kayıt
            db.execute("INSERT INTO hv_btc(tf, t, yon, p, okunan, oylar, durum, ts) VALUES(86400, 1, 1, 0.6, ?, ?, 'acik', 1)",
                       (len(hepsi), json.dumps(hepsi)))
            db.commit()
            son = [r for r in HG.btc_ozet(db, frozenset(havuz)) if r["tf"] == 86400][0]["son"]
            self.assertEqual(son["okunan"], 12)
            self.assertEqual(son["yukari"] + son["asagi"] + son["notr"], 12)
            son_eski = [r for r in HG.btc_ozet(db) if r["tf"] == 86400][0]["son"]
            self.assertEqual(son_eski["okunan"], len(hepsi))
            db.close()

    def test_kart_secim_bilgisi_karneden(self):
        secilen = list(GH.YON_SIRA[:GH.HAVUZ_BOYU])
        sira = [dict(kod=k, sira=i + 1, puan=50.0) for i, k in enumerate(GH.YON_SIRA)]
        sira[-1]["kopya"] = GH.YON_SIRA[0]
        karne = dict(secim=dict(secilen=secilen, siralama=sira, kopyalar=[dict(a=GH.YON_SIRA[0], b=GH.YON_SIRA[-1], ayni_pct=99.9)]))
        kart = {k["kod"]: k for k in GH.kartlar(karne)}
        son = kart[GH.YON_SIRA[-1]]
        self.assertEqual((son["kopya"], son["kopya_ad"], son["kopya_pct"]), (GH.YON_SIRA[0], GH.GOSTERGE_AD[GH.YON_SIRA[0]], 99.9))
        self.assertIsNone(kart[GH.YON_SIRA[1]]["kopya"])
        self.assertEqual(sum(1 for k in kart.values() if k["havuzda"]), GH.HAVUZ_BOYU)
        self.assertFalse(kart[GH.YON_SIRA[-1]]["havuzda"]); self.assertIsNone(kart["adx"]["havuzda"])   # kalite oy vermez
        self.assertEqual(kart[GH.YON_SIRA[0]]["sira"], 1)


@unittest.skipIf(np is None, "numpy yok (laboratuvar yalnız geliştirme ortamında)")
class Secim(unittest.TestCase):
    def test_ilk_yuz_yalniz_sira_ile_ve_canli_verisi_olmayan_dusuk(self):
        import havuz_lab as L
        r = random.Random(3); kod = list(GH.YON_SIRA)
        hz = {g: {tf: {k: r.gauss(0, 5) for k in kod} for tf in G["tfler"]} for g, G in L.GRUPLAR.items()}
        for g in hz:
            for tf in hz[g]: hz[g][tf]["cvd"] = 1e6                            # BTC'de en güçlü; Scalping / HL'de canlı verisi yok
        sec, satir = L.havuz_secimi(hz)
        self.assertEqual(len(sec), GH.HAVUZ_BOYU); self.assertEqual(len(set(sec)), GH.HAVUZ_BOYU)
        self.assertEqual([x["kod"] for x in satir[:GH.HAVUZ_BOYU]], sec)
        self.assertEqual(len(satir), len(kod)); self.assertEqual(sum(x["havuzda"] for x in satir), GH.HAVUZ_BOYU)
        cvd = next(x for x in satir if x["kod"] == "cvd")
        self.assertEqual(cvd["grup"]["btc"], 100.0); self.assertEqual(cvd["grup"]["scalping"], 0.0)
        # işaret önemsiz: ters bilgi de bilgidir
        hz2 = {g: {tf: {k: -z for k, z in d.items()} for tf, d in t.items()} for g, t in hz.items()}
        self.assertEqual(L.havuz_secimi(hz2)[0], sec)

    def test_kopya_aday_havuzda_iki_kez_sayilmaz(self):
        import havuz_lab as L
        kod = list(GH.YON_SIRA)
        hz = {g: {tf: {k: float(len(kod) - i) for i, k in enumerate(kod)} for tf in G["tfler"]} for g, G in L.GRUPLAR.items()}
        sec, satir = L.havuz_secimi(hz, kopya=[(kod[0], kod[1])])
        self.assertIn(kod[0], sec); self.assertNotIn(kod[1], sec)                     # yalnız sırası yüksek olan
        self.assertEqual(len(sec), GH.HAVUZ_BOYU); self.assertIn(kod[GH.HAVUZ_BOYU], sec)   # yerine bir sonraki aday girer
        r1 = next(x for x in satir if x["kod"] == kod[1]); self.assertEqual(r1["kopya"], kod[0]); self.assertFalse(r1["havuzda"])

    def test_kopya_olcumu_yalniz_yon_verilen_satirlarda(self):
        import havuz_lab as L
        rng = np.random.default_rng(0); n = 5000; K = len(GH.YON_SIRA)
        V = rng.integers(-1, 2, size=(n, K)).astype(np.int8)
        V[:, 1] = V[:, 0]                                                         # birebir aynı
        V[:, 2] = 0; V[:, 3] = 0; V[:50, 2] = 1; V[:50, 3] = -1                  # çoğu zaman ikisi de 0 ama yön verince ters
        o = L.kopya_ciftleri(V)
        self.assertEqual(o[(0, 1)], 1.0); self.assertEqual(o[(2, 3)], 0.0); self.assertLess(o[(0, 4)], 0.6)
        self.assertEqual(L.kopya_ciftleri(V, {(0, 1): 0.9})[(0, 1)], 0.9)         # hücreler arasında en küçüğü

    def test_dogrulama_ve_test_verisi_secimi_degistirmez(self):
        """Eğitim dönemi aynı, doğrulama / test dönemindeki oylar ve sonuçlar tamamen değişse de seçim aynı kalır."""
        import os, tempfile
        import havuz_lab as L
        e0, d0, s0, son = L.BOLME["btc"]; K = len(GH.YON_SIRA)

        def yaz(klasor, tohum_sonrasi):
            rng = np.random.default_rng(1); n = 3000
            t = np.linspace(e0 + 86400, son - 86400, n).astype(np.int64) // 14400 * 14400
            v = rng.integers(-1, 2, size=(n, K)).astype(np.int8); y = rng.choice([-1, 1], n).astype(np.int8)
            for j in range(0, K, 3): v[:, j] = np.where(rng.random(n) < 0.7, y, -y)            # bazıları bilgili
            sonra = t >= d0
            r2 = np.random.default_rng(tohum_sonrasi)
            v[sonra] = r2.integers(-1, 2, size=(int(sonra.sum()), K)); y[sonra] = r2.choice([-1, 1], int(sonra.sum()))
            for tf in (14400, 86400):
                L._kaydet(os.path.join(klasor, f"BTC_{tf}.npz"), t, v, np.full(n, K), np.ones(n, bool), y, np.zeros(n))

        sonuc = []
        for tohum in (5, 99):
            with tempfile.TemporaryDirectory() as d:
                yaz(d, tohum)
                with unittest.mock.patch.object(L, "GRUPLAR", {"btc": L.GRUPLAR["btc"]}):
                    sonuc.append(L.secim_yap(d)["secilen"])
        self.assertEqual(sonuc[0], sonuc[1])
        self.assertTrue(all(GH.YON_I[k] % 3 == 0 for k in sonuc[0][:K // 3]))      # bilgili sütunlar başta

    def test_yukleme_eksik_oyu_havuz_uzerinden_sayar(self):
        """Laboratuvar 'en az 10' kuralını canlıyla aynı biçimde YALNIZ havuzdaki göstergelerle sayar; eksik oy sonra 0 olur."""
        import os, tempfile
        import havuz_lab as L
        K = len(GH.YON_SIRA); n = 6
        v = np.full((n, K), L.EKSIK, np.int8)
        havuz = list(GH.YON_SIRA[:GH.HAVUZ_BOYU]); dis = list(GH.YON_SIRA[GH.HAVUZ_BOYU:])
        v[0, :] = 1                                                                # hepsi okunur
        v[1, [GH.YON_I[k] for k in havuz[:9]]] = -1; v[1, [GH.YON_I[k] for k in dis]] = 1   # havuzda 9 → dışarıda
        v[2, [GH.YON_I[k] for k in havuz[:10]]] = 1                                # havuzda tam 10
        t = np.arange(n, dtype=np.int64) * 14400 + L.BOLME["btc"][0]
        with tempfile.TemporaryDirectory() as d:
            L._kaydet(os.path.join(d, "BTC_14400.npz"), t, v, np.zeros(n), np.ones(n, bool), np.ones(n), np.zeros(n))
            a = L.yukle(d, "btc", 14400, havuz)
            b = L.yukle(d, "btc", 14400)
        self.assertEqual(a["t"].tolist(), [t[0], t[2]]); self.assertEqual(a["ok"].tolist(), [GH.HAVUZ_BOYU, 10])
        self.assertEqual(b["t"].tolist(), [t[0], t[1], t[2]])                     # havuzsuz: 9 + 21 = 30 okunur
        self.assertFalse((a["v"] == L.EKSIK).any()); self.assertEqual(int(a["v"][1].sum()), 10)


if __name__ == "__main__":
    unittest.main()
