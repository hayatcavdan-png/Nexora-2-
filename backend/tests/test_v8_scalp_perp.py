"""NEXORA 8 Scalping perp PAPER geçişi: ürün sözleşmesi (LAB = GÖLGE = PAPER), LONG/SHORT muhasebe, maliyetler (ücret / spread /
kayma / fonlama), SL / TP / doğrulanabilir trailing / azami süre, risk (%0,5 / %3 / 3 açık / kaldıraçsız / martingale yok / AI
yükseltemez), kanıt kapısı, ortak portföy kapısı, bayat veri, sabit ödemeli sistem arşivi, 9 profil, lab (HL veri ayrıştırma, kullanım
hakkı, bağımsız test penceresi, optimizasyon), canlı uzmanlar, ekran verisi ve servis bağlantısı."""
from collections import deque
import hashlib, json, os, sqlite3, sys, tempfile, unittest
from dataclasses import FrozenInstanceError
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from nexora.v8 import egitim as E
from nexora.v8 import scalp_lab_perp as L
from nexora.v8 import scalp_paper as SP
from nexora.v8 import scalp_urun as U
from nexora.v8 import sozlesme as SOZ
from nexora.v8.portfoy import PortfoyKapisi

T0 = 1_800_000_000.0                                     # tam saat değil; UTC
ATR = {("SC_005", c): 1.0 for c in ("BTC", "ETH", "SOL")}


def kanitli_karne(sinif="DOGRULANMIS", alt=0.05, n=150, bagimsiz=True, onay=True, sozlesme=None, coinler=("BTC", "ETH", "SOL")):
    h = dict(param=dict(hizli=12, yavas=26), seviye=dict(sl=1.5, tp=3.0, iz_tetik=1.0, iz_mesafe=1.0),
             kanit=dict(sozlesme=sozlesme or U.SC_LAB_PERP.hash(), bagimsiz_test=bagimsiz, sinif=sinif, alt=alt, n_etkin=n,
                        neden=[] if sinif == "DOGRULANMIS" else ["ücret kademesi doğrulanmadı"]),
             onay=dict(kim="sahip") if onay else None)
    return dict(hucreler={"SC_005": {c: {"g:ema_x": h} for c in coinler}})


def aday(coin="BTC", yon=1, profil="SC_005", strateji="g:ema_x", **k):
    return dict(profil=profil, coin=coin, yon=yon, strateji=strateji, param=dict(hizli=12, yavas=26), guven=0.6, **k)


class Sozlesme(unittest.TestCase):
    def test_lab_golge_paper_ayni_ekonomik_sozlesme_sabit_odeme_yok(self):
        self.assertEqual(U.ekonomik_farklar(U.SC_LAB_PERP, U.SC_GOLGE_PERP), [])
        self.assertEqual(U.ekonomik_farklar(U.SC_GOLGE_PERP, U.SC_PAPER_PERP), [])
        for s in U.SOZLESMELER.values():
            self.assertEqual((s.urun, s.venue, s.odeme), ("perp", "hyperliquid", ""))
            self.assertNotIn("odeme", dict(s.maliyet))
            self.assertEqual(s.durum()[0], "DATA_BLOCKED")                 # maliyet/veri doğrulanmadı → kanıt değil
            self.assertIn(s.kod, SOZ.HEPSI)
        self.assertTrue(SOZ.SC_SHADOW_HL_BBO.sozluk()["arsiv"]); self.assertFalse(U.SC_PAPER_PERP.sozluk()["arsiv"])
        self.assertTrue(U.ozet()["lab_golge_paper_esit"]); self.assertFalse(U.ozet()["sabit_odeme"])
        self.assertTrue(U.ekonomik_farklar(SOZ.SC_SHADOW_HL_BBO, U.SC_GOLGE_PERP))   # eski sabit ödemeli kanıt aktarılamaz

    def test_dokuz_profil_sureler_ayri(self):
        self.assertEqual(U.BARLAR, (1, 3, 5, 15, 30, 60, 120, 180, 240))
        for p in U.PROFILLER.values():
            self.assertLess(p.mum_dk, p.tahmin_ufku_dk); self.assertLess(p.tahmin_ufku_dk, p.azami_pozisyon_dk)
            self.assertEqual(p.karar_sikligi_dk, p.mum_dk)
        from nexora.v8 import profiller as PR
        sc = [x for x in PR.ozet({})["profiller"] if x["grup"] == "scalping"]
        self.assertEqual(len(sc), 9)
        for x in sc:
            self.assertIsNone(x["vade_dk"]); self.assertEqual(x["urun"]["model"], "perp_paper"); self.assertTrue(x["urun"]["esit"])
            self.assertEqual(x["durum"], "DATA_BLOCKED"); self.assertFalse(x["risk"]["paper_izni"]); self.assertEqual(x["risk"]["kaldirac"], 1.0)
        self.assertEqual({p.id: p.ufuk_bar for p in E.profil_listesi() if p.grup == "scalping"},
                         {k: v.ufuk_bar for k, v in U.PROFILLER.items()})
        self.assertIsNone(E.ODEME); self.assertGreater(E.UCRET_PCT["scalping"], 0)


