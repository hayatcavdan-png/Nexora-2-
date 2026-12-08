"""7.3 Scalping AI Master Robot: gösterge kütüphanesi (referans hesaplarla), geleceği görmeme, mum birleştirme, uzman stratejiler,
kesin vade (zaman damgalı giriş/vade fiyatı, doğrulanamayan vade → geçersiz/iade), gölge/aktif ayrımı, Risk Koruyucu kuralları
(martingale yok), karantina, AI ağırlık terfisi, karne tutarlılığı, servis (sahte HL), arşiv sonuçlandırma, ekran ve sunucu.
Gerçek ağ yok; gerçek para yok."""
import json, math, os, random, shutil, sqlite3, sys, tempfile, unittest
from unittest import mock

from nexora import operasyon as O, scalp as S, scalp_ekran as E, scalp_lab as L, scalp_master as M
from nexora.scalp_gosterge import AILELER, GOSTERGELER, Gostergeler, aile_teyidi, bilesenler, sinyal_skoru
from nexora.scalp_motor import CoinMotor, Karar
from nexora.scalp_mum import Birlestirici, DakikaMum
from nexora.scalp_strateji import KRIPTON, STRATEJILER, TERS, TF_SN, UZMANLAR, Sinyal, yz
import scalp_takip as T

NOW = 1_796_126_400.0                     # 300'e bölünür (1 / 3 / 5 dk sınırı)
B_POZ = dict(trend=0.5, momentum=0.3, hacim=0.1, akis=None, yapi=-0.2, volatilite=0.8, veri=1.0)
X0 = [0.0] * 20


