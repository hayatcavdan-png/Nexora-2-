"""Hyperliquid gölge yarış ve kadro (5.37 · 01.12.2026, sahip onayı). İŞLEM YOK: yalnızca ölçüm ve paper kopya kararı.

Gölge yarış: takip edilen her trader'a sanal 100 $ verilir. Trader'ın her pozisyonu (hl_sinyal ölçümü: bizim gördüğümüz an,
ücret ve fonlama dahil NET getiri) aynı kuralla kopyalanmış sayılır: teminat = varlığın TEMINAT_PAY'ı, kaldıraç hl_paper ile
aynı (3x), kayıp teminatla sınırlı. Açık pozisyonlar şu anki fiyatla değerlenir (zararı açık tutan iyi görünmez).
Not: yarış pozisyonları sırayla bileşik sayar; aynı anda açık pozisyonların teminat yarışı yok sayılır (yaklaşım).

Kadro (durum makinesi):
  deneniyor  DNA ≥ 70 ve karar 'kopyalanabilir' olan trader takibe alınır, gölgede ölçülür.
  kopya      deneniyor + gölgede ≥ 10 kapanan işlem, yarış getirisi > 0 ve düşüş %8'den küçük. hl_paper YALNIZCA bunları kopyalar.
  elendi     gölge düşüşü %12'yi aşarsa ya da DNA 55'in altına inerse. 14 gün sonra DNA yine ≥ 70 ise yeniden denenir.
Her durum değişikliği hl_kadro_gecmis'e yazılır."""
import sqlite3, time

from nexora import hl_dna

PENCERE_GUN = 14
TEMINAT_PAY = 0.20
KALDIRAC = 3.0
TERFI_PUAN, TERFI_ISLEM, TERFI_DUSUS = 70, 10, 8.0
ELE_DUSUS, ELE_PUAN = 12.0, 55
BEKLEME_GUN = 14

SEMA = """CREATE TABLE IF NOT EXISTS hl_kadro(wallet TEXT PRIMARY KEY, durum TEXT, ts REAL, neden TEXT);
CREATE TABLE IF NOT EXISTS hl_kadro_gecmis(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, wallet TEXT, eski TEXT, yeni TEXT, neden TEXT);"""


def kur(db):
    db.executescript(SEMA); hl_dna.kur(db)


def _getiri(r):
    g = r["getiri_net_pct"] if r["getiri_net_pct"] is not None else r["getiri_pct"]
    return 0.0 if g is None else g


def yaris(db, now=None, gun=PENCERE_GUN):
    """{wallet: dict(n, acik, getiri_pct, dusus_pct)} — son `gun` günde açılan ölçümlerden sanal 100 $ hesap."""
    now = now or time.time()
    try:
        rows = db.execute("""SELECT wallet, durum, giris_ts, cikis_ts, getiri_pct, getiri_net_pct, anlik_pct FROM hl_sinyal
                             WHERE giris_ts >= ? ORDER BY COALESCE(cikis_ts, giris_ts)""", (now - gun * 86400,)).fetchall()
    except sqlite3.OperationalError:
        return {}
    w_ = TEMINAT_PAY
    out = {}
    for r in rows:
        m = out.setdefault(r["wallet"], dict(deger=100.0, tepe=100.0, dusus=0.0, n=0, acik=0, acik_pct=0.0))
        if r["durum"] == "kapandi" and r["getiri_pct"] is not None:
            m["deger"] *= 1 + w_ * max(_getiri(r) * KALDIRAC, -100.0) / 100
            m["n"] += 1; m["tepe"] = max(m["tepe"], m["deger"]); m["dusus"] = min(m["dusus"], m["deger"] / m["tepe"] - 1)
        elif r["durum"] == "acik":
            m["acik"] += 1; m["acik_pct"] += w_ * max((r["anlik_pct"] or 0.0) * KALDIRAC, -100.0) / 100
    sonuc = {}
    for w, m in out.items():
        son = m["deger"] * (1 + m["acik_pct"])                  # açıklar şu anki fiyatla
        dusus = min(m["dusus"], son / max(m["tepe"], son) - 1)
        sonuc[w] = dict(n=m["n"], acik=m["acik"], getiri_pct=round(son - 100.0, 2), dusus_pct=round(100 * dusus, 2))
    return sonuc


def durumlar(db):
    try: return {r[0]: dict(durum=r[1], ts=r[2], neden=r[3]) for r in db.execute("SELECT wallet, durum, ts, neden FROM hl_kadro")}
    except sqlite3.OperationalError: return {}


def durum(db, wallet):
    try:
        r = db.execute("SELECT durum FROM hl_kadro WHERE wallet=?", ((wallet or "").lower(),)).fetchone()
    except sqlite3.OperationalError:
        return None
    return r[0] if r else None


