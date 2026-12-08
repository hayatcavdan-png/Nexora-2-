"""G12-2 Scalping SALT OKUNUR denetim aracı — gerçek emir yok, DB'ye yazma yok (SQLite `mode=ro` URI; yazma denemesi hata verir).

  python3 scalp_denetim.py [DB] [--out rapor.json] [--simdi EPOCH] [--izle strateji:tf,...]

Çıktı (JSON): şema uyumu, 24 saat / 7 gün kapsama, SHADOW (golge) / PAPER (aktif) dağılımı, geçersiz kayıt nedenleri ve oranları
(coin / vade başına), kazanma oranı paydası (yalnız kazandi+kaybetti; berabere ve geçersiz iade sayılır, paydaya girmez),
başa baş eşiği, Wilson alt sınırı, karantina ve izlenen stratejiler, PAPER engel kodları (scalp_master.aktif_izin ile aynı kurallar;
eşikler DEĞİŞTİRİLMEZ, modülden okunur) ve Android için kısa özet. Bu bir ölçüm raporudur; kârlılık iddiası değildir.
"""
import argparse, json, math, os, re, sqlite3, sys, time

from nexora import scalp_master as M

IZLENEN_VARSAYILAN = (("uyumsuzluk", 180), ("k_wavetrend", 60), ("k_ce_macd_rsi", 180))
SEMA_SURUM = "sm-7.3"


