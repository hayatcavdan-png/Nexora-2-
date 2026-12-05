"""P0-3: bileşik profil / veri anahtarı ve katı manifest. Karışık, eksik, kaydı olmayan ya da hash'i tutmayan dosya reddedilir;
var olan kayıt üstüne yazılmaz (yeni sürüm = yeni anahtar)."""
import fcntl
import hashlib, json, os
from dataclasses import asdict, dataclass

MANIFEST_AD = "V8_MANIFEST.json"
MANIFEST_SURUM = "v8-manifest-1"


@dataclass(frozen=True)
class Anahtar:
    grup: str
    venue: str
    urun: str
    sembol: str
    veri_surum: str
    formul_surum: str
    mum_sn: int
    vade_sn: int
    karar_sn: int
    model_surum: str = ""

    def kimlik(self):
        return "|".join(str(v) for v in asdict(self).values())


def sha256_dosya(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for p in iter(lambda: f.read(1 << 20), b""): h.update(p)
    return h.hexdigest()


def oku(klasor):
    yol = os.path.join(klasor, MANIFEST_AD)
    if not os.path.exists(yol): return None
    with open(yol, encoding="utf-8") as f: m = json.load(f)
    if m.get("surum") != MANIFEST_SURUM: raise ValueError(f"manifest sürümü desteklenmiyor: {m.get('surum')}")
    return m


def kaydet(klasor, dosya, anahtar, satir, t_ilk, t_son, ustune_yaz=False):
    """Dosyayı manifeste ekler. Aynı dosya adı farklı hash/anahtarla zaten kayıtlıysa ValueError (sessiz üstüne yazma yok)."""
    with open(os.path.join(klasor, MANIFEST_AD + ".lock"), "a") as kilit:
        fcntl.flock(kilit, fcntl.LOCK_EX)
        return _kaydet_kilitli(klasor, dosya, anahtar, satir, t_ilk, t_son, ustune_yaz)


def _kaydet_kilitli(klasor, dosya, anahtar, satir, t_ilk, t_son, ustune_yaz):
    m = oku(klasor) or dict(surum=MANIFEST_SURUM, girdiler={})
    h = sha256_dosya(os.path.join(klasor, dosya))
    yeni = dict(anahtar=asdict(anahtar), kimlik=anahtar.kimlik(), sha256=h, satir=int(satir), t_ilk=t_ilk, t_son=t_son)
    eski = m["girdiler"].get(dosya)
    if eski is not None and eski != yeni and not ustune_yaz:
        raise ValueError(f"{dosya}: manifestte farklı içerikle kayıtlı; üstüne yazılmaz (yeni sürüm anahtarı kullanın)")
    m["girdiler"][dosya] = yeni
    gecici = os.path.join(klasor, MANIFEST_AD + ".tmp")
    with open(gecici, "w", encoding="utf-8") as f: json.dump(m, f, ensure_ascii=False, sort_keys=True, indent=1)
    os.replace(gecici, os.path.join(klasor, MANIFEST_AD))
    return yeni


def dogrula(klasor, dosyalar, grup, mum_sn, hash_kontrol=True):
    """Hücrenin dosyaları: hepsi manifestte, aynı grup / venue / ürün / veri ve formül sürümü / mum / vade, hash tutuyor.
    BTC hücresinde tek sembol. Dönüş: ortak anahtar alanları (dict). Hata: ValueError."""
    m = oku(klasor)
    if m is None: raise ValueError(f"{MANIFEST_AD} yok: manifestsiz veri kabul edilmez")
    if not dosyalar: raise ValueError("hücrede dosya yok")
    ortak = None
    for f in dosyalar:
        g = m["girdiler"].get(f)
        if g is None: raise ValueError(f"{f}: manifestte kayıt yok")
        a = g["anahtar"]
        if a["grup"] != grup or int(a["mum_sn"]) != int(mum_sn):
            raise ValueError(f"{f}: anahtar uyuşmuyor ({a['grup']}/{a['mum_sn']} ≠ {grup}/{mum_sn})")
        if hash_kontrol and sha256_dosya(os.path.join(klasor, f)) != g["sha256"]:
            raise ValueError(f"{f}: SHA256 manifestle uyuşmuyor")
        sabit = {k: a[k] for k in ("venue", "urun", "veri_surum", "formul_surum", "vade_sn", "karar_sn")}
        if ortak is None: ortak = sabit
        elif sabit != ortak: raise ValueError(f"{f}: karışık hücre (venue/ürün/sürüm/vade farklı): {sabit} ≠ {ortak}")
    if grup == "btc":
        semboller = {m["girdiler"][f]["anahtar"]["sembol"] for f in dosyalar}
        if len(semboller) != 1 or len(dosyalar) != 1: raise ValueError(f"BTC hücresi tek sembol/tek dosya: {sorted(semboller)}")
    return ortak


def kurtar(klasor, uzanti=".npz"):
    """Süreç ölümü kurtarma (NPZ yayımlandı ama manifest kaydı yazılmadan süreç öldü / manifest kaydı var ama dosya yok).
    Manifestte kaydı olmayan veri dosyaları silinmez: `_yetim/` altına taşınır (yeniden üretim aynı adı kullanabilsin, kanıt kalsın).
    Kaydı olup dosyası olmayan girdiler manifestten çıkarılmaz; rapor edilir (sessiz düzeltme yok). Dönüş: dict(yetim, kayip)."""
    with open(os.path.join(klasor, MANIFEST_AD + ".lock"), "a") as kilit:
        fcntl.flock(kilit, fcntl.LOCK_EX)
        m = oku(klasor) or dict(girdiler={})
        kayitli = set(m["girdiler"])
        yetim = sorted(f for f in os.listdir(klasor) if f.endswith(uzanti) and f not in kayitli)
        if yetim:
            hedef = os.path.join(klasor, "_yetim"); os.makedirs(hedef, exist_ok=True)
            for f in yetim: os.replace(os.path.join(klasor, f), os.path.join(hedef, f))
        kayip = sorted(f for f in kayitli if not os.path.exists(os.path.join(klasor, f)))
        return dict(yetim=yetim, kayip=kayip)
