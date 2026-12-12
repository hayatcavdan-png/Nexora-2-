"""NATIVE V2 — Kripton PASİF (varsayılan, üretim) davranışı. Her test pasif modu açıkça kurar; hiçbir pasif kontrol atlanmaz.
Aktif / araştırma modu ayrı dosyada: test_kripton_aktif.py. Arşivin kendi davranışı: test_scalp_kripton.py (aktif)."""
import hashlib, json, os, tempfile, unittest
from unittest import mock

from _kripton_ortak import HAVUZ_KARNE_SHA256, master_db, mod, motor_kos
from nexora import gosterge_havuzu as GH, kripton_kapi, scalp_ekran
from nexora.scalp_gosterge import Gostergeler, ozet_degerler
from nexora.scalp_kripton import KRIPTON_OZET, KriptonGostergeleri
from nexora.scalp_master import karne_yukle
from nexora.scalp_strateji import KRIPTON, TEMEL, Sinyal, havuz_sinyali
from test_scalp_master import seri

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALAN_34 = ("rsi", "srsi_k", "stoch_k", "macd_hist", "cci", "wr", "roc", "mom", "adx", "pdi", "mdi", "st_yon", "ichi_konum", "psar_yon",
           "serit", "bb_pctb", "bb_gen", "atr_pct", "vwap_z", "obv_egim", "mfi", "cmf", "rvol", "vp_konum", "cvd_oran", "obi", "sikisma",
           "ema9", "ema21", "ema50", "ema100", "ema200", "vwap", "hma")


def _son_g(n=1500):
    gs = Gostergeler(); g = None
    for x in seri(n): g = gs.ekle(x)
    return g


