"""Hyperliquid Trader DNA (5.37 · 01.12.2026, sahip onayı). SALT OKUNUR: herkese açık info API, işlem yok, anahtar yok.

Eski yöntem bir trader'ı ancak bizim ileriye dönük 30 ölçümümüz biriktikten sonra 'uygun' sayıyordu; 9 günde hiç uygun trader
çıkmadı. DNA, trader'ın son 90 günlük dolumlarını hemen okur, kapanan pozisyonlarını (sıfırdan açılıp sıfıra dönen bölümler)
yeniden kurar ve 0–100 arası bir puan verir:
  kâr faktörü (25) · kazanma oranı (10) · aylık tutarlılık (15) · en büyük düşüş (20) · örnek büyüklüğü (10)
  · gecikme dayanımı (10) · net kârda olmak (10); tek coin yoğunluğu ve yüksek kaldıraç puan düşürür.
Kesin eleme (puandan bağımsız 'kopyalanamaz'): 20'den az kapanan işlem, medyan tutma < 10 dk, günde 200+ dolum, net zarar.
Karar: puan ≥ 70 'kopyalanabilir', ≥ 55 'izle', altı 'zayif'.

Gecikme dayanımı TAHMİNDİR: ortalama işlem getirisinin, bizim ödeyeceğimiz gecikme + taker maliyetinden (iki taraf) sonra
ne kadarının kaldığı. Gecikme maliyeti canlı ölçümden (hl_sinyal: kaynak fiyatı → gördüğümüz an) alınır; yoksa varsayılan.
Getiriler kaldıraçsızdır (pozisyonun en büyük büyüklüğüne göre). Trader'ın geçmiş kaldıracı dolumlardan okunamaz; yalnızca
şu anki açık pozisyonlarının kaldıracı bilinir."""
import json, math, os, sqlite3, time

from nexora import hl

GECMIS_GUN = 90
EN_FAZLA_SAYFA = 6                # 6 × 2000 dolum
EN_AZ_ISLEM = 20
EN_AZ_TUTMA_DK = 10.0
YUKSEK_FREKANS = 200              # günde dolum
YENILE_GUN = 7
KOPYALANABILIR, IZLE = 70, 55
GECIKME_PCT = 0.05                # tek taraf varsayılan gecikme maliyeti (%)
ESIK = 1e-9

SEMA = """CREATE TABLE IF NOT EXISTS hl_dna(wallet TEXT PRIMARY KEY, ts REAL, puan INTEGER, karar TEXT, stil TEXT, ozet TEXT,
  gerekce TEXT, hata TEXT);"""


def kur(db):
    db.executescript(SEMA)


def dolumlar(ist, wallet, now, gun=GECMIS_GUN, sayfa=EN_FAZLA_SAYFA):
    """Son `gun` günün vadeli dolumları (sayfalı; tekrarlar ayıklanır), zamana göre sıralı."""
    bas = int((now - gun * 86400) * 1000); gorulen, out = set(), []
    for _ in range(sayfa):
        parca = ist.dolumlar(wallet, bas) or []
        yeni = 0
        for d in parca:
            tid = str(d.get("tid") or (str(d.get("hash", "")) + str(d.get("time"))))
            if tid in gorulen: continue
            gorulen.add(tid); out.append(d); yeni += 1
        if len(parca) < 2000 or not yeni: break
        bas = max(int(d.get("time", 0)) for d in parca) + 1
    return sorted(out, key=lambda d: (d.get("time", 0), str(d.get("tid"))))


def _f(v, var=0.0):
    try: return float(v)
    except (TypeError, ValueError): return var


