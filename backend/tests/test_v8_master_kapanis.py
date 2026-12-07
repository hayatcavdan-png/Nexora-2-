"""Master komut §20 P0/P1 regresyon testleri (sentetik; gerçek piyasa sonucu DEĞİLDİR).

P0-1 --dot-contract gerçek ve şemaya uygun JSON ister; P0-2 Reservoir / hak içeriği kontrol noktası anahtarına girer;
P1-6 sabit sütun aile / Meff değildir; P1-7 Meff geçerli (PSD) korelasyondan; P1 aile içi negatif korelasyon oyu silmez;
P1-5/14 ailesi verisiz satır nötr sayılmaz; P1-8/9 yazma kuyruğu kapanışta satır kaybetmez / zaman aşımını gizlemez;
P1-13 değişmiş model dosyası yüklenmez; §14 ortak ısınma arama uzayının üst sınırı değildir.
"""
import json, os, sqlite3, sys, tempfile, threading, time, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np

import kaggle_egitim as K
from nexora.v8 import aile as AI, havuz_ozellik as HO, isinma as IS, yazma_kuyrugu as YK

EK = HO.EKSIK


def _oylar(n=3000, k=12, tohum=1):
    r = np.random.default_rng(tohum)
    return np.sign(r.normal(size=(n, k))).astype(np.int8)


class Kontrat(unittest.TestCase):
    def _yaz(self, icerik):
        f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False); f.write(icerik); f.close(); return f.name

    def test_gecerli_kontrat_ve_sha(self):
        k, sha = K.kontrat_oku(self._yaz(json.dumps({"HL_060": [1, 1], "SC_001": [5, 1]})))
        self.assertEqual(k, {"HL_060": [1, 1], "SC_001": [5, 1]}); self.assertEqual(len(sha), 64)

    def test_gecersiz_kontratlar_reddedilir(self):
        for ic in ("", "[1,2]", "{}", json.dumps({"YOK_001": [1, 1]}), json.dumps({"HL_060": [0, 1]}),
                   json.dumps({"HL_060": [1.5, 1]}), json.dumps({"HL_060": [1]}), json.dumps({"HL_060": [True, 1]}), "{bozuk"):
            with self.assertRaises(ValueError, msg=ic): K.kontrat_oku(self._yaz(ic))
        with self.assertRaises(ValueError): K.kontrat_oku("/yok/contract.json")
        with self.assertRaises(ValueError): K.kontrat_oku("HL_060:1,1")            # dosya değil, satır içi metin

    def test_cli_gecersiz_kontratta_durur(self):
        d = tempfile.mkdtemp()
        with self.assertRaises(SystemExit):
            K.main(["--veri", d, "--cikti", os.path.join(d, "c"), "--dot-contract", self._yaz("{}"), "--sadece", "BTC:HL_060"])


class IcerikImzasi(unittest.TestCase):
    def test_ayni_yol_farkli_icerik_farkli_anahtar(self):
        r = tempfile.mkdtemp(); os.makedirs(os.path.join(r, "fills_perp")); f = os.path.join(r, "fills_perp", "20260101.lz4")
        with open(f, "wb") as fh: fh.write(b"a" * 100)
        i1, dos = K.icerik_imzasi(r); self.assertIn(os.path.join("fills_perp", "20260101.lz4"), dos)
        ayar = dict(butce=4, havuz=True, bir_dk_son=0, veri_imza="x", reservoir=r, reservoir_imza=i1, hak_imza="h")
        a1 = K.anahtar("BTC:HL_060", ayar, "s")
        time.sleep(0.01)
        with open(f, "wb") as fh: fh.write(b"b" * 100)                      # AYNI yol, aynı boyut, farklı içerik
        i2, _ = K.icerik_imzasi(r); self.assertNotEqual(i1, i2)
        self.assertNotEqual(a1, K.anahtar("BTC:HL_060", dict(ayar, reservoir_imza=i2), "s"))

    def test_onbellek_ayni_icerikte_ayni_imza(self):
        r = tempfile.mkdtemp(); ob = os.path.join(tempfile.mkdtemp(), "ob.json")
        with open(os.path.join(r, "x"), "wb") as fh: fh.write(b"123")
        self.assertEqual(K.icerik_imzasi(r, ob)[0], K.icerik_imzasi(r, ob)[0])

    def test_hak_eklenince_anahtar_degisir(self):
        ayar = dict(butce=4, havuz=True, bir_dk_son=0, veri_imza="x", hak_imza=K.hak_imzasi({}))
        a0 = K.anahtar("BTC:HL_060", ayar, "s")
        b = os.path.join(tempfile.mkdtemp(), "lisans.txt")
        with open(b, "w") as fh: fh.write("CC BY 4.0")
        h = dict(kaynak="hydromancer", belge=b, onaylayan="sahip", tarih="2026-12-06")
        self.assertNotEqual(a0, K.anahtar("BTC:HL_060", dict(ayar, hak_imza=K.hak_imzasi(h)), "s"))


