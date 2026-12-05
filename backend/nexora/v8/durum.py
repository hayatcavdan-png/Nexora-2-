"""Madde 1 (restart / ısınma): sürümlü gösterge checkpoint'i ve gösterge başına ölçülmüş yakınsama tablosu.

İki yol, ikisi de nedensel:
  1. CHECKPOINT (birincil): v2 `Gostergeler` nesnesi son tf-mumundan sonra diske yazılır. Yeniden başlatmada yalnız
     formül sürümü + gösterge kodu hash'i + zaman dilimi tutar ve sıradaki tf-mumu tam `son_t + tf` ise yüklenir → kesintisiz
     çalışmayla BİREBİR aynı vektör / skor / karar (pickle tam durumu taşır). Uymazsa soğuk başlangıç.
  2. REPLAY (yedek): checkpoint yoksa ya da geçersizse motor soğuk başlar; v2 model, üyelerinden biri için son sıfırlamadan bu
     yana görülen mum sayısı (`g["n"]`) `veri/v8_yakinsama.json` gereğinden azsa ABSTAIN eder. Tablo ölçülmüştür (sentetik),
     dış tohumlarda sınanmıştır; gerçek piyasa kanıtı değildir.
Checkpoint dosyası yalnız bu sürecin kendi yazdığı yerel dosyadır (ağdan / kullanıcıdan gelmez); yine de başlıktaki SHA-256 ile
yük doğrulanmadan açılmaz. Üretim veritabanına yazılmaz.
"""
import hashlib, json, os, pickle, tempfile

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YAKINSAMA_YOLU = os.path.join(KOK, "veri", "v8_yakinsama.json")
DURUM_KLASORU = os.path.join(KOK, "veri", "v8_durum")
KOD_DOSYALARI = ("scalp_gosterge.py", "scalp_kripton.py", "havuz_ek.py", "gosterge_havuzu.py")
CP_SURUM = 1
BASLIK_MAX = 4096


def _yukle_tablo(yol=YAKINSAMA_YOLU):
    """(hazır mum, oturum sn): hazır = max(ölçülmüş çelişki yakınsaması, kendi ısınması) — restart tarafında None ya da farklı
    olup skoru değiştirebilecek son mum; oturum göstergeleri (VWAP, gün/hafta açılışı, pivot) süreyle."""
    try:
        with open(yol, encoding="utf-8") as f: d = json.load(f)
        return {k: int(v) for k, v in d.get("hazir", d["gerek"]).items()}, {k: int(v) for k, v in d.get("oturum_sn", {}).items()}
    except (OSError, ValueError, KeyError):
        return None, None


YAKINSAMA, OTURUM_SN = _yukle_tablo()


def gerek(k):
    """Göstergenin restart sonrası güvenilir olması için gereken mum sayısı (tablo yoksa güvenli taraf: None)."""
    if YAKINSAMA is None: return None
    return YAKINSAMA.get(k, 0)


def yakinsamamis(uyeler, n, sn=None):
    """Model üyelerinden son sıfırlamadan bu yana `n` mum / `sn` saniye ile henüz hazır olmayanlar (tablo / n yoksa hepsi).
    Oturum göstergesi için sn bilinmiyorsa hazır sayılmaz."""
    if n is None or YAKINSAMA is None: return sorted(uyeler)
    return sorted(k for k in uyeler if n < YAKINSAMA.get(k, 0) or (k in OTURUM_SN and (sn is None or sn < OTURUM_SN[k])))


def gerek_sn(uyeler):
    return max([OTURUM_SN.get(k, 0) for k in uyeler] + [0]) if OTURUM_SN else 0


_KOD = None


def kod_hash():
    global _KOD
    if _KOD is None:
        h = hashlib.sha256()
        for ad in KOD_DOSYALARI:
            with open(os.path.join(KOK, ad), "rb") as f: h.update(ad.encode() + b"\0" + f.read())
        _KOD = h.hexdigest()[:16]
    return _KOD


def kaydet(yol, durumlar):
    """durumlar: {tf: (son_t, Gostergeler)}. Atomik yazım (geçici dosya + fsync + os.replace). Dönüş: {tf: başlık}."""
    kayit = {}
    for tf, (son_t, gs) in durumlar.items():
        yuk = pickle.dumps(gs, protocol=pickle.HIGHEST_PROTOCOL)
        kayit[int(tf)] = (dict(cp=CP_SURUM, formul=gs.surum, kod=kod_hash(), tf=int(tf), son_t=int(son_t), n=int(gs.say),
                               sha=hashlib.sha256(yuk).hexdigest()), yuk)
    klasor = os.path.dirname(os.path.abspath(yol)); os.makedirs(klasor, exist_ok=True)
    fd, gecici = tempfile.mkstemp(dir=klasor, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            for tf, (b, yuk) in sorted(kayit.items()):
                bb = json.dumps(b, sort_keys=True).encode()
                f.write(len(bb).to_bytes(4, "big") + bb + len(yuk).to_bytes(8, "big") + yuk)
            f.flush(); os.fsync(f.fileno())
        os.replace(gecici, yol)
    except BaseException:
        if os.path.exists(gecici): os.remove(gecici)
        raise
    return {tf: b for tf, (b, _) in kayit.items()}


def oku(yol, formul):
    """({tf: (başlık, Gostergeler)}, {tf: red nedeni}) — yalnız checkpoint sürümü, formül sürümü ve gösterge kodu hash'i tutan,
    SHA-256'sı doğrulanan kayıtlar açılır. Dosya yoksa ({}, {})."""
    out, red = {}, {}
    try:
        with open(yol, "rb") as f: veri = f.read()
    except OSError:
        return out, red
    i = 0
    while i < len(veri):
        try:
            bn = int.from_bytes(veri[i:i + 4], "big"); i += 4
            if bn > BASLIK_MAX: raise ValueError("başlık boyu")
            b = json.loads(veri[i:i + bn]); i += bn
            yn = int.from_bytes(veri[i:i + 8], "big"); i += 8
            yuk = veri[i:i + yn]; i += yn
        except ValueError:
            red["dosya"] = "bozuk kayıt"; break
        tf = b.get("tf")
        if len(yuk) != yn or hashlib.sha256(yuk).hexdigest() != b.get("sha"): red[tf] = "SHA-256 tutmuyor"; continue
        if b.get("cp") != CP_SURUM: red[tf] = "checkpoint sürümü farklı"; continue
        if b.get("formul") != formul: red[tf] = f"formül sürümü farklı ({b.get('formul')} ≠ {formul})"; continue
        if b.get("kod") != kod_hash(): red[tf] = "gösterge kodu değişmiş (hash farklı) → soğuk başlangıç"; continue
        out[tf] = (b, pickle.loads(yuk))
    return out, red


def devam_edebilir_mi(baslik, ilk_t):
    """Checkpoint, bu tf'de sıradaki mum `ilk_t` ile kesintisiz mi? (son_t + tf == ilk_t)"""
    return baslik is not None and int(baslik["son_t"]) + int(baslik["tf"]) == int(ilk_t)


def yol(coin, klasor=None):
    ad = "".join(ch for ch in str(coin) if ch.isalnum() or ch in "-_")[:32] or "x"
    return os.path.join(klasor or DURUM_KLASORU, f"{ad}.ckpt")
