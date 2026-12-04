"""Pocket Robot kuralının sanal ölçümü (7.1 · 04.12.2026, sahip isteği "evet ekle"). TAMAMEN PAPER: gerçek para yok,
hiçbir platforma (Pocket Option, Telegram botu) bağlanılmaz, emir gönderilmez.

Kaynak: sahibin paylaştığı Telegram "Pocket Robot" ekran kaydı. Kayıtta gözlenen kural:
  - Sinyal ("Bearish / Bullish setup"): RSI aşırı alım/satım, MACD kesişimi, fiyatın MA50 ve MA200'e göre konumu → yön.
  - Oturum: sinyal gelince AYNI YÖNDE 5 döngü; işlemler art arda açılır (bir işlemin kapanış fiyatı sonrakinin açılışı).
  - Döngü: 1 $ ile başlar; kaybedince tutar ×2,3 ("Smart Scaling" = martingale): 1 → 2,3 → 5,3 → 12,2 → 28 → 64,4 → 148 $.
    Kazanınca döngü biter; sonraki döngü yine 1 $ ile başlar.
  - Vade 5 sn; ödeme ≈ %92 (1 $ yatırıp kazanınca 1,92 $ dönüş). Videodaki bakiye 1.261 $.

Burada iki AYRI sanal hesap ölçülür (Scalping grubunun 100 $'lık hesabından bağımsız):
  r5   5 sn vade      r60   1 dk vade
Her biri 1.261 $ ile başlar. Fiyat: Hyperliquid orta fiyatı (BTC, ETH, SOL). Pocket Option'ın OTC fiyatı platformun kendi ürettiği
fiyattır ve dışarıdan alınamaz; bu yüzden parite birebir aynı değildir, KURAL aynıdır.
  - En çok 7 adım: 7. adım da kaybedilirse döngü kaybedilmiş sayılır (−261,2 $) ve oturum biter.
  - Berabere (fiyat aynı): tutar iade edilir, aynı adım tekrarlanır.
  - Kasa sıradaki adımı karşılayamazsa martingale kendi kuralını sürdüremez: bu BATMA sayılır. Batma sayacı artar ve ölçüm
    sürsün diye yeni tur yine 1.261 $ ile başlar. Tüm turların toplam K/Z'si ayrıca tutulur (sıfırlama kaybı gizlemez).
  - Vade fiyatı 30 sn içinde alınamazsa (kesinti) işlem iade edilir ve oturum kapanır (ölçüm bozulmasın).
  - Grup durdurulunca ya da SCALP=0 iken yeni işlem açılmaz; açık işlem vadesinde sonuçlanır ve oturum kapanır.
Sinyal yorumu (robot_sinyal): ekrandaki dört gösterge oylanır; en az 3'ü aynı yönü gösterince oturum açılır.

7.3: İKİ HESAP DA ARŞİVDE (ARSIV). 5 sn vade aktif işlem seçiminden çıkarıldı; Master Robot kuralları martingale'i, kayıptan sonra
tutar artırmayı ve sermaye sıfırlamayı yasaklar, bu yüzden 1 dk hesabı da yeni oturum açmaz. Açık kalan işlem kesin vadeyle
(KESINTI_SN) sonuçlanır, katlama adımı açılmaz, oturum kapanır. Geçmiş kayıtlar silinmez."""
import json, math, sqlite3, time

from nexora import scalp

HESAPLAR = (("r5", 5), ("r60", 60))
HESAP_AD = dict(r5="5 sn vade", r60="1 dk vade")
ODEME = 0.92
BAZ = 1.0
KAT = 2.3
MAKS_ADIM = 7
DONGU = 5
BASLANGIC = 1261.0
KESINTI_SN = 3                   # 7.3: vade fiyatı vadeden en çok 3 sn sonra okunmuş olmalı; değilse iade
ARSIV = True                     # 7.3: yeni oturum ve katlama adımı yok
EN_AZ_MUM = 201                  # MA200 + 1

SEMA = """
CREATE TABLE IF NOT EXISTS sr_hesap(kod TEXT PRIMARY KEY, nakit REAL, tur INTEGER, batma INTEGER, tur_ts REAL, oturum TEXT,
  oturum_no INTEGER DEFAULT 0, seri INTEGER DEFAULT 0, en_uzun_seri INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS sr_islem(id INTEGER PRIMARY KEY AUTOINCREMENT, hesap TEXT, tur INTEGER, oturum INTEGER, dongu INTEGER,
  adim INTEGER, ts REAL, coin TEXT, yon INTEGER, tutar REAL, giris_px REAL, vade_ts REAL, durum TEXT DEFAULT 'acik',
  cikis_px REAL, cikis_ts REAL, kz REAL, neden TEXT);
CREATE INDEX IF NOT EXISTS sr_islem_hesap ON sr_islem(hesap, durum);
CREATE TABLE IF NOT EXISTS sr_dongu(id INTEGER PRIMARY KEY AUTOINCREMENT, hesap TEXT, tur INTEGER, oturum INTEGER, ts REAL,
  bitis_ts REAL, coin TEXT, yon INTEGER, adim INTEGER, sonuc TEXT, kz REAL);
"""


