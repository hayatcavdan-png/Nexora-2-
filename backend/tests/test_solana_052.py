"""CONNECTION 05.2: kota durum dosyasının ATOMİK yazımı (yazım ortasında çökme 429 soğumasını kaybettirmez;
süreçler arası güncelleme kaybı yok). İzole; ağ/üretim yok."""
import json, multiprocessing, os, stat, tempfile, unittest
from unittest import mock

from nexora import rpc_kota
from nexora.rpc_kota import KotaYoneticisi


class Saat:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t
    def uyu(self, s): self.t += s


def _isci(yol, n):
    k = KotaYoneticisi(rps=8, durum_dosyasi=yol, rastgele=lambda: 0.0)
    for _ in range(n): k.hiz_siniri()


class AtomikKotaDosyasi(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "kota.json"); self.s = Saat()

    def k(self): return KotaYoneticisi(rps=8, durum_dosyasi=self.yol, saat=self.s, uyu=self.s.uyu, rastgele=lambda: 1.0)

    def test_yazim_ortasinda_cokme_onceki_durumu_korur(self):
        k = self.k(); sure = k.hiz_siniri(retry_after="30")            # kalıcı soğuma
        once = open(self.yol).read()
        with mock.patch.object(rpc_kota.os, "replace", side_effect=OSError("elektrik kesildi")):
            with self.assertRaises(OSError): k.basarili()
        self.assertEqual(open(self.yol).read(), once)                   # yarım/boş JSON yok
        y = self.k()                                                    # yeniden başlatma: soğuma hâlâ geçerli
        self.assertAlmostEqual(y.ozet()["soguma_kalan_sn"], sure, places=3)
        self.assertEqual(y.ozet()["ardisik_429"], 1)

    def test_basarili_yazimda_gecici_dosya_kalmaz_ve_izin_0600(self):
        self.k().hiz_siniri()
        self.assertEqual(sorted(os.listdir(self.d)), ["kota.json", "kota.json.kilit"])
        self.assertEqual(stat.S_IMODE(os.stat(self.yol).st_mode), 0o600)
        self.assertIn("soguma_bitis", json.load(open(self.yol)))

    def test_surecler_arasi_guncelleme_kaybi_yok(self):
        ps = [multiprocessing.Process(target=_isci, args=(self.yol, 25)) for _ in range(4)]
        for p in ps: p.start()
        for p in ps: p.join(60)
        self.assertTrue(all(p.exitcode == 0 for p in ps))
        self.assertEqual(json.load(open(self.yol))["ardisik_429"], 100)   # 4 süreç x 25: her artış kalıcı

    def test_eski_bicimli_dosya_okunur(self):
        with open(self.yol, "w") as f: json.dump(dict(jeton=0.0, son=self.s.t, soguma_bitis=self.s.t + 50, ardisik_429=3), f)
        self.assertEqual(self.k().ozet()["ardisik_429"], 3)             # 05 biçimindeki mevcut dosya geçişte korunur


if __name__ == "__main__":
    unittest.main()