class Aileler(unittest.TestCase):
    def test_sabit_sutun_aile_ve_meff_degil(self):
        V = _oylar(k=10); sabit = np.zeros((len(V), 3), np.int8); sabit[:, 2] = 1          # hep nötr ×2, hep +1 ×1
        kod = [f"g{i}" for i in range(10)] + ["notr1", "notr2", "hep_long"]
        a = AI.veri_aileleri(np.hstack([V, sabit]), kod, EK)
        self.assertEqual(sorted(a["bilgisiz"]), ["hep_long", "notr1", "notr2"])
        self.assertEqual(a["aile_sayisi"], 10); self.assertNotIn("notr1", a["harita"])
        self.assertLessEqual(a["meff"], 10.0 + 1e-9)

    def test_psd_olmayan_matris_meff_sisirmez(self):
        R = np.array([[1, .9, .9], [.9, 1, -.9], [.9, -.9, 1]])                          # özdeğer < 0 (geçersiz korelasyon)
        P, en_kucuk, duz = AI.gecerli_korelasyon(R)
        self.assertLess(en_kucuk, 0); self.assertTrue(duz)
        self.assertGreaterEqual(np.linalg.eigvalsh(P).min(), -1e-9); self.assertTrue(np.allclose(np.diag(P), 1))
        lam = np.abs(np.linalg.eigvalsh(R)); eski = float(np.sum((lam >= 1) + (lam - np.floor(lam))))     # v2: |λ|
        self.assertLessEqual(AI.meff_li_ji(R), 3.0 + 1e-9); self.assertGreater(eski, AI.meff_li_ji(R))

    def test_negatif_korelasyonlu_uye_oyu_silmez(self):
        r = np.random.default_rng(3); x = np.sign(r.normal(size=4000)).astype(np.int8)
        V = np.column_stack([x, -x, _oylar(4000, 10, 9)])
        kod = ["a", "a_ters"] + [f"g{i}" for i in range(10)]
        a = AI.veri_aileleri(V, kod, EK)
        self.assertEqual(a["harita"]["a"], a["harita"]["a_ters"]); self.assertEqual(a["yon"]["a"] * a["yon"]["a_ters"], -1)
        X, adlar = HO.aile_ozellikleri(V, kod, a["harita"], a["yon"])
        j = adlar.index(a["harita"]["a"]); self.assertTrue(np.allclose(np.abs(X[:, j]), 1.0))     # v2'de hep 0 olurdu
        X0, _ = HO.aile_ozellikleri(V, kod, a["harita"]); self.assertTrue(np.allclose(X0[:, j], 0.0))

    def test_aile_kapsama_eksik_notr_degil(self):
        V = _oylar(500, 4); V[10:20, :2] = EK
        harita = {"k0": "A01", "k1": "A01", "k2": "A02", "k3": "A03"}
        kap = HO.aile_kapsama(V, ["k0", "k1", "k2", "k3"], harita)
        self.assertFalse(kap[10:20].any()); self.assertTrue(kap[:10].all() and kap[20:].all())

    def test_rejim_kararliligi_ve_yigilma_raporu(self):
        V = _oylar(3000, 12); kod = [f"g{i}" for i in range(12)]
        m = np.zeros(3000, bool); m[:1500] = True
        r = AI.rejim_kararliligi(V, kod, EK, dict(dusuk=m, yuksek=~m))
        self.assertEqual(r["dusuk"]["aile"], 12); self.assertEqual(r["dusuk"]["rand_uyum"], 1.0)
        a = AI.veri_aileleri(V, kod, EK); self.assertEqual(a["en_buyuk_aile"], 1); self.assertFalse(a["psd_duzeltildi"])


