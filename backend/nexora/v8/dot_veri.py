"""Madde 10: Dot ham verisinin DOĞRULANARAK içe alınması (model aktivasyonu YOK).

Girdi: 1 dk OHLCV (NPZ: t/o/h/l/c/v ya da CSV başlığı t,o,h,l,c,v; t = UTC dakika başı epoch sn) + manifest JSON
{sha256 (kaynak dosyanın), kaynak, lisans, varlik, venue}. Kabul koşulları (biri tutmazsa içe alınmaz, neden yazılır):
  - manifest alanları dolu, kaynak dosyanın SHA-256'sı manifestle aynı;
  - t artan, tekrarsız, dakika başına hizalı; o/h/l/c sonlu ve > 0; h ≥ max(o, c), l ≤ min(o, c); v ≥ 0 ve sonlu.
Boşluklar (eksik dakikalar) hata değildir, sayılıp raporlanır. Kullanılmış dış dönemlerle (8.0.1 / Dot V04–V06, tarih defteri)
kesişen aralıklar `kullanilmis_donem` alanında listelenir: bu aralıklar YENİ holdout sayılmaz. Çıktı usta dosya sözleşmesidir:
gelen/<profil>.npz + gelen/<profil>.json; `aktivasyon` her zaman False.
Kullanım: python3 -m nexora.v8.dot_veri --kaynak dot.npz --manifest dot.json --profil HL_015 --klasor /tmp/usta/gelen
"""
import argparse, hashlib, json, os, tempfile

import numpy as np

from nexora.v8 import dogrulama as DOG

ALANLAR = ("t", "o", "h", "l", "c", "v")
MANIFEST = ("sha256", "kaynak", "lisans", "varlik", "venue")
TARIH_DEFTERI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "veri", "v8_tarih_defteri.json")


def sha256(yol):
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for p in iter(lambda: f.read(1 << 20), b""): h.update(p)
    return h.hexdigest()


def oku(yol):
    if yol.endswith(".csv"):
        a = np.genfromtxt(yol, delimiter=",", names=True, dtype=float)
        eksik = [k for k in ALANLAR if k not in (a.dtype.names or ())]
        if eksik: raise ValueError(f"CSV alanı eksik {eksik}")
        d = {k: np.atleast_1d(a[k]) for k in ALANLAR}
    else:
        z = np.load(yol, allow_pickle=False)
        eksik = [k for k in ALANLAR if k not in z.files]
        if eksik: raise ValueError(f"NPZ alanı eksik {eksik}")
        d = {k: np.asarray(z[k]) for k in ALANLAR}
    t = d["t"].astype(float)
    if not np.all(np.isfinite(t)) or np.any(t != np.round(t)): raise ValueError("t tam sayı epoch saniye olmalı")
    d["t"] = d["t"].astype(np.int64)
    for k in ALANLAR[1:]: d[k] = d[k].astype(np.float64)
    return d