def ro_baglan(yol):
    if not os.path.exists(yol): raise FileNotFoundError(f"DB yok: {yol}")
    db = sqlite3.connect(f"file:{os.path.abspath(yol)}?mode=ro", uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA query_only=ON")
    return db


def beklenen_sema():
    m = sqlite3.connect(":memory:"); m.executescript(M.SEMA)
    out = {t: [r[1] for r in m.execute(f"PRAGMA table_info({t})")]
           for (t,) in m.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'sm_%'")}
    m.close(); return out


def sema_kontrol(db):
    bek = beklenen_sema()
    var = {t: [r[1] for r in db.execute(f"PRAGMA table_info({t})")]
           for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'sm_%'")}
    eksik_tablo = sorted(set(bek) - set(var))
    eksik_kolon = {t: sorted(set(bek[t]) - set(var[t])) for t in bek if t in var and set(bek[t]) - set(var[t])}
    fazla_kolon = {t: sorted(set(var[t]) - set(bek[t])) for t in bek if t in var and set(var[t]) - set(bek[t])}
    return dict(surum=SEMA_SURUM, ok=not eksik_tablo and not eksik_kolon, eksik_tablo=eksik_tablo, eksik_kolon=eksik_kolon,
                fazla_kolon=fazla_kolon, tablolar=sorted(var))


def wilson_alt(k, n, z=1.96):
    if n == 0: return None
    p = k / n; d = 1 + z * z / n
    return round((p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d, 4)


def neden_grubu(s):
    """Geçersiz nedenini gruplar: 'dış neden / iç neden', sayılar '#'. Örn.
    'vade fiyatı doğrulanamadı (vade fiyatı bayat (37 sn)): iade' → 'vade fiyatı doğrulanamadı / vade fiyatı bayat'."""
    if not s: return "neden_yok"
    def sade(x):
        while True:
            y = re.sub(r"\([^()]*\)", "", x)
            if y == x: break
            x = y
        x = re.sub(r"[-+]?\d+(\.\d+)?", "#", x)
        return re.sub(r"\s+", " ", x).strip(" :;,")
    dis = sade(s.split("(", 1)[0] + (s[s.rindex(")") + 1:] if ")" in s else ""))
    dis = re.sub(r"\s*:\s*iade$", "", dis).strip(" :;,")
    ic = ""
    if "(" in s and ")" in s: ic = sade(s[s.index("(") + 1:s.rindex(")")])
    g = f"{dis} / {ic}" if ic else dis
    return g[:100] or "neden_yok"


def kapsama(db, bas, son):
    out = {}
    for r in db.execute("SELECT hesap, durum, COUNT(*) n FROM sm_islem WHERE karar_ts >= ? AND karar_ts < ? GROUP BY hesap, durum", (bas, son)):
        out.setdefault(r["hesap"], {})[r["durum"]] = r["n"]
    ilk_son = db.execute("SELECT MIN(karar_ts), MAX(karar_ts), COUNT(*) FROM sm_islem WHERE karar_ts >= ? AND karar_ts < ?", (bas, son)).fetchone()
    # saat kapsaması: karar bulunan saat / pencere saati (servis kesintisi göstergesi; sinyal yoksa da boş saat olabilir)
    saatler = db.execute("SELECT COUNT(DISTINCT CAST(karar_ts / 3600 AS INTEGER)) FROM sm_islem WHERE karar_ts >= ? AND karar_ts < ?",
                         (bas, son)).fetchone()[0]
    pencere_saat = max(1, round((son - bas) / 3600))
    return dict(bas=bas, son=son, ilk=ilk_son[0], en_son=ilk_son[1], toplam=ilk_son[2], hesap=out,
                saat_kapsama=dict(dolu=saatler, pencere=pencere_saat, oran=round(saatler / pencere_saat, 4)))


def gecersiz_analizi(db, bas, son):
    satir = db.execute("""SELECT hesap, coin, tf, durum, sonuc_neden FROM sm_islem WHERE karar_ts >= ? AND karar_ts < ?
                          AND durum IN ('kazandi','kaybetti','berabere','gecersiz')""", (bas, son)).fetchall()
    grup, coin_tf = {}, {}
    for r in satir:
        c = coin_tf.setdefault((r["coin"], r["tf"]), dict(coin=r["coin"], tf=r["tf"], bitti=0, gecersiz=0))
        c["bitti"] += 1
        if r["durum"] == "gecersiz":
            c["gecersiz"] += 1; g = neden_grubu(r["sonuc_neden"]); grup[g] = grup.get(g, 0) + 1
    for c in coin_tf.values(): c["oran"] = round(c["gecersiz"] / c["bitti"], 4) if c["bitti"] else None
    top = sum(grup.values()); n = len(satir)
    return dict(bitti=n, gecersiz=top, oran=round(top / n, 4) if n else None,
                neden=sorted(({"neden": g, "n": v, "pay": round(v / top, 4)} for g, v in grup.items()), key=lambda x: -x["n"]),
                coin_tf=sorted(coin_tf.values(), key=lambda x: (-(x["oran"] or 0), x["coin"], x["tf"])),
                kural="geçersiz (iade) kayıt kazanç/kayba ÇEVRİLMEZ; kesinti, bayat fiyat ve giriş zaman aşımı geçersizdir")


def ozet_tablosu(db, hesap):
    out = []
    for r in db.execute("SELECT * FROM sm_ozet WHERE hesap=? ORDER BY strateji, tf", (hesap,)):
        k, l = r["kazandi"], r["kaybetti"]; n = k + l; tf = r["tf"]
        be = M.basabas(tf) if tf in M.ODEME else None
        out.append(dict(strateji=r["strateji"], tf=tf, kazandi=k, kaybetti=l, berabere=r["berabere"], gecersiz=r["gecersiz"],
                        payda=n, kazanma=round(k / n, 4) if n else None, wilson_alt=wilson_alt(k, n),
                        basabas=round(be, 4) if be else None, odeme=M.ODEME.get(tf), kz=round(r["kz"] or 0.0, 4)))
    return out


def strateji_durumlari(db):
    return {(r["strateji"], r["tf"]): dict(durum=r["durum"], neden=r["neden"], ts=r["ts"])
            for r in db.execute("SELECT * FROM sm_strateji")}


def paper_engelleri(karne, golge, durumlar, durduruldu):
    """scalp_master.aktif_izin ile AYNI kurallar, makine kodlu. Eşikler modülden: CANLI_TEYIT_N, basabas(tf)."""
    onayli = M.onayli_hucreler(karne or {})
    g = {(x["strateji"], x["tf"]): x for x in golge}
    anahtar = sorted(set(g) | {(s, tf) for (s, tf, _c) in onayli} | set(durumlar), key=lambda x: (str(x[0]), x[1] or 0))
    out = []
    for s, tf in anahtar:
        kod = []
        if durduruldu: kod.append("SISTEM_DURDURULDU")
        if not any(k[0] == s and k[1] == tf for k in onayli): kod.append("KARNE_ONAY_YOK")
        if (durumlar.get((s, tf)) or {}).get("durum") == "karantina": kod.append("KARANTINA")
        x = g.get((s, tf)) or dict(kazandi=0, payda=0)
        if x["payda"] < max(1, M.CANLI_TEYIT_N): kod.append(f"CANLI_TEYIT_EKSIK:{x['payda']}/{M.CANLI_TEYIT_N}")
        elif tf in M.ODEME and x["kazandi"] / x["payda"] < M.basabas(tf): kod.append("CANLI_BASABAS_ALTI")
        kod.append("BAGIMSIZ_DIS_TEST_YOK")          # G12 kuralı: bağımsız dış test olmadan PAPER_APPROVED verilmez
        out.append(dict(strateji=s, tf=tf, paper_hazir=False, kod=kod))
    return out


def izlenen(golge, durumlar, liste):
    out = []
    for s, tf in liste:
        x = next((r for r in golge if r["strateji"] == s and r["tf"] == tf), None)
        out.append(dict(strateji=s, tf=tf, bulundu=x is not None, durum=(durumlar.get((s, tf)) or {}).get("durum", "izlemede"),
                        **({k: x[k] for k in ("payda", "kazanma", "wilson_alt", "basabas", "gecersiz")} if x else {})))
    return out


def denetle(db, now=None, karne=None, izle=IZLENEN_VARSAYILAN):
    now = now or time.time()
    durumlar = strateji_durumlari(db)
    golge = ozet_tablosu(db, "golge"); aktif = ozet_tablosu(db, "aktif")
    dur = db.execute("SELECT v FROM sm_durum WHERE k='durduruldu'").fetchone()
    durduruldu = bool(dur[0]) if dur else False
    karantina = sorted(f"{s}:{tf}" for (s, tf), d in durumlar.items() if d["durum"] == "karantina")
    engel = paper_engelleri(karne, golge, durumlar, durduruldu)
    g24, g7 = gecersiz_analizi(db, now - 86400, now), gecersiz_analizi(db, now - 7 * 86400, now)
    r = dict(uretim=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)), salt_okunur=True, sema=sema_kontrol(db),
             kapsama=dict(s24=kapsama(db, now - 86400, now), g7=kapsama(db, now - 7 * 86400, now)),
             gecersiz=dict(s24=g24, g7=g7), golge=golge, aktif=aktif, karantina=dict(n=len(karantina), liste=karantina),
             izlenen=izlenen(golge, durumlar, izle), paper_engel=engel, durduruldu=durduruldu,
             esikler=dict(CANLI_TEYIT_N=M.CANLI_TEYIT_N, KARANTINA_N=M.KARANTINA_N, ODEME=M.ODEME,
                          basabas={tf: round(M.basabas(tf), 4) for tf in M.ODEME}, RISK=M.RISK),
             bayraklar=dict(orders_submitted=False, production_changed=False, auto_paper_activation=False))
    r["android"] = dict(ts=now, sema_ok=r["sema"]["ok"], golge_24s=sum(r["kapsama"]["s24"]["hesap"].get("golge", {}).values()),
                        aktif_24s=sum(r["kapsama"]["s24"]["hesap"].get("aktif", {}).values()), gecersiz_oran_24s=g24["oran"],
                        gecersiz_ilk_neden=g24["neden"][0]["neden"] if g24["neden"] else None, karantina=len(karantina),
                        paper_hazir=sum(1 for e in engel if e["paper_hazir"]), karar="WAIT", not_="ölçüm; kârlılık iddiası değil")
    return r


def main(argv):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("db", nargs="?", default=M.DB); a.add_argument("--out"); a.add_argument("--simdi", type=float)
    a.add_argument("--karne"); a.add_argument("--izle", help="strateji:tf,strateji:tf")
    x = a.parse_args(argv)
    izle = tuple((p.split(":")[0], int(p.split(":")[1])) for p in x.izle.split(",")) if x.izle else IZLENEN_VARSAYILAN
    if x.out and os.path.abspath(x.out) == os.path.abspath(x.db): raise SystemExit("çıktı DB üzerine yazılamaz")
    db = ro_baglan(x.db)
    try: r = denetle(db, x.simdi, M.karne_yukle(x.karne), izle)
    finally: db.close()
    s = json.dumps(r, ensure_ascii=False, indent=1, default=str)
    if x.out:
        with open(x.out, "w", encoding="utf-8") as f: f.write(s)
    else: print(s)


if __name__ == "__main__":
    main(sys.argv[1:])