class Muhasebe(unittest.TestCase):
    def test_long_short_kz_ucret_dahil(self):
        r = U.muhasebe(U.LONG, 2.0, 100.0, 103.0, U.MALIYET.ucret(200), U.MALIYET.ucret(206), 0.0)
        self.assertAlmostEqual(r["brut"], 6.0); self.assertAlmostEqual(r["net"], 6.0 - 0.09 - 0.0927)
        self.assertAlmostEqual(U.muhasebe(U.SHORT, 2.0, 100.0, 103.0, 0.0, 0.0, 0.0)["brut"], -6.0)
        self.assertAlmostEqual(U.muhasebe(U.SHORT, 2.0, 100.0, 97.0, 0.0, 0.0, -0.5)["net"], 6.5)   # negatif fonlama = alınan

    def test_dolum_taraf_spread_kayma(self):
        px, d = U.dolum(U.LONG, True, 99.0, 101.0)
        self.assertAlmostEqual(px, 101.0 * (1 + U.KAYMA_VARSAYIM_PCT / 100)); self.assertFalse(d["kayma_olculdu"])
        self.assertAlmostEqual(d["spread_pct"], 2.0)
        self.assertLess(U.dolum(U.LONG, False, 99.0, 101.0)[0], 99.0)                     # LONG çıkış: bid − kayma
        self.assertLess(U.dolum(U.SHORT, True, 99.0, 101.0)[0], 99.0)                     # SHORT giriş: bid
        defter = ([(99.0, 1.0), (98.0, 5.0)], [(101.0, 1.0), (102.0, 5.0)])
        px, d = U.dolum(U.LONG, True, 99.0, 101.0, 2.0, defter)
        self.assertAlmostEqual(px, 101.5); self.assertTrue(d["kayma_olculdu"])
        self.assertFalse(U.dolum(U.LONG, True, 99.0, 101.0, 50.0, defter)[1]["kayma_olculdu"])   # defter yetmedi → varsayım
        with self.assertRaises(ValueError): U.dolum(U.LONG, True, 101.0, 99.0)                 # ters kotasyon

    def test_fonlama_saatlik_bilinmeyen_sifir_degil(self):
        h = 1_800_000_000 // 3600 * 3600
        o, b, n = U.fonlama(U.LONG, 1000.0, h - 10, h + 3600 + 5, {h: 0.0001, h + 3600: -0.0002})
        self.assertEqual((b, n), (0, 2)); self.assertAlmostEqual(o, 0.1 - 0.2)
        o, b, n = U.fonlama(U.SHORT, 1000.0, h - 10, h + 3600 + 5, {h: 0.0001})
        self.assertEqual((b, n), (1, 2)); self.assertAlmostEqual(o, -0.1 + 1000 * U.FONLAMA_VARSAYIM_SAAT / 100)
        self.assertEqual(U.fonlama(U.LONG, 1000.0, h + 10, h + 100, {}), (0.0, 0, 0))     # saat sınırı geçilmedi
        self.assertEqual(U.kanit_durumu(True, 1, True)[0], "ARASTIRMA")
        self.assertEqual(U.kanit_durumu(True, 0, True), ("DOGRULANMIS", []))
        self.assertIn("ücret kademesi doğrulanmadı", U.kanit_durumu(True, 0)[1])


class RiskVeBoyut(unittest.TestCase):
    def test_boyut_yuzde_yarim_kaldiracsiz_martingale_yok(self):
        q, nom, risk = U.boyut(1000.0, 100.0, 98.0)
        self.assertLessEqual(risk, 5.0 + 1e-9); self.assertLessEqual(nom, 1000 / 3 + 1e-9)
        self.assertAlmostEqual(U.boyut(1000.0, 100.0, 99.99)[1], 1000 / 3)             # dar stop → kaldıraçsız nominal tavanı
        self.assertEqual(U.boyut(1000.0, 100.0, 98.0, acik_nominal=1000.0)[0], 0.0)
        self.assertEqual(U.boyut(1000.0, 100.0, 98.0)[0], q)                            # boyut yalnız varlık + stop: seri girdisi yok

    def test_risk_yukseltilemez_ai_dahil(self):
        for k in (dict(islem_risk_pct=0.01), dict(maks_acik=4), dict(kaldirac=2.0), dict(en_az_kanit_n=10), dict(gunluk_zarar_pct=0.05)):
            with self.assertRaises(ValueError): U.sikilastir(U.RISK, U.RiskSiniri(**k))
        self.assertEqual(U.sikilastir(U.RISK, U.RiskSiniri(islem_risk_pct=0.004)).islem_risk_pct, 0.004)
        with self.assertRaises(ValueError): SP.YZSecici(U.RiskSiniri(gunluk_zarar_pct=0.05))
        y = SP.YZSecici(U.RiskSiniri(islem_risk_pct=0.004))
        with self.assertRaises(ValueError): y.risk_degistir(U.RISK)                       # sıkılaştırılan geri gevşetilemez
        with self.assertRaises(FrozenInstanceError): U.RISK.islem_risk_pct = 0.02
        with self.assertRaises(ValueError): SP.PaperMotor(sqlite3.connect(":memory:"), karne={}, risk=U.RiskSiniri(maks_acik=5))

    def test_ai_seviyeleri_profil_araliginda(self):
        p = U.PROFILLER["SC_015"]
        s = U.Seviyeler.sec(p, 50, 0.01, -3, 99)
        self.assertEqual((s.sl_atr, s.tp_atr, s.iz_tetik_atr, s.iz_mesafe_atr), (p.sl_atr[1], p.tp_atr[0], p.iz_tetik_atr[0], p.iz_mesafe_atr[1]))
        secim = SP.YZSecici().sec([aday(seviye_oneri=dict(sl=100, tp=100, iz_tetik=100, iz_mesafe=100))], kanitli_karne())
        self.assertEqual(secim[0]["seviye"].sl_atr, U.PROFILLER["SC_005"].sl_atr[1])
        secim = SP.YZSecici().sec([aday(), aday(strateji="g:roc"), aday(coin="DOGE"), aday(yon=0)], kanitli_karne())
        self.assertEqual([x["izin"] for x in secim], [True, False, False, False])          # kanıtsız / geçersiz aday seçilmez


