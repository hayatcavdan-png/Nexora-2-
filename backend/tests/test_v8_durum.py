"""Madde 1 + 2: restart paritesi (checkpoint ve yakınsama kapısı), boşlukta sıfırlama, NPZ↔manifest süreç ölümü kurtarma,
lab ↔ canlı ABSTAIN / yön / skor paritesi ve 10 bağımsız aile kapısı. Sentetik veri; ağ ve üretim verisi yok."""
import json, os, random, subprocess, sys, tempfile, unittest
from unittest import mock

import numpy as np

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)
import havuz_lab as L  # noqa: E402
from nexora import gosterge_havuzu as GH  # noqa: E402
from nexora.scalp_gosterge import Gostergeler  # noqa: E402
from nexora.scalp_motor import CoinMotor  # noqa: E402
from nexora.v8 import durum as DUR, manifest as MAN, zaman  # noqa: E402

BAS = 1795996800                                     # UTC gün başı


def seri(tohum, n, tf=60, bas=BAS):
    r = random.Random(tohum); c = 100.0; out = []
    for i in range(n):
        o = c; c = o * (1 + r.gauss(0, .004) + (0.002 if (i // 400) % 2 else -0.002) * r.random())
        v = r.uniform(0, 15) if r.random() > .05 else 0.0
        out.append((bas + i * tf, o, max(o, c) * (1 + r.random() * .002), min(o, c) * (1 - r.random() * .002), c, v, v * r.random()))
    return out


def oy_n(rows):
    g = Gostergeler("8.0.2"); out = []
    for x in rows:
        s = g.ekle(x); out.append((GH.oylar(s), s["n"], s["sn"]))
    return out


def model(uyeler, kume=4):
    kumeler = [uyeler[i::kume] for i in range(kume)]
    return dict(kumeler=[dict(ad=u[0], uyeler=u) for u in kumeler], agirlik=[0.6, -0.4, 0.3, 0.5][:kume], sabit=0.05,
                esik=0.02, kural="v2", formul_surum="8.0.2", sozlesme="x")


class Yakinsama(unittest.TestCase):
    def test_tablo_olculmus_ve_dis_sinama_sifir(self):
        with open(DUR.YAKINSAMA_YOLU, encoding="utf-8") as f: d = json.load(f)
        self.assertEqual(d["formul_surum"], "8.0.2")
        son = d["dis_sinama"][-1]["sonuc"]                                                  # son dış tur: ≤ 1 / 23,8 M (sonra eklendi)
        self.assertLessEqual(sum(r["celiski"] for r in son), 1); self.assertGreater(sum(r["karsilastirilan"] for r in son), 2e7)
        self.assertEqual(DUR.gerek("laguerre"), 48)
        for k in ("ema50_200", "nvi", "pvi", "range_filter", "ema200"): self.assertGreater(DUR.gerek(k), 250)
        self.assertEqual(DUR.yakinsamamis({"rsi", "nvi"}, None), ["nvi", "rsi"])           # n bilinmiyor → hepsi

    def test_denetci_bulgusu_yeniden_uretilir_ve_kapi_celiskiyi_sifirlar(self):
        """Denetçi: 250 mumluk ısınma ile 180 karşılaştırmada 70 fark. Kapısız ham oy farkı yeniden üretilir; kapılı v2
        karar (araştırma kapısı, aile hariç) restart sonrası ya ABSTAIN ya da kesintisiz çalışmayla BİREBİR aynıdır."""
        rr = random.Random(1027); c = 100; rows = []
        for i in range(360):
            o = c; c = o * (1 + rr.uniform(-.006, .006)); v = rr.uniform(1, 15)
            rows.append((BAS + i * 60, o, max(o, c) + .1, min(o, c) - .1, c, v, v * .4))

        def ham(r):
            g = Gostergeler("8.0.2"); return [GH.oylar(g.ekle(x)) for x in r]
        p = zaman.yeniden_baslatma_paritesi(rows, ham, 250, [250, 300, 350])
        self.assertEqual((p["karsilastirilan"], p["farkli"]), (180, 70))                    # bulgu yeniden üretildi
        rows = seri(4242, 3600, tf=300); tam = oy_n(rows)
        M = GH.HavuzModeli(model(sorted(GH.YON_SIRA)))
        kars = esit = abstain = 0
        for bas in (300, 650):
            for j, (v, n, sn) in enumerate(oy_n(rows[bas:])):
                r = M.karar_oylar(v, n, sn, aile_kapisi=False)
                if r is None: abstain += 1; continue
                u = M.karar_oylar(*tam[bas + j], aile_kapisi=False)
                kars += 1; esit += int(u is not None and (u["yon"], u["p"]) == (r["yon"], r["p"]))
        self.assertGreater(kars, 400); self.assertEqual(esit, kars); self.assertGreater(abstain, 0)

    def test_kisa_bellekli_model_hizla_karar_verir(self):
        M = GH.HavuzModeli(model(sorted(k for k in GH.YON_SIRA if (DUR.gerek(k) or 0) <= 60 and k not in DUR.OTURUM_SN)))
        g = Gostergeler("8.0.2"); son = None
        for x in seri(77, 400):
            s = g.ekle(x); son = M.karar_oylar(GH.oylar(s), s["n"], s["sn"], aile_kapisi=False)
        self.assertIsNotNone(son, M.son_red)

    def test_aile_kapisi_canlida_atlanamaz(self):
        M = GH.HavuzModeli(model(sorted(GH.YON_SIRA)))
        g = Gostergeler("8.0.2")
        for x in seri(5, 2600): s = g.ekle(x)
        self.assertIsNone(M.karar(s))
        self.assertIn("bağımsız aile", M.son_red)                                            # 8 aile < 10: yapısal ABSTAIN
        self.assertLess(len(set(GH.AILE.values())), GH.EN_AZ_AILE)


class Checkpoint(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.m = {60: GH.HavuzModeli(model(sorted(GH.YON_SIRA))), 300: GH.HavuzModeli(model(sorted(GH.YON_SIRA)))}

    def _motor(self):
        return CoinMotor("BTC", {}, {}, dict(self.m))

    def _g2(self, mot, rows):
        out = []
        for x in rows:
            for k in mot.mum(x):
                h = mot.havuz.get(k.tf)
                if h is not None and getattr(h, "g2", None) is not None:
                    out.append((k.tf, k.t, json.dumps(GH.oylar(h.g2), sort_keys=True), h.g2["n"]))
        return out

    def test_checkpoint_ile_restart_birebir(self):
        rows = seri(9, 1500); tam = self._g2(self._motor(), rows)
        b = self._motor(); ilk = self._g2(b, rows[:900])
        yol = DUR.yol("BTC", self.d); DUR.kaydet(yol, b.v8_durum())
        kayit, red = DUR.oku(yol, "8.0.2"); self.assertEqual(red, {}); self.assertEqual(set(kayit), {60, 300})
        c = self._motor(); c.v8_durum_yukle(kayit)
        self.assertEqual(ilk + self._g2(c, rows[900:]), tam)                                # vektör + n birebir

    def test_gecersiz_checkpoint_soguk_baslar(self):
        rows = seri(10, 700); b = self._motor(); self._g2(b, rows[:600])
        yol = DUR.yol("BTC", self.d); DUR.kaydet(yol, b.v8_durum())
        self.assertIn(60, DUR.oku(yol, "8.0.1")[1])                                         # formül sürümü farklı
        with mock.patch.object(DUR, "_KOD", "baska"): self.assertIn(60, DUR.oku(yol, "8.0.2")[1])   # kod hash'i farklı
        ham = bytearray(open(yol, "rb").read()); ham[-5] ^= 0xFF
        with open(yol, "wb") as f: f.write(bytes(ham))
        self.assertIn("SHA-256", " ".join(map(str, DUR.oku(yol, "8.0.2")[1].values())))
        DUR.kaydet(yol, b.v8_durum()); kayit, _ = DUR.oku(yol, "8.0.2")
        c = self._motor(); c.v8_durum_yukle(kayit)
        out = [x for x in self._g2(c, rows[660:]) if x[0] == 60]                            # 1 saatlik boşluk → devralma yok
        self.assertEqual(out[0][3], 1)

    def test_bosluk_durumu_sifirlar(self):
        rows = seri(11, 600); rows = rows[:300] + rows[310:]
        ns = [x[3] for x in self._g2(self._motor(), rows) if x[0] == 60]
        self.assertEqual(ns[299], 300); self.assertEqual(ns[300], 1)


class NpzManifest(unittest.TestCase):
    def test_surec_olumu_yetim_npz_kurtarilir(self):
        d = tempfile.mkdtemp(); K = len(GH.YON_SIRA)
        kod = (f"import sys, os, numpy as np; sys.path.insert(0, {KOK!r}); import havuz_lab as L; from nexora.v8 import manifest as MAN\n"
               "MAN.kaydet = lambda *a, **k: os._exit(9)\n"
               f"t = np.arange(10, dtype=np.int64) * 60 + {BAS}\n"
               f"L._kaydet(os.path.join({d!r}, 'BTC_60'), t, np.zeros((10, {K}), np.int8), np.full(10, {K}), np.ones(10, bool), "
               "np.ones(10, np.int8), np.zeros(10, np.float32))\n")
        r = subprocess.run([sys.executable, "-c", kod], cwd=KOK, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(r.returncode, 9)                                                    # NPZ yayımlandı, manifest yazılmadan öldü
        self.assertTrue(os.path.exists(os.path.join(d, "BTC_60.npz")))
        with self.assertRaises(ValueError): MAN.dogrula(d, ["BTC_60.npz"], "scalping", 60)   # yetim kabul edilmez
        self.assertEqual(MAN.kurtar(d), ["BTC_60.npz"])
        self.assertTrue(os.path.exists(os.path.join(d, "_yetim", "BTC_60.npz")))
        t = np.arange(10, dtype=np.int64) * 60 + BAS
        L._kaydet(os.path.join(d, "BTC_60"), t, np.zeros((10, K), np.int8), np.full(10, K), np.ones(10, bool),
                  np.ones(10, np.int8), np.zeros(10, np.float32), n=np.arange(10))
        MAN.dogrula(d, ["BTC_60.npz"], "scalping", 60)
        self.assertEqual(MAN.kurtar(d), [])
        self.assertIn("n", np.load(os.path.join(d, "BTC_60.npz")).files)


class LabCanliParite(unittest.TestCase):
    def test_canli_kapi_numpy_esit_ve_parite_sifir(self):
        rng = np.random.default_rng(3); K = len(GH.YON_SIRA); N = 1500
        V = rng.integers(-1, 2, size=(N, K)).astype(np.int8)
        V[rng.random((N, K)) < 0.3] = L.EKSIK
        n = rng.integers(-1, 3000, N).astype(np.int32); sn = rng.integers(-1, 900_000, N).astype(np.int64)
        md = model(sorted(GH.YON_SIRA)[:40] + ["vwap"])
        kumeler = [k["uyeler"] for k in md["kumeler"]]
        yon, p = L.yonler(np.array([md["sabit"]] + md["agirlik"]), L.kume_matrisi(V, kumeler), md["esik"])
        for aile in (False, True):
            Kk = L.canli_kapi(V, n, kumeler, aile_kapisi=aile, sn=sn)
            if not aile: self.assertTrue(0 < Kk.sum() < N)
            r = L.parite(md, V, n, np.where(Kk, yon, L.ABSTAIN), p, ornek=N, aile_kapisi=aile, sn=sn)
            self.assertEqual((r["abstain_farki"], r["yon_farki"]), (0, 0), r); self.assertLessEqual(r["skor_farki_maks"], 1e-4)


if __name__ == "__main__":
    unittest.main()
