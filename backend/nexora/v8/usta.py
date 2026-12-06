"""Madde 6: yerel Master AI (LLM / harici API YOK) — 27 profil için sürekli öğrenme hattı.

Profil başına DAG (nexora.v8.ajan, kod + konfig hash'li kontrol noktası, gerçek iş günlüğü):
    veri → ozellik → optimizasyon → egitim → denetim → golge → risk
  - veri: yalnız DOSYA SÖZLEŞMESİ ile gelen 1 dk OHLCV (gelen/<profil>.npz + gelen/<profil>.json {sha256, kaynak, lisans}); SHA-256
    tutmayan, kaynağı / lisansı yazmayan dosya reddedilir. `fixture=True` yalnız işlev sınaması (kanit_turu=fixture).
  - optimizasyon + egitim: nexora.v8.egitim (sınırlı arama, iç katlar, holdout tek bakış). Aday model şampiyon kaydına ADAY olarak
    yazılır (model hash ile). Şampiyon yoksa ilk aday da şampiyon OLMAZ (yalnız manuel karar).
  - denetim: aile şartı, serileştirme paritesi, holdout Δlog-kayıp, kanıt türü → "arastirma" / "aday".
  - golge: gölge tahminleri dosya sözleşmesiyle (gelen/<profil>_golge.jsonl: model_hash, karar_at, etiket_at, p, y, y_at) gelir;
    etiket yalnız label_available_at'ten sonra yazılır (sampiyon.Kayit). Sayaçlar model hash'ine bağlıdır (sürüm değişince sıfır).
    Karşılaştırma olgun eşleşmelerle + PSI sürüklenme.
  - risk: PAPER izni HER ZAMAN False; terfi yalnız sampiyon.Kayit.terfi + manuel onay, geri alma geri_al ile.
Harici ajanlar (Claude / Dot / Codex) yalnız `gelen/` klasörüne dosya bırakır; durum `giden/<profil>.json` dosyasına yazılır.
"""
import hashlib, json, os, zlib

from nexora.v8 import ajan as AJ, dot_veri as DV, egitim as E, onbellek as OB, sampiyon as SP
from nexora.v8.zaman import NedenselZaman

ADIMLAR = ("veri", "ozellik", "optimizasyon", "egitim", "denetim", "golge", "risk")