def kademe(adim):
    """Adımın tutarı: 1 → 2,3 → 5,3 → 12,2 → 28 → 64,4 → 148 (videodaki gibi 0,1 $'a yuvarlanır)."""
    return round(BAZ * KAT ** (adim - 1), 1)


KADEMELER = [kademe(i) for i in range(1, MAKS_ADIM + 1)]


def dayanir(nakit):
    """Yeni döngüde art arda kaç kayba kasa yeter (en çok MAKS_ADIM)."""
    t = 0.0
    for i, k in enumerate(KADEMELER):
        t += k
        if t > nakit + 1e-9: return i
    return MAKS_ADIM


# ---------------------------------------------------------------- sinyal (saf)
def macd(x, a=12, b=26, s=9):
    ea, eb = scalp.ema(x, a), scalp.ema(x, b)
    if not eb: return None, None
    m = [ea[i + (b - a)] - eb[i] for i in range(len(eb))]
    sg = scalp.ema(m, s)
    return (m[-1], sg[-1]) if sg else (None, None)


def robot_sinyal(k):
    """Kapanmış 1 dk kapanışlarından (eskiden yeniye) Pocket Robot yönü: (yon ±1 / 0, oylar).
    Oylar: RSI 14 > 70 aşağı / < 30 yukarı; MACD (12, 26, 9) sinyalin altında aşağı / üstünde yukarı;
    fiyat MA50'nin altında aşağı / üstünde yukarı; fiyat MA200'ün altında aşağı / üstünde yukarı. En az 3 oy aynı yöndeyse sinyal."""
    if len(k) < EN_AZ_MUM: return 0, None
    son = k[-1]
    r = scalp.rsi(k, 14)
    m, sg = macd(k)
    ma50, ma200 = sum(k[-50:]) / 50, sum(k[-200:]) / 200
    def isaret(x): return (x > 0) - (x < 0)
    oy = dict(rsi=-1 if r is not None and r > 70 else 1 if r is not None and r < 30 else 0,
              macd=0 if m is None else isaret(m - sg), ma50=isaret(son - ma50), ma200=isaret(son - ma200))
    asagi, yukari = sum(1 for v in oy.values() if v < 0), sum(1 for v in oy.values() if v > 0)
    yon = -1 if asagi >= 3 else 1 if yukari >= 3 else 0
    return yon, dict(oy, rsi_deger=None if r is None else round(r, 1))


