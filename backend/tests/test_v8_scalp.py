"""NEW-SC-GAPS: kesinti geçmişi (sonuncusu öncekini silmez), kesinti aralığı (son mesajdan yeniden bağlanmaya), BBO kabul kuralı
(ters / bozuk / bayat / gelecek saat / sırasız) ve sessiz piyasanın kesinti sayılmaması."""
import sqlite3, unittest

from nexora import scalp_master as M
import scalp_takip as T
from tests.test_scalp_master import NOW, karar


class Kesinti(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.m = M.Master(self.db, saat=lambda: NOW, karne={})

    def durum(self, coin):
        return self.db.execute("SELECT durum, sonuc_neden FROM sm_islem WHERE coin=?", (coin,)).fetchone()

    def test_eski_kesinti_sonrakiyle_ezilmez(self):
        m = self.m
        m.karar([karar(coin="SOL")], {"SOL": dict(ok=True)}, NOW)
        m.fiyat("SOL", NOW + 1, 5.0)
        m.akis_kesildi("SOL", NOW + 20)                         # işlem İÇİNDE
        m.akis_kesildi("SOL", NOW + 200)                        # işlemden SONRA (8.0.1: yalnız bu tutulurdu)
        m.fiyat("SOL", NOW + 61, 6.0); m.fiyat("SOL", NOW + 62, 6.0)
        r = self.durum("SOL"); self.assertEqual(r[0], "gecersiz"); self.assertIn("kesildi", r[1])

    def test_kesinti_araligi_islemi_kapsar(self):
        m = self.m
        m.karar([karar(coin="ETH")], {"ETH": dict(ok=True)}, NOW)
        m.fiyat("ETH", NOW + 1, 5.0)
        m.akis_kesildi("ETH", NOW + 90, bas=NOW + 10)          # bağlantı NOW+10'da sustu, NOW+90'da yeniden kuruldu
        m.fiyat("ETH", NOW + 91, 6.0)
        self.assertEqual(self.durum("ETH")[0], "gecersiz")

    def test_sessiz_piyasa_kesinti_degil(self):
        m = self.m
        m.karar([karar(coin="BTC")], {"BTC": dict(ok=True)}, NOW)
        m.fiyat("BTC", NOW + 0.5, 100.0); m.fiyat("BTC", NOW + 50, 101.0); m.fiyat("BTC", NOW + 61, 101.0)
        self.assertEqual(self.durum("BTC")[0], "kazandi")

    def test_kesinti_gecmisi_sinirli(self):
        for i in range(50): self.m.akis_kesildi("X", NOW + i * 600)
        self.assertLessEqual(len(self.m.kesinti["X"]), M.KESINTI_SAKLA_SN // 600 + 1)


class V8Kapi(unittest.TestCase):
    """P1-VERSION: aktif izin v8 kanıtı ister; 8.0.1 sayaçları yeni modele aktarılmaz; lab ≠ gölge sözleşmesi → teyit yok."""

    def setUp(self):
        from tests.test_gosterge_havuzu import karne_dict
        from tests.test_scalp_master import onayli_karne
        self.karne_dict, self.onayli_karne = karne_dict, onayli_karne
        self.db = sqlite3.connect(":memory:")
        from unittest import mock
        from nexora import gosterge_havuzu as GH
        p = mock.patch.object(GH, "EN_AZ_AILE", 1)        # sözleşme/kanıt mantığını sınamak için; 10 aile kapısı ayrı testte
        p.start(); self.addCleanup(p.stop)

    def test_eski_karne_hucresi_v8_kaniti_degil(self):
        m = M.Master(self.db, saat=lambda: NOW, karne=self.onayli_karne())
        self.db.execute("INSERT INTO sm_ozet(hesap, strateji, tf, kazandi, kaybetti) VALUES('golge','donus',60,60,40)"); self.db.commit()
        f, ac = m.karar([karar()], {"BTC": dict(ok=True)}, NOW)
        self.assertEqual(ac, []); self.assertIn("v8 kanıtı değil", f[0]["izin_neden"])

    def _havuz(self, sozlesme):
        from nexora import gosterge_havuzu as GH
        k = self.karne_dict(durum="onay"); h = k["gruplar"]["scalping"]["hucreler"][0]
        h["model"].update(kural="v2", formul_surum="8.0.2", sozlesme=sozlesme)
        h["v8"] = dict(model_hash=GH.HavuzModeli(h["model"]).hash)
        m = M.Master(self.db, saat=lambda: NOW, karne={}, havuz_karne=k)
        self.db.execute("INSERT INTO sm_ozet(hesap, strateji, tf, kazandi, kaybetti) VALUES('golge','havuz',60,600,400)"); self.db.commit()
        return m, h["v8"]["model_hash"]

    def test_lab_golge_sozlesmesi_farkliysa_teyit_yok(self):
        from nexora.v8 import sozlesme as SOZ
        m, _ = self._havuz(SOZ.LAB_SOZLESMESI["scalping"].hash())
        izin, neden = m.aktif_izin("havuz", 60, "BTC")
        self.assertFalse(izin); self.assertIn("sözleşmesi farklı", neden)

    def test_kanit_model_hashe_bagli_ve_manuel_onay_ister(self):
        from nexora.v8 import sozlesme as SOZ
        g = SOZ.sc_golge(M.ODEME[60]).hash()
        m, mh = self._havuz(g)
        izin, neden = m.aktif_izin("havuz", 60, "BTC")
        self.assertFalse(izin); self.assertIn("v8 gölge kanıtı bekleniyor (0/", neden)       # 600/400 eski sayaç aktarılmaz
        self.db.execute("INSERT INTO sm_kanit(model_hash, sozlesme, tf, kazandi, kaybetti) VALUES(?,?,60,70,30)", ("baska", g))
        self.assertIn("(0/", m.aktif_izin("havuz", 60, "BTC")[1])                             # başka modelin kanıtı sayılmaz
        self.db.execute("INSERT INTO sm_kanit(model_hash, sozlesme, tf, kazandi, kaybetti) VALUES(?,?,60,70,30)", (mh, g))
        self.assertIn("manuel onay yok", m.aktif_izin("havuz", 60, "BTC")[1])
        m._yaz(f"v8_onay:{mh}", 1)
        self.assertEqual(m.aktif_izin("havuz", 60, "BTC"), (True, None))

    def test_ortam_degiskeni_v8_kapisini_atlatamaz(self):
        """Eski SCALP_V8_KAPI=0 yolu: bayrak kapalı olsa bile aktif izin v8 kapısından geçer (modül yeniden yüklenmez)."""
        from nexora.v8 import sozlesme as SOZ
        from unittest import mock
        with mock.patch.object(M, "V8_KAPI", False), mock.patch.object(M, "V8_KAPI_ORTAM", "0"):
            m, mh = self._havuz(SOZ.sc_golge(M.ODEME[60]).hash())
            self.assertFalse(m.aktif_izin("havuz", 60, "BTC")[0])

    def test_odeme_orani_degisirse_kanit_kimligi_degisir(self):
        from nexora.v8 import sozlesme as SOZ
        self.assertNotEqual(SOZ.sc_golge(0.85).hash(), SOZ.sc_golge(0.80).hash())
        m, mh = self._havuz(SOZ.sc_golge(0.80).hash())                                   # model başka ödemeyle kaydedilmiş
        self.assertIn("sözleşmesi farklı", m.aktif_izin("havuz", 60, "BTC")[1])

    def test_on_aile_yoksa_model_yuklenmez(self):
        from nexora import gosterge_havuzu as GH
        from nexora.v8 import sozlesme as SOZ
        from unittest import mock
        with mock.patch.object(GH, "EN_AZ_AILE", 10):
            m, _ = self._havuz(SOZ.sc_golge(M.ODEME[60]).hash())
            self.assertEqual(m.havuz, {}); self.assertFalse(m.aktif_izin("havuz", 60, "BTC")[0])

    def test_golge_islem_model_hash_ile_kanit_biriktirir(self):
        from nexora.v8 import sozlesme as SOZ
        from nexora.scalp_strateji import Sinyal
        m, mh = self._havuz(SOZ.sc_golge(M.ODEME[60]).hash())
        k = karar(coin="BTC", oylar={"havuz": Sinyal(1, 1.0, "havuz", ["rsi"])})
        m.karar([k], {"BTC": dict(ok=True)}, NOW)
        m.fiyat("BTC", NOW + 0.5, 100.0); m.fiyat("BTC", NOW + 45, 101.0); m.fiyat("BTC", NOW + 61, 101.0)
        r = self.db.execute("SELECT model_hash, kazandi FROM sm_kanit").fetchall()
        self.assertEqual([tuple(x) for x in r], [(mh, 1)])


class Kotasyon(unittest.TestCase):
    def test_kurallar(self):
        R = T.kotasyon_reddi
        self.assertIsNone(R(99.0, 101.0, 1.0, 1.0, NOW, NOW + 0.3))
        self.assertEqual(R(101.0, 101.0, 1.0, 1.0, NOW, NOW), "ters")
        self.assertEqual(R(102.0, 101.0, 1.0, 1.0, NOW, NOW), "ters")
        self.assertEqual(R(0.0, 101.0, 1.0, 1.0, NOW, NOW), "bozuk")
        self.assertEqual(R(float("nan"), 101.0, 1.0, 1.0, NOW, NOW), "bozuk")
        self.assertEqual(R(99.0, 101.0, 1.0, 1.0, NOW, NOW + T.BBO_BAYAT_SN + 1), "bayat")
        self.assertEqual(R(99.0, 101.0, 1.0, 1.0, NOW + T.SAAT_ILERI_SN + 1, NOW), "gelecek")
        self.assertEqual(R(99.0, 101.0, 1.0, 1.0, NOW, NOW, son_ts=NOW + 1), "sirasiz")

    def test_ters_kotasyon_fiyat_olmaz_ve_kesinti_isaretler(self):
        db = sqlite3.connect(":memory:")
        m = M.Master(db, saat=lambda: NOW, karne={})
        s = T.Servis.__new__(T.Servis)                         # ağsız: yalnız mesaj işleyici
        s.m = m; s.red = {}; s.gecikme = []; s.son_mesaj = 0.0
        c = type("C", (), dict(ad="BTC", son_bbo=None, son_mid=None, obi=None))()
        s.coin = {"BTC": c}
        bbo = lambda b, a, t: {"channel": "bbo", "data": {"coin": "BTC", "time": int(t * 1000),
                                                          "bbo": [{"px": str(b), "sz": "1"}, {"px": str(a), "sz": "1"}]}}
        s.mesaj(bbo(101, 100, NOW), NOW)
        self.assertIsNone(c.son_mid); self.assertEqual(s.red, {"ters": 1}); self.assertIn("BTC", m.kesinti)
        s.mesaj(bbo(99, 101, NOW + 1), NOW + 1)
        self.assertEqual(c.son_mid, 100.0); self.assertEqual(m.son["BTC"], (NOW + 1, 100.0))


if __name__ == "__main__":
    unittest.main()
