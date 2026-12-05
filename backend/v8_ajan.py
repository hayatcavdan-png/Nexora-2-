"""NEXORA 8.0.2 yerel denetim ajanı (çevrimdışı). Ağ yok, emir yok, üretim veritabanına yazmaz; yalnız --cikti klasörüne yazar.

Adımlar: profiller (27 profil durumu) → sözleşmeler → tarih defteri (kapalı dış dönemler) → manifest doğrulama (--veri verilirse)
→ kartlar (ölçülmüş ısınma) → rapor. Kesilirse aynı komut kaldığı adımdan devam eder (kontrol noktası: <cikti>/ajan.db).

Kullanım: python3 v8_ajan.py --cikti /tmp/v8 [--veri lab_klasoru] [--karne nexora/veri/havuz_karne.json]
Master AI (madde 6): NEXORA_RUNTIME=dev python3 v8_ajan.py --cikti /tmp/v8 --usta [--profil HL_015 | (hepsi)] [--fixture]
  profil başına veri → özellik → optimizasyon → eğitim → denetim → gölge → risk (nexora.v8.usta); veri yalnız <cikti>/gelen/ dosya
  sözleşmesiyle; durum <cikti>/giden/<profil>.json. PAPER izni vermez, terfi etmez.
"""
import argparse, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def adimlar(arg):
    from nexora import gosterge_havuzu as GH
    from nexora.v8 import dogrulama as DOG, kartlar as KR, manifest as MAN, profiller as PR, sozlesme as SOZ
    karne = GH.karne_yukle(arg.karne)

    def profiller(_): p = PR.ozet(karne); return dict(sayac=p["sayac"], onayli=p["onayli"], profil={x["id"]: x["durum"] for x in p["profiller"]})
    def sozlesmeler(_): return SOZ.ozet()
    def tarih(_):
        with open(os.path.join(os.path.dirname(PR.__file__), "..", "veri", "v8_tarih_defteri.json"), encoding="utf-8") as f:
            return [list(x) for x in DOG.kullanilmis_dis_donemler(json.load(f))]
    def manifest(_):
        if not arg.veri: return dict(durum="veri klasörü verilmedi (ham arşiv repoda yok)")
        m = MAN.oku(arg.veri); return dict(durum="var" if m else "yok", dosya=len((m or {}).get("girdiler") or {}))
    def kartlar(_): return KR.ozet(karne)
    def rapor(b):
        out = {k: b[k] for k in ("profiller", "sozlesmeler", "tarih", "manifest", "kartlar")}
        with open(os.path.join(arg.cikti, "v8_ajan_rapor.json"), "w", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False, indent=1)
        return dict(yazildi="v8_ajan_rapor.json")
    return dict(profiller=(profiller, []), sozlesmeler=(sozlesmeler, []), tarih=(tarih, []), manifest=(manifest, []),
                kartlar=(kartlar, []), rapor=(rapor, ["profiller", "sozlesmeler", "tarih", "manifest", "kartlar"]))


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--cikti", required=True); ap.add_argument("--veri"); ap.add_argument("--karne")
    ap.add_argument("--usta", action="store_true"); ap.add_argument("--profil"); ap.add_argument("--fixture", action="store_true")
    ap.add_argument("--deneme", type=int, default=10)
    arg = ap.parse_args(argv)
    os.makedirs(arg.cikti, exist_ok=True)
    if arg.usta:
        if os.getenv("NEXORA_RUNTIME") not in ("dev", "test"):
            print("Master AI eğitim hattı yalnız araştırma ortamında: NEXORA_RUNTIME=dev|test"); return 2
        import v8_egitim as EG
        from nexora.v8 import usta
        pr = [EG.profil_bul(arg.profil)] if arg.profil else EG.tum_profiller()
        s = usta.calistir(arg.cikti, pr, butce=dict(deneme=arg.deneme), fixture=arg.fixture)
        print(json.dumps({k: dict(hata=v["hata"], atlandi=v["atlandi"]) for k, v in s.items()}, ensure_ascii=False))
        return 0
    from nexora.v8.ajan import Ajan
    s = Ajan(os.path.join(arg.cikti, "ajan.db"), "v8_denetim").calistir(adimlar(arg), dict(_girdi=[arg.veri, arg.karne]))
    print(json.dumps(s, ensure_ascii=False))
    return 0 if not s["hata"] else 1


if __name__ == "__main__":
    sys.exit(main())