class Kuyruk(unittest.TestCase):
    def _db(self):
        yol = os.path.join(tempfile.mkdtemp(), "q.db"); k = sqlite3.connect(yol)
        k.execute("CREATE TABLE t(a INTEGER PRIMARY KEY, b TEXT)"); k.commit(); k.close(); return yol

    def test_kapali_kuyruk_satir_almaz(self):
        q = YK.YazmaKuyrugu(self._db(), "INSERT INTO t VALUES(?,?)"); q.koy((1, "a"))
        r = q.kapat(); self.assertEqual((r["kabul"], r["yazilan"], r["bekleyen"]), (1, 1, 0))
        with self.assertRaises(RuntimeError): q.koy((2, "b"))

    def test_kapanis_zaman_asimi_gizlenmez_ve_satir_sonra_yazilir(self):
        yol = self._db(); q = YK.YazmaKuyrugu(yol, "INSERT INTO t VALUES(?,?)", maks=100, toplu=10)
        kilit = sqlite3.connect(yol, isolation_level=None); kilit.execute("BEGIN IMMEDIATE")
        for i in range(30): self.assertTrue(q.koy((i, "x")))
        with self.assertRaises(YK.KapanisZamanAsimi) as c: q.kapat(zaman_asimi=0.2)
        self.assertIn("diskte değil", str(c.exception)); self.assertGreater(q.bekleyen(), 0)
        kilit.execute("COMMIT"); kilit.close()
        r = q.kapat(zaman_asimi=10); self.assertEqual(r["bekleyen"], 0)
        self.assertEqual(sqlite3.connect(yol).execute("SELECT COUNT(*) FROM t").fetchone()[0], 30)

    def test_kapanis_yarisinda_kabul_edilen_kaybolmaz(self):
        yol = self._db(); q = YK.YazmaKuyrugu(yol, "INSERT INTO t VALUES(?,?)", maks=50, toplu=7); alinan = []; kilit = threading.Lock()

        def ur(b):
            for j in range(300):
                try:
                    if q.koy((b * 10000 + j, "y"), zaman_asimi=0.01):
                        with kilit: alinan.append(1)
                except RuntimeError:
                    return
        ts = [threading.Thread(target=ur, args=(i,)) for i in range(6)]
        for t in ts: t.start()
        time.sleep(0.02); r = q.kapat(zaman_asimi=20)
        for t in ts: t.join()
        n = sqlite3.connect(yol).execute("SELECT COUNT(*) FROM t").fetchone()[0]
        self.assertEqual(n, len(alinan)); self.assertEqual(r["yazilan"], len(alinan))


class Isinma(unittest.TestCase):
    def test_ortak_isinma_taban_ve_gostergeye_ozgu(self):
        from nexora.v8 import egitim as E
        self.assertEqual(IS.ISINMA_TABAN, 147)
        eski = max([147] + [IS.gereken_bar(k, {x: max(lo, hi) for x, (lo, hi, _) in oz[1].items()}) for k, oz in E.OZ.items()])
        self.assertGreaterEqual(eski, 400)                                   # eski ortak ısınma: 240 dk'da 66,7 gün / parça
        src = open(K.__file__, encoding="utf-8").read()
        self.assertIn("prof._dot_warmup=IS.ISINMA_TABAN", src); self.assertEqual(K.EN_AZ_ORNEK, 100)

    def test_ortusmeyen_sayim(self):
        from nexora.v8 import model_yarisi as Y
        karar = np.arange(0, 100, 10); etiket = karar + 25                     # her örnek 2,5 karar sürer
        self.assertEqual(Y.ortusmeyen(karar, etiket, np.arange(10)), 4)