def yeni_durum(cur, cur_ts, dna, y, now):
    """Saf kural. cur: mevcut durum ya da None; dna: dict(puan, karar) ya da None; y: yarış satırı ya da None.
    Dönüş: (yeni_durum ya da None (kadroda değil), neden)."""
    p = dna.get("puan") if dna else None
    k = dna.get("karar") if dna else None
    dd_kotu = y is not None and y["dusus_pct"] <= -ELE_DUSUS
    dna_kotu = p is not None and p < ELE_PUAN
    iyi_dna = p is not None and p >= TERFI_PUAN and k == "kopyalanabilir"
    if cur == "elendi":
        if now - (cur_ts or 0) >= BEKLEME_GUN * 86400 and iyi_dna and not dd_kotu:
            return "deneniyor", f"bekleme bitti, DNA {p}: yeniden deneniyor"
        return "elendi", None
    if cur in ("kopya", "deneniyor") and (dd_kotu or dna_kotu):
        return "elendi", (f"gölge düşüşü %{y['dusus_pct']}" if dd_kotu else f"DNA {p} < {ELE_PUAN}")
    gecti = y is not None and y["n"] >= TERFI_ISLEM and y["getiri_pct"] > 0 and y["dusus_pct"] > -TERFI_DUSUS
    if cur == "kopya": return "kopya", None
    if cur == "deneniyor":
        if gecti and iyi_dna: return "kopya", f"gölgede {y['n']} işlem, %{y['getiri_pct']:+.2f}, düşüş %{y['dusus_pct']}"
        return "deneniyor", None
    if iyi_dna:
        if gecti: return "kopya", f"DNA {p} ve gölgede {y['n']} işlem %{y['getiri_pct']:+.2f}"
        return "deneniyor", f"DNA {p}: gölgede deneniyor"
    return None, None


def guncelle(db, now=None):
    """Kadroyu DNA ve gölge yarışa göre günceller. Dönüş: dict(degisen=[(wallet, eski, yeni, neden)], sayim)."""
    now = now or time.time(); kur(db)
    dna = {r["wallet"]: r for r in hl_dna.liste(db, n=100_000)}
    y = yaris(db, now)
    mevcut = durumlar(db)
    degisen = []
    for w in set(dna) | set(mevcut):
        c = mevcut.get(w) or {}
        yd, neden = yeni_durum(c.get("durum"), c.get("ts"), dna.get(w), y.get(w), now)
        if yd is None or yd == c.get("durum"): continue
        db.execute("INSERT OR REPLACE INTO hl_kadro VALUES(?,?,?,?)", (w, yd, now, neden))
        db.execute("INSERT INTO hl_kadro_gecmis(ts, wallet, eski, yeni, neden) VALUES(?,?,?,?,?)", (now, w, c.get("durum"), yd, neden))
        degisen.append((w, c.get("durum"), yd, neden))
    db.commit()
    say = {}
    for d in durumlar(db).values(): say[d["durum"]] = say.get(d["durum"], 0) + 1
    return dict(degisen=degisen, sayim=say)


def secim(db, n=40):
    """Takip listesi: kopya + deneniyor, sonra elenmemiş en yüksek DNA (kopyalanabilir/izle)."""
    d = durumlar(db)
    once = [w for w, x in sorted(d.items(), key=lambda kv: kv[1]["durum"] != "kopya") if x["durum"] in ("kopya", "deneniyor")]
    elendi = {w for w, x in d.items() if x["durum"] == "elendi"}
    ek = [r["wallet"] for r in hl_dna.liste(db, n=4 * n) if r["karar"] in ("kopyalanabilir", "izle") and r["wallet"] not in elendi]
    return list(dict.fromkeys(once + ek))[:max(n, len(once))]


def lab(db, now=None, n=20):
    """Uygulamadaki 'Trader Laboratuvarı': özet sayılar, DNA listesi, gölge yarış tablosu."""
    now = now or time.time()
    d, y = durumlar(db), yaris(db, now)
    try:
        analiz = db.execute("SELECT COUNT(*) FROM hl_dna WHERE puan IS NOT NULL").fetchone()[0]
        kop = db.execute("SELECT COUNT(*) FROM hl_dna WHERE karar='kopyalanabilir'").fetchone()[0]
    except sqlite3.OperationalError:
        analiz = kop = 0
    dna = hl_dna.liste(db, n=n)
    for r in dna: r["durum"] = (d.get(r["wallet"]) or {}).get("durum")
    yar = []
    for w, m in y.items():
        yar.append(dict(wallet=w, durum=(d.get(w) or {}).get("durum"), puan=next((r["puan"] for r in dna if r["wallet"] == w), None), **m))
    yar.sort(key=lambda m: (-(m["n"] + m["acik"] > 0), -m["getiri_pct"]))
    try:
        gecmis = [dict(r) for r in db.execute("SELECT ts, wallet, eski, yeni, neden FROM hl_kadro_gecmis ORDER BY id DESC LIMIT 10")]
    except sqlite3.OperationalError:
        gecmis = []
    say = {}
    for x in d.values(): say[x["durum"]] = say.get(x["durum"], 0) + 1
    return dict(analiz=analiz, kopyalanabilir=kop, kopya=say.get("kopya", 0), deneniyor=say.get("deneniyor", 0),
                elendi=say.get("elendi", 0), dna=dna, yaris=yar[:n], gecmis=gecmis,
                kurallar=dict(terfi_puan=TERFI_PUAN, terfi_islem=TERFI_ISLEM, terfi_dusus=TERFI_DUSUS, ele_dusus=ELE_DUSUS,
                              ele_puan=ELE_PUAN, bekleme_gun=BEKLEME_GUN, teminat_pct=round(100 * TEMINAT_PAY), kaldirac=KALDIRAC,
                              pencere_gun=PENCERE_GUN))
