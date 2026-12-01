"""BTC rejim motoru v2: kural (geleceği görmeme), bant, örneklem dışı sınama ve paper motoru."""
import json, math, os, random, shutil, tempfile, unittest
from unittest import mock

from nexora import btc_v2 as v
from nexora.btc_ongoru import BTC_MINT
from nexora.constants import USDC_MINT


def seri(n=420, mu=0.003, oyn=0.01, tohum=1, bas=10000.0):
    r = random.Random(tohum); k = [bas]
    for _ in range(n - 1): k.append(k[-1] * math.exp(mu + oyn * r.gauss(0, 1)))
    return k


class Quoter:
    def __init__(self, fiyat, etki=0.1, hata=False):
        self.fiyat, self.etki, self.hata, self.n = fiyat, etki, hata, 0

    def quote(self, giris, cikis, miktar):
        self.n += 1
        if self.hata: raise OSError("teklif yok")
        if giris == USDC_MINT and cikis == BTC_MINT:
            out = miktar / 1e6 / self.fiyat * 1e8 * 0.999
        elif giris == BTC_MINT and cikis == USDC_MINT:
            out = miktar / 1e8 * self.fiyat * 1e6 * 0.999
        else:
            raise ValueError("beklenmeyen çift")
        return dict(out_amount=int(out), price_impact_pct=self.etki)


class KuralTests(unittest.TestCase):
    def test_yukselen_tum_oylar_dusen_sifir(self):
        k = seri(mu=0.004)
        m = v.maruziyet_at(k, len(k) - 1)
        self.assertEqual(m["oy"], 6); self.assertTrue(all(m["oylar"].values()))
        self.assertAlmostEqual(m["hedef"], m["carpan"], places=3)
        d = seri(mu=-0.004)
        self.assertEqual(v.maruziyet_at(d, len(d) - 1)["hedef"], 0.0)
        self.assertIsNone(v.maruziyet_at(k, v.EN_AZ_GUN - 2))

    def test_oynaklik_maruziyeti_kucultur_asla_buyutmez(self):
        sakin, firtina = seri(mu=0.004, oyn=0.005), seri(mu=0.006, oyn=0.06, tohum=4)
        self.assertEqual(v.maruziyet_at(sakin, len(sakin) - 1)["carpan"], 1.0)
        m = v.maruziyet_at(firtina, len(firtina) - 1)
        self.assertLess(m["carpan"], 1.0); self.assertLessEqual(m["hedef"], m["oy"] / 6)

    def test_gelecegi_gormez(self):
        k = seri(); i = 300
        once = v.maruziyet_at(k, i)
        k2 = k[:i + 1] + [x * 3 for x in k[i + 1:]]
        self.assertEqual(once, v.maruziyet_at(k2, i))

    def test_bant_ve_cikis(self):
        self.assertEqual(v.karar_ver(0.67, 0.6)[0], "bekle")
        self.assertEqual(v.karar_ver(0.67, 0.33)[0], "al")
        self.assertEqual(v.karar_ver(0.33, 0.67)[0], "sat")
        self.assertEqual(v.karar_ver(0.0, 0.1)[0], "sat")                   # hedef 0: bant beklenmez
        self.assertEqual(v.karar_ver(0.0, 0.0)[0], "bekle")