def bolumler(fills):
    """Kapanan ve açık pozisyon bölümleri. Pencereden önce açılmış pozisyonlar (ilk dolumda startPosition ≠ 0) ölçülmez."""
    acik, out = {}, []
    for d in sorted(fills, key=lambda x: (x.get("time", 0), str(x.get("tid")))):
        coin = d.get("coin") or ""
        if not coin or coin.startswith("@") or "/" in coin: continue
        try:
            bas = float(d["startPosition"]); sz = float(d["sz"]) * (1 if d.get("side") == "B" else -1); px = float(d["px"])
        except (KeyError, TypeError, ValueError):
            continue
        yeni, ts = bas + sz, d.get("time", 0) / 1000
        b = acik.get(coin)
        if b is None:
            if abs(bas) <= ESIK and abs(yeni) > ESIK:
                acik[coin] = dict(coin=coin, yon=1 if yeni > 0 else -1, giris_ts=ts, adet=abs(yeni), deger=abs(yeni) * px,
                                  en_buyuk=abs(yeni), pnl=_f(d.get("closedPnl")), ucret=_f(d.get("fee")), cikis_ts=None)
            continue
        b["pnl"] += _f(d.get("closedPnl")); b["ucret"] += _f(d.get("fee"))
        if abs(yeni) > abs(bas) and (yeni > 0) == (b["yon"] > 0):               # büyütme: ortalama giriş fiyatı
            b["adet"] += abs(sz); b["deger"] += abs(sz) * px
        b["en_buyuk"] = max(b["en_buyuk"], abs(yeni)) if (yeni > 0) == (b["yon"] > 0) else b["en_buyuk"]
        if abs(yeni) <= ESIK or (yeni > 0) != (b["yon"] > 0):
            b["cikis_ts"] = ts; out.append(b); del acik[coin]
            if abs(yeni) > ESIK:                                                 # yön değişti: yeni bölüm
                acik[coin] = dict(coin=coin, yon=1 if yeni > 0 else -1, giris_ts=ts, adet=abs(yeni), deger=abs(yeni) * px,
                                  en_buyuk=abs(yeni), pnl=0.0, ucret=0.0, cikis_ts=None)
    for b in out + list(acik.values()):
        ort_px = b["deger"] / b["adet"] if b["adet"] else 0.0
        b["notional"] = b["en_buyuk"] * ort_px
        b["net"] = b["pnl"] - b["ucret"]
        b["getiri_pct"] = b["net"] / b["notional"] * 100 if b["notional"] > 0 else 0.0
    return out, list(acik.values())


def _md(v):
    v = sorted(v); n = len(v)
    return None if not n else (v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2)


def _kis(x, a, b):
    return max(a, min(b, x))


