"""NATIVE INTELLIGENCE V1: Kripton pasif arşiv kapısı — regresyon testleri (gerçek karne dosyaları, belirlenimci mum serisi)."""
import json, os, unittest

from nexora import gosterge_havuzu as GH
from nexora import kripton_kapi, scalp_ekran
from nexora.scalp_gosterge import Gostergeler, ozet_degerler
from nexora.scalp_master import karne_kombolari, karne_yukle
from nexora.scalp_motor import CoinMotor
from nexora.scalp_strateji import KRIPTON, TEMEL, Sinyal, havuz_sinyali
from test_scalp_master import seri

ALAN_34 = ("rsi", "srsi_k", "stoch_k", "macd_hist", "cci", "wr", "roc", "mom", "adx", "pdi", "mdi", "st_yon", "ichi_konum", "psar_yon",
           "serit", "bb_pctb", "bb_gen", "atr_pct", "vwap_z", "obv_egim", "mfi", "cmf", "rvol", "vp_konum", "cvd_oran", "obi", "sikisma",
           "ema9", "ema21", "ema50", "ema100", "ema200", "vwap", "hma")      # 55 canlı alanın Kripton özeti dışındaki 34'ü (21'i Kripton)


def _calistir(mod, n=1500):
    os.environ["NEXORA_KRIPTON"] = mod
    m = CoinMotor("BTC", None, karne_kombolari(karne_yukle()), GH.modeller(GH.karne_yukle(), "scalping"))
    out = []
    for x in seri(n): out.extend(m.mum(x))
    return out