def _sha(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for p in iter(lambda: f.read(1 << 20), b""): h.update(p)
    return h.hexdigest()


def gelen_dogrula(klasor, profil):
    """Dosya sözleşmesi: (veri dict, üst bilgi) ya da ValueError (veri engeli / bozuk sözleşme)."""
    npz, ust = os.path.join(klasor, f"{profil}.npz"), os.path.join(klasor, f"{profil}.json")
    if not (os.path.exists(npz) and os.path.exists(ust)): raise ValueError(f"{profil}: gelen veri yok (veri engeli)")
    with open(ust, encoding="utf-8") as f: u = json.load(f)
    eksik = [k for k in ("sha256", "kaynak", "lisans") if not u.get(k)]
    if eksik: raise ValueError(f"{profil}: sözleşme alanı eksik {eksik}")
    if _sha(npz) != u["sha256"]: raise ValueError(f"{profil}: SHA-256 tutmuyor")
    d = DV.oku(npz)
    _, hata = DV.dogrula_ohlcv(d)                                  # madde 10: OHLCV bütünlüğü (sıra, tekrar, OHLC, hacim)
    if hata: raise ValueError(f"{profil}: veri doğrulanamadı: {'; '.join(hata)}")
    return d, u


def adimlar(profil, gelen, kayit, butce, fixture=False, fixture_gun=40, onbellek=None):
    pid = profil["id"]

    def _m1(b):
        if "_m1" not in b:
            if fixture: b["_m1"] = E.fixture(n_dk=60 * 24 * fixture_gun, tohum=zlib.crc32(pid.encode()) % 1000); b["_u"] = None
            else: b["_m1"], b["_u"] = gelen_dogrula(gelen, pid)
        return b["_m1"]

    def veri(b):
        m = _m1(b); u = b["_u"]
        if fixture: return dict(kaynak="fixture", kanit_turu="fixture", satir=int(len(m["t"])))
        return dict(kaynak=u["kaynak"], lisans=u["lisans"], sha256=u["sha256"], kanit_turu="gercek_veri", satir=int(len(m["t"])))

    def ozellik(b):
        o = E.birlestir(_m1(b), profil["mum_dk"])
        _, ek = E.ozellikler(o, {k: E.varsayilan(k) for k in E.UZAY}, list(E.UZAY))
        return dict(mum=int(len(o["t"])), eksik_oran=round(float(ek.mean()), 4), t_ilk=int(o["t"][0]), t_son=int(o["t"][-1]))

    def _art(b):
        if "_art" not in b:
            b["_art"] = E.calistir(_m1(b), profil, butce=butce, motor="yerel" if fixture else "otomatik",
                                   kanit_turu=b["veri"]["kanit_turu"], ablasyon=False, onbellek=onbellek)
        return b["_art"]

    def optimizasyon(b):
        a = _art(b)
        return dict(parametre=a["parametre"], motor=a["arama"]["motor"], deneme=a["arama"]["deneme"], ic_puan=a["arama"]["en_iyi_ic_puan"])

    def egitim(b):
        a = _art(b)
        if not kayit.db.execute("SELECT 1 FROM v8_model WHERE model_hash=?", (a["model_hash"],)).fetchone():
            kayit.kaydet(pid, a["model_hash"], dict(model=a["model"], parametre=a["parametre"], gostergeler=a["gostergeler"],
                                                     kanit_turu=a["kanit_turu"]), now=float(a["veri"]["t_son"]))
        return dict(model_hash=a["model_hash"], holdout=a["holdout"], parite=a["serilestirme_parite_maks"], aileler=a["aileler"],
                    kanit_turu=a["kanit_turu"], aktivasyon=a["aktivasyon"])

    def denetim(b):
        e = b["egitim"]; neden = list(e["aktivasyon"]["neden"])
        if e["parite"] != 0.0: neden.insert(0, "serileştirme paritesi bozuk")
        if (e["holdout"].get("dlog") or -1) <= 0: neden.append("holdout'ta taban oranı geçemedi")
        return dict(karar="arastirma" if neden else "aday", neden=neden)

    def golge(b):
        mh = b["egitim"]["model_hash"]; yol = os.path.join(gelen, f"{pid}_golge.jsonl")
        say = dict(okunan=0, yazilan=0, etiket=0, red=0, tekrar=0)
        if os.path.exists(yol):
            with open(yol, encoding="utf-8") as f:
                for satir in f:
                    say["okunan"] += 1
                    try:
                        r = json.loads(satir)
                        z = NedenselZaman(r["karar_at"], r["karar_at"], r["karar_at"], r["etiket_at"], r["etiket_at"])
                        try:
                            kayit.tahmin(pid, r["model_hash"], z, r["p"]); say["yazilan"] += 1
                        except Exception:
                            say["tekrar"] += 1                                   # aynı (model, karar anı) ikinci kez yazılmaz
                        if r.get("y") is not None:
                            say["etiket"] += kayit.etiket(pid, r["karar_at"], r["y"], r.get("y_at", 0))
                    except (KeyError, ValueError, TypeError):
                        say["red"] += 1                                          # erken etiket / bozuk satır
            kayit.db.commit()
        n = kayit.db.execute("SELECT COUNT(*) FROM v8_tahmin WHERE profil=? AND model_hash=? AND y IS NOT NULL", (pid, mh)).fetchone()[0]
        kars = kayit.karsilastir(pid, mh) if kayit.sampiyon(pid) else dict(gecti=False, neden="şampiyon yok (ilk şampiyon manuel)")
        return dict(dosya=os.path.exists(yol), sayac=say, olgun_etiket_bu_model=n,
                    karsilastirma={k: kars.get(k) for k in ("gecti", "neden", "n", "psi")})

    def risk(b):
        return dict(paper_izni=False, otomatik_terfi=False, sampiyon=kayit.sampiyon(pid),
                    neden="yeni PAPER aktivasyonu ayrı manuel onay + yeterli bağımsız kanıt ister (04_KAPANIS_KRITERLERI)")

    return dict(veri=(veri, []), ozellik=(ozellik, ["veri"]), optimizasyon=(optimizasyon, ["ozellik"]),
                egitim=(egitim, ["optimizasyon"]), denetim=(denetim, ["egitim"]), golge=(golge, ["egitim"]),
                risk=(risk, ["denetim", "golge"]))


def calistir(klasor, profiller, butce=None, fixture=False, fixture_gun=40, saat=None):
    """Her profil için DAG; durum giden/<profil>.json. Dönüş: {profil: ajan özeti}."""
    gelen, giden = os.path.join(klasor, "gelen"), os.path.join(klasor, "giden")
    os.makedirs(gelen, exist_ok=True); os.makedirs(giden, exist_ok=True)
    kayit = SP.Kayit(os.path.join(klasor, "sampiyon.db"))
    out = {}; ob = OB.BarOnbellek()                                      # aynı feed'i kullanan profiller bar birleştirmesini paylaşır
    for p in profiller:
        a = AJ.Ajan(os.path.join(klasor, "ajan.db"), f"usta:{p['id']}", **({"saat": saat} if saat else {}))
        konfig = dict(butce=butce, fixture=fixture, fixture_gun=fixture_gun, egitim_kod=E.kod_hash())
        s = a.calistir(adimlar(p, gelen, kayit, butce, fixture, fixture_gun, ob), dict(_konfig=konfig, _girdi=p), en_cok_deneme=1)
        d = a.durum()
        rapor = dict(profil=p["id"], ozet=s, adimlar={k: (json.loads(d[k]["sonuc"]) if k in d and d[k]["sonuc"] else None) for k in ADIMLAR},
                     hata={k: v["hata"] for k, v in d.items() if v["durum"] == "hata"})
        with open(os.path.join(giden, f"{p['id']}.json"), "w", encoding="utf-8") as f: json.dump(rapor, f, ensure_ascii=False)
        out[p["id"]] = s
    return out