def dogrula_ohlcv(d):
    """(rapor, hatalar). hatalar boşsa veri sözleşmeye uygundur."""
    hata = []; n = len(d["t"])
    if n == 0: return dict(satir=0), ["boş veri"]
    if any(len(d[k]) != n for k in ALANLAR): return dict(satir=n), ["alan uzunlukları farklı"]
    t = d["t"]; o, h, l, c, v = (d[k] for k in ALANLAR[1:])
    dt = np.diff(t)
    if np.any(t % 60 != 0): hata.append(f"dakika başına hizasız satır: {int(np.sum(t % 60 != 0))}")
    if np.any(dt == 0): hata.append(f"tekrar eden zaman: {int(np.sum(dt == 0))}")
    if np.any(dt < 0): hata.append(f"geriye giden zaman: {int(np.sum(dt < 0))}")
    fiyat = np.vstack([o, h, l, c])
    if not np.all(np.isfinite(fiyat)) or np.any(fiyat <= 0):
        hata.append("sonlu olmayan ya da ≤ 0 fiyat")
    else:
        bozuk = (h < np.maximum(o, c) - 1e-12) | (l > np.minimum(o, c) + 1e-12) | (h < l)
        if np.any(bozuk): hata.append(f"OHLC tutarsız satır: {int(np.sum(bozuk))}")
    if not np.all(np.isfinite(v)) or np.any(v < 0): hata.append("negatif / sonlu olmayan hacim")
    bosluk = int(np.sum(dt[dt > 60] // 60 - 1)) if n > 1 else 0
    return dict(satir=n, t_ilk=int(t[0]), t_son=int(t[-1]), eksik_dakika=bosluk,
                kapsama=round(n / max(1, (int(t[-1]) - int(t[0])) // 60 + 1), 6), sifir_hacim=int(np.sum(v == 0))), hata


def kullanilmis_kesisim(t_ilk, t_son, defter=None):
    """Tarih defterindeki kullanılmış dış dönemlerle [t_ilk, t_son] kesişimleri (yeni holdout sayılmaz). Defter yoksa None."""
    try:
        with open(defter or TARIH_DEFTERI, encoding="utf-8") as f: kayit = json.load(f)
    except (OSError, ValueError):
        return None
    return [dict(varlik=v, donem=ad, bas=max(a, t_ilk), bit=min(b, t_son + 60)) for v, a, b, ad in DOG.kullanilmis_dis_donemler(kayit)
            if a < t_son + 60 and t_ilk < b]


def _atomik(yol, yaz):
    klasor = os.path.dirname(os.path.abspath(yol)); fd, gec = tempfile.mkstemp(dir=klasor, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            yaz(f); f.flush(); os.fsync(f.fileno())
        os.replace(gec, yol)
    except BaseException:
        if os.path.exists(gec): os.remove(gec)
        raise


def ice_aktar(kaynak, manifest, profil, klasor, defter=None):
    """Dönüş: (kabul, üst bilgi / red nedeni). Kabul edilirse gelen/<profil>.npz + .json yazılır."""
    try:
        with open(manifest, encoding="utf-8") as f: m = json.load(f)
    except (OSError, ValueError) as e:
        return False, dict(neden=f"manifest okunamadı: {e}")
    eksik = [k for k in MANIFEST if not m.get(k)]
    if eksik: return False, dict(neden=f"manifest alanı eksik {eksik}")
    if sha256(kaynak) != m["sha256"]: return False, dict(neden="kaynak dosyanın SHA-256'sı manifestle tutmuyor")
    try:
        d = oku(kaynak)
    except (OSError, ValueError) as e:
        return False, dict(neden=f"veri okunamadı: {e}")
    rapor, hata = dogrula_ohlcv(d)
    if hata: return False, dict(neden="; ".join(hata), dogrulama=rapor)
    os.makedirs(klasor, exist_ok=True)
    npz = os.path.join(klasor, f"{profil}.npz")
    _atomik(npz, lambda f: np.savez(f, **d))
    ust = dict(sha256=sha256(npz), kaynak=m["kaynak"], lisans=m["lisans"], varlik=m["varlik"], venue=m["venue"],
               kaynak_sha256=m["sha256"], dogrulama=rapor, kullanilmis_donem=kullanilmis_kesisim(rapor["t_ilk"], rapor["t_son"], defter),
               kanit_turu="gercek_veri", aktivasyon=False,
               not_="kullanılmış dönemler yeni holdout değildir; PAPER aktivasyonu ayrı manuel onay ister")
    _atomik(os.path.join(klasor, f"{profil}.json"), lambda f: f.write(json.dumps(ust, ensure_ascii=False).encode()))
    return True, ust


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--kaynak", required=True); a.add_argument("--manifest", required=True)
    a.add_argument("--profil", required=True); a.add_argument("--klasor", required=True)
    x = a.parse_args(argv)
    ok, u = ice_aktar(x.kaynak, x.manifest, x.profil, x.klasor)
    print(json.dumps(dict(kabul=ok, **u), ensure_ascii=False))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