class KapiTest(unittest.TestCase):
    def setUp(self):
        self._eski = os.environ.get("NEXORA_KRIPTON")

    def tearDown(self):
        if self._eski is None: os.environ.pop("NEXORA_KRIPTON", None)
        else: os.environ["NEXORA_KRIPTON"] = self._eski

    def test_varsayilan_pasif(self):
        os.environ.pop("NEXORA_KRIPTON", None)
        self.assertFalse(kripton_kapi.aktif()); self.assertEqual(kripton_kapi.durum(), "PASIF_ARSIV")
        os.environ["NEXORA_KRIPTON"] = " AKTIF "
        self.assertTrue(kripton_kapi.aktif())
        os.environ["NEXORA_KRIPTON"] = "evet"            # tanınmayan değer → güvenli taraf: pasif
        self.assertFalse(kripton_kapi.aktif())

    def test_ortak_gostergeler_ozgu_degil(self):
        self.assertEqual(len(KRIPTON), 24)
        self.assertNotIn("ema100", kripton_kapi.OZGU_GOSTERGELER); self.assertNotIn("rsi7", kripton_kapi.OZGU_GOSTERGELER)
        self.assertEqual(len(kripton_kapi.OZGU_GOSTERGELER), 15)

    def test_pasif_ve_aktif_karsilastirma(self):
        pas, akt = _calistir("pasif"), _calistir("aktif")
        self.assertEqual(len(pas), len(akt)); self.assertGreater(len(pas), 300)
        kr_akt = kk_akt = 0
        for p, a in zip(pas, akt):
            self.assertFalse([s for s in p.oylar if s in KRIPTON or s.startswith("kk:")])     # Kripton uzmanı / kombinasyonu yok
            self.assertIsNone(p.av)                                                          # atomlar hesaplanmaz
            kr_akt += sum(1 for s in KRIPTON if a.oylar.get(s)); kk_akt += sum(1 for s in a.oylar if s.startswith("kk:") and a.oylar[s])
            for s in TEMEL: self.assertEqual(p.oylar.get(s), a.oylar.get(s), s)               # 10 temel strateji birebir aynı
            self.assertEqual(list(p.x), list(a.x))                                           # AI özellik vektörü aynı
            for s, v in p.oylar.items():                                                     # None = HOLD; yon +1 LONG / −1 SHORT
                self.assertTrue(v is None or (isinstance(v, Sinyal) and v.yon in (1, -1)), s)
            self.assertEqual(ozet_degerler(p.g), ozet_degerler(a.g))                         # göstergeler aynı (silinmedi)
        self.assertGreater(kr_akt, 0); self.assertGreater(kk_akt, 0)                         # aktif modda sinyal vardı (boş geçmiyor)

    def test_havuz_kripton_bagimli_model_hold(self):
        modeller = GH.modeller(GH.karne_yukle(), "scalping")
        self.assertTrue(modeller)
        gs = Gostergeler(); son = None
        for x in seri(1500): son = gs.ekle(x)
        os.environ["NEXORA_KRIPTON"] = "pasif"
        for tf, md in modeller.items():
            self.assertTrue(kripton_kapi.havuz_bagimli(md), tf)       # 8.0.1 havuz modellerinin hepsinde Kripton üyesi var
            self.assertIsNone(havuz_sinyali(md, son))
        temiz = GH.HavuzModeli(dict(kumeler=[dict(uyeler=["rsi", "macd"])], agirlik=[3.0], sabit=0.0, esik=0.0))
        self.assertFalse(kripton_kapi.havuz_bagimli(temiz))           # Kripton üyesiz model pasifte de aynen çalışır
        p = havuz_sinyali(temiz, son)
        os.environ["NEXORA_KRIPTON"] = "aktif"
        self.assertEqual(p, havuz_sinyali(temiz, son))

    def test_btc_hl_havuz_golge_hold(self):
        from nexora import havuz_golge as HG
        karne = GH.karne_yukle()
        gs = Gostergeler(); son = None
        for x in seri(1500): son = gs.ekle(x)
        for grup in ("btc", "hl"):
            for tf, md in GH.modeller(karne, grup, hepsi=True).items():
                os.environ["NEXORA_KRIPTON"] = "pasif"; k = HG.karar_kaydi(son, md)
                self.assertIsNone(k["yon"]); self.assertIsNone(k["p"]); self.assertTrue(k["oylar"])   # okuma kaydı korunur, karar HOLD
                os.environ["NEXORA_KRIPTON"] = "aktif"
                self.assertIsNotNone(HG.karar_kaydi(son, md)["p"], (grup, tf))

    def test_55_alan(self):
        os.environ["NEXORA_KRIPTON"] = "pasif"
        gs = Gostergeler(); son = None
        for x in seri(1500): son = gs.ekle(x)
        oz = ozet_degerler(son)
        self.assertEqual([k for k in ALAN_34 if k not in oz and k != "obi"], [])           # OBI yalnız canlı emir defteriyle
        from nexora.scalp_kripton import KRIPTON_OZET
        self.assertEqual(len(ALAN_34) + len(KRIPTON_OZET), 55)
        self.assertEqual([k for k in KRIPTON_OZET if k not in oz], [])                       # Kripton özet alanları da dolu

    def test_ekran_pasif_durum_ve_finansal_iddia_yok(self):
        os.environ["NEXORA_KRIPTON"] = "pasif"
        k = scalp_ekran.kripton(karne_yukle() or {}, [])
        self.assertEqual(k["durum"], "PASIF_ARSIV"); self.assertEqual(k["finansal_etki"], "ÖLÇÜLMEDİ")
        self.assertEqual(len(k["stratejiler"]), 24)                                          # arşiv görünür kalır
        metin = json.dumps({a: k[a] for a in ("durum", "durum_aciklama", "finansal_etki")}, ensure_ascii=False).lower()
        for yasak in ("kâr arttı", "kazanç", "başarı oranı", "iyileşti"): self.assertNotIn(yasak, metin)

    def test_lab_betikleri_aktif(self):
        kok = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for ad in ("scalp_lab_uret.py", "scalp_lab_kripton.py"):
            with open(os.path.join(kok, ad), encoding="utf-8") as f:
                self.assertIn('os.environ.setdefault("NEXORA_KRIPTON", "aktif")', f.read())


if __name__ == "__main__":
    unittest.main()