class SinamaTests(unittest.TestCase):
    def mumlar(self, tohum=3):
        r = random.Random(tohum); k = [10000.0]
        for i in range(2400):
            mu = 0.0025 if (i // 300) % 2 == 0 else -0.002
            k.append(k[-1] * math.exp(mu + 0.035 * r.gauss(0, 1)))
        return [(1.5e9 + i * 86400, c) for i, c in enumerate(k)]

    def test_yapi_ve_kabul_olcutu(self):
        r = v.sina(self.mumlar())
        for ad in ("v2", "sma100", "tut"):
            self.assertIn("sharpe", r["sonuc"][ad]["sinama"])
        s, t = r["sonuc"]["v2"]["sinama"], r["sonuc"]["sma100"]["sinama"]
        beklenen = (s["sharpe"] or -9) > (t["sharpe"] or -9) and s["en_buyuk_dusus_pct"] >= t["en_buyuk_dusus_pct"] and s["getiri_pct"] > 0
        self.assertEqual(r["kabul"], beklenen)
        self.assertEqual(r["sonuc"]["tut"]["sinama"]["piyasada_pct"], 100.0)
        self.assertTrue(any("v2" in l for l in v.rapor_satirlari(r)))
        with self.assertRaises(ValueError): v.sina(self.mumlar()[:300])

    def test_maliyet_getiriyi_dusurur(self):
        k = [c for _, c in self.mumlar()]
        bedava, pahali = v.simule(k, 200, len(k), maliyet=0.0), v.simule(k, 200, len(k), maliyet=0.02)
        self.assertGreater(bedava["getiri_pct"], pahali["getiri_pct"]); self.assertGreater(bedava["islem"], 0)

    def test_sinama_dosyasi(self):
        d = tempfile.mkdtemp(); yol = os.path.join(d, "s.json")
        r = v.sina(self.mumlar()); v.sinama_yaz(r, yol)
        self.assertEqual(v.sinama_oku(yol)["kabul"], r["kabul"])
        self.assertIsNone(v.sinama_oku(os.path.join(d, "yok.json")))
        shutil.rmtree(d, ignore_errors=True)


class MotorTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "v2.db")
        self.env = mock.patch.dict(os.environ, {"BTC_V2": "1"}); self.env.start()
        self.db = v.baglan(self.yol)

    def tearDown(self):
        self.db.close(); self.env.stop(); shutil.rmtree(self.d, ignore_errors=True)

    def gun(self, k, gun_no):
        return lambda now: [(1.7e9 + (gun_no - len(k) + 1 + i) * 86400, c) for i, c in enumerate(k)]

    def test_al_bekle_sat_dongusu(self):
        k = seri(mu=0.004, oyn=0.005)
        r = v.calistir(self.db, Quoter(k[-1]), self.gun(k, 0), now=1.8e9)
        self.assertEqual(r["karar"], "al"); self.assertGreater(r["sonra"], 0.9)
        self.assertEqual(v.calistir(self.db, Quoter(k[-1]), self.gun(k, 0), now=1.8e9 + 60)["neden"], "bugünün kararı verildi")
        k2 = k + [k[-1] * 1.001]
        self.assertEqual(v.calistir(self.db, Quoter(k2[-1]), self.gun(k2, 1), now=1.8e9 + 86400)["karar"], "bekle")
        d = seri(mu=-0.004, oyn=0.005, bas=k2[-1])
        r = v.calistir(self.db, Quoter(d[-1]), self.gun(d, 2), now=1.8e9 + 2 * 86400)
        self.assertEqual(r["karar"], "sat"); self.assertEqual(r["sonra"], 0.0)
        o = v.ozet(self.yol, os.path.join(self.d, "yok.json"))
        self.assertFalse(o["bos"]); self.assertEqual(o["islem"], 2); self.assertEqual(o["ana_motor"], "sma100")
        self.assertEqual(len(o["gunluk"]), 3); self.assertEqual(o["oy_sayisi"], 6)
        self.assertLess(o["kz_pct"], 0)                                          # düşüşte çıktı ama maliyet + düşüş
        sat = self.db.execute("SELECT kz FROM v2_islem WHERE yon='sat'").fetchone()[0]
        self.assertLess(sat, 0)

    def test_kismi_satis_maliyet_esasi(self):
        k = seri(mu=0.004, oyn=0.005)
        v.calistir(self.db, Quoter(k[-1]), self.gun(k, 0), now=1.8e9)
        with mock.patch.object(v, "maruziyet_at", return_value=dict(hedef=0.5, oy=3, oylar={}, oyn=0.2, carpan=1.0)):
            r = v.calistir(self.db, Quoter(k[-1]), self.gun(k + [k[-1]], 1), now=1.8e9 + 86400)
        self.assertEqual(r["karar"], "sat"); self.assertAlmostEqual(r["sonra"], 0.5, delta=0.02)
        self.assertGreater(v._al(self.db, "adet"), 0); self.assertGreater(v._al(self.db, "maliyet"), 0)

    def test_teklif_yoksa_gun_yazilmaz_sonra_yeniden_dener(self):
        k = seri(mu=0.004, oyn=0.005)
        r = v.calistir(self.db, Quoter(k[-1], hata=True), self.gun(k, 0), now=1.8e9)
        self.assertEqual(r["durum"], "ertelendi")
        self.assertIsNone(self.db.execute("SELECT 1 FROM v2_gun").fetchone())
        self.assertEqual(v._al(self.db, "nakit"), v.BASLANGIC)
        self.assertEqual(v.calistir(self.db, Quoter(k[-1]), self.gun(k, 0), now=1.8e9 + 3600)["karar"], "al")

    def test_yuksek_fiyat_etkisi_ertelenir(self):
        k = seri(mu=0.004, oyn=0.005)
        r = v.calistir(self.db, Quoter(k[-1], etki=2.0), self.gun(k, 0), now=1.8e9)
        self.assertEqual(r["durum"], "ertelendi"); self.assertIn("etki", r["neden"])

    def test_kapali_ve_bos_ozet(self):
        with mock.patch.dict(os.environ, {"BTC_V2": "0"}):
            self.assertEqual(v.calistir(self.db, Quoter(1), lambda t: [], now=1.8e9), dict(durum="kapali"))
        o = v.ozet(os.path.join(self.d, "yok.db"), os.path.join(self.d, "yok.json"))
        self.assertTrue(o["bos"]); self.assertEqual(o["ana_motor"], "sma100")

    def test_sinama_kabul_ise_ana_motor_v2(self):
        yol = os.path.join(self.d, "s.json")
        with open(yol, "w") as f:
            json.dump(dict(ts=1, kabul=True, sonuc={a: dict(sinama=dict(getiri_pct=1)) for a in ("v2", "sma100", "tut")}), f)
        self.assertEqual(v.ozet(os.path.join(self.d, "yok.db"), yol)["ana_motor"], "v2")

    def test_yetersiz_veri_hata(self):
        r = v.calistir(self.db, Quoter(1), lambda t: [(1.0, 1.0)] * 50, now=1.8e9)
        self.assertEqual(r["durum"], "hata")


if __name__ == "__main__":
    unittest.main()
