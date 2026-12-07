"""NEXORA 8.0.2 yerel denetim ajanı (çevrimdışı). Ağ yok, emir yok, üretim veritabanına yazmaz; yalnız --cikti klasörüne yazar.

Adımlar: profiller (27 profil durumu) → sözleşmeler → tarih defteri (kapalı dış dönemler) → manifest doğrulama (--veri verilirse)
→ kartlar (ölçülmüş ısınma) → rapor. Kesilirse aynı komut kaldığı adımdan devam eder (kontrol noktası: <cikti>/ajan.db).

Kullanım: python3 v8_ajan.py --cikti /tmp/v8 [--veri lab_klasoru] [--karne nexora/veri/havuz_karne.json]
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


def master(arg):
    """Kapanış görevi 5–6: Master AI + 27 uzman ajan (eğitim hattı). --fixture N: sentetik 1 dk (yalnız işlev testi; performans
    kanıtı değil). --veri: dosya sözleşmesi <veri>/<grup>/*.npz + V8_MANIFEST.json. Ağ / emir / üretim DB yazımı yok."""
    from nexora.v8 import egitim as E, master as MS
    from nexora.v8.portfoy import PortfoyKapisi
    profs = [p for p in E.profil_listesi() if not arg.profil or p.id in arg.profil.split(",")]
    kapi = PortfoyKapisi(os.path.join(arg.cikti, "portfoy_sanal.db"), deger=1000.0)
    ayar = dict(veri=arg.veri, fixture=arg.fixture, butce=arg.butce, model=arg.model)
    if arg.yaris: ayar["yaris"] = True                    # 8 aday model yarışı + artefakt kaydet/yükle doğrulaması
    m = MS.Master(arg.cikti, ayar, risk_kapi=kapi)
    s = m.calistir(profs)
    with open(os.path.join(arg.cikti, "v8_master_rapor.json"), "w", encoding="utf-8") as f: json.dump(s, f, ensure_ascii=False, indent=1)
    from nexora.v8 import motor27 as M27                  # 27 motor durum tablosu + motor başına bileşen dosyası
    M27.yaz(arg.cikti, M27.tablo(arg.cikti))
    print(json.dumps(dict(profil=s["profil"], sayac=s["sayac"]), ensure_ascii=False))
    return 0 if all(not v["hata"] for v in s["profiller"].values()) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--cikti", required=True); ap.add_argument("--veri"); ap.add_argument("--karne")
    ap.add_argument("--master", action="store_true", help="27 uzman ajanlı eğitim hattı")
    ap.add_argument("--fixture", type=int, default=0); ap.add_argument("--butce", type=int, default=8)
    ap.add_argument("--model", default="lojistik"); ap.add_argument("--profil")
    ap.add_argument("--yaris", action="store_true", help="8 aday model yarışı (LightGBM/XGBoost/River/Optuna/…)")
    arg = ap.parse_args(argv)
    os.makedirs(arg.cikti, exist_ok=True)
    if arg.master: return master(arg)
    from nexora.v8.ajan import Ajan
    s = Ajan(os.path.join(arg.cikti, "ajan.db"), "v8_denetim").calistir(adimlar(arg), dict(_girdi=[arg.veri, arg.karne]))
    print(json.dumps(s, ensure_ascii=False))
    return 0 if not s["hata"] else 1


if __name__ == "__main__":
    sys.exit(main())