def seri(n, tohum=7, bas=NOW - 86400 * 2, vb=True):
    """Belirlenimci rastgele yürüyüş + trend parçaları (1 dk mumlar)."""
    r = random.Random(tohum); px = 100.0; out = []
    for i in range(n):
        egim = 0.0006 if (i // 400) % 3 == 0 else -0.0005 if (i // 400) % 3 == 1 else 0.0
        o = px; c = max(1.0, o * (1 + egim + r.gauss(0, 0.002)))
        h = max(o, c) * (1 + abs(r.gauss(0, 0.0008))); l = min(o, c) * (1 - abs(r.gauss(0, 0.0008)))
        v = 10 + abs(r.gauss(0, 5)) * (3 if i % 97 == 0 else 1)
        out.append((int(bas + i * 60), o, h, l, c, v, v * r.uniform(0.2, 0.8) if vb else None)); px = c
    return out


def karar(coin="BTC", tf=60, t=NOW, oylar=None, tam=True):
    return Karar(coin, tf, t, dict(rsi=40.0, c=100.0), oylar or {"donus": Sinyal(1, 0.5, "bant altı", ("bb", "rsi"))}, dict(B_POZ), X0,
                 "yatay", tam)


def onayli_karne(strateji="donus", tf=60, ci_alt=56.0):
    return dict(hucreler=[dict(strateji=strateji, tf=tf, coin=None, onay=True, test=dict(ci_alt=ci_alt))])


# ====================================================================== göstergeler
class GostergeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = seri(900)
        cls.gs = Gostergeler(); cls.snap = [dict(cls.gs.ekle(m)) for m in cls.m]

    def test_kutuphane(self):
        kod = [g[0] for g in GOSTERGELER]
        self.assertEqual(len(kod), 30 + 17); self.assertEqual(len(set(kod)), len(kod))        # 7.3: 30 · 7.4 Kripton: 17
        self.assertTrue(all(g[2] in AILELER for g in GOSTERGELER))
        self.assertEqual([g[0] for g in GOSTERGELER if g[4]], ["obi"])                  # yalnızca emir defteri dengesizliği canlı-yalnız

    def test_referans_ema_rsi_bollinger_macd(self):
        c = [m[4] for m in self.m]
        def ema(x, n):
            out = [None] * len(x); k = 2 / (n + 1); v = None
            for i, a in enumerate(x):
                if i == n - 1: v = sum(x[:n]) / n
                elif i >= n: v += k * (a - v)
                out[i] = v
            return out
        e9 = ema(c, 9)
        for i in (8, 50, 899): self.assertAlmostEqual(self.snap[i]["ema9"], e9[i], places=9)
        self.assertIsNone(self.snap[7]["ema9"])
        # Wilder RSI (14), SMA tohumlu
        ak = al = None; kz = []; ks = []
        for i in range(1, len(c)):
            d = c[i] - c[i - 1]; kz.append(max(d, 0)); ks.append(max(-d, 0))
            if i == 14: ak, al = sum(kz) / 14, sum(ks) / 14
            elif i > 14: ak += (kz[-1] - ak) / 14; al += (ks[-1] - al) / 14
            if i >= 14 and i in (14, 300, 899):
                self.assertAlmostEqual(self.snap[i]["rsi"], 100 - 100 / (1 + ak / al), places=9)
        # Bollinger (20, 2σ, popülasyon) ve Donchian (ÖNCEKİ 20 mum)
        i = 500; p = c[i - 19:i + 1]; o = sum(p) / 20; sd = math.sqrt(sum((x - o) ** 2 for x in p) / 20)
        self.assertAlmostEqual(self.snap[i]["bb_ust"], o + 2 * sd, places=9)
        self.assertEqual(self.snap[i]["dc_ust"], max(m[2] for m in self.m[i - 20:i]))
        self.assertEqual(self.snap[i]["dc_alt"], min(m[3] for m in self.m[i - 20:i]))
        # MACD (12, 26, 9)
        m12, m26 = ema(c, 12), ema(c, 26)
        macd = [None if b is None else a - b for a, b in zip(m12, m26)]
        self.assertAlmostEqual(self.snap[899]["macd"], macd[899], places=9)
        sig = ema([x for x in macd if x is not None], 9)
        self.assertAlmostEqual(self.snap[899]["macd_sinyal"], sig[-1], places=9)

    def test_vwap_gun_oturumu_ve_cvd(self):
        i = 899; t = self.m[i][0]; gun = t // 86400
        dk = [m for m in self.m[:i + 1] if m[0] // 86400 == gun]
        tp = [(m[2] + m[3] + m[4]) / 3 for m in dk]
        self.assertAlmostEqual(self.snap[i]["vwap"], sum(a * m[5] for a, m in zip(tp, dk)) / sum(m[5] for m in dk), places=9)
        son = self.m[i - 2:i + 1]
        self.assertAlmostEqual(self.snap[i]["cvd_oran"], sum(2 * m[6] - m[5] for m in son) / sum(m[5] for m in son), places=9)
        g = Gostergeler()
        for m in seri(10, vb=False): x = g.ekle(m)
        self.assertIsNone(x["cvd_oran"]); self.assertIsNone(x["cvd_bar"]); self.assertIsNone(x["obi"])   # veri yoksa gösterge yok

    def test_gelecegi_gormez(self):
        degisik = self.m[:600] + [(t, o * 1.5, h * 1.5, l * 1.5, c * 1.5, v * 9, vb) for t, o, h, l, c, v, vb in self.m[600:]]
        g = Gostergeler(); s2 = [dict(g.ekle(m)) for m in degisik]
        self.assertEqual(s2[:600], self.snap[:600])                                      # 600. mumdan önceki değerler değişmez
        self.assertNotEqual(s2[650], self.snap[650])

    def test_bilesen_ve_skor_sinirlari(self):
        for g in self.snap[250:]:
            b = bilesenler(g)
            for k in ("trend", "momentum", "hacim", "akis", "yapi"):
                if b[k] is not None: self.assertTrue(-1 <= b[k] <= 1, k)
            self.assertTrue(0 <= b["veri"] <= 1); self.assertTrue(b["volatilite"] is None or 0 <= b["volatilite"] <= 1)
            for yon in (1, -1):
                s = sinyal_skoru(b, yon); self.assertTrue(s is None or 0 <= s <= 100)
                self.assertTrue(0 <= aile_teyidi(b, yon) <= 5)


# ====================================================================== mumlar ve motor
class MumTest(unittest.TestCase):
    def test_birlestirici_sinir_ve_eksik(self):
        b = Birlestirici(3); t0 = int(NOW)
        dk = [(t0 + i * 60, 10 + i, 20 + i, 1 + i, 11 + i, 1.0, 0.5) for i in range(6)]
        self.assertIsNone(b.ekle(dk[0])); self.assertIsNone(b.ekle(dk[1]))
        m, tam = b.ekle(dk[2])
        self.assertEqual(m, (t0, 10, 22, 1, 13, 3.0, 1.5)); self.assertTrue(tam)
        b.ekle(dk[3]); m, tam = b.ekle(dk[5])                                            # 4. dakika eksik
        self.assertEqual(m[0], t0 + 180); self.assertFalse(tam)
        b = Birlestirici(5); b.ekle((t0 + 120, 1, 1, 1, 1, 1, None)); b.ekle((t0 + 180, 1, 1, 1, 1, 1, None))
        self.assertEqual(b.ekle((t0 + 240, 1, 1, 1, 1, 1, None)), ((t0, 1, 1, 1, 1, 3, None), False))   # pencere ortasından başladı

    def test_dakika_mum(self):
        d = DakikaMum(); b = int(NOW)
        d.islem(b + 0.5, 100.0, 1.0, True); d.islem(b + 1, 101.0, 2.0, False); d.islem(b + 59, 99.0, 1.0, True)
        out = d.islem(b + 125, 102.0, 1.0, False)
        self.assertEqual(out, [(b, 100.0, 101.0, 99.0, 99.0, 4.0, 2.0), (b + 60, 99.0, 99.0, 99.0, 99.0, 0.0, 0.0)])   # işlemsiz dakika düz
        self.assertEqual(d.islem(b + 70, 50.0, 1.0, True), []); self.assertEqual(d.gec, 1)   # kapanmış dakikaya geç işlem
        self.assertEqual(d.kapat(b + 181), []); self.assertEqual(d.kapat(b + 182)[0][0], b + 120)   # 2 sn gecikme payı
        self.assertEqual(d.kapat(b + 243), [(b + 180, 102.0, 102.0, 102.0, 102.0, 0.0, 0.0)])
        d = DakikaMum(son_t=b - 60, baslangic=b)
        self.assertEqual(d.islem(b - 1, 1.0, 1.0, True), []); self.assertIsNone(d.m)     # bağlantı öncesi işlem alınmaz

    def test_coin_motor_kararlari(self):
        mot = CoinMotor("BTC"); t0 = int(NOW); out = []
        for i in range(10): out += mot.mum((t0 + i * 60, 1, 1, 1, 1, 1, None))
        say = {tf: [k for k in out if k.tf == tf] for tf in TF_SN}
        self.assertEqual([len(say[tf]) for tf in TF_SN], [10, 3, 2])
        self.assertEqual([k.t for k in say[300]], [t0 + 300, t0 + 600])                 # karar anı = mumun bitişi
        self.assertEqual([k.t for k in say[180]], [t0 + 180, t0 + 360, t0 + 540])
        out = mot.mum((t0 + 660, 1, 1, 1, 1, 1, None))                                  # 10. dakika eksik
        self.assertFalse(out[0].tam)


# ====================================================================== uzmanlar
class StratejiTest(unittest.TestCase):
    def test_uzman_sinyalleri_gecerli(self):
        mot = CoinMotor("ETH"); goren = set(); kod = {g[0] for g in GOSTERGELER}
        for m in seri(3000, tohum=11):
            for k in mot.mum(m):
                for s, sg in k.oylar.items():
                    if sg is None: continue
                    goren.add(s)
                    self.assertIn(sg.yon, (1, -1)); self.assertTrue(0 <= sg.guc <= 1); self.assertTrue(sg.neden)
                    self.assertTrue(set(sg.gostergeler) <= kod | {"yz"}, sg.gostergeler)
                    self.assertNotIn("obi", sg.gostergeler)                                # canlı-yalnız gösterge aktif kararda yok
                self.assertEqual(len(k.x), 20)
        self.assertGreaterEqual(len(goren), 6, goren); self.assertNotIn("yz", goren)       # model verilmedi → AI sinyali yok

    def test_yz_esik(self):
        self.assertIsNone(yz(None, X0))
        w = [0.0] * 21; w[1] = 2.0; x = [1.0] + [0.0] * 19
        self.assertEqual(yz(dict(w=w, esik=0.56), x).yon, 1)
        self.assertEqual(yz(dict(w=w, esik=0.56), [-1.0] + [0.0] * 19).yon, -1)
        self.assertIsNone(yz(dict(w=w, esik=0.99), x))
        self.assertEqual(set(UZMANLAR) | {"yz"}, set(STRATEJILER))


# ====================================================================== Master: kesin vade ve gölge/aktif
class MasterTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")

    def tearDown(self):
        self.db.close()

    def mm(self, karne=None):
        return M.Master(self.db, saat=lambda: NOW, karne={} if karne is None else karne)

    def satir(self, hesap="golge", strateji="donus"):
        return self.db.execute("SELECT * FROM sm_islem WHERE hesap=? AND strateji=?", (hesap, strateji)).fetchone()

    def test_kesin_vade_kazanc(self):
        m = self.mm(); m.karar([karar()], {"BTC": dict(ok=True)}, NOW)
        self.assertEqual(self.satir()["durum"], "bekliyor")
        m.fiyat("BTC", NOW - 1, 90.0)                                                    # karar anından önceki fiyat giriş olamaz
        self.assertEqual(self.satir()["durum"], "bekliyor")
        m.fiyat("BTC", NOW + 0.25, 100.0)
        r = self.satir(); self.assertEqual((r["durum"], r["giris_px"], r["giris_ts"], r["vade_ts"]), ("acik", 100.0, NOW + 0.25, NOW + 60.25))
        m.fiyat("BTC", NOW + 30, 99.0); m.fiyat("BTC", NOW + 60.25, 100.2)               # vadedeki son fiyat
        self.assertEqual(self.satir()["durum"], "acik")
        self.assertEqual(m.fiyat("BTC", NOW + 61, 90.0), 1)                              # vade sonrası fiyat sonucu DEĞİŞTİRMEZ
        r = self.satir(); self.assertEqual((r["durum"], r["cikis_px"], r["cikis_ts"]), ("kazandi", 100.2, NOW + 60.25))
        self.assertAlmostEqual(r["kz"], 0.85)
        oz = self.db.execute("SELECT kazandi, kz FROM sm_ozet WHERE hesap='golge' AND strateji='donus' AND tf=60").fetchone()
        self.assertEqual(oz[0], 1)

    def test_berabere_ve_kayip(self):
        m = self.mm()
        m.karar([karar(oylar={"donus": Sinyal(1, 0.5, "a", ("bb",)), "akis": Sinyal(-1, 0.5, "b", ("cvd",))})], {"BTC": dict(ok=True)}, NOW)
        m.fiyat("BTC", NOW + 1, 100.0); m.fiyat("BTC", NOW + 61, 100.0); m.fiyat("BTC", NOW + 62, 100.0)
        self.assertEqual(self.satir()["durum"], "berabere"); self.assertEqual(self.satir(strateji="akis")["durum"], "berabere")
        m.karar([karar(t=NOW + 100, oylar={"donus": Sinyal(1, 0.5, "a", ("bb",))})], {"BTC": dict(ok=True)}, NOW + 100)
        m.fiyat("BTC", NOW + 101, 100.0); m.fiyat("BTC", NOW + 150, 99.0); m.fiyat("BTC", NOW + 162, 99.0)
        r = self.db.execute("SELECT durum, kz FROM sm_islem ORDER BY id DESC").fetchone()
        self.assertEqual((r[0], r[1]), ("kaybetti", -1.0))

    def test_giris_zaman_asimi_bayat_ve_kesinti_gecersiz(self):
        m = self.mm()
        m.karar([karar()], {"BTC": dict(ok=True)}, NOW)
        m.kontrol(NOW + M.GIRIS_BEKLE_SN + 1)
        r = self.satir(); self.assertEqual(r["durum"], "gecersiz"); self.assertIn("giriş", r["sonuc_neden"])
        m.karar([karar(coin="ETH")], {"ETH": dict(ok=True)}, NOW + 100)                  # vade fiyatı bayat (son fiyat 60 sn eski)
        m.fiyat("ETH", NOW + 101, 10.0); m.fiyat("ETH", NOW + 200, 11.0)
        r = self.db.execute("SELECT durum, sonuc_neden FROM sm_islem WHERE coin='ETH'").fetchone()
        self.assertEqual(r[0], "gecersiz"); self.assertIn("bayat", r[1])
        m.karar([karar(coin="SOL")], {"SOL": dict(ok=True)}, NOW + 300)                  # işlem süresince akış kesildi
        m.fiyat("SOL", NOW + 301, 5.0); m.akis_kesildi("SOL", NOW + 320); m.fiyat("SOL", NOW + 355, 6.0); m.fiyat("SOL", NOW + 362, 6.0)
        r = self.db.execute("SELECT durum, sonuc_neden FROM sm_islem WHERE coin='SOL'").fetchone()
        self.assertEqual(r[0], "gecersiz"); self.assertIn("kesildi", r[1])

    def test_g12_coklu_kesinti_sonraki_kesinti_oncekini_silmez(self):
        """G12 görev 84/85: işlem süresindeki kesinti, vadeden SONRA gelen ikinci kesintiyle ezilmemeli (eski kod geçerli sayıyordu)."""
        m = self.mm()
        m.karar([karar(coin="SOL")], {"SOL": dict(ok=True)}, NOW)
        m.fiyat("SOL", NOW + 1, 5.0)                                                      # giriş NOW+1, vade NOW+61
        m.akis_kesildi("SOL", NOW + 20)                                                   # işlem içinde kesinti
        m.fiyat("SOL", NOW + 55, 6.0)
        m.akis_kesildi("SOL", NOW + 62)                                                   # vadeden sonra ikinci kesinti
        m.fiyat("SOL", NOW + 63, 6.0)
        r = self.db.execute("SELECT durum, sonuc_neden FROM sm_islem WHERE coin='SOL'").fetchone()
        self.assertEqual(r[0], "gecersiz"); self.assertIn("kesildi", r[1])

    def test_g12_kesinti_defteri_budama_ve_sinir(self):
        d = M.KesintiDefteri(saklama_sn=100, coin_basina=5)
        for t in range(10): d.ekle("BTC", NOW + t)
        self.assertEqual(len(d.kayit["BTC"]), 5)                                          # sınırlı
        self.assertTrue(d.kesisir("BTC", NOW + 9, NOW + 9)); self.assertFalse(d.kesisir("ETH", NOW, NOW + 9))
        d.ekle("BTC", NOW + 500)                                                          # eskiler budanır
        self.assertEqual(list(d.kayit["BTC"]), [NOW + 500])
        self.assertFalse(d.kesisir("BTC", NOW + 10, NOW + 499)); self.assertTrue(d.kesisir("BTC", NOW + 499, NOW + 501))
        self.assertGreaterEqual(M.KESINTI_SAKLAMA_SN, max(M.ODEME) + M.GIRIS_BEKLE_SN + M.VADE_SESSIZ_SN)

    def test_g12_kesinti_disindaki_islem_gecerli(self):
        m = self.mm()
        m.akis_kesildi("SOL", NOW - 5)                                                    # işlemden ÖNCE kesinti
        m.karar([karar(coin="SOL")], {"SOL": dict(ok=True)}, NOW)
        m.fiyat("SOL", NOW + 1, 5.0); m.fiyat("SOL", NOW + 60, 6.0)
        m.akis_kesildi("SOL", NOW + 62); m.fiyat("SOL", NOW + 63, 6.0)                    # vadeden sonra kesinti: sonucu bozmaz
        self.assertEqual(self.db.execute("SELECT durum FROM sm_islem WHERE coin='SOL'").fetchone()[0], "kazandi")

    def test_g12_yeniden_baslatmada_acik_islem_gecersiz(self):
        """Defter bellekte; yeniden başlatma, Servis.baglandi → akis_kesildi(now) ile açık işlemin penceresine kesinti yazar."""
        m = self.mm(); m.karar([karar(coin="SOL")], {"SOL": dict(ok=True)}, NOW); m.fiyat("SOL", NOW + 1, 5.0)
        m2 = M.Master(self.db, saat=lambda: NOW + 30, karne={})                           # süreç yeniden başladı
        m2.akis_kesildi("SOL", NOW + 30)
        m2.fiyat("SOL", NOW + 60, 6.0); m2.fiyat("SOL", NOW + 63, 6.0)
        r = self.db.execute("SELECT durum, sonuc_neden FROM sm_islem WHERE coin='SOL'").fetchone()
        self.assertEqual(r[0], "gecersiz"); self.assertIn("kesildi", r[1])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sm_islem WHERE coin='SOL'").fetchone()[0], 1)   # çift sonuç yok

    def test_g12_cift_sonuclandirma_yok(self):
        """İki Master örneği (ör. eski süreç kapanmadan yenisi başladı) aynı işlemi sonuçlandırsa da özet ve nakit bir kez değişir."""
        m = self.mm(); m.karar([karar()], {"BTC": dict(ok=True)}, NOW); m.fiyat("BTC", NOW + 1, 100.0)
        m2 = M.Master(self.db, saat=lambda: NOW, karne={})
        m.fiyat("BTC", NOW + 60, 101.0); m.fiyat("BTC", NOW + 62, 101.0)
        m2.fiyat("BTC", NOW + 60, 101.0); m2.fiyat("BTC", NOW + 62, 101.0)
        oz = self.db.execute("SELECT kazandi, kz FROM sm_ozet WHERE hesap='golge' AND strateji='donus' AND tf=60").fetchone()
        self.assertEqual(oz[0], 1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sm_islem WHERE durum='kazandi'").fetchone()[0], 1)

    def test_sessiz_vade_saglikliysa_son_fiyat_degilse_iade(self):
        m = self.mm()
        m.karar([karar(), karar(coin="ETH")], {"BTC": dict(ok=True), "ETH": dict(ok=True)}, NOW)
        m.fiyat("BTC", NOW + 1, 100.0); m.fiyat("BTC", NOW + 50, 101.0)
        m.fiyat("ETH", NOW + 1, 10.0); m.fiyat("ETH", NOW + 50, 11.0)
        m.kontrol(NOW + 61 + M.VADE_SESSIZ_SN + 1, {"BTC": True, "ETH": False})
        self.assertEqual(self.satir()["durum"], "kazandi")                               # son fiyat vadeden 11 sn önce, akış sağlıklı
        self.assertEqual(self.db.execute("SELECT durum FROM sm_islem WHERE coin='ETH'").fetchone()[0], "gecersiz")

    def test_veri_yoksa_golge_bile_yok_ve_ters_hipotez_yalniz_golge(self):
        m = self.mm()
        m.karar([karar()], {"BTC": dict(ok=False, neden="bayat fiyat")}, NOW)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sm_islem").fetchone()[0], 0)
        f, _ = m.karar([karar(oylar={"trend": Sinyal(1, 0.6, "t", ("ema",))})], {"BTC": dict(ok=True)}, NOW + 60)
        r = {x[0]: (x[1], x[2]) for x in self.db.execute("SELECT strateji, hesap, yon FROM sm_islem")}
        self.assertEqual(r, dict(trend=("golge", 1), trend_ters=("golge", -1)))
        self.assertTrue(set(TERS) <= set(STRATEJILER))
        radar = json.loads(self.db.execute("SELECT v FROM sm_durum WHERE k='radar'").fetchone()[0])
        self.assertEqual(radar["firsat"][0]["izin_neden"], "backtest karnesinde onay yok"); self.assertIsNone(radar["firsat"][0]["olasilik"])

    def test_aktif_ancak_karne_ve_canli_teyitle(self):
        m = self.mm(onayli_karne())
        f, ac = m.karar([karar()], {"BTC": dict(ok=True)}, NOW)
        self.assertEqual(ac, []); self.assertIn("canlı gölge teyidi", f[0]["izin_neden"])
        self.db.execute("INSERT INTO sm_ozet(hesap, strateji, tf, kazandi, kaybetti) VALUES('golge','donus',60,50,50)"); self.db.commit()
        f, ac = m.karar([karar(t=NOW + 60)], {"BTC": dict(ok=True)}, NOW + 60)
        self.assertEqual(ac, []); self.assertIn("başa başın altında", f[0]["izin_neden"])
        self.db.execute("UPDATE sm_ozet SET kazandi=60, kaybetti=40"); self.db.commit()
        f, ac = m.karar([karar(t=NOW + 120)], {"BTC": dict(ok=True)}, NOW + 120)
        self.assertEqual(len(ac), 1)
        r = self.satir("aktif"); self.assertEqual(r["tutar"], 5.0); self.assertAlmostEqual(m._al("nakit"), 995.0)
        self.assertAlmostEqual(r["olasilik"], 0.56); self.assertAlmostEqual(r["ev"], round(0.56 * 0.85 - 0.44, 4))
        self.assertIsNotNone(json.loads(r["gostergeler"])); self.assertEqual(r["kullanilan"], "bb,rsi")
        m.fiyat("BTC", NOW + 121, 100.0); m.fiyat("BTC", NOW + 181, 99.0); m.fiyat("BTC", NOW + 182, 99.0)
        self.assertAlmostEqual(m._al("nakit"), 995.0)                                    # kayıp: tutar geri gelmez
        self.assertEqual(self.satir("aktif")["durum"], "kaybetti")

    def test_canli_teyit_sifirsa_bile_gozlemsiz_izin_yok(self):
        # Eşik yanlışlıkla 0 yapılsa da sıfıra bölme olmaz ve gözlemsiz hücre aktife geçmez.
        m = self.mm(onayli_karne())
        with mock.patch.object(M, "CANLI_TEYIT_N", 0):
            izin, neden = m.aktif_izin("donus", 60, "BTC")
        self.assertFalse(izin); self.assertIn("canlı gölge teyidi", neden)

    def test_karantina_ve_durdurma_aktifi_engeller(self):
        m = self.mm(onayli_karne())
        self.db.execute("INSERT INTO sm_ozet(hesap, strateji, tf, kazandi, kaybetti) VALUES('golge','donus',60,60,40)")
        m._strateji_yaz("donus", 60, "karantina", "test", NOW); self.db.commit()
        f, ac = m.karar([karar()], {"BTC": dict(ok=True)}, NOW)
        self.assertEqual((ac, f[0]["izin_neden"]), ([], "karantinada"))
        m._strateji_yaz("donus", 60, "izlemede", "test", NOW); self.db.commit()
        with tempfile.TemporaryDirectory() as d:
            yol = os.path.join(d, "m.db"); db = sqlite3.connect(yol); m2 = M.Master(db, saat=lambda: NOW, karne=onayli_karne())
            db.execute("INSERT INTO sm_ozet(hesap, strateji, tf, kazandi, kaybetti) VALUES('golge','donus',60,60,40)"); db.commit()
            M.durdur_yaz(True, yol, NOW)
            self.assertEqual(m2.karar([karar()], {"BTC": dict(ok=True)}, NOW)[1], [])
            M.durdur_yaz(False, yol, NOW)
            self.assertEqual(len(m2.karar([karar(t=NOW + 60)], {"BTC": dict(ok=True)}, NOW + 60)[1]), 1)
            db.close()


# ====================================================================== Risk Koruyucu
class G121ScalpTest(unittest.TestCase):
    """G12.1: karar teşhisi (sinyal yok / veto ayrımı), gecikme ayrımı, bakiye-iade değişmezleri, çökme atomikliği, eski açık kayıtlar."""

    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "m.db"); self.db = sqlite3.connect(self.yol)

    def tearDown(self):
        self.db.close(); shutil.rmtree(self.d, ignore_errors=True)

    def aktif_master(self, db=None, saat=NOW):
        m = M.Master(db or self.db, saat=lambda: saat, karne=onayli_karne())
        m.aktif_izin = lambda s, tf, c: (True, None)                    # canlı teyit varsayımı (yalnız test)
        return m

    def test_sinyal_yok_ile_vetolar_ayri_sayilir(self):
        m = M.Master(self.db, saat=lambda: NOW, karne={})
        m.karar([karar(oylar={"donus": None})], {"BTC": dict(ok=True)}, NOW)
        m.karar([karar(t=NOW + 60)], {"BTC": dict(ok=False, neden="bayat fiyat (40 sn)")}, NOW + 60)
        m.karar([karar(t=NOW + 120)], {"BTC": dict(ok=True)}, NOW + 120)
        m.karar([karar(t=NOW + 180, tam=False)], {"BTC": dict(ok=True)}, NOW + 180)
        k = m.teshis_ozet()["karar"]
        self.assertEqual(k["SINYAL_YOK"], 1); self.assertEqual(k["VERI_BAYAT_FIYAT"], 1); self.assertEqual(k["VETO_KARNE"], 1)
        self.assertEqual(k["VERI_EKSIK_MUM"], 1); self.assertEqual(k["mum_karari"], 4)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sm_islem").fetchone()[0], 1)    # eksik mum/bayat → gölge yazılmaz

    def test_manuel_durdurma_ve_risk_vetosu_ayri(self):
        m = self.aktif_master()
        m._yaz("durduruldu", 1); m.karar([karar()], {"BTC": dict(ok=True)}, NOW)
        self.assertEqual(m.teshis_ozet()["karar"].get("VETO_MANUEL_DURDURMA"), 1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sm_islem WHERE hesap='aktif'").fetchone()[0], 0)
        m._yaz("durduruldu", 0); m.risk.kontrol = lambda *a: (False, 0, "test risk")
        m.karar([karar(t=NOW + 60)], {"BTC": dict(ok=True)}, NOW + 60)
        self.assertEqual(m.teshis_ozet()["karar"].get("VETO_RISK"), 1)

    def test_sinyal_ve_giris_gecikmesi_ayri(self):
        m = M.Master(self.db, saat=lambda: NOW, karne={})
        m.karar([karar(t=NOW - 0.4)], {"BTC": dict(ok=True)}, NOW)       # mum bitişi → karar 400 ms
        m.fiyat("BTC", NOW + 1.5, 100.0)                                 # karar → giriş 1500 ms
        o = m.teshis_ozet(); self.assertEqual(o["sinyal_gecikme_ms"]["p50"], 400); self.assertEqual(o["giris_gecikme_ms"]["p50"], 1500)
        m.nabiz(NOW, dict(ws_ok=True))
        self.assertIn("karar_teshis", json.loads(self.db.execute("SELECT v FROM sm_durum WHERE k='saglik'").fetchone()[0]))

    def test_bakiye_iade_degismezi(self):
        """nakit + açık aktif tutarlar == başlangıç + kapanmış aktif kz (kazanç, kayıp, beraberlik, geçersiz/iade)."""
        m = self.aktif_master()
        def degismez():
            nakit = m._al("nakit"); acik = sum(r["tutar"] for r in m.acik())
            kz = self.db.execute("SELECT COALESCE(SUM(kz),0) FROM sm_islem WHERE hesap='aktif' AND durum IN ('kazandi','kaybetti','berabere','gecersiz')").fetchone()[0]
            self.assertAlmostEqual(nakit + acik, M.BASLANGIC + kz, places=6)
        t = NOW
        for coin, cikis, kes in (("BTC", 101.0, False), ("ETH", 99.0, False), ("SOL", 100.0, False), ("XRP", 101.0, True)):
            m.karar([karar(coin=coin, t=t)], {coin: dict(ok=True)}, t); degismez()
            m.fiyat(coin, t + 1, 100.0); degismez()
            if kes: m.akis_kesildi(coin, t + 20)
            m.fiyat(coin, t + 60, cikis); m.fiyat(coin, t + 62, cikis); degismez()
            t += 400
        d = dict(self.db.execute("SELECT coin, durum FROM sm_islem WHERE hesap='aktif'").fetchall())
        self.assertEqual(d, {"BTC": "kazandi", "ETH": "kaybetti", "SOL": "berabere", "XRP": "gecersiz"})

    def test_cokme_aninda_sonuclandirma_yarim_kalmaz_ve_yeniden_oynatilir(self):
        m = self.aktif_master(); m.karar([karar()], {"BTC": dict(ok=True)}, NOW); m.fiyat("BTC", NOW + 1, 100.0)
        nakit0 = m._al("nakit")
        def coktu(*a): raise RuntimeError("güç kesildi")
        m._ozet = coktu
        with self.assertRaises(RuntimeError): m.fiyat("BTC", NOW + 61, 101.0); m.fiyat("BTC", NOW + 62, 101.0)
        self.db.close()                                                  # commit edilmeden süreç öldü
        self.db = sqlite3.connect(self.yol)
        durum = dict(self.db.execute("SELECT hesap, durum FROM sm_islem").fetchall())
        self.assertEqual(durum, {"aktif": "acik", "golge": "acik"})        # yarım sonuç yok
        m2 = self.aktif_master(self.db, saat=NOW + 61); self.assertEqual(m2._al("nakit"), nakit0)
        m2.fiyat("BTC", NOW + 61, 101.0); m2.fiyat("BTC", NOW + 62, 101.0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sm_islem WHERE durum='kazandi'").fetchone()[0], 2)
        self.assertEqual(self.db.execute("SELECT SUM(kazandi) FROM sm_ozet").fetchone()[0], 2)          # bir kez sayıldı

    def test_eski_surum_acik_kaydi_guvenle_sonuclanir(self):
        M.Master(self.db, saat=lambda: NOW, karne={})
        self.db.execute("""INSERT INTO sm_islem(hesap, karar_ts, coin, tf, yon, strateji, tutar, giris_ts, giris_px, vade_ts, durum)
                           VALUES('golge', ?, 'BTC', 60, 1, 'donus', 1.0, ?, 100.0, ?, 'acik')""", (NOW - 30, NOW - 29, NOW + 31))
        self.db.commit()
        m = M.Master(self.db, saat=lambda: NOW, karne={}); m.akis_kesildi("BTC", NOW)       # yeniden başlatma = kesinti
        m.fiyat("BTC", NOW + 31, 101.0); m.fiyat("BTC", NOW + 33, 101.0)
        r = self.db.execute("SELECT durum, sonuc_neden FROM sm_islem").fetchone()
        self.assertEqual(r[0], "gecersiz"); self.assertIn("kesildi", r[1])                  # kesinti içeren eski açık işlem kazanç sayılmaz

    def test_vade_fiyati_yalniz_bbo_ortasindan_trade_ohlc_sonuc_vermez(self):
        import inspect
        kaynak = inspect.getsource(T.Servis.mesaj)
        self.assertEqual(kaynak.count("self.m.fiyat("), 1)
        self.assertLess(kaynak.index('elif ch == "bbo"'), kaynak.index("self.m.fiyat("))        # yalnız BBO dalında
        self.assertNotIn("self.m.fiyat(", inspect.getsource(T._mum_rest) + inspect.getsource(T.Servis.tohumla))


class RiskTest(unittest.TestCase):
    def d(self, **k):
        x = dict(nakit=1000.0, deger=1000.0, gun_kz=0.0, gun_bas_deger=1000.0, acik=[], seri=0, son_kayip_ts=None, veri_ok=True,
                 saat_ok=True, korelasyon=None)
        x.update(k); return x

    def test_kurallar(self):
        r = M.RiskKoruyucu()
        self.assertEqual(r.kontrol("BTC", 1, self.d(), NOW), (True, 5.0, None))
        self.assertFalse(r.kontrol("BTC", 1, self.d(veri_ok=False), NOW)[0])
        self.assertEqual(r.kontrol("BTC", 1, self.d(saat_ok=False), NOW)[2], "saat uyumsuzluğu")
        self.assertIn("bekleme", r.kontrol("BTC", 1, self.d(seri=3, son_kayip_ts=NOW - 100), NOW)[2])
        self.assertTrue(r.kontrol("BTC", 1, self.d(seri=3, son_kayip_ts=NOW - 901), NOW)[0])   # 15 dk sonra serbest
        uc = [("ETH", 1, 5.0), ("SOL", 1, 5.0), ("XRP", 1, 5.0)]
        self.assertIn("en çok 3", r.kontrol("BTC", 1, self.d(acik=uc), NOW)[2])
        self.assertIn("aynı coinde", r.kontrol("BTC", -1, self.d(acik=[("BTC", 1, 5.0)]), NOW)[2])
        kor = lambda a, b: 0.9
        self.assertIn("korelasyon", r.kontrol("BTC", 1, self.d(acik=[("ETH", 1, 5.0)], korelasyon=kor), NOW)[2])
        self.assertTrue(r.kontrol("BTC", -1, self.d(acik=[("ETH", 1, 5.0)], korelasyon=kor), NOW)[0])   # ters yön: aynı risk değil
        self.assertIn("korelasyon", r.kontrol("BTC", -1, self.d(acik=[("ETH", 1, 5.0)], korelasyon=lambda a, b: -0.9), NOW)[2])
        self.assertIn("günlük zarar", r.kontrol("BTC", 1, self.d(gun_kz=-20.0, acik=[("ETH", 1, 5.0), ("SOL", -1, 5.0)]), NOW)[2])
        self.assertTrue(r.kontrol("BTC", 1, self.d(gun_kz=-15.0, acik=[("ETH", 1, 5.0), ("SOL", -1, 5.0)]), NOW)[0])   # tam sınırda
        self.assertIn("nakit", r.kontrol("BTC", 1, self.d(nakit=3.0), NOW)[2])
        self.assertIn("en az", r.kontrol("BTC", 1, self.d(deger=100.0, gun_bas_deger=100.0), NOW)[2])

    def test_martingale_yok_ve_sabit_kurallar(self):
        r = M.RiskKoruyucu(); deger = 1000.0; tutarlar = []
        for _ in range(10):                                                              # art arda kayıplar
            ok, t, _ = r.kontrol("BTC", 1, self.d(nakit=deger, deger=deger, gun_bas_deger=1e9), NOW)
            tutarlar.append(t); deger -= t
        self.assertTrue(all(b <= a for a, b in zip(tutarlar, tutarlar[1:])))              # kayıptan sonra tutar ARTMAZ
        self.assertEqual(M.RISK, dict(islem_pct=0.005, maks_acik=3, coin_basina=1, gunluk_zarar_pct=0.03, kayip_serisi=3, bekleme_sn=900,
                                      korelasyon_esik=0.8, korelasyon_maks=1, en_az_tutar=1.0))

    def test_master_seri_bekleme(self):
        db = sqlite3.connect(":memory:"); m = M.Master(db, saat=lambda: NOW, karne={})
        for i in range(3):
            db.execute("INSERT INTO sm_islem(hesap, karar_ts, coin, tf, yon, strateji, tutar, durum, cikis_ts, kz) "
                       "VALUES('aktif',?, 'BTC', 60, 1, 'donus', 5, 'kaybetti', ?, -5)", (NOW - 300 + i, NOW - 200 + i))
        self.assertEqual(m.seri(), (3, NOW - 198))
        d = m._risk_durumu(NOW, {}); self.assertAlmostEqual(d["gun_kz"], -15.0)
        self.assertFalse(m.risk.kontrol("ETH", 1, d, NOW)[0]); self.assertTrue(m.risk.kontrol("ETH", 1, d, NOW + 900)[0])
        db.close()


# ====================================================================== öğrenme: karantina ve AI terfisi
class OgrenmeTest(unittest.TestCase):
    def ekle(self, m, n, kaz, ts, strateji="trend"):
        """Sonuçlanmış gölge işlemleri (Master'ın sonuçlandırma sayaç yolu ile)."""
        for i in range(n):
            d = "kazandi" if i < kaz else "kaybetti"
            m._ozet(dict(hesap="golge", strateji=strateji, tf=60, karar_ts=ts + i), d, 0.85 if d == "kazandi" else -1.0)
        m.db.commit()

    def test_karantina_ve_donus(self):
        db = sqlite3.connect(":memory:"); m = M.Master(db, saat=lambda: NOW, karne={})
        self.ekle(m, 99, 30, NOW - 3600)
        self.assertEqual(m.saatlik(NOW), [])                                             # 100'den az işlem: karar yok
        self.ekle(m, 1, 0, NOW - 10)
        self.assertEqual(m.saatlik(NOW), [("trend", 60, "karantina")])
        self.assertEqual(m.strateji_durumu("trend", 60)[0], "karantina")
        self.ekle(m, 100, 72, NOW + 10)
        self.assertEqual(m.saatlik(NOW + 3600), [("trend", 60, "izlemede")])
        self.assertEqual(m._saat_istat("trend", 60, NOW + 1), (0, 0))                   # karantina saatinden önceki saat sayılmaz
        self.assertEqual(m.risk.r, M.RISK)                                               # öğrenme risk sınırlarını değiştirmez
        self.assertEqual(db.execute("SELECT COUNT(*) FROM sm_olay WHERE tur='karantina'").fetchone()[0], 1)
        db.close()

    def test_ai_terfi_kurali(self):
        cm = M.CevrimiciModel([0.0] * 21)
        for i in range(1999):
            s = 1.0 if i % 2 else -1.0; cm.gozlem([s] + [0.0] * 19, int(s > 0), [0.0] * 21, 0.56)
        self.assertFalse(cm.terfi_edilebilir(60))                                        # 2000 gözlem dolmadı
        cm.gozlem([1.0] + [0.0] * 19, 1, [0.0] * 21, 0.56)
        self.assertTrue(cm.terfi_edilebilir(60)); self.assertLess(cm.m["ll_golge"], cm.m["ll_aktif"])
        r = random.Random(3); cm2 = M.CevrimiciModel([0.0] * 21)
        for i in range(3000):
            cm2.gozlem([r.uniform(-1, 1) for _ in range(20)], r.randint(0, 1), [0.0] * 21, 0.56)
        self.assertFalse(cm2.terfi_edilebilir(60))                                       # gürültü öğrenilip aktife geçmez

    def test_saatlik_terfi_ve_kayit(self):
        db = sqlite3.connect(":memory:")
        m = M.Master(db, saat=lambda: NOW, karne=dict(modeller={"60": dict(w=[0.0] * 21, esik=0.56)}))
        self.assertEqual(m.model(60)["w"], [0.0] * 21)
        g = m.modeller[60]["golge"]; g.w = [0.1] * 21; g.m = dict(ll_aktif=1000.0, ll_golge=980.0, n=2500, sinyal_n=500, sinyal_kaz=330)
        m.saatlik(NOW)
        self.assertEqual(m.model(60)["w"], [0.1] * 21)
        self.assertEqual(json.loads(db.execute("SELECT w FROM sm_model WHERE tf=60 AND tur='aktif'").fetchone()[0]), [0.1] * 21)
        self.assertEqual(M.Master(db, saat=lambda: NOW, karne=dict(modeller={"60": dict(w=[0.0] * 21)})).model(60)["w"], [0.1] * 21)
        db.close()


# ====================================================================== istatistik ve karne
class LabTest(unittest.TestCase):
    def test_istatistik(self):
        a, u = L.wilson(50, 100); self.assertAlmostEqual(a, 0.4038, places=3); self.assertAlmostEqual(u, 0.5962, places=3)
        self.assertAlmostEqual(L.binom_p(60, 100, 0.5), 0.0284, places=3)
        self.assertAlmostEqual(L.binom_p(10100, 20000, 0.5), L.binom_p(10101, 20001, 0.5), delta=0.005)   # kesin ↔ normal yaklaşım
        self.assertEqual([round(x, 6) for x in L.holm([0.01, 0.04, 0.03])], [0.03, 0.06, 0.06])
        self.assertEqual([round(x, 6) for x in L.bh([0.01, 0.04, 0.03])], [0.03, 0.04, 0.04])
        k = L.karne([1, 1, -1, 0, -1, -1], 0.85)
        self.assertEqual((k["n"], k["kazanan"], k["berabere"], k["net"], k["maks_dusus"], k["en_uzun_seri"]), (5, 2, 1, -1.3, 3.0, 3))
        # berabere (iade) kayıp serisini bozmaz: canlıdaki 3 kayıp → 15 dk bekleme kuralıyla aynı tanım
        self.assertAlmostEqual(M.basabas(60), 0.5405, places=4); self.assertAlmostEqual(M.ev(M.basabas(60), 60), 0.0, places=9)

    def test_karne_dosyasi_tutarli(self):
        k = M.karne_yukle(); self.assertIsNotNone(k)
        self.assertEqual(k["basabas_pct"], {"60": 54.05, "180": 54.05, "300": 54.05})
        self.assertGreaterEqual(k["toplam_simule"], 100_000)
        self.assertEqual(len(k["hucreler"]), len(STRATEJILER) * len(TF_SN))
        for h in k["hucreler"]:
            if not h.get("onay"): continue                                               # onaylı her hücre kuralın tamamını sağlar
            self.assertLess(h["dogrulama"]["p_holm"], 0.05); self.assertGreaterEqual(h["test"]["n"], 200)
            self.assertGreater(h["test"]["ci_alt"], 54.05); self.assertGreater(h["wf"]["oran_pct"], 54.05)
        self.assertTrue(all(not h["strateji"].endswith("_ters") for h in k["hucreler"] + k["coin_hucreleri"]))
        self.assertEqual(set(M.onayli_hucreler(k)), {(h["strateji"], h["tf"], h.get("coin")) for h in k["hucreler"] + k["coin_hucreleri"]
                                                       if h.get("onay")})


# ====================================================================== servis (sahte Hyperliquid)
class SahteHL:
    def __init__(self, mumlar):
        self.mumlar = mumlar; self.istek = []

    def info(self, govde):
        self.istek.append(govde["type"])
        if govde["type"] == "metaAndAssetCtxs":
            return [dict(universe=[dict(name="BTC"), dict(name="ETH"), dict(name="SOL", isDelisted=True)]),
                    [dict(dayNtlVlm="9e8"), dict(dayNtlVlm="1e6"), dict(dayNtlVlm="9e8")]]
        r = govde["req"]; bas, son = r["startTime"] // 1000, r["endTime"] // 1000
        return [dict(t=m[0] * 1000, o=str(m[1]), h=str(m[2]), l=str(m[3]), c=str(m[4]), v=str(m[5])) for m in self.mumlar if bas <= m[0] <= son]


class ServisTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = sqlite3.connect(os.path.join(self.d, "m.db"), check_same_thread=False)
        gecmis = [m for m in seri(T.TOHUM_DK + 5, bas=NOW - 60 * (T.TOHUM_DK + 5)) if m[0] < NOW]
        self.gecmis = [m for i, m in enumerate(gecmis) if i != 500]                      # REST'te bir dakika eksik → düz mum
        self.ist = SahteHL(self.gecmis)

    def tearDown(self):
        self.db.close(); shutil.rmtree(self.d, ignore_errors=True)

    def servis(self, eski_db=None):
        with mock.patch.object(M, "karne_yukle", lambda yol=None: {}):
            return T.Servis(self.db, self.ist, saat=lambda: NOW, eski_db=eski_db, bekle=lambda s: None)

    @staticmethod
    def bbo(coin, ts, bid, ask, bs=1.0, as_=1.0):
        return dict(channel="bbo", data=dict(coin=coin, time=int(ts * 1000), bbo=[dict(px=str(bid), sz=str(bs), n=1), dict(px=str(ask), sz=str(as_), n=1)]))

    @staticmethod
    def islem(coin, ts, px, sz, taraf):
        return dict(channel="trades", data=[dict(coin=coin, side=taraf, px=str(px), sz=str(sz), time=int(ts * 1000))])

    def test_g121_mum_kaynagi_etiketlenir_rest_duz_ayri(self):
        s = self.servis(); s.likidite_guncelle(NOW - 20)
        c = s.coin["BTC"]; s.tohumla(c, int(NOW // 60) * 60 - 60)
        mk = s.mum_kaynak; self.assertGreater(mk["rest"], 0); self.assertGreaterEqual(mk["rest_duz"], 1)    # eksik dakika = düz dolgu
        self.assertEqual(mk["canli"], 0)

    def test_likidite_suzgeci(self):
        s = self.servis(); self.assertEqual(s.likidite_guncelle(NOW), ["BTC"])
        self.assertIn("5 M$", s.likidite["ETH"]["neden"]); self.assertEqual(s.likidite["SOL"]["neden"], "listeden çıkarıldı")
        self.assertEqual(s.likidite["XRP"]["neden"], "Hyperliquid'de yok")
        self.assertIn("likidite", json.dumps(dict(self.db.execute("SELECT k, v FROM sm_durum").fetchall())))

    def test_canli_akis_karar_ve_gec_mum(self):
        s = self.servis(); s.likidite_guncelle(NOW - 20); s.baglandi(NOW - 20)
        s.tik(NOW + 5)                                                                   # REST doldurma (tek istek)
        btc = s.coin["BTC"]; self.assertTrue(btc.hazir); self.assertEqual(self.ist.istek.count("candleSnapshot"), 1)
        self.assertEqual(btc.motor.son_t, NOW - 60)
        eksik = self.gecmis[499][0] + 60
        self.assertEqual(self.db.execute("SELECT v FROM sm_mum WHERE coin='BTC' AND t=?", (eksik,)).fetchone()[0], 0.0)
        self.assertFalse(s.veri(NOW + 5)["BTC"]["ok"])                                    # akış henüz yok: işlem açılmaz
        s.mesaj(self.bbo("BTC", NOW + 10, 99.9, 100.1, 3.0, 1.0), NOW + 10.3)
        self.assertAlmostEqual(btc.obi, 0.5); self.assertAlmostEqual(btc.son_mid, 100.0)
        s.mesaj(self.islem("BTC", NOW + 11, 100.1, 2.0, "B"), NOW + 11.2)
        s.mesaj(self.islem("BTC", NOW + 40, 99.9, 1.0, "A"), NOW + 40.2)
        s.mesaj(self.bbo("BTC", NOW + 61, 99.8, 100.0), NOW + 61.2)
        with mock.patch.object(s.m, "karar", wraps=s.m.karar) as k:
            s.tik(NOW + 62.5)
        self.assertEqual(k.call_count, 1)
        ks, veri = k.call_args[0][0], k.call_args[0][1]
        self.assertEqual([(x.coin, x.tf, x.t, x.tam) for x in ks], [("BTC", 60, NOW + 60, True)])
        self.assertEqual(ks[0].g["c"], 99.9); self.assertEqual(ks[0].g["v"], 3.0)
        self.assertTrue(veri["BTC"]["ok"]); self.assertFalse(veri["ETH"]["ok"])
        self.assertAlmostEqual(ks[0].g["cvd_bar"], (2 * 2.0 - 3.0) / 3.0)                 # taker alış hacmi gerçek veriden
        n = self.db.execute("SELECT COUNT(*) FROM sm_islem WHERE hesap='golge' AND karar_ts=?", (NOW + 62.5,)).fetchone()[0]
        self.assertEqual(n, sum(1 for v in ks[0].oylar.values() if v) + sum(1 for s_ in TERS if ks[0].oylar.get(s_)))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM sm_islem WHERE hesap='aktif'").fetchone()[0], 0)   # onaylı hücre yok
        # geç işlenen mum: karar verilmez
        s.mesaj(self.islem("BTC", NOW + 70, 100.0, 1.0, "B"), NOW + 70.1)
        with mock.patch.object(s.m, "karar", wraps=s.m.karar) as k:
            s.son_mesaj = NOW + 179; s.tik(NOW + 180)
        self.assertEqual(k.call_count, 0); self.assertEqual(s.bekleyen, {})
        g = json.loads(self.db.execute("SELECT v FROM sm_durum WHERE k='gostergeler'").fetchone()[0])
        self.assertIn("60", g["coinler"]["BTC"]); self.assertIsNotNone(self.db.execute("SELECT v FROM sm_durum WHERE k='nabiz'").fetchone())

    def test_arsiv_kesin_vadeyle_sonuclanir(self):
        eski = sqlite3.connect(os.path.join(self.d, "eski.db"))
        with mock.patch.dict(os.environ, {"SCALP": "1"}), mock.patch.object(S, "ARSIV", False):
            sc = S.Scalp(eski, saat=lambda: NOW)
            sc.ac("trend", "BTC", 1, 100.0, NOW - S.SURE_SN + 1)                         # vade NOW+1
            sc.ac("donus", "ETH", 1, 10.0, NOW - S.SURE_SN + 1)                          # ETH fiyatı gelmeyecek → iade
        s = self.servis(eski_db=eski); s.likidite_guncelle(NOW); s.baglandi(NOW - 20)
        s.mesaj(self.bbo("BTC", NOW + 1.5, 100.9, 101.1), NOW + 1.6)
        s.tik(NOW + 2)
        self.assertEqual(tuple(eski.execute("SELECT durum, cikis_px FROM sc_islem WHERE coin='BTC'").fetchone()), ("kazandi", 101.0))
        s.tik(NOW + 1 + S.VADE_TOLERANS_SN + 1)
        r = eski.execute("SELECT durum, neden FROM sc_islem WHERE coin='ETH'").fetchone()
        self.assertEqual(r[0], "berabere"); self.assertIn("iade", r[1])
        s.tik(NOW + 10); self.assertTrue(s.arsiv_bitti)
        self.assertEqual(eski.execute("SELECT COUNT(*) FROM sc_islem").fetchone()[0], 2)  # yeni işlem açılmadı
        eski.close()


# ====================================================================== ekran ve sunucu
class EkranTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.yol = os.path.join(self.d, "m.db")
        db = sqlite3.connect(self.yol); m = M.Master(db, saat=lambda: NOW, karne=onayli_karne())
        db.execute("INSERT INTO sm_ozet(hesap, strateji, tf, kazandi, kaybetti) VALUES('golge','donus',60,60,40)"); db.commit()
        m.karar([karar(t=NOW - 200)], {"BTC": dict(ok=True)}, NOW - 200)
        m.fiyat("BTC", NOW - 199, 100.0); m.fiyat("BTC", NOW - 139, 101.0); m.fiyat("BTC", NOW - 138, 101.0)
        m.karar([karar(t=NOW - 30)], {"BTC": dict(ok=True)}, NOW - 30); m.fiyat("BTC", NOW - 29, 101.0)
        m.nabiz(NOW - 5, dict(ws_ok=True, saat_ok=True)); db.close()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_grup_ve_detay(self):
        g = O.grup_scalp(self.yol, NOW)
        self.assertEqual((g["kod"], g["durum"], g["acik"], g["kapanan"], g["kapasite"]), ("scalp", "calisiyor", 1, 1, 3))
        self.assertEqual(g["basari_pct"], 100.0); self.assertAlmostEqual(g["gerceklesen_kz"], 5.0 * 0.85, places=4)
        self.assertAlmostEqual(g["deger"], 1000 + 5.0 * 0.85, places=4); self.assertEqual(g["basabas_pct"], 54.05)
        self.assertEqual(g["vadeler_sn"], [60, 180, 300]); self.assertGreaterEqual(g["sinyal_bugun"], 2)
        self.assertEqual(O.grup_scalp(self.yol, NOW + 3600)["durum"], "baglanti_yok")
        self.assertIsNone(O.grup_scalp(os.path.join(self.d, "yok.db"), NOW))
        json.dumps(O.disa(g))
        d = E.detay(g, NOW); sc = d["scalp"]; json.dumps(d)
        self.assertTrue(sc["paper"]); self.assertIn("Pocket Option", sc["uyari"])
        self.assertEqual(len(sc["gostergeler"]["kutuphane"]), len(GOSTERGELER))
        kombo = [h for h in ((E.karne() or {}).get("kripton") or {}).get("kombo_hucreleri", []) if h.get("golge")]
        self.assertEqual(len(sc["stratejiler"]), (len(STRATEJILER) + len(TERS)) * len(TF_SN) + len(kombo))   # 7.4: gölgedeki kombinasyonlar
        self.assertEqual(sum(1 for x in sc["stratejiler"] if x["kaynak"] == "kombinasyon"), len(kombo))
        kr = sc["kripton"]; json.dumps(kr)
        self.assertEqual(len(kr["stratejiler"]), len(KRIPTON)); self.assertEqual(len(kr["gostergeler"]), 17)
        for x in kr["stratejiler"]:
            self.assertEqual([v["tf"] for v in x["vadeler"]], list(TF_SN)); self.assertTrue(x["gostergeler"]); self.assertTrue(x["videolar"])
        for x in kr["kombolar"]:
            self.assertTrue(x["ad"].startswith("Kombinasyon: ")); self.assertIn(x["durum"], ("onayli", "golgede", "elendi"))
        st = {(x["strateji"], x["tf"]): x for x in sc["stratejiler"]}
        self.assertEqual(st[("donus", 60)]["golge"]["n"], 101)                           # 100 tohum + 1 sonuçlanan (açık olan sayılmaz)
        self.assertEqual(sc["risk"]["kurallar"], M.RISK); self.assertEqual(len(sc["acik"]), 1); self.assertEqual(len(sc["gecmis"]), 1)
        x = sc["gecmis"][0]
        self.assertEqual((x["strateji"], x["tf"], x["yon_ad"], x["durum"], x["kullanilan"]), ("donus", 60, "YUKARI", "kazandi", ["bb", "rsi"]))
        self.assertIsInstance(x["gostergeler"], dict)
        self.assertIsNone(d["arsiv"])                                                    # 7.1 veritabanı verilmedi

    def test_durum_metni_gercek_karne(self):
        k = M.karne_yukle(); onay = [h for h in k["hucreler"] if h.get("onay")]
        g = O.grup_scalp(self.yol, NOW); sc = E.detay(g, NOW)["scalp"]
        self.assertEqual(sc["genel"]["onayli_hucre"], len(onay))
        if not onay: self.assertIn("Aktif işlem yok", sc["durum_metni"])

    def test_sunucu_durdur_baslat(self):
        env = mock.patch.dict(os.environ, dict(NEXORA_API_KEY="k", NEXORA_DB=os.path.join(self.d, "p.db"), UYELIK_DB=os.path.join(self.d, "u.db"),
                                               SCALP_DB=os.path.join(self.d, "yok.db"), SCALP_MASTER_DB=self.yol,
                                               HL_DB=os.path.join(self.d, "h.db"), BTC_V2_DB=os.path.join(self.d, "v.db"),
                                               SCALP_HAVUZ_DB=os.path.join(self.d, "yok_havuz.db")))
        env.start(); dizin = mock.patch("nexora.hesap.DIZIN", os.path.join(self.d, "hesap")); dizin.start()
        sys.modules.pop("server", None)
        try:
            import server
            with mock.patch("time.time", lambda: NOW):
                d = server._grup_detay("scalp")
                self.assertEqual((d["kod"], d["durum"]), ("scalp", "calisiyor")); self.assertIn("scalp", d); self.assertIsNone(d["arsiv"])
                self.assertFalse(any(k.startswith("_") for k in d)); json.dumps(d)
                r = server._grup_kontrol("scalp", True)
                self.assertEqual(r["durduruldu"], dict(scalp=True)); self.assertTrue(r["ok"])
                self.assertEqual(server._grup_detay("scalp")["durum"], "durduruldu")
                self.assertTrue(server._grup_kontrol("scalp", False)["ok"])
        finally:
            dizin.stop(); env.stop(); sys.modules.pop("server", None)


if __name__ == "__main__":
    unittest.main()