def analiz(fills, now, hesap_degeri=None, kaldirac=None, gecikme_pct=GECIKME_PCT, gun=GECMIS_GUN):
    """Saf fonksiyon: dolumlardan DNA. Dönüş: dict(puan, karar, stil, ozet, gerekce, rozetler, uyarilar)."""
    kap, acik = bolumler(fills)
    kap = [b for b in kap if b["cikis_ts"] >= now - gun * 86400]
    n = len(kap)
    zaman = [d.get("time", 0) for d in fills]
    sure_gun = max(1.0, (max(zaman) - min(zaman)) / 86_400_000 if len(zaman) > 1 else 1.0)
    dolum_gun = len(fills) / sure_gun
    if n == 0:
        return dict(puan=0, karar="kopyalanamaz", stil="—", gerekce="son 90 günde kapanmış işlem yok", rozetler=[], uyarilar=[],
                    ozet=dict(n=0, acik=len(acik), dolum_gun=round(dolum_gun, 1)))
    net = [b["net"] for b in kap]
    kar, zarar = sum(x for x in net if x > 0), -sum(x for x in net if x < 0)
    pf = (kar / zarar) if zarar > 0 else (5.0 if kar > 0 else 0.0)
    kazanma = sum(x > 0 for x in net) / n
    tutma_dk = _md([(b["cikis_ts"] - b["giris_ts"]) / 60 for b in kap])
    ort_getiri = sum(b["getiri_pct"] for b in kap) / n
    toplam = sum(net)
    aylar = {}
    for b in kap: aylar.setdefault(time.strftime("%Y-%m", time.gmtime(b["cikis_ts"])), []).append(b["net"])
    arti_ay = sum(1 for v in aylar.values() if sum(v) > 0)
    taban = (hesap_degeri - toplam) if hesap_degeri and hesap_degeri - toplam > 0 else max(1.0, (_md([b["notional"] for b in kap]) or 1) * 2)
    deger, tepe, dd = taban, taban, 0.0
    for b in sorted(kap, key=lambda b: b["cikis_ts"]):
        deger += b["net"]; tepe = max(tepe, deger); dd = min(dd, deger / tepe - 1 if tepe > 0 else 0)
    coin_say = {}
    for b in kap: coin_say[b["coin"]] = coin_say.get(b["coin"], 0) + 1
    tek_coin, tek_pay = max(coin_say.items(), key=lambda x: x[1]); tek_pay /= n
    maliyet = 2 * (gecikme_pct + hl.TAKER_PCT)
    korunan = _kis((ort_getiri - maliyet) / ort_getiri, 0.0, 1.0) if ort_getiri > 0 else 0.0

    s = (_kis((pf - 1) / 1.5, 0, 1) * 25 + _kis((kazanma - 0.40) / 0.25, 0, 1) * 10
         + (arti_ay / len(aylar) * 15 if len(aylar) >= 2 else 0) + _kis(1 + dd / 0.30, 0, 1) * 20
         + _kis(n / 100, 0, 1) * 10 + korunan * 10 + (10 if toplam > 0 else 0))
    uyarilar = []
    if tek_pay > 0.4: uyarilar.append(f"Tek coin %{round(100 * tek_pay)} ({tek_coin})")
    if tek_pay > 0.6: s -= 5
    if kaldirac and kaldirac > 10:
        uyarilar.append(f"Yüksek kaldıraç {kaldirac:.0f}x"); s -= 10
    puan = int(round(_kis(s, 0, 100)))

    eleme = []
    if n < EN_AZ_ISLEM: eleme.append(f"yetersiz geçmiş ({n} < {EN_AZ_ISLEM} kapanan işlem)")
    if tutma_dk is not None and tutma_dk < EN_AZ_TUTMA_DK: eleme.append(f"çok hızlı (medyan tutma {tutma_dk:.0f} dk)")
    if dolum_gun > YUKSEK_FREKANS: eleme.append(f"yüksek frekans (günde {dolum_gun:.0f} dolum)")
    if toplam <= 0: eleme.append("90 günde net zararda")
    karar = "kopyalanamaz" if eleme else ("kopyalanabilir" if puan >= KOPYALANABILIR else "izle" if puan >= IZLE else "zayif")
    stil = "Scalp" if tutma_dk < 30 else ("Gün içi" if tutma_dk < 240 else "Swing")
    rozetler = []
    if len(aylar) >= 3 and arti_ay / len(aylar) >= 0.8: rozetler.append("Tutarlı")
    if kaldirac and kaldirac <= 5: rozetler.append("Düşük kaldıraç")
    if tutma_dk >= 60: rozetler.append("Kopyalanabilir hız")
    if pf >= 2: rozetler.append("Güçlü kâr faktörü")
    coinler = [c for c, _ in sorted(coin_say.items(), key=lambda x: -x[1])[:3]]
    ozet = dict(n=n, acik=len(acik), kazanma_pct=round(100 * kazanma, 1), kar_faktoru=round(min(pf, 99.0), 2),
                tutma_dk=round(tutma_dk, 1), ort_getiri_pct=round(ort_getiri, 3), net_usd=round(toplam, 2),
                dusus_pct=round(dd * 100, 1), arti_ay=arti_ay, ay=len(aylar), tek_coin_pct=round(100 * tek_pay),
                korunan_pct=round(100 * korunan), dolum_gun=round(dolum_gun, 1), kaldirac=kaldirac,
                hesap_degeri=None if hesap_degeri is None else round(hesap_degeri), coinler=coinler,
                gecikme_pct=round(gecikme_pct, 4))
    gerekce = "; ".join(eleme) if eleme else (f"puan {puan}: kâr faktörü {ozet['kar_faktoru']}, kazanma %{ozet['kazanma_pct']}, "
                                              f"düşüş %{ozet['dusus_pct']}, {arti_ay}/{len(aylar)} ay artı")
    return dict(puan=puan, karar=karar, stil=stil, ozet=ozet, gerekce=gerekce, rozetler=rozetler, uyarilar=uyarilar)


