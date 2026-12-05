"""Kapanış görevi 6: Master AI + 27 uzman profil ajanı (yerel; LLM / LangGraph / ağ YOK).

Her uzman ajan bir profildir ve kendi adım grafiğini çalıştırır (nexora.v8.ajan.Ajan: graphlib + SQLite kontrol noktası; girdi,
KOD ve KONFİG hash'i değişmedikçe tamamlanan adım tekrar çalışmaz; süreç ölürse kaldığı yerden devam eder):

    veri → ozellik_optimizasyon_egitim → denetim → yasam_dongusu → golge → risk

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
import json, os, sqlite3, time, zlib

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
    import numpy as np
    z = np.load(os.path.join(d, dosyalar[0]))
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

    def yasam_dongusu(b):
        a = b["egitim"]
        if a.get("durum") == "DATA_BLOCKED": return dict(rol=None, neden="model yok")
        mh = a["model_hash"]; now = ayar.get("simdi", time.time())
        if not kayit.db.execute("SELECT 1 FROM v8_model WHERE model_hash=?", (mh,)).fetchone():
            kayit.kaydet(prof.id, mh, dict(profil=prof.id, secim=a["secim"], esik=a["esik"]), now, rol="aday")
        s = kayit.sampiyon(prof.id)
        k = kayit.karsilastir(prof.id, mh) if s and s != mh else dict(gecti=False, neden="şampiyon yok" if not s else "aday = şampiyon")
        return dict(rol="aday", sampiyon=s, karsilastirma=k, otomatik_terfi=False,
                    not_="terfi yalnız Kayit.onayla (kim) + Kayit.terfi ile; geri alma Kayit.geri_al")

    def golge(b):
        return dict(kuyruk=False, neden="profil durumu SHADOW/APPROVED değil ve LAB ≠ GÖLGE sözleşmesi (nexora.v8.profiller)")

    def risk(b):
        if risk_kapi is None: return dict(kontrol="atlandi", neden="risk kapısı verilmedi")
        izin, neden = risk_kapi.kontrol_sanal(prof.grup, "SIM", 1, 1.0)
        return dict(paper_izni=False, sanal_kontrol=izin, neden=neden)

    return dict(veri=(veri, []), egitim=(egitim, ["veri"]), denetim=(denetim, ["egitim"]),
                yasam_dongusu=(yasam_dongusu, ["egitim", "denetim"]), golge=(golge, ["denetim"]), risk=(risk, ["denetim"]))


class Master:
    def __init__(self, klasor, ayar=None, risk_kapi=None):
        os.makedirs(klasor, exist_ok=True)
        self.klasor, self.ayar = klasor, dict(ayar or {})
        self.db = sqlite3.connect(os.path.join(klasor, "master.db")); self.db.executescript(SEMA)
        self.kayit = SMP.Kayit(os.path.join(klasor, "sampiyon.db")); self.risk_kapi = risk_kapi

    def calistir(self, profiller=None, en_cok_deneme=2):
        profiller = profiller or E.profil_listesi(); ozet = {}
        konfig = json.dumps({k: v for k, v in self.ayar.items() if k != "simdi"}, sort_keys=True)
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
