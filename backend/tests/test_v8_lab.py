"""NEXORA 8.0.2 laboratuvar uçtan uca (sentetik, ağ yok, üretim verisi yok): manifest, bileşik anahtar, kapalı dış dönem
karantinası, model hash, artefakt paritesi, bağımlılık düzeltmeli kabul ve karne sürümü."""
import os, sys, tempfile, unittest
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from unittest.mock import patch

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import havuz_lab as L  # noqa: E402
from nexora import gosterge_havuzu as GH  # noqa: E402
from nexora.v8 import manifest as MAN  # noqa: E402

K = len(GH.YON_SIRA)


def _seri(tf, bolme, n, tohum):
    e0, _, _, son = L.BOLME[bolme]
    adim = 3600 if tf == 900 else tf
    t = np.unique(np.linspace(e0 + 86400, son - 86400, n).astype(np.int64) // adim * adim)
    rng = np.random.default_rng(tohum); m = len(t)
    y = rng.choice([-1, 1], m).astype(np.int8)
    v = rng.integers(-1, 2, size=(m, K)).astype(np.int8)
    for j in range(0, K, 4): v[:, j] = np.where(rng.random(m) < 0.62, y, -y)      # bazı göstergeler bilgili
    ret = (y * 0.4 + rng.normal(0, 0.3, m)).astype(np.float32)
    return t, v, y, ret


def _yaz(d, ad, tf, bolme, n, tohum, anahtar=None):
    t, v, y, ret = _seri(tf, bolme, n, tohum)
    L._kaydet(os.path.join(d, f"{ad}_{tf}"), t, v, np.full(len(t), K, np.int8), np.ones(len(t), bool), y, ret, anahtar=anahtar)


class LabUcdanUca(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = tempfile.mkdtemp()
        for grup, G in L.GRUPLAR.items():
            for tf in G["tfler"]:
                for i, ad in enumerate(["BTC"] if grup == "btc" else ["AAAUSDT", "BBBUSDT"]):
                    _yaz(cls.d, ad, tf, G["bolme"], 3000, tf + i)
        cls.karne = L.egit(cls.d, os.path.join(cls.d, "k.json"), os.path.join(cls.d, "r.md"))

    def test_karne_surumu_ve_metadata(self):
        k = self.karne
        self.assertEqual((k["surum"], k["kural"], k["formul_surum"]), ("8.0.2", "v2", "8.0.2"))
        self.assertEqual(k["v8"]["aile_m"], 6)
        self.assertEqual(len(k["v8"]["manifest"]["girdiler"]), 10)
        for g in L.GRUPLAR:
            self.assertEqual(len(k["v8"]["lab_sozlesme"][g]["hash"]), 16)

    def test_kullanilmis_dis_donem_karantina_onay_yok(self):
        """8.0.1 doğrulama/test dönemleri ve Dot dış dönemleri kullanılmış: hiçbir hücre 'onay' olamaz."""
        v8_say = 0
        for G in self.karne["gruplar"].values():
            for h in G["hucreler"]:
                self.assertNotEqual(h["durum"], "onay")
                if h.get("v8"):
                    v8_say += 1
                    self.assertTrue(h["v8"]["dis_donem_kullanildi"]); self.assertEqual(h["durum"], "karantina")
                    self.assertEqual(h["v8"]["artefakt"]["farkli"], 0)
                    self.assertEqual(len(h["v8"]["model_hash"]), 16)
                    self.assertFalse(h["v8"]["kalibrasyon"]["olasilik_iddiasi"])
                    self.assertIn("n_etkin", h["v8"]["bagimli"]["test"])
                    self.assertEqual(h["model"]["formul_surum"], "8.0.2")
        self.assertGreater(v8_say, 0)

    def test_karantina_canli_golgeye_yuklenmez(self):
        for g in ("scalping", "btc"):
            self.assertEqual(GH.modeller(self.karne, g), {})

    def test_rapor_karantinayi_yazar(self):
        with open(os.path.join(self.d, "r.md"), encoding="utf-8") as f: self.assertIn("KARANTİNA", f.read())


class KapiKontrol(unittest.TestCase):
    """Kontrol: kapalı dönem yokken güçlü sentetik sinyal kabul kapılarını geçer, bilgisiz (rastgele) sinyal geçemez →
    karantina kararı sinyal yokluğundan değil, kullanılmış dış dönem kuralından gelir."""

    def _calis(self, bilgi):
        d = tempfile.mkdtemp(); eski = L._kapali_donemler
        for i, ad in enumerate(("AAAUSDT", "BBBUSDT")):
            t, v, y, ret = _seri(60, "kisa", 3000, 60 + i)
            if not bilgi: y = np.random.default_rng(99 + i).choice([-1, 1], len(t)).astype(np.int8)
            L._kaydet(os.path.join(d, f"{ad}_60"), t, v, np.full(len(t), K, np.int8), np.ones(len(t), bool), y, ret)
        try:
            L._kapali_donemler = lambda: []
            return L.hucre(d, "scalping", 60)
        finally:
            L._kapali_donemler = eski

    def test_guclu_sinyal_bagimli_kabulu_gecer(self):
        h = self._calis(True)
        self.assertFalse(h["v8"]["dis_donem_kullanildi"]); self.assertTrue(h["v8"]["bagimli"]["test"]["gecti"])

    def test_bilgisiz_sinyal_gecemez(self):
        h = self._calis(False)
        self.assertTrue(h.get("durum") == "elendi" or not h["v8"]["bagimli"]["test"]["gecti"])


class Manifest(unittest.TestCase):
    def test_parallel_writers_preserve_every_registration(self):
        with tempfile.TemporaryDirectory() as d, ProcessPoolExecutor(4) as pool:
            futures = [pool.submit(_yaz, d, f"COIN{i}", 60, "kisa", 100, i) for i in range(16)]
            for future in futures:
                future.result()
            files = [f"COIN{i}_60.npz" for i in range(16)]
            self.assertEqual(set(MAN.oku(d)["girdiler"]), set(files))
            MAN.dogrula(d, files, "scalping", 60)

    def test_missing_outer_period_registry_stops_training(self):
        with tempfile.TemporaryDirectory() as d, patch.object(L, "TARIH_DEFTERI", os.path.join(d, "missing.json")):
            with self.assertRaises(FileNotFoundError):
                L.secim_yap(d)

    def test_manifestsiz_dosya_reddedilir(self):
        d = tempfile.mkdtemp(); t, v, y, ret = _seri(14400, "btc", 500, 1)
        np.savez(os.path.join(d, "BTC_14400.npz"), t=t, v=v, ok=np.full(len(t), K, np.int8), tam=np.ones(len(t), bool), y=y, ret=ret)
        with self.assertRaises(ValueError): L.yukle(d, "btc", 14400)

    def test_uzerine_yazma_ve_hash_bozulmasi(self):
        d = tempfile.mkdtemp()
        _yaz(d, "BTC", 14400, "btc", 500, 1)
        with self.assertRaises(ValueError): _yaz(d, "BTC", 14400, "btc", 500, 1)
        L.yukle(d, "btc", 14400)
        with open(os.path.join(d, "BTC_14400.npz"), "ab") as f: f.write(b"x")
        with self.assertRaises(ValueError): L.yukle(d, "btc", 14400)

    def test_karisik_formul_surumu_reddedilir(self):
        d = tempfile.mkdtemp()
        _yaz(d, "AAAUSDT", 60, "kisa", 300, 0)
        a = L._anahtar(os.path.join(d, "BBBUSDT_60.npz"))
        _yaz(d, "BBBUSDT", 60, "kisa", 300, 1, anahtar=MAN.Anahtar(**dict(asdict(a), formul_surum="8.0.1")))
        with self.assertRaises(ValueError): L.yukle(d, "scalping", 60)


if __name__ == "__main__":
    unittest.main()