class PasifTest(unittest.TestCase):
    """Pasif + izole aday (NEXORA_KRIPTON_HESAP=kapali): en sıkı pasif; Kripton hesabı da durur."""
    def setUp(self):
        self._m = mod("pasif", "kapali"); self._m.__enter__(); self.assertTrue(kripton_kapi.hesap_kapali())
        self.assertFalse(kripton_kapi.aktif()); self.assertFalse(kripton_kapi.arastirma_modu())

    def tearDown(self):
        self._m.__exit__(None, None, None)

    def test_varsayilan_ve_taninmayan_deger_pasif(self):
        with mod(None): self.assertFalse(kripton_kapi.aktif()); self.assertEqual(kripton_kapi.durum(), "PASIF_ARSIV")
        with mod("evet"): self.assertFalse(kripton_kapi.aktif())

    def test_ozgu_ortak_ayrimi(self):
        self.assertEqual(len(KRIPTON), 24)
        self.assertEqual(len(kripton_kapi.OZGU_GOSTERGELER), 15)
        self.assertEqual(kripton_kapi.ORTAK, frozenset(("ema100", "rsi7")))
        self.assertFalse(kripton_kapi.OZGU_ALANLAR & kripton_kapi.ORTAK)
        # ortak matematik Kripton modülüne bağlı değil
        import ast
        for ad in ("ortak_matematik.py", "havuz_ek.py"):
            t = ast.parse(open(os.path.join(KOK, "nexora", ad), encoding="utf-8").read())
            mods = {n.module for n in ast.walk(t) if isinstance(n, ast.ImportFrom)} | \
                   {a.name for n in ast.walk(t) if isinstance(n, ast.Import) for a in n.names}
            self.assertNotIn("nexora.scalp_kripton", mods, ad)

    def test_kripton_gosterge_hesabi_calismaz_ve_alan_yazilmaz(self):
        with mock.patch.object(KriptonGostergeleri, "ekle", side_effect=AssertionError("pasifte Kripton hesabı çağrıldı")):
            g = _son_g()
        self.assertEqual(sorted(kripton_kapi.OZGU_ALANLAR & set(g)), [])            # sıfır / sahte değer değil: alan hiç yok
        self.assertIsNotNone(g["ema100"]); self.assertIsNotNone(g["rsi7"])

    def test_55_alan_eksik_sifir_gosterilmez(self):
        oz = ozet_degerler(_son_g())
        self.assertEqual([k for k in ALAN_34 if k not in oz and k != "obi"], ["hma"])  # OBI yalnız canlı; V29 üretim: hma bağımlı
        self.assertEqual(len(ALAN_34) + len(KRIPTON_OZET), 55)
        self.assertEqual(sorted(k for k in KRIPTON_OZET if k in oz), ["rsi7"])        # ema100 seviye alanlarında, rsi7 özette
        self.assertNotIn(0, [oz.get(k, "yok") for k in kripton_kapi.OZGU_ALANLAR])
        oy = GH.oylar(_son_g())
        self.assertTrue(all(oy[k] is None for k in kripton_kapi.OZGU_GOSTERGELER))     # havuz: okunamadı (None), 0 oyu değil
        self.assertIsNotNone(oy["ema100"]); self.assertIsNotNone(oy["rsi7"])

    def test_temel_strateji_ve_ai_vektoru_degismez(self):
        pas, akt = motor_kos("pasif", hesap="kapali"), motor_kos("aktif")
        self.assertEqual(len(pas), len(akt)); self.assertGreater(len(pas), 300)
        for p, a in zip(pas, akt):
            self.assertFalse([s for s in p.oylar if s in KRIPTON or s.startswith("kk:")]); self.assertIsNone(p.av)
            for s in TEMEL: self.assertEqual(p.oylar.get(s), a.oylar.get(s), s)
            self.assertEqual(list(p.x), list(a.x)); self.assertEqual(p.b, a.b); self.assertEqual(p.rejim, a.rejim)
            for s, v in p.oylar.items(): self.assertTrue(v is None or (isinstance(v, Sinyal) and v.yon in (1, -1)), s)
            op, oa = ozet_degerler(p.g), ozet_degerler(a.g)
            self.assertEqual(op, {k: v for k, v in oa.items() if k not in kripton_kapi.OZGU_ALANLAR})   # ortaklar birebir

    def test_kripton_bagimli_havuz_modelleri_arsivde_hold_ve_degismez(self):
        yol = GH.KARNE_YOLU
        self.assertEqual(hashlib.sha256(open(yol, "rb").read()).hexdigest(), HAVUZ_KARNE_SHA256)
        karne = GH.karne_yukle(); g = _son_g(); bagimli = 0
        for grup, d in karne["gruplar"].items():
            self.assertFalse(any(kripton_kapi.havuz_bagimli(x) for x in GH.modeller(karne, grup, hepsi=True).values()))  # V29: yüklenmez
            for h in d["hucreler"]:
                if not h.get("model"): continue
                md = GH.HavuzModeli(h["model"])                                          # arşivdeki model doğrudan kurulsa bile HOLD
                if not kripton_kapi.havuz_bagimli(md): continue
                bagimli += 1; w0, k0 = list(md.w), [list(k) for k in md.kumeler]
                self.assertIsNone(md.karar(g)); self.assertIsNone(havuz_sinyali(md, g))
                self.assertEqual((md.w, md.kumeler), (w0, k0))                         # ağırlık / özellik değişmedi
        self.assertEqual(bagimli, 6)                                                    # 5'i canlı yolda yüklenir (btc 14400 elendi)

    def test_btc_hl_golge_kaydi_hold_ve_kripton_okumasi_yok(self):
        from nexora import havuz_golge as HG
        karne = GH.karne_yukle(); g = _son_g()
        for grup in ("btc", "hl"):
            for tf, md in GH.modeller(karne, grup, hepsi=True).items():
                k = HG.karar_kaydi(g, md)
                self.assertIsNone(k["yon"]); self.assertIsNone(k["p"])
                self.assertFalse(set(k["oylar"]) & kripton_kapi.OZGU_GOSTERGELER)

    def test_ekran_sozlesmesi_ve_istege_bagli_arsiv(self):
        with tempfile.TemporaryDirectory() as d:
            yol = os.path.join(d, "m.db")
            now, aktif_n = master_db(yol, "aktif")                                       # Kripton geçmişi olan DB
            self.assertEqual(aktif_n, 0)
            g = scalp_ekran.grup(yol, now + 60); s = scalp_ekran.detay(g, now + 60)["scalp"]
            k = s["kripton"]
            self.assertEqual(k["durum"], "PASIF_ARSIV"); self.assertEqual(k["finansal_etki"], "ÖLÇÜLMEDİ")
            self.assertEqual(k["arsiv_yolu"], "/kripton-arsiv"); self.assertEqual(k["strateji_sayisi"], 24)
            self.assertNotIn("stratejiler", k); self.assertNotIn("videolar", k)
            self.assertEqual({x["kaynak"] for x in s["stratejiler"]}, {"temel"})
            self.assertFalse({x["kod"] for x in s["gostergeler"]["kutuphane"]} & kripton_kapi.OZGU_GOSTERGELER)
            ar = scalp_ekran.kripton_arsiv(g, now + 60)
            self.assertEqual(len(ar["kripton"]["stratejiler"]), 24)
            self.assertTrue(ar["stratejiler"]); self.assertFalse([x for x in ar["stratejiler"] if x["kaynak"] == "temel"])
            kayit = sum((x.get("golge") or {}).get("n", 0) + (x.get("golge") or {}).get("gecersiz", 0) for x in ar["stratejiler"])
            self.assertGreater(kayit, 0)                                                  # geçmiş korunur, arşivden okunur (sonuçlanan + geçersiz)
            self.assertGreater(len(json.dumps(ar, default=str)), 5 * len(json.dumps(k)))
        metin = json.dumps({a: k[a] for a in ("durum", "durum_aciklama", "finansal_etki")}, ensure_ascii=False).lower()
        for yasak in ("kâr arttı", "kazanç", "başarı oranı", "iyileşti"): self.assertNotIn(yasak, metin)

    def test_arsiv_ucu_yalniz_kurucu(self):
        import server
        self.assertNotIn("/kripton-arsiv", server.H.UYE_GET)
        self.assertIn('parts.path == "/kripton-arsiv"', open(server.__file__, encoding="utf-8").read())

    def test_lab_kripton_kendiliginden_acmaz(self):
        for ad in ("scalp_lab_uret.py", "scalp_lab_kripton.py"):
            s = open(os.path.join(KOK, ad), encoding="utf-8").read()
            self.assertNotIn("setdefault(\"NEXORA_KRIPTON\"", s); self.assertIn("kripton_kapi.lab_kapisi(sys.argv)", s)
        with self.assertRaises(SystemExit): kripton_kapi.lab_kapisi(["x.py", "a", "b"])
        self.assertFalse(kripton_kapi.aktif())

    def test_bagimlilik_sozlesmesi(self):
        self.assertEqual(kripton_kapi.sozlesme_ihlalleri(["rsi", "ema100", "rsi7", "macd_hist"]), [])
        self.assertEqual(kripton_kapi.sozlesme_ihlalleri(["rsi", "wt1", "crsi"]), ["crsi", "wt1"])