class Pozisyon_(unittest.TestCase):
    def test_trailing_yalniz_lehte_ve_dogrulanabilir(self):
        sev = U.Seviyeler(1.0, 10.0, 1.0, 0.5)
        p = U.Pozisyon("BTC", U.LONG, 1.0, 100.0, 0, 1.0, sev, 10 ** 6)
        kap = [(60, 100.5), (120, 101.2), (180, 100.9), (240, 102.0), (300, 101.0)]
        for t, c in kap: p.bar_kapanisi(t, c)
        self.assertEqual([round(x["iz"], 9) for x in p.iz_log], [100.7, 101.5])             # geri çekilmede iz düşmez
        self.assertEqual(p.iz_log, U.iz_dogrula(100.0, U.LONG, 1.0, sev, kap))
        self.assertEqual(p.etkin_stop()[1], "trailing")
        self.assertEqual(p.tetik(400, 101.4), "trailing")
        s = U.Pozisyon("BTC", U.SHORT, 1.0, 100.0, 0, 1.0, sev, 10 ** 6)
        for t, c in ((60, 98.5), (120, 99.0)): s.bar_kapanisi(t, c)
        self.assertAlmostEqual(s.iz, 99.0); self.assertEqual(s.tetik(130, 99.0), "trailing")

    def test_sl_tp_azami_sure_ve_muhafazakar_bar(self):
        sev = U.Seviyeler(1.0, 2.0, 5.0, 1.0)
        p = U.Pozisyon("ETH", U.LONG, 1.0, 100.0, 0, 1.0, sev, 600)
        self.assertEqual((p.sl, p.tp), (99.0, 102.0))
        self.assertEqual(p.tetik(10, 98.9), "stop_loss"); self.assertEqual(p.tetik(10, 102.1), "take_profit")
        self.assertEqual(p.tetik(600, 100.0), "azami_sure"); self.assertIsNone(p.tetik(10, 100.5))
        self.assertEqual(p.bar_tetik(0, 100.0, 102.5, 98.5, 100.0), ("stop_loss", 99.0))   # aynı barda ikisi → stop
        self.assertEqual(p.bar_tetik(0, 98.0, 100.0, 97.0, 99.0), ("stop_loss", 98.0))    # boşluk: açılış
        self.assertEqual(p.bar_tetik(540, 100.0, 100.5, 99.5, 100.2), ("azami_sure", 100.2))
        with self.assertRaises(ValueError): U.Pozisyon("ETH", 0, 1.0, 100.0, 0, 1.0, sev, 60)
        with self.assertRaises(ValueError): U.Pozisyon("ETH", 1, 1.0, 100.0, 0, None, sev, 60)