# ---------------------------------------------------------------- hesaplar (paper)
class Robot:
    def __init__(self, db, saat=time.time):
        self.db, self.saat = db, saat
        self.db.row_factory = sqlite3.Row
        self.db.executescript(scalp.SEMA + SEMA)
        for kod, _ in HESAPLAR:
            self.db.execute("INSERT OR IGNORE INTO sr_hesap(kod, nakit, tur, batma, tur_ts) VALUES(?,?,1,0,?)", (kod, BASLANGIC, saat()))
        self.db.commit()

    # -- yardımcılar
    def hesap(self, kod):
        return dict(self.db.execute("SELECT * FROM sr_hesap WHERE kod=?", (kod,)).fetchone())

    def _yaz(self, kod, **alan):
        self.db.execute(f"UPDATE sr_hesap SET {', '.join(f'{k}=?' for k in alan)} WHERE kod=?", (*alan.values(), kod))

    def oturum(self, kod):
        o = self.hesap(kod)["oturum"]
        return json.loads(o) if o else None

    def _oturum_yaz(self, kod, o):
        self._yaz(kod, oturum=None if o is None else json.dumps(o))

    def acik_islem(self, kod):
        return self.db.execute("SELECT * FROM sr_islem WHERE hesap=? AND durum='acik'", (kod,)).fetchone()

    def _izinli(self):
        if ARSIV: return False
        r = self.db.execute("SELECT v FROM sc_durum WHERE k='durduruldu'").fetchone()
        return scalp.acik_mi() and not (r and r[0])

    def aktif(self):
        """Herhangi bir hesapta süren oturum var mı (servis bu sırada saniyede bir fiyat okur)."""
        return self.db.execute("SELECT 1 FROM sr_hesap WHERE oturum IS NOT NULL").fetchone() is not None

    # -- işleyiş
    def basla(self, kod, coin, yon, fiyat, now=None):
        """Boştaki hesapta yeni oturum açar ve ilk işlemi (1 $) açar. Dönüş: True/False."""
        now = now or self.saat()
        if yon not in (1, -1) or not fiyat or fiyat <= 0 or not self._izinli(): return False
        if self.oturum(kod) is not None or self.acik_islem(kod) is not None: return False
        no = (self.hesap(kod)["oturum_no"] or 0) + 1
        o = dict(no=no, coin=coin, yon=yon, dongu=0, adim=1, dongu_ts=now, dongu_kz=0.0, ts=now)
        self._yaz(kod, oturum_no=no)
        ok = self._ac(kod, o, fiyat, now)
        self.db.commit()
        return ok

    def basla_hepsi(self, coin, yon, fiyat, now=None):
        return sum(1 for kod, _ in HESAPLAR if self.basla(kod, coin, yon, fiyat, now))

    def _ac(self, kod, o, fiyat, now):
        h = self.hesap(kod); sure = dict(HESAPLAR)[kod]
        tutar = kademe(o["adim"])
        if tutar > h["nakit"] + 1e-9:                                   # martingale sürdürülemiyor → BATMA
            self._dongu_bitir(kod, h, o, "kasa", now)
            self._yaz(kod, nakit=BASLANGIC, tur=h["tur"] + 1, batma=h["batma"] + 1, tur_ts=now, oturum=None)
            return False
        self.db.execute("""INSERT INTO sr_islem(hesap, tur, oturum, dongu, adim, ts, coin, yon, tutar, giris_px, vade_ts)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (kod, h["tur"], o["no"], o["dongu"] + 1, o["adim"], now, o["coin"], o["yon"],
                                                             tutar, fiyat, now + sure))
        self._yaz(kod, nakit=h["nakit"] - tutar)
        self._oturum_yaz(kod, o)
        return True

    def _dongu_bitir(self, kod, h, o, sonuc_, now):
        self.db.execute("INSERT INTO sr_dongu(hesap, tur, oturum, ts, bitis_ts, coin, yon, adim, sonuc, kz) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (kod, h["tur"], o["no"], o["dongu_ts"], now, o["coin"], o["yon"], o["adim"], sonuc_, round(o["dongu_kz"], 6)))

    def adim(self, fiyatlar, now=None):
        """Vadesi dolan işlemi sonuçlandırır ve kurala göre sıradakini aynı anda açar. Dönüş: sonuçlanan işlem sayısı."""
        now = now or self.saat(); n = 0
        for kod, _ in HESAPLAR:
            r = self.acik_islem(kod)
            if r is None:
                if self.oturum(kod) is not None and not self._izinli(): self._oturum_yaz(kod, None)
                continue
            if now < r["vade_ts"]: continue
            px = fiyatlar.get(r["coin"])
            gec = now - r["vade_ts"] > KESINTI_SN
            if not px and not gec: continue
            h = self.hesap(kod); o = self.oturum(kod) or dict(no=r["oturum"], coin=r["coin"], yon=r["yon"], dongu=0, adim=r["adim"],
                                                               dongu_ts=r["ts"], dongu_kz=0.0, ts=r["ts"])
            if gec:                                                       # kesinti: iade, oturum kapanır
                self.db.execute("UPDATE sr_islem SET durum='berabere', cikis_px=?, cikis_ts=?, kz=0, neden=? WHERE id=?",
                                (px, now, "vade fiyatı alınamadı (kesinti): iade", r["id"]))
                self._yaz(kod, nakit=h["nakit"] + r["tutar"]); self._dongu_bitir(kod, h, o, "kesinti", now)
                self._oturum_yaz(kod, None); n += 1; continue
            d, kz, iade = scalp.sonuc(r["yon"], r["giris_px"], px, r["tutar"], ODEME)
            self.db.execute("UPDATE sr_islem SET durum=?, cikis_px=?, cikis_ts=?, kz=? WHERE id=?", (d, px, now, kz, r["id"]))
            nakit = h["nakit"] + iade; n += 1
            seri = h["seri"] + 1 if d == "kaybetti" else 0 if d == "kazandi" else h["seri"]
            self._yaz(kod, nakit=nakit, seri=seri, en_uzun_seri=max(h["en_uzun_seri"], seri))
            h = self.hesap(kod)
            o["dongu_kz"] += kz
            devam = True
            if d == "kazandi":
                self._dongu_bitir(kod, h, o, "kazandi", now)
                o.update(dongu=o["dongu"] + 1, adim=1, dongu_ts=now, dongu_kz=0.0)
                if o["dongu"] >= DONGU: devam = False                       # oturum tamamlandı
            elif d == "kaybetti":
                if o["adim"] >= MAKS_ADIM:
                    self._dongu_bitir(kod, h, o, "kaybetti", now); devam = False
                else:
                    o["adim"] += 1
            if devam and self._izinli():
                self._ac(kod, o, px, now)                                    # art arda: kapanış fiyatı yeni açılış
            else:
                if devam and o["adim"] > 1: self._dongu_bitir(kod, h, o, "durduruldu", now)
                self._oturum_yaz(kod, None)
        if n: self.db.commit()
        return n


# ---------------------------------------------------------------- özet (uygulama ve rapor)
def _seyrek(noktalar, en_cok=120):
    if len(noktalar) <= en_cok: return noktalar
    adim = len(noktalar) / en_cok
    return [noktalar[int(i * adim)] for i in range(en_cok)] + [noktalar[-1]]


def ozet(c, now=None):
    """Hesap başına ölçüm. c: sqlite bağlantısı (salt okunur olabilir). Tablo yoksa []."""
    now = now or time.time()
    try:
        hesaplar = {r[0]: r for r in c.execute("SELECT kod, nakit, tur, batma, tur_ts, oturum, seri, en_uzun_seri FROM sr_hesap")}
    except sqlite3.OperationalError:
        return []
    p0 = 1.0 / (1.0 + ODEME); out = []
    for kod, sure in HESAPLAR:
        h = hesaplar.get(kod)
        if h is None: continue
        _, nakit, tur, batma, tur_ts, oturum, seri, en_uzun = h
        say = dict(c.execute("SELECT durum, COUNT(*) FROM sr_islem WHERE hesap=? GROUP BY durum", (kod,)).fetchall())
        kaz, kay = say.get("kazandi", 0), say.get("kaybetti", 0); n = kaz + kay
        acik = c.execute("SELECT tutar, coin, yon, adim, vade_ts FROM sr_islem WHERE hesap=? AND durum='acik'", (kod,)).fetchone()
        toplam_kz = c.execute("SELECT COALESCE(SUM(kz), 0) FROM sr_islem WHERE hesap=? AND durum!='acik'", (kod,)).fetchone()[0]
        egri = [[round(t), round(v, 2)] for t, v in c.execute(
            "SELECT cikis_ts, SUM(kz) OVER (ORDER BY id) FROM sr_islem WHERE hesap=? AND durum!='acik' ORDER BY id", (kod,))]
        dongu = c.execute("SELECT sonuc, adim, kz FROM sr_dongu WHERE hesap=?", (kod,)).fetchall()
        dag = {str(i): 0 for i in range(1, MAKS_ADIM + 1)}
        for s, a, _ in dongu:
            if s == "kazandi": dag[str(a)] = dag.get(str(a), 0) + 1
        dsay = {s: sum(1 for x in dongu if x[0] == s) for s in ("kazandi", "kaybetti", "kasa", "durduruldu", "kesinti")}
        kazanc = [x[2] for x in dongu if x[0] == "kazandi"]
        o = json.loads(oturum) if oturum else None
        z = (kaz / n - p0) / math.sqrt(p0 * (1 - p0) / n) if n else None
        out.append(dict(
            kod=kod, ad=HESAP_AD[kod], vade_sn=sure, baslangic=BASLANGIC, nakit=round(nakit, 2),
            deger=round(nakit + (acik[0] if acik else 0.0), 2), tur=tur, batma=batma, tur_ts=tur_ts,
            tur_kz=round(nakit + (acik[0] if acik else 0.0) - BASLANGIC, 2), toplam_kz=round(toplam_kz, 2),
            islem=n, kazanan=kaz, berabere=say.get("berabere", 0), oran_pct=round(100 * kaz / n, 1) if n else None,
            basabas_pct=round(100 * p0, 2), z=None if z is None else round(z, 2),
            dongu_kazanilan=dsay["kazandi"], dongu_kaybedilen=dsay["kaybetti"], dongu_kasa=dsay["kasa"],
            dongu_dagilim=dag, ort_dongu_kazanc=round(sum(kazanc) / len(kazanc), 2) if kazanc else None,
            en_buyuk_dongu_kaybi=round(min((x[2] for x in dongu), default=0.0), 2) if dongu else None,
            seri=seri, en_uzun_seri=en_uzun, dayanir=dayanir(nakit + (acik[0] if acik else 0.0)),
            oturum=None if o is None else dict(coin=o["coin"], yon="YUKARI" if o["yon"] > 0 else "AŞAĞI", dongu=o["dongu"] + 1,
                                               dongu_toplam=DONGU, adim=o["adim"], tutar=kademe(o["adim"]),
                                               vade_ts=acik[4] if acik else None),
            egri=_seyrek(egri)))
    return out


KURALLAR = dict(odeme_pct=round(100 * ODEME), kat=KAT, maks_adim=MAKS_ADIM, dongu=DONGU, baz=BAZ, baslangic=BASLANGIC,
                kademeler=KADEMELER, tam_dongu_kaybi=round(sum(KADEMELER), 1), basabas_pct=round(100 / (1 + ODEME), 2))
