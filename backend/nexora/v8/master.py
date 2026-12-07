"""Kapanış görevi 6: Master AI + 27 uzman profil ajanı (yerel; LLM / LangGraph / ağ YOK).

Her uzman ajan bir profildir ve kendi adım grafiğini çalıştırır (nexora.v8.ajan.Ajan: graphlib + SQLite kontrol noktası; girdi,
KOD ve KONFİG hash'i değişmedikçe tamamlanan adım tekrar çalışmaz; süreç ölürse kaldığı yerden devam eder):

    veri → ozellik_optimizasyon_egitim → denetim → yasam_dongusu → golge → risk ; egitim → model_yarisi (8 aday; ayar yaris)

  veri          : dosya sözleşmesi <veri>/<grup>/*.npz|csv (1 dk, UTC) + V8_MANIFEST.json; yoksa DATA_BLOCKED (uydurma yok).
  egitim        : nexora.v8.egitim.egit (iç katlarda parametre araması, kalibrasyon, dış blokta tek değerlendirme).
  denetim       : bağımsız kontroller — dış blok kullanılmış mı, aile şartı, artefakt hash yeniden hesap, olasılık iddiası.
  yasam_dongusu : sampiyon.Kayit'a ADAY olarak kayıt (otomatik terfi YOK); şampiyon varsa olgun etiketle eşli karşılaştırma,
                  PSI sürüklenme; kötüleşen şampiyon için geri alma ÖNERİSİ (geri alma riski azaltır ama yine kayıtlı onay ister).
  golge         : yalnız profil durumu SHADOW/APPROVED ve sözleşme eşitse gölge kuyruğu; değilse neden yazılır.
  risk          : v8 portföy kapısı ile sanal kontrol (paper_izni False; emir yok).

Master: 27 ajanı sırayla (sınırlı işçi) çalıştırır, iş günlüğünü (v8_master_is) yazar, sayaçları ve hataları toplar.
Harici Claude / Dot / Codex oturumu yoktur; dosya sözleşmesi dışında bağlantı kurulmaz.
"""
import hashlib, json, os, sqlite3, time, zlib

from nexora.v8 import egitim as E
from nexora.v8 import manifest as MAN
from nexora.v8 import sampiyon as SMP
from nexora.v8.ajan import Ajan

MASTER_SURUM = "v8-master-1"
SEMA = """CREATE TABLE IF NOT EXISTS v8_master_is(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, profil TEXT, adim TEXT, durum TEXT,
  sure_sn REAL, ozet TEXT);"""


def veri_oku(klasor, grup, en_cok=None):
    """Dosya sözleşmesi: <klasor>/<grup>/ altında manifestli 1 dk dosyalar (npz: t,o,h,l,c,v). Dönüş: (mumlar, kaynak) ya da
    (None, neden). İlk sembol kullanılır (profil başına tek ürün); karışık ürün manifest kontrolünde reddedilir."""
    if not klasor: return None, "veri klasörü verilmedi (ham arşiv repoda yok)"
    d = os.path.join(klasor, grup)
    if not os.path.isdir(d): return None, f"{grup}: veri klasörü yok"
    dosyalar = sorted(f for f in os.listdir(d) if f.endswith(".npz"))
    if not dosyalar: return None, f"{grup}: 1 dk dosyası yok"
    try: MAN.dogrula(d, dosyalar[:1], grup, 60)
    except ValueError as e: return None, f"{grup}: manifest reddi: {e}"
    from nexora.v8 import veri_hakki as VH                # kullanım hakkı doğrulanmamış veri eğitimde kullanılmaz
    izin, neden = VH.manifest_hakki(d, grup)
    if not izin: return None, f"{grup}: DATA_BLOCKED — {neden}"
    import numpy as np
    z = np.load(os.path.join(d, dosyalar[0]))
    from nexora.v8 import veri_butunlugu as VB            # bozuk OHLCV (tekrar / geri giden zaman, OHLC, hacim) eğitime girmez
    eksik = [k for k in VB.ALANLAR if k not in z.files]
    if eksik: return None, f"{grup}: DATA_BLOCKED — alan eksik {eksik}"
    _, hata = VB.dogrula_ohlcv({k: np.asarray(z[k]) for k in VB.ALANLAR})
    if hata: return None, f"{grup}: DATA_BLOCKED — veri bütünlüğü: {'; '.join(hata)}"
    n = len(z["t"]) if en_cok is None else min(en_cok, len(z["t"]))
    return [(int(z["t"][i]), float(z["o"][i]), float(z["h"][i]), float(z["l"][i]), float(z["c"][i]), float(z["v"][i]))
            for i in range(len(z["t"]) - n, len(z["t"]))], dosyalar[0]