class Motor(unittest.TestCase):
    def setUp(self):
        self.t = [T0]
        self.pf = PortfoyKapisi(":memory:", deger=1000.0, saat=lambda: self.t[0])
        self.db = sqlite3.connect(":memory:")

    def motor(self, karne=None, portfoy="pf"):
        return SP.PaperMotor(self.db, saat=lambda: self.t[0], karne=kanitli_karne() if karne is None else karne,
                             portfoy=self.pf if portfoy == "pf" else portfoy)

    def test_kanitsiz_aday_paper_acmaz_golgeye_yazilir(self):
        for k, beklenen in ((dict(hucreler={}), "kanıtı yok"), (kanitli_karne(sinif="ARASTIRMA"), "araştırma"),
                            (kanitli_karne(alt=-0.01), "pozitif beklenti kanıtlanmadı"), (kanitli_karne(n=50), "etkin örneklem"),
                            (kanitli_karne(bagimsiz=False), "bağımsız test"), (kanitli_karne(onay=False), "manuel onay"),
                            (kanitli_karne(sozlesme=SOZ.SC_SHADOW_HL_BBO.hash()), "sözleşme hash")):
            self.db = sqlite3.connect(":memory:")
            m = self.motor(k); m.kotasyon("BTC", T0 - 1, 99.99, 100.01)
            r = m.karar([aday()], T0, ATR)
            self.assertEqual(r["acilan"], []); self.assertEqual(len(r["golge"]), 1)
            self.assertIn(beklenen, r["red"][0][1])
            self.assertEqual(m.varlik(), SP.BASLANGIC)

    def test_eksik_bayat_fiyat_ve_atr_yok(self):
        m = self.motor()
        self.assertIn("fiyat yok", m.karar([aday()], T0, ATR)["red"][0][1])
        m.kotasyon("BTC", T0 - 30, 99.99, 100.01)
        self.assertIn("bayat", m.karar([aday()], T0, ATR)["red"][0][1])
        self.assertEqual(m.kotasyon("ETH", T0, 99.99, 100.01, alinma=T0 + 20), [])          # bayat kotasyon fiyat sayılmaz
        self.assertNotIn("ETH", m.kot)
        m.kotasyon("BTC", T0, 99.99, 100.01)
        self.assertIn("ATR", m.karar([aday()], T0, {})["red"][0][1])
        self.assertEqual(m.acik(), []); self.assertEqual(m.acik("golge"), [])

    def test_kanitli_long_acilir_stopta_kapanir_portfoy_kapanir(self):
        m = self.motor(); m.kotasyon("BTC", T0 - 1, 99.99, 100.01)
        r = m.karar([aday()], T0, ATR); self.assertEqual(len(r["acilan"]), 1)
        self.assertEqual(self.pf.acik()[0]["durum"], "rezerve"); self.assertLessEqual(self.pf.acik()[0]["tutar"], 5.0 + 1e-9)
        self.t[0] = T0 + 1; m.kotasyon("BTC", T0 + 1, 100.0, 100.02)
        self.assertEqual(self.pf.acik()[0]["durum"], "acik")                               # dolumda onaylandı
        a = m.acik()[0]; self.assertEqual(a["durum"], "acik")
        self.assertAlmostEqual(a["giris_px"], 100.02 * 1.0001); self.assertAlmostEqual(a["sl"], a["giris_px"] - 1.5)
        self.t[0] = T0 + 60; m.kotasyon("BTC", T0 + 60, a["sl"] - 0.01, a["sl"] + 0.01)
        k = dict(self.db.execute("SELECT * FROM sp_poz WHERE hesap='paper'").fetchone())
        self.assertEqual((k["durum"], k["cikis_neden"]), ("kapandi", "stop_loss"))
        brut = (k["cikis_px"] - k["giris_px"]) * k["miktar"]
        self.assertAlmostEqual(k["net"], brut - k["giris_ucret"] - k["cikis_ucret"] - k["fonlama"])
        self.assertGreaterEqual(k["net"], -5.0 - 1e-6)                                     # %0,5 risk (boşluksuz)
        self.assertEqual(k["kanit_sinifi"], "ARASTIRMA")                                    # kayma ölçülmedi + ücret kademesi
        self.assertAlmostEqual(m.varlik(), SP.BASLANGIC + k["net"])
        self.assertEqual(self.pf.acik(), []); self.assertAlmostEqual(self.pf.gunluk_kz(), k["net"])

    def test_short_take_profit_ve_trailing_olay(self):
        m = self.motor(); m.kotasyon("ETH", T0 - 1, 99.99, 100.01)
        m.karar([aday("ETH", -1)], T0, ATR); m.kotasyon("ETH", T0 + 1, 99.99, 100.01)
        m.bar("ETH", "SC_005", T0 + 300, 98.5)                                              # ≥ 1 ATR kâr → iz
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sp_olay WHERE tur='iz'").fetchone()[0], 2)   # paper + gölge
        m.kotasyon("ETH", T0 + 310, 96.9, 96.92)
        k = dict(self.db.execute("SELECT * FROM sp_poz WHERE hesap='paper'").fetchone())
        self.assertEqual(k["cikis_neden"], "take_profit"); self.assertGreater(k["net"], 0)
        self.assertEqual(len(json.loads(k["iz_log"])), 1)

    def test_azami_sure_ve_bayat_veride_kapanmaz(self):
        m = self.motor(); m.kotasyon("SOL", T0 - 1, 99.99, 100.01)
        m.karar([aday("SOL")], T0, ATR); m.kotasyon("SOL", T0 + 1, 99.99, 100.01)
        son = T0 + 1 + U.PROFILLER["SC_005"].azami_pozisyon_dk * 60
        self.t[0] = son + 30; m.zaman(son + 30)                                             # kotasyon bayat → kapanmaz
        self.assertEqual(len(m.acik()), 1)
        self.assertGreaterEqual(self.db.execute("SELECT COUNT(*) FROM sp_olay WHERE tur='bayat'").fetchone()[0], 1)
        m.kotasyon("SOL", son + 31, 100.2, 100.22)
        k = dict(self.db.execute("SELECT * FROM sp_poz WHERE hesap='paper'").fetchone())
        self.assertEqual((k["cikis_neden"], k["bosluk"]), ("azami_sure", 1))

    def test_giris_kotasyonu_gelmezse_iptal_muhasebe_yok(self):
        m = self.motor(); m.kotasyon("BTC", T0 - 1, 99.99, 100.01)
        m.karar([aday()], T0, ATR); self.assertLess(m._al("nakit"), SP.BASLANGIC)
        m.zaman(T0 + U.GIRIS_BEKLE_SN + 1)
        self.assertEqual(m.acik(), []); self.assertEqual(m._al("nakit"), SP.BASLANGIC); self.assertEqual(self.pf.acik(), [])

    def test_en_cok_uc_ayni_coin_korelasyon_ve_gunluk_zarar(self):
        m = self.motor(portfoy=None)
        for c in U.COINLER: m.kotasyon(c, T0 - 1, 99.99, 100.01)
        kor = lambda a, b: 0.9
        r = m.karar([aday("BTC"), aday("ETH"), aday("SOL")], T0, ATR, korelasyon=kor)
        self.assertEqual(len(r["acilan"]), 2)                                               # 3. aynı yönlü korelasyonlu → red
        self.assertTrue(any("korelasyon" in n for _, n in r["red"]))
        self.assertIn("aynı coinde", m.karar([aday("BTC", -1)], T0 + 1, ATR)["red"][0][1])
        self.assertEqual(len(m.karar([aday("SOL", -1)], T0 + 1, ATR, korelasyon=kor)["acilan"]), 1)
        m2 = SP.PaperMotor(sqlite3.connect(":memory:"), saat=lambda: T0, karne=kanitli_karne(coinler=("BTC", "ETH", "SOL")), portfoy=None)
        self.assertEqual(m2.risk.maks_acik, 3)
        m.db.execute("UPDATE sp_poz SET durum='kapandi', net=-31, cikis_ts=? WHERE hesap='paper'", (T0,))
        self.assertIn("günlük zarar", m._risk(dict(coin="BTC", yon=1), 1.0, T0 + 3, None))

    def test_ucten_fazla_acilmaz(self):
        m = self.motor(portfoy=None)
        for c in U.COINLER: m.kotasyon(c, T0 - 1, 99.99, 100.01)
        self.assertEqual(len(m.karar([aday("BTC"), aday("ETH", -1), aday("SOL")], T0, ATR)["acilan"]), 3)
        m.db.execute("UPDATE sp_poz SET coin='XRP' WHERE hesap='paper' AND coin='BTC'")
        self.assertIn("en çok 3", m.karar([aday("BTC")], T0 + 1, ATR)["red"][0][1])

    def test_portfoy_kapisi_ve_hl_kopya_muhasebesi_ayri(self):
        self.pf.kill_switch(True, "kurucu", "test")
        m = self.motor(); m.kotasyon("BTC", T0 - 1, 99.99, 100.01)
        r = m.karar([aday()], T0, ATR)
        self.assertIn("kill switch", r["red"][0][1]); self.assertEqual(m._al("nakit"), SP.BASLANGIC)
        self.pf.kill_switch(False, "kurucu")
        self.assertTrue(self.pf.rezerve("hl:x", "hl", "ETH", 1, 4.0)[0])                  # HL kopya grubu ayrı grup anahtarı
        self.assertEqual(len(m.karar([aday()], T0 + 1, ATR)["acilan"]), 1)
        self.assertEqual({p["grup"] for p in self.pf.acik()}, {"hl", "scalping"})
        tablolar = {x[0] for x in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertFalse(tablolar & {"hl_poz", "sm_islem", "sc_islem"})                    # ayrı defter

    def test_restart_acik_pozisyon_ve_iz_korunur(self):
        m = self.motor(); m.kotasyon("BTC", T0 - 1, 99.99, 100.01)
        m.karar([aday()], T0, ATR); m.kotasyon("BTC", T0 + 1, 99.99, 100.01)
        m.bar("BTC", "SC_005", T0 + 300, 101.5)
        m2 = SP.PaperMotor(self.db, saat=lambda: self.t[0], karne=kanitli_karne(), portfoy=self.pf)
        for pid, (_, p) in m2.poz.items():
            self.assertIsNotNone(p.iz); self.assertEqual(p.iz_log, m.poz[pid][1].iz_log)

    def test_ozet(self):
        o = self.motor(dict(hucreler={})).ozet()
        self.assertEqual(o["model"], "kripto PERP PAPER (sabit ödeme yok)"); self.assertEqual(o["varlik"], SP.BASLANGIC)


class Arsiv(unittest.TestCase):
    def test_sabit_odemeli_master_arsiv_kipi_ve_salt_okunur_kopya(self):
        from nexora import scalp_master as M
        from tests.test_scalp_master import NOW, karar
        d = tempfile.mkdtemp(); yol = os.path.join(d, "m.db")
        db = sqlite3.connect(yol)
        m = M.Master(db, saat=lambda: NOW, karne={}, havuz_karne={})
        m.karar([karar(t=NOW)], {"BTC": dict(ok=True)}, NOW); db.commit()
        n0 = db.execute("SELECT COUNT(*) FROM sm_islem").fetchone()[0]; self.assertGreater(n0, 0)
        a = M.Master(db, saat=lambda: NOW, karne={}, havuz_karne={}, arsiv=True)
        self.assertEqual(a.karar([karar(t=NOW + 60)], {"BTC": dict(ok=True)}, NOW + 60), ([], []))
        self.assertEqual(db.execute("SELECT COUNT(*) FROM sm_islem").fetchone()[0], n0)
        self.assertIsNotNone(a._al("arsiv")); db.commit(); db.close()
        with open(yol, "rb") as f: once = hashlib.sha256(f.read()).hexdigest()
        man = M.arsivle(yol, os.path.join(d, "arsiv"), now=NOW)
        with open(yol, "rb") as f: self.assertEqual(hashlib.sha256(f.read()).hexdigest(), once)   # kaynak değişmedi
        kopya = os.path.join(d, "arsiv", man["dosya"])
        with open(kopya, "rb") as f: self.assertEqual(hashlib.sha256(f.read()).hexdigest(), man["sha256"])
        self.assertEqual(man["tablo_satir"]["sm_islem"], n0); self.assertEqual(os.stat(kopya).st_mode & 0o222, 0)
        with self.assertRaises(FileExistsError): M.arsivle(yol, os.path.join(d, "arsiv"), now=NOW)

    def test_servis_varsayilani_arsiv(self):
        import inspect
        import scalp_takip as T
        self.assertTrue(inspect.signature(T.Servis.__init__).parameters["arsiv"].default)


class Lab(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mum = E.sentetik_1dk(9000)

    def test_hl_mum_ayristirma_ve_sayfalama(self):
        r = [dict(t=60_000 * 5, o="1", h="2", l="0.5", c="1.5", v="3"), dict(t=60_000 * 5, o="1", h="2", l="0.5", c="1.5", v="3"),
             dict(t=60_000 * 6 + 1000, o="1", h="2", l="0.5", c="1.5", v="3"), dict(t=60_000 * 7, o="1", h="0.9", l="0.5", c="1.5", v="3"),
             dict(t=60_000 * 8, o="x")]
        self.assertEqual(L.hl_mum_coz(r), [(300, 1.0, 2.0, 0.5, 1.5, 3.0)])                # tekrar / hizasız / bozuk atıldı
        cagri = []
        class Ist:
            def info(self, g):
                cagri.append(g); a = g["req"]["startTime"] // 1000
                return [dict(t=(a + 60 * i) * 1000, o=1, h=1, l=1, c=1, v=0) for i in range(L.HL_MUM_SAYFA)]
        out = L.hl_mumlar(Ist(), "BTC", 0, 60 * (L.HL_MUM_SAYFA + 10))
        self.assertEqual(len(out), L.HL_MUM_SAYFA + 10); self.assertEqual(len(cagri), 2)
        with self.assertRaises(ValueError): L.hl_mumlar(Ist(), "DOGE", 0, 60)
        class F:
            def info(self, g): return [dict(time=3600_000 * 2 + 5, fundingRate="0.0000125"), dict(time=1)]
        self.assertEqual(L.hl_fonlama(F(), "BTC", 0, 10 ** 5), {7200: 0.0000125})

    def test_kullanim_hakki_ve_bagimsiz_test(self):
        self.assertFalse(L.HL_HAKKI.egitim_izni()[0])
        self.assertTrue(L.VeriHakki("x", "u", "egitim", "sahip", "2026-12-05", True).egitim_izni()[0])
        self.assertFalse(L.VeriHakki("x", "u", "arastirma", "sahip", "2026-12-05", True).egitim_izni()[0])
        for a, b in (("2026-04-01", "2026-04-15"), ("2026-11-07", "2026-11-18"), ("2025-12-01", "2025-12-10"), ("2026-06-01", "2026-07-01")):
            self.assertFalse(L.bagimsiz_test_penceresi(a, b, "2026-01-01")[0], (a, b))           # önceki dış/geliştirme pencereleri
        self.assertFalse(L.bagimsiz_test_penceresi("2026-11-19", "2026-11-25", "2026-11-20")[0])  # dondurmadan önce görülen
        self.assertTrue(L.bagimsiz_test_penceresi("2026-12-10", "2026-12-20", "2026-12-05")[0])

    def test_backtest_paper_ile_ayni_muhasebe_ve_arastirma(self):
        sev = dict(sl=1.5, tp=3.0, iz_tetik=1.0, iz_mesafe=1.0)
        isl = L.backtest(self.mum, "SC_005", "BTC", "g:ema_x", dict(hizli=12, yavas=26), sev)
        self.assertGreater(len(isl), 50)
        self.assertEqual({x["sinif"] for x in isl}, {"ARASTIRMA"})
        self.assertTrue({x["neden"] for x in isl} <= {"stop_loss", "take_profit", "trailing", "azami_sure", "veri_boslugu"})
        self.assertEqual({x["yon"] for x in isl}, {1, -1})
        for x in isl:
            self.assertAlmostEqual(x["net_r"], x["brut_r"] - x["ucret_r"] - x["fonlama_r"])
            self.assertLessEqual(x["cikis_ts"] - x["karar_ts"], U.PROFILLER["SC_005"].azami_pozisyon_dk * 60 + 60)
        json.dumps(isl)
        ters = L.backtest(self.mum, "SC_005", "BTC", "ters:ema_x", dict(hizli=12, yavas=26), sev)
        self.assertEqual(ters[0]["yon"], -isl[0]["yon"])
        k = L.kanit(isl, bagimsiz_test=True)
        self.assertEqual(k["sinif"], "ARASTIRMA"); self.assertEqual(k["sozlesme"], U.SC_LAB_PERP.hash())
        kr = dict(hucreler={"SC_005": {"BTC": {"g:ema_x": dict(kanit=k, onay={"kim": "s"})}}})
        self.assertFalse(SP.kanit_izni(kr, "SC_005", "BTC", "g:ema_x")[0])               # lab araştırması PAPER açtıramaz

    def test_optimizasyon_yalniz_gelistirme_ve_hucre(self):
        t0 = self.mum[0][0]; t1 = self.mum[-1][0] + 60
        gel = (t0, t0 + (t1 - t0) * 2 // 3)
        with mock.patch.object(L, "backtest", wraps=L.backtest) as bt:
            o = L.optimize(self.mum, "SC_005", "BTC", "g:sma_fiyat", gel, butce=3, yontem="rastgele")
            self.assertTrue(all(c.kwargs["bit"] <= gel[1] for c in bt.call_args_list))   # test penceresi okunmaz
        self.assertTrue(o["yontem"].startswith("rastgele")); self.assertEqual(o["deneme"], 3)
        if o["param"] is not None:
            p = U.PROFILLER["SC_005"]; self.assertTrue(p.sl_atr[0] <= o["seviye"]["sl"] <= p.sl_atr[1])
        h = L.hucre(self.mum, "SC_005", "BTC", "g:sma_fiyat", gel, (gel[1], t1), dondurma=gel[1], butce=3)
        if h.get("durum") != "DATA_BLOCKED":
            self.assertEqual(h["durum"], "RESEARCH"); self.assertFalse(h["egitim_izni"]); self.assertIsNone(h["onay"])
            self.assertTrue(any("kullanım hakkı" in g for g in h["gerekce"]))
            kr = L.karne([h]); self.assertIn("g:sma_fiyat", kr["hucreler"]["SC_005"]["BTC"])
            self.assertFalse(SP.kanit_izni(kr, "SC_005", "BTC", "g:sma_fiyat")[0])

    @unittest.skipUnless(E._optuna_var(), "optuna kurulu değil — gerçek TPE yolu atlandı")
    def test_optimizasyon_optuna(self):
        t0 = self.mum[0][0]
        o = L.optimize(self.mum, "SC_005", "BTC", "g:sma_fiyat", (t0, t0 + 6000 * 60), butce=3)
        self.assertEqual(o["yontem"], "optuna-tpe"); self.assertEqual(o["deneme"], 3)

    @unittest.skipIf(E._optuna_var(), "optuna kurulu: güvenli hata yolu bu ortamda sınanamaz")
    def test_optuna_zorlaninca_acik_engel(self):
        from nexora.v8.ml_adaptor import AdaptorYok
        with self.assertRaises(AdaptorYok): L.optimize(self.mum, "SC_005", "BTC", "g:sma_fiyat", (0, 1), butce=1, yontem="optuna")


class Uzmanlar_(unittest.TestCase):
    def test_bar_uretimi_eksik_dakika_ve_aday(self):
        mum = E.sentetik_1dk(5 * 70, t0=1_796_126_400)
        u = SP.Uzmanlar(karne=kanitli_karne())
        sonuc = [u.mum("BTC", m) for m in mum]
        kap5 = [k for _, _, ks in sonuc for k in ks if k[0] == "SC_005"]
        self.assertEqual(len(kap5), 70); self.assertTrue(all(t % 300 == 0 for _, t, _ in kap5))
        ad = [x for a, _, _ in sonuc for x in a]
        self.assertTrue(ad); self.assertIn("g:ema_x", {a["strateji"] for a in ad})
        self.assertTrue(all(a["coin"] == "BTC" and a["yon"] in (1, -1) for a in ad))
        u2 = SP.Uzmanlar(); eksik = [m for i, m in enumerate(mum[:10]) if i != 2]
        k = [k for m in eksik for k in u2.mum("ETH", m)[2] if k[0] == "SC_005"]
        self.assertEqual([t for _, t, _ in k], [mum[0][0] + 600])                          # eksik dakikalı 5 dk bar üretilmedi


class Ekran(unittest.TestCase):
    def test_perp_ekran_verisi(self):
        from nexora import scalp_ekran as SE
        d = tempfile.mkdtemp(); yol = os.path.join(d, "p.db")
        self.assertIn("henüz yok", SE.perp(yol, T0)["neden"])
        db = sqlite3.connect(yol); m = SP.PaperMotor(db, saat=lambda: T0, karne=kanitli_karne(), portfoy=None)
        m.kotasyon("BTC", T0 - 1, 99.99, 100.01); m.karar([aday()], T0, ATR); m.kotasyon("BTC", T0 + 1, 99.99, 100.01); db.close()
        o = SE.perp(yol, T0)
        self.assertFalse(o["sabit_odeme"]); self.assertEqual(o["acik"][0]["yon_ad"], "LONG"); self.assertEqual(len(o["urun"]["profiller"]), 9)
        self.assertEqual(o["golge"]["acik"], 1); self.assertLess(o["hesap"]["nakit"], o["hesap"]["varlik"])
        json.dumps(o)


class Servis(unittest.TestCase):
    def test_servis_perp_kancalari(self):
        import scalp_takip as T
        from tests.test_scalp_master import NOW
        s = T.Servis.__new__(T.Servis)
        s.perp = SP.PaperMotor(sqlite3.connect(":memory:"), saat=lambda: NOW, karne=kanitli_karne(), portfoy=None)
        s.uzman = SP.Uzmanlar(s.perp.karne)
        s.veri = lambda now: {"BTC": dict(ok=True)}; s.korelasyon = lambda a, b: None
        c = type("C", (), dict(ad="BTC"))()
        for m in E.sentetik_1dk(5 * 70, t0=int(NOW)):
            s.perp.kotasyon("BTC", m[0] + 59, m[4] * 0.9999, m[4] * 1.0001)
            s._perp_mum(c, m, m[0] + 61)
        self.assertGreater(s.perp.db.execute("SELECT COUNT(*) FROM sp_poz WHERE hesap='golge'").fetchone()[0], 0)
        self.assertGreater(s.perp.db.execute("SELECT COUNT(*) FROM sp_poz WHERE hesap='paper'").fetchone()[0], 0)
        s.veri = lambda now: {"BTC": dict(ok=False, neden="bayat fiyat")}
        n0 = s.perp.db.execute("SELECT COUNT(*) FROM sp_poz").fetchone()[0]
        for m in E.sentetik_1dk(10, t0=int(NOW) + 5 * 70 * 60): s._perp_mum(c, m, m[0] + 61)
        self.assertEqual(s.perp.db.execute("SELECT COUNT(*) FROM sp_poz").fetchone()[0], n0)

    def test_canli_l2_defter_dolumda_kullanilir(self):
        """Canlı l2Book → coin defteri; taze defter perp kotasyonuna geçer (kayma VWAP ile ölçülür), bayat/bozuk defter geçmez."""
        import scalp_takip as T
        L = {"coin": "BTC", "time": 1_000_000, "levels": [[{"px": "100.0", "sz": "0.5", "n": 1}, {"px": "99.9", "sz": "2", "n": 1}],
                                                          [{"px": "100.1", "sz": "0.5", "n": 1}, {"px": "100.2", "sz": "2", "n": 1}]]}
        al, sat, ts = T.l2_coz(L); self.assertEqual(al[0], (100.0, 0.5)); self.assertEqual(ts, 1000.0)
        self.assertIsNone(T.l2_coz(dict(L, levels=[L["levels"][1], L["levels"][0]])))          # çapraz defter
        self.assertIsNone(T.l2_coz(dict(L, levels=[[], L["levels"][1]])))
        s = T.Servis.__new__(T.Servis); s.red = {}; s.gecikme = deque(maxlen=10); s.son_mesaj = None
        s.m = type("M", (), dict(fiyat=lambda *a: None, akis_kesildi=lambda *a: None))()
        c = T.Coin.__new__(T.Coin); c.ad = "BTC"; c.son_bbo = None; c.son_mid = None; c.obi = None; c.defter = None; c.defter_ts = None
        s.coin = {"BTC": c}; gelen = []
        s.perp = type("P", (), dict(kotasyon=lambda self_, *a, **k: gelen.append(k.get("defter"))))()
        bbo = lambda t: {"channel": "bbo", "data": {"coin": "BTC", "time": t, "bbo": [{"px": "100.0", "sz": "1"}, {"px": "100.1", "sz": "1"}]}}
        s.mesaj({"channel": "l2Book", "data": L}, 1000.2)
        s.mesaj(bbo(1_000_500), 1000.6); self.assertEqual(gelen[-1][1][0], (100.1, 0.5))
        s.mesaj(bbo(1_005_000), 1005.1); self.assertIsNone(gelen[-1])                          # defter 5 sn bayat → kullanılmaz
        px, d = U.dolum(U.LONG, True, 100.0, 100.1, 1.0, (al, sat))
        self.assertTrue(d["kayma_olculdu"]); self.assertAlmostEqual(px, (0.5 * 100.1 + 0.5 * 100.2) / 1.0)


if __name__ == "__main__":
    unittest.main()