class GuvenliYukleme(unittest.TestCase):
    def test_degismis_model_dosyasi_yuklenmez(self):
        from nexora.v8 import model_yarisi as Y
        d = tempfile.mkdtemp(); X = np.random.default_rng(1).normal(size=(300, 3)); y = (X[:, 0] > 0).astype(float)
        m = Y._olustur("taban", 2).fit(X, y); yollar = m.kaydet(d)
        sha = {os.path.basename(p): Y._sha_dosya(p) for p in yollar}
        Y._yukle("taban", yollar, beklenen=sha)
        with open(yollar[0], "ab") as fh: fh.write(b"\x00")
        with self.assertRaises(ValueError): Y._yukle("taban", yollar, beklenen=sha)


if __name__ == "__main__":
    unittest.main()


class GolgeSuzgec(unittest.TestCase):
    """§9: geriye / ileri ayrımı, hüküm yalnız ileri, nötr kök neden, eski satır doldurulmaz."""

    def test_geriye_ileri_ayri_ve_notr_neden(self):
        from nexora import havuz_golge as HG
        yol = os.path.join(tempfile.mkdtemp(), "h.db"); db = HG.db_ac(yol)
        sat = []
        for i in range(120): sat.append((i, 1, 0, 1.0 + 0.1 * (i % 3), None))              # aynı yön, ileri
        for i in range(120, 160): sat.append((i, -1, 0, -1.0 - 0.1 * (i % 3), None))      # ters yön, ileri
        for i in range(160, 460): sat.append((i, 1, 1, 5.0, None))                         # geriye dönük aynı yön (hükme girmez)
        for i, (n_) in enumerate(("dusuk_guven", "celiskili", None)): sat.append((500 + i, 0, 0, 0.1, n_))
        for sid, u, ger, ret, nd in sat:
            db.execute("INSERT INTO hv_hl(sinyal_id, yon, giris_ts, uyum, durum, getiri_net_pct, geriye, ts, notr_neden) "
                       "VALUES(?,?,?,?,?,?,?,?,?)", (sid, 1, 1000.0, u, "kapandi", ret, ger, 1001.0, nd))
        db.commit(); o = HG.hl_ozet(db)
        self.assertEqual(o["ileri"]["kapanan"], 163); self.assertEqual(o["geriye"]["kapanan"], 300)
        self.assertEqual(o["ileri"]["dilim"]["ayni"]["n"], 120); self.assertEqual(o["dilim"]["ayni"]["n"], 420)
        self.assertEqual(o["notr_neden"], {"dusuk_guven": 1, "celiskili": 1, "kayitsiz_eski_satir": 1})
        self.assertIn("ortalama", o["getiri_turu"]); self.assertEqual(o["zaman_hatasi"], 0)
        self.assertIn("anlamlı biçimde daha iyi", o["hukum"])                              # 120 / 40 ileri, belirgin fark

    def test_notr_nedeni_sirasi(self):
        from nexora import havuz_golge as HG
        self.assertEqual(HG.notr_nedeni(None, 50, None, {}), "model_yok")
        self.assertEqual(HG.notr_nedeni(object(), 5, None, {}), "eksik_veri")
        self.assertEqual(HG.notr_nedeni(object(), 50, None, {}), "aile_yetersiz")
        self.assertEqual(HG.notr_nedeni(object(), 50, dict(yon=0), {"a": 1, "b": -1, "c": 1}), "celiskili")
        self.assertEqual(HG.notr_nedeni(object(), 50, dict(yon=0), {"a": 1, "b": 1, "c": 1, "d": 0}), "dusuk_guven")
        self.assertIsNone(HG.notr_nedeni(object(), 50, dict(yon=1), {}))