class PasifVarsayilanTest(unittest.TestCase):
    """Varsayılan pasif (anahtar yok): Kripton karara girmez ama özgü gösterge hesabı sürer — DOT v8 havuz kartları bunu kullanır."""
    def setUp(self):
        self._m = mod("pasif"); self._m.__enter__(); self.addCleanup(self._m.__exit__, None, None, None)

    def test_anahtar_varsayilan_kapali_degil_ve_aktifte_gecersiz(self):
        self.assertFalse(kripton_kapi.aktif()); self.assertFalse(kripton_kapi.hesap_kapali())
        with mod("aktif", "kapali"): self.assertFalse(kripton_kapi.hesap_kapali())   # geri alma modunda hesap hep açık
        with mod("pasif", "evet"): self.assertFalse(kripton_kapi.hesap_kapali())     # yalnız tam "kapali" değeri

    def test_hesap_surer_havuz_oylari_aktifle_ayni(self):
        g = _son_g()
        self.assertEqual(sorted(kripton_kapi.OZGU_ALANLAR - set(g)), [])
        with mod("aktif"): ga = _son_g()
        oy, oya = GH.oylar(g), GH.oylar(ga)
        self.assertEqual({k: v is None for k, v in oy.items()}, {k: v is None for k, v in oya.items()})   # DOT kart ısınması korunur
        self.assertEqual(oy, oya)

    def test_karar_kripton_siz_temel_ve_vektor_ayni(self):
        pas, akt = motor_kos("pasif"), motor_kos("aktif")
        self.assertEqual(len(pas), len(akt)); self.assertGreater(len(pas), 300)
        for p, a in zip(pas, akt):
            self.assertFalse([s for s in p.oylar if s in KRIPTON or s.startswith("kk:")]); self.assertIsNone(p.av)
            for s in TEMEL: self.assertEqual(p.oylar.get(s), a.oylar.get(s), s)
            self.assertEqual(list(p.x), list(a.x)); self.assertEqual(p.b, a.b); self.assertEqual(p.rejim, a.rejim)

    def test_havuz_bagimli_modeller_hold(self):
        karne = GH.karne_yukle(); g = _son_g(); n = 0
        for grup, d in karne["gruplar"].items():
            self.assertFalse(any(kripton_kapi.havuz_bagimli(x) for x in GH.modeller(karne, grup, hepsi=True).values()))  # V29: yüklenmez
            for h in d["hucreler"]:
                md = GH.HavuzModeli(h["model"]) if h.get("model") else None
                if md is not None and kripton_kapi.havuz_bagimli(md): n += 1; self.assertIsNone(md.karar(g))
        self.assertEqual(n, 6)


if __name__ == "__main__":
    unittest.main()
