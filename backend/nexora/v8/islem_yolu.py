"""Kapanış (ek görev 5): BTC ve Hyperliquid v8 İŞLEM YOLU — ortak portföy kapısına güvenli bağlantı.

Bu yol EMİR GÖNDERMEZ ve bağlı PAPER motoru çağırmaz: v8 kararı yalnız şu koşulların HEPSİ sağlanırsa portföy kapısında sanal
pozisyon (niyet) olarak rezerve + açılır, karar vadesi kapanınca gerçekleşen getiriyle kapatılır. Böylece BTC / HL v8 riski,
Scalping v8 ile aynı atomik kapıdan (grup / toplam / korelasyon / günlük zarar / mükerrer / kill switch) geçer.

Kapılar (sıra önemli; ilk başarısız olan neden yazılır):
  1. model v2 (8.0.2) ve artefakt hash'i karnedeki v8 hash'iyle aynı;
  2. model bağımsız aile şartını sağlıyor (veri güdümlü aile + Meff ≥ 10, ya da taksonomi);
  3. karne hücresi 'onay';
  4. LAB ve GÖLGE ürün sözleşmesi eşit (değilse gölge teyit sayılmaz → işlem yok);
  5. manuel onay kaydı (v8_onay:<model_hash>, kim);
  6. portföy kapısı izni (atomik rezervasyon).
Bugünkü karne ve sözleşmelerle 1–4 sağlanmaz: yol KAPALIDIR ve nedenini kaydeder. Model aktivasyonu yapılmaz.
"""
import json, time

from nexora.v8 import sozlesme as SOZ

SEMA = """CREATE TABLE IF NOT EXISTS v8_giris(anahtar TEXT PRIMARY KEY, grup TEXT, tf INTEGER, coin TEXT, yon INTEGER, tutar REAL,
  izin INTEGER, neden TEXT, model_hash TEXT, ts REAL, kapandi INTEGER DEFAULT 0, kz REAL);"""


def onay_kaydi(db, model_hash, kim, now=None):
    if not kim: raise ValueError("manuel onay için kim gerekli")
    db.execute("CREATE TABLE IF NOT EXISTS hv_durum(k TEXT PRIMARY KEY, v TEXT)")
    db.execute("INSERT OR REPLACE INTO hv_durum VALUES(?,?)", (f"v8_onay:{model_hash}", json.dumps(dict(kim=kim, ts=now or time.time()))))
    db.commit()


def _onay(db, mh):
    try: r = db.execute("SELECT v FROM hv_durum WHERE k=?", (f"v8_onay:{mh}",)).fetchone()
    except Exception: return None
    return json.loads(r[0]) if r else None


def izin(db, grup, model, hucre):
    """Dönüş: (izin, neden). Portföy kapısından ÖNCEKİ v8 kapıları."""
    if model is None: return False, "model yok"
    if getattr(model, "kural", "v1") != "v2": return False, "8.0.1 modeli: v8 işlem yolu yok"
    v8 = (hucre or {}).get("v8") or {}
    if not v8.get("model_hash") or v8["model_hash"] != model.hash: return False, "karne v8 hash'i yüklü modelle aynı değil / yok"
    if not getattr(model, "aile_yeterli", False): return False, "bağımsız aile şartı sağlanmadı"
    if (hucre or {}).get("durum") != "onay": return False, f"karne hücresi onaylı değil ({(hucre or {}).get('durum')})"
    lab, golge = SOZ.LAB_SOZLESMESI[grup], SOZ.GOLGE_SOZLESMESI[grup]
    if SOZ.farklar(lab, golge): return False, f"LAB ({lab.kod}) ≠ GÖLGE ({golge.kod}) ürün sözleşmesi: teyit yok"
    if not _onay(db, model.hash): return False, f"manuel onay yok (model {model.hash})"
    return True, None


def giris(db, portfoy, grup, tf, coin, yon, tutar, anahtar, model, hucre, now):
    """v8 girişi: kapılar → portföy rezervasyonu → açık. Her deneme v8_giris tablosuna yazılır (kanıt). Dönüş: (izin, neden)."""
    db.executescript(SEMA)
    if not yon: return False, "yön yok"
    ok, neden = izin(db, grup, model, hucre)
    if ok:
        if portfoy is None: ok, neden = False, "portföy kapısı yapılandırılmadı (V8_PORTFOY_DB): giriş yok"
        else:
            ok, neden = portfoy.rezerve(anahtar, grup, coin, yon, tutar, param_hash=model.hash)
            if ok: portfoy.onayla(anahtar)
    db.execute("INSERT OR IGNORE INTO v8_giris(anahtar, grup, tf, coin, yon, tutar, izin, neden, model_hash, ts) VALUES(?,?,?,?,?,?,?,?,?,?)",
               (anahtar, grup, tf, coin, int(yon), float(tutar), int(ok), neden, getattr(model, "hash", None), now))
    return ok, neden


def kapat(db, portfoy, anahtar, getiri_pct):
    """Vade sonu: açık v8 sanal pozisyonu gerçekleşen getiriyle kapatır (maliyet sözleşmesi çağıranın getirisindedir)."""
    db.executescript(SEMA)
    r = db.execute("SELECT yon, tutar, izin, kapandi FROM v8_giris WHERE anahtar=?", (anahtar,)).fetchone()
    if not r or not r[2] or r[3]: return False
    kz = float(r[1]) * float(r[0]) * float(getiri_pct) / 100.0
    if portfoy is not None: portfoy.kapat(anahtar, kz)
    db.execute("UPDATE v8_giris SET kapandi=1, kz=? WHERE anahtar=?", (kz, anahtar))
    return True
