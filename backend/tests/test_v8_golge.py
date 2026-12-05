"""8.0.2 gölge ölçümü (P0-1 / P1-VERSION / P0-2-BTC): boşluk → yalnız kesintisiz kuyruk, geriye dönük telafi kararı canlı ölçüme
girmez, karar satırında model hash + formül + sözleşme, 8.0.1 şeması bozulmadan genişler (satır silinmez)."""
import sqlite3, tempfile, os, unittest

from nexora import havuz_golge as HG
from tests.test_gosterge_havuzu import NOW, karne_dict, mumlar


class Golge(unittest.TestCase):
    def setUp(self):
        self.tf = 14400; self.bas = NOW - 700 * self.tf - (NOW % self.tf)
        self.seri = mumlar(702, tf=self.tf, t0=self.bas, tohum=4)
        self.now = self.seri[-1][0] + 60                    # son mum açık; son kapanan mumun kararı 60 sn önce

    def _tur(self, db, seri, now, karne=None):
        return HG.btc_turu(db, karne or karne_dict("btc", self.tf), now, getir=lambda t: seri if t == self.tf else [])

    def test_bosluktan_sonra_isinma_yoksa_karar_yok(self):
        seri = self.seri[:500] + self.seri[560:]            # 60 mum eksik: son kesintisiz parça 142 mum < 250
        db = HG.db_ac(":memory:")
        self.assertEqual(self._tur(db, seri, self.now)["yeni"], 0)

    def test_sirasiz_liste_karar_uretmez(self):
        seri = list(self.seri); seri[-5], seri[-4] = seri[-4], seri[-5]
        db = HG.db_ac(":memory:")
        self.assertEqual(self._tur(db, seri, self.now)["yeni"], 0)

    def test_geriye_donuk_telafi_isaretlenir_ve_olcume_girmez(self):
        db = HG.db_ac(":memory:")
        self._tur(db, self.seri, self.now)
        rows = db.execute("SELECT t, geriye, model_hash, formul FROM hv_btc ORDER BY t").fetchall()
        self.assertEqual([r["geriye"] for r in rows], [1, 1, 0])              # son 3 mumdan yalnız son karar zamanında
        self.assertTrue(all(len(r["model_hash"]) == 16 and r["formul"] == "8.0.1" for r in rows))
        self._tur(db, self.seri, self.now + 2 * self.tf)                       # servis 2 mum gecikti: yeni karar da geriye dönük
        oz = HG.btc_ozet(db)[0]
        self.assertEqual(oz["geriye_donuk"], 3)
        canli = db.execute("SELECT COUNT(*) FROM hv_btc WHERE durum='kapandi' AND geriye=0 AND yon IS NOT NULL").fetchone()[0]
        self.assertEqual(oz["karar"], canli)

    def test_801_semasi_genisler_satir_kaybi_yok(self):
        d = tempfile.mkdtemp(); yol = os.path.join(d, "h.db")
        k = sqlite3.connect(yol)
        k.executescript("CREATE TABLE hv_btc(tf INTEGER, t INTEGER, yon INTEGER, p REAL, okunan INTEGER, oylar TEXT, giris_px REAL,"
                        " cikis_px REAL, getiri_pct REAL, durum TEXT DEFAULT 'acik', ts REAL, PRIMARY KEY(tf, t));"
                        "INSERT INTO hv_btc(tf,t,yon,okunan,oylar,durum) VALUES(14400,1,1,12,'{}','kapandi');")
        k.commit(); k.close()
        db = HG.db_ac(yol)
        r = db.execute("SELECT t, geriye, model_hash FROM hv_btc").fetchall()
        self.assertEqual([(x[0], x[1], x[2]) for x in r], [(1, None, None)])
        HG.db_ac(yol).close()                                                   # ikinci açılış idempotent

    def test_v2_model_10_aile_yoksa_golgeye_girmez(self):
        """Kapanış P1-COVERAGE: < 10 bağımsız aile içeren v2 model araştırmada kalır; gölge kararı üretilmez."""
        from nexora import gosterge_havuzu as GH
        karne = karne_dict("btc", self.tf); karne["gruplar"]["btc"]["hucreler"][0]["model"].update(kural="v2", formul_surum="8.0.2")
        self.assertEqual(GH.modeller(karne, "btc"), {})
        db = HG.db_ac(":memory:")
        self._tur(db, self.seri, self.now, karne)
        self.assertEqual({r[0] for r in db.execute("SELECT formul FROM hv_btc")}, {None})


if __name__ == "__main__":
    unittest.main()