_ONBELLEK = {}


def _ortak_veri(grup, ayar):
    """Paylaşımlı 1 dk veri önbelleği (grup başına; süreç içinde). Bellek tavanı: en çok 3 grup × seri."""
    k = (grup, ayar.get("veri"), ayar.get("fixture"))
    if k not in _ONBELLEK:
        _ONBELLEK[k] = (E.sentetik_1dk(ayar["fixture"], tohum=zlib.crc32(grup.encode()) % 1000 + 1) if ayar.get("fixture")
                        else veri_oku(ayar.get("veri"), grup)[0])
    return _ONBELLEK[k]


def uzman_adimlari(prof, ayar, kayit, risk_kapi=None):
    """Bir profilin uzman ajan grafiği. ayar: dict(veri, fixture, butce, model)."""
    def veri(_):
        if ayar.get("fixture"):
            return dict(durum="FIXTURE", kaynak="sentetik (gerçek piyasa değil)", n=ayar["fixture"])
        m, k = veri_oku(ayar.get("veri"), prof.grup)
        return dict(durum="VAR" if m else "DATA_BLOCKED", kaynak=k, n=len(m) if m else 0)

    def egitim(b):
        if b["veri"]["durum"] == "DATA_BLOCKED": return dict(durum="DATA_BLOCKED", neden=b["veri"]["kaynak"])
        m = _ortak_veri(prof.grup, ayar)                     # paylaşımlı: grup başına bir kez yüklenir (27 kez değil)
        if prof.mum_dk == 1: m = m[-30000:]
        return E.egit(m, prof, butce=ayar.get("butce", 8), model=ayar.get("model", "lojistik"))

    def denetim(b):
        a = b["egitim"]
        if a.get("durum") == "DATA_BLOCKED": return dict(gecti=False, neden=a.get("neden"))
        bulgular = []
        if a["durum"] not in ("RESEARCH", "DATA_BLOCKED"): bulgular.append("eğitim modülü RESEARCH dışı durum üretti")
        if len(a["aileler"]) < E.EN_AZ_AILE: bulgular.append(f"aile {len(a['aileler'])} < {E.EN_AZ_AILE}")
        if not a["dis"]["kabul_bagimli"]: bulgular.append(f"dış blok bağımlılık düzeltmeli kabul yok: {a['dis']['kabul_neden']}")
        if a["dis"]["ort"] is not None and a["dis"]["ort"] <= max(0.0, a["dis"]["taban"]["hep_uzun"]):
            bulgular.append("temel politika (hep uzun / işlemsiz) geçilmedi")
        if ayar.get("fixture"): bulgular.append("FIXTURE verisi: performans kanıtı değil")
        return dict(gecti=not bulgular, bulgular=bulgular, model_hash=a["model_hash"], olasilik_iddiasi=False,
                    dis_blok_yeni_holdout=False)

    def model_kaydi(b):
        """Artefakt diske (içerik hash'li, üstüne yazılmaz) — model kaydı; tahmin kaydı artefakttan ayrılır."""
        a = b["egitim"]
        if a.get("durum") != "RESEARCH": return dict(yazildi=False, neden=a.get("neden") or a.get("durum"))
        d = os.path.join(ayar.get("_klasor", "."), "modeller", prof.id); os.makedirs(d, exist_ok=True)
        govde = {k: v for k, v in a.items() if k != "dis_kayit"}
        metin = json.dumps(govde, sort_keys=True, ensure_ascii=False, default=str)
        yol = os.path.join(d, f"{a['model_hash']}.json")
        if os.path.exists(yol):
            with open(yol, encoding="utf-8") as f:
                if f.read() != metin: raise ValueError(f"{yol}: aynı hash farklı içerik (üstüne yazılmaz)")
        else:
            with open(yol + ".tmp", "w", encoding="utf-8") as f: f.write(metin)
            os.replace(yol + ".tmp", yol)
        return dict(yazildi=True, yol=os.path.relpath(yol, ayar.get("_klasor", ".")), sha256=hashlib.sha256(metin.encode()).hexdigest())

    def yasam_dongusu(b):
        """Aday kaydı → nedensel zamanlı tahminler → YALNIZ olgun etiketler (simdi ≥ label_available_at) → şampiyonla eşli
        karşılaştırma + PSI → çevrimiçi öğrenici (River varsa River, yoksa açıkça 'cevrimici_lojistik') olgun etiketle güncellenir.
        Otomatik terfi YOK; geri alma Kayit.geri_al(kim)."""
        a = b["egitim"]
        if a.get("durum") != "RESEARCH": return dict(rol=None, neden="model yok")
        from nexora.v8 import ml_adaptor as MA
        from nexora.v8.zaman import NedenselZaman
        mh = a["model_hash"]; now = ayar.get("simdi", time.time())
        if not kayit.db.execute("SELECT 1 FROM v8_model WHERE model_hash=?", (mh,)).fetchone():
            kayit.kaydet(prof.id, mh, dict(profil=prof.id, secim=a["secim"], esik=a["esik"], dosya=b["model_kaydi"].get("yol")), now, rol="aday")
        dk = a.get("dis_kayit") or {}; yazilan = olgun = erken = 0
        for t, e, p, y in zip(dk.get("karar", []), dk.get("etiket_at", []), dk.get("p", []), dk.get("y", [])):
            z = NedenselZaman(t, t, t, e - 60, e)
            try: kayit.tahmin(prof.id, mh, z, p); yazilan += 1
            except sqlite3.IntegrityError: pass
            if now >= e: olgun += kayit.etiket(prof.id, t, y, now)
            else: erken += 1
        kayit.db.commit()
        s = kayit.sampiyon(prof.id)
        k = kayit.karsilastir(prof.id, mh) if s and s != mh else dict(gecti=False, neden="şampiyon yok" if not s else "aday = şampiyon")
        ps = [r[0] for r in kayit.db.execute("SELECT p FROM v8_tahmin WHERE model_hash=? ORDER BY karar_at", (mh,))]
        psi = kayit.psi(ps[:len(ps) // 2], ps[len(ps) // 2:]) if len(ps) >= 20 else None
        n = len((dk.get("X") or [[]])[0])
        try: ogr = MA.cevrimici(n, "river"); yontem = "river"
        except MA.AdaptorYok as e: ogr = MA.cevrimici(n, "yerel"); yontem = f"cevrimici_lojistik (River yok: {e.neden[:60]})"
        ogrenilen = sum(1 for x, t, e, y in zip(dk.get("X", []), dk.get("karar", []), dk.get("etiket_at", []), dk.get("y", []))
                        if now >= e and ogr.ogren(x, y, t, e, now))
        return dict(rol="aday", sampiyon=s, karsilastirma=k, otomatik_terfi=False, tahmin=yazilan, olgun_etiket=olgun,
                    bekleyen_etiket=erken, psi=psi, surukleme=(psi is not None and psi >= SMP.PSI_ESIK),
                    cevrimici=dict(yontem=yontem, ogrenilen=ogrenilen),
                    not_="terfi yalnız Kayit.onayla (kim) + Kayit.terfi ile; geri alma Kayit.geri_al")

    def model_yarisi(b):
        """8 aday model yarışı (taban/lojistik/LightGBM/XGBoost/River/topluluk/rejim/Optuna) — yalnız ayar['yaris'] ise.
        Seçim iç katlarla; dış blok tek değerlendirme; artefakt kaydet → SHA-256 → yeniden yükle → tahmin eşitliği."""
        a = b["egitim"]
        if not ayar.get("yaris"): return dict(durum="ATLANDI", neden="yarış kapalı (ayar yaris=False)")
        if a.get("durum") != "RESEARCH": return dict(durum=a.get("durum") or "TRAINING_FAILED", neden=a.get("neden"))
        from nexora.v8 import gosterge_onbellek as GO, model_yarisi as MY
        m = _ortak_veri(prof.grup, ayar)
        if prof.mum_dk == 1: m = m[-30000:]
        ob = GO.Onbellek(os.path.join(ayar.get("_klasor", "."), "gosterge_onbellek"))
        try:
            r = MY.profil_yarisi(m, prof, [(x["kod"], x["p"]) for x in a["secim"]],
                                 klasor=os.path.join(ayar.get("_klasor", "."), "modeller", prof.id, "yaris", a["model_hash"]),
                                 butce=ayar.get("butce", 8), onbellek=ob)
            r["onbellek"] = ob.ozet()
        finally:
            ob.kapat()
        if r.get("artefakt"):
            r["artefakt"]["klasor"] = os.path.relpath(os.path.join(ayar.get("_klasor", "."), "modeller", prof.id, "yaris", a["model_hash"]),
                                                      ayar.get("_klasor", "."))
        return r

    def golge(b):
        from nexora.v8 import profiller as PR
        p = next((x for x in PR.profiller({}) if x["id"] == prof.id), None)
        ok = bool(p) and p["durum"] in ("SHADOW", "APPROVED") and p["urun"]["esit"] and b["denetim"].get("gecti")
        return dict(kuyruk=ok, registry_durum=p and p["durum"], sozlesme_esit=p and p["urun"]["esit"],
                    neden=None if ok else "registry durumu / LAB≠GÖLGE sözleşmesi / denetim → gölge kuyruğu yok")

    def risk(b):
        if risk_kapi is None: return dict(kontrol="atlandi", neden="risk kapısı verilmedi")
        izin, neden = risk_kapi.kontrol_sanal(prof.grup, "SIM", 1, 1.0)
        return dict(paper_izni=False, sanal_kontrol=izin, neden=neden)

    return dict(veri=(veri, []), egitim=(egitim, ["veri"]), denetim=(denetim, ["egitim"]),
                model_kaydi=(model_kaydi, ["egitim"]), yasam_dongusu=(yasam_dongusu, ["egitim", "denetim", "model_kaydi"]),
                golge=(golge, ["denetim"]), risk=(risk, ["denetim"]), model_yarisi=(model_yarisi, ["egitim"]))


class Master:
    def __init__(self, klasor, ayar=None, risk_kapi=None):
        os.makedirs(klasor, exist_ok=True)
        self.klasor, self.ayar = klasor, dict(ayar or {}, _klasor=klasor)
        self.db = sqlite3.connect(os.path.join(klasor, "master.db")); self.db.executescript(SEMA)
        self.kayit = SMP.Kayit(os.path.join(klasor, "sampiyon.db")); self.risk_kapi = risk_kapi

    def calistir(self, profiller=None, en_cok_deneme=2):
        profiller = profiller or E.profil_listesi(); ozet = {}
        konfig = json.dumps({k: v for k, v in self.ayar.items() if k not in ("simdi", "_klasor")}, sort_keys=True)
        for prof in profiller:
            bas = time.time()
            aj = Ajan(os.path.join(self.klasor, "ajan.db"), f"uzman:{prof.id}")
            s = aj.calistir(uzman_adimlari(prof, self.ayar, self.kayit, self.risk_kapi),
                            dict(_girdi=[prof.id, self.ayar.get("veri")], _konfig=konfig), en_cok_deneme=en_cok_deneme)
            durum = aj.durum(); eg = json.loads(durum["egitim"]["sonuc"]) if durum.get("egitim", {}).get("sonuc") else {}
            ozet[prof.id] = dict(calisan=s["calisan"], hata=s["hata"], atlandi=s["atlandi"], egitim=eg.get("durum"),
                                 model_hash=eg.get("model_hash"), neden=eg.get("neden"))
            with self.db:
                self.db.execute("INSERT INTO v8_master_is(ts, profil, adim, durum, sure_sn, ozet) VALUES(?,?,?,?,?,?)",
                                (time.time(), prof.id, ",".join(s["calisan"]) or "-", "hata" if s["hata"] else "tamam",
                                 round(time.time() - bas, 3), json.dumps(ozet[prof.id], ensure_ascii=False)))
        say = {}
        for v in ozet.values(): say[v["egitim"] or "HATA"] = say.get(v["egitim"] or "HATA", 0) + 1
        return dict(surum=MASTER_SURUM, profil=len(ozet), sayac=say, profiller=ozet)