def canli_gecikme(db, gun=30, now=None):
    """Canlı ölçülen tek taraf gecikme maliyeti medyanı (%, mutlak). Yeterli ölçüm (≥ 20) yoksa None."""
    now = now or time.time()
    try:
        v = [abs(r[0] * (r[1] / r[2] - 1) * 100) for r in db.execute(
            "SELECT yon, giris_px, kaynak_px FROM hl_sinyal WHERE kaynak_px > 0 AND giris_ts >= ?", (now - gun * 86400,))]
    except sqlite3.OperationalError:
        return None
    return _md(v) if len(v) >= 20 else None


def hesap_bilgisi(ist, wallet):
    """(hesap değeri $, şu anki pozisyonların en yüksek kaldıracı) — alınamazsa (None, None)."""
    try:
        r = ist.info({"type": "clearinghouseState", "user": wallet}) or {}
    except Exception:
        return None, None
    hd = _f((r.get("marginSummary") or {}).get("accountValue"), None)
    kl = [_f(((a.get("position") or {}).get("leverage") or {}).get("value"), None) for a in r.get("assetPositions") or []]
    kl = [k for k in kl if k]
    return hd, (max(kl) if kl else None)


class Dna:
    def __init__(self, db, ist=None, saat=time.time):
        self.db, self.ist, self.saat = db, ist or hl.Istemci(), saat
        kur(db)

    def analiz_et(self, wallet, now=None):
        now = now or self.saat(); wallet = wallet.lower()
        try:
            f = dolumlar(self.ist, wallet, now)
            hd, kl = hesap_bilgisi(self.ist, wallet)
            r = analiz(f, now, hd, kl, canli_gecikme(self.db, now=now) or GECIKME_PCT)
            self.db.execute("INSERT OR REPLACE INTO hl_dna VALUES(?,?,?,?,?,?,?,NULL)",
                            (wallet, now, r["puan"], r["karar"], r["stil"],
                             json.dumps(dict(r["ozet"], rozetler=r["rozetler"], uyarilar=r["uyarilar"]), ensure_ascii=False), r["gerekce"]))
        except Exception as e:
            r = None
            self.db.execute("INSERT OR REPLACE INTO hl_dna(wallet, ts, puan, karar, hata) VALUES(?,?,NULL,'hata',?)",
                            (wallet, now, f"{type(e).__name__}: {str(e)[:120]}"))
        self.db.commit()
        return r

    def tara(self, adaylar, limit=150, now=None):
        """Son YENILE_GUN günde analiz edilmemiş adayları (sırayla) en fazla `limit` tane analiz eder. Dönüş: analiz sayısı."""
        now = now or self.saat(); n = 0
        taze = {r[0] for r in self.db.execute("SELECT wallet FROM hl_dna WHERE ts >= ? AND karar != 'hata'", (now - YENILE_GUN * 86400,))}
        for w in dict.fromkeys(a.lower() for a in adaylar if a and a.lower().startswith("0x")):
            if n >= limit: break
            if w in taze: continue
            self.analiz_et(w, now); n += 1
        return n


def satir(r):
    """hl_dna satırı -> API sözlüğü."""
    d = dict(wallet=r["wallet"], ts=r["ts"], puan=r["puan"], karar=r["karar"], stil=r["stil"], gerekce=r["gerekce"], hata=r["hata"])
    try: d.update(json.loads(r["ozet"] or "{}"))
    except ValueError: pass
    return d


def liste(db, n=20, karar=None):
    try:
        q = "SELECT * FROM hl_dna WHERE puan IS NOT NULL" + (" AND karar=?" if karar else "") + " ORDER BY puan DESC, ts DESC LIMIT ?"
        return [satir(r) for r in db.execute(q, ((karar, n) if karar else (n,)))]
    except sqlite3.OperationalError:
        return []
