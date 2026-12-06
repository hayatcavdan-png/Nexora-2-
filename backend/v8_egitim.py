"""Madde 5 CLI: 27 profil eğitim hattı (araştırma). Üretim sunucusunda ÇALIŞMAZ (NEXORA_RUNTIME=dev|test gerekir).

Örnekler (backend klasöründen):
  NEXORA_RUNTIME=dev python3 v8_egitim.py --fixture --profil HL_015 --deneme 20 --cikti /tmp/egitim
  NEXORA_RUNTIME=dev python3 v8_egitim.py --veri hl_eth_1m.npz --profil HL_015 --model lightgbm --cikti /tmp/egitim
  NEXORA_RUNTIME=dev python3 v8_egitim.py --fixture --hepsi --deneme 5 --ablasyon-yok --cikti /tmp/egitim

--veri: 1 dk OHLCV NPZ (t: int64 UTC başlangıç sn, o/h/l/c/v float). Kaynağı ve lisansı doğrulanmamış veri kullanılmaz; Dot ham
arşivi gelince manifestiyle verilir. --fixture sonuçları performans kanıtı DEĞİLDİR (kanit_turu=fixture).
Çıktı: <cikti>/<profil>.json artefaktları + ozet.json. Canlı karneye, profil kaydına ya da veritabanına yazılmaz.
"""
import argparse, json, os, resource, sys, time

import numpy as np

from nexora.v8 import egitim as E, onbellek as OB
from nexora.v8 import profiller as PR


FIXTURE_GUN = 110                       # 240 dk profilinde ≥ 600 tam mum


def profil_bul(pid):
    for grup, kisa, _ in PR.GRUPLAR:
        for bar in PR.BARLAR:
            if f"{kisa}_{bar:03d}" == pid: return dict(id=pid, grup=grup, mum_dk=bar)
    raise SystemExit(f"bilinmeyen profil: {pid} (ör. HL_015, BTC_240, SC_001)")


def tum_profiller():
    return [dict(id=f"{kisa}_{bar:03d}", grup=grup, mum_dk=bar) for grup, kisa, _ in PR.GRUPLAR for bar in PR.BARLAR]


class _Sabit:
    """Feed kimliği bir kez hesaplanır (27 kez SHA-256 yok)."""

    def __init__(self, ob, kim): self.ob, self.kim = ob, kim

    def al(self, m1, bar, uret): return self.ob.al(m1, bar, uret, kimlik=self.kim)


def veri_oku(yol):
    d = np.load(yol)
    eksik = [k for k in ("t", "o", "h", "l", "c", "v") if k not in d.files]
    if eksik: raise SystemExit(f"{yol}: alan eksik {eksik}")
    return {k: d[k] for k in ("t", "o", "h", "l", "c", "v")}


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    k = a.add_mutually_exclusive_group(required=True); k.add_argument("--profil"); k.add_argument("--hepsi", action="store_true")
    v = a.add_mutually_exclusive_group(required=True); v.add_argument("--veri"); v.add_argument("--fixture", action="store_true")
    a.add_argument("--model", default="lojistik", choices=("lojistik", "lightgbm", "xgboost"))
    a.add_argument("--motor", default="otomatik", choices=("otomatik", "yerel"))
    a.add_argument("--deneme", type=int, default=E.BUTCE["deneme"]); a.add_argument("--sure", type=int, default=E.BUTCE["sure_sn"])
    a.add_argument("--ic-kat", type=int, default=E.BUTCE["ic_kat"]); a.add_argument("--vade", type=int, default=1)
    a.add_argument("--bellek-mb", type=int, default=2048, help="süreç adres alanı üst sınırı (RLIMIT_AS)")
    a.add_argument("--ablasyon-yok", action="store_true"); a.add_argument("--cikti", required=True)
    a.add_argument("--tohum", type=int, default=7)
    x = a.parse_args(argv)
    if os.getenv("NEXORA_RUNTIME") not in ("dev", "test"):
        raise SystemExit("eğitim yalnız araştırma ortamında: NEXORA_RUNTIME=dev|test (üretim sunucusunda ağır eğitim çalışmaz)")
    if x.model != "lojistik" and not E.adaptorler().get(x.model):
        raise SystemExit(f"{x.model} kurulu değil (isteğe bağlı adaptör); lojistik taban her zaman kullanılabilir")
    if x.bellek_mb:
        lim = x.bellek_mb * 1024 * 1024; resource.setrlimit(resource.RLIMIT_AS, (lim, resource.getrlimit(resource.RLIMIT_AS)[1]))
    m1 = E.fixture(n_dk=60 * 24 * FIXTURE_GUN) if x.fixture else veri_oku(x.veri)
    os.makedirs(x.cikti, exist_ok=True)
    ozet = []; ob = OB.BarOnbellek(); kim = OB.feed_kimligi(m1)                 # 27 profil tek feed → bar başına tek birleştirme
    for p in (tum_profiller() if x.hepsi else [profil_bul(x.profil)]):
        bas = time.time()
        try:
            art = E.calistir(m1, p, butce=dict(deneme=x.deneme, sure_sn=x.sure, ic_kat=x.ic_kat), tohum=x.tohum, tur=x.model,
                             motor=x.motor, kanit_turu="fixture" if x.fixture else "gercek_veri", vade=x.vade,
                             ablasyon=not x.ablasyon_yok, onbellek=_Sabit(ob, kim))
        except (ValueError, MemoryError) as e:
            ozet.append(dict(profil=p["id"], durum="hata", neden=f"{type(e).__name__}: {str(e)[:200]}"))
            print(json.dumps(ozet[-1], ensure_ascii=False), flush=True); continue
        with open(os.path.join(x.cikti, f"{p['id']}.json"), "w", encoding="utf-8") as f: json.dump(art, f, ensure_ascii=False)
        h = art["holdout"]
        ozet.append(dict(profil=p["id"], durum="tamam", mum=art["veri"]["mum"], deneme=art["arama"]["deneme"], motor=art["arama"]["motor"],
                         holdout_dlog=h.get("dlog"), holdout_ev=h.get("ev"), aile=len(art["aileler"]), aktivasyon=art["aktivasyon"]["izin"],
                         kanit_turu=art["kanit_turu"], sure_sn=round(time.time() - bas, 2)))
        print(json.dumps(ozet[-1], ensure_ascii=False), flush=True)
    with open(os.path.join(x.cikti, "ozet.json"), "w", encoding="utf-8") as f:
        json.dump(dict(profiller=ozet, maksimum_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                       bellek_siniri_mb=x.bellek_mb, adaptorler=E.adaptorler(), bar_onbellek=ob.rapor()), f, ensure_ascii=False)
    return ozet


if __name__ == "__main__":
    sys.exit(0 if all(o["durum"] == "tamam" for o in main()) else 1)
