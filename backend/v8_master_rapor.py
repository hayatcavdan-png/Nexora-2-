"""NEXORA 8 master komut teslim raporlarının MAKİNE ÜRETİMİ kısmı (salt okur; ağ, emir, üretim DB'si yok).

Çıktı (docs/v80/master_final/): gosterge_envanteri.json (124 kart + parametre kapsamı + karne 8.0.1 eğitim seçimi),
parametre_kapsami.json, kripton_envanteri.json, uzun_tf_orneklem.json. Kaynaklar: kartlar.kartlar, parametre_zekasi,
nexora/veri/havuz_karne.json (8.0.1, 2026-12-05 09:00 UTC), nexora/veri/kripton_katalog.json, veri_kapsami.orneklem.
Gösterge başına doğrulama / canlı gölge performansı karnede TUTULMUYOR → alanlar 'kayitta_yok' (uydurulmaz).
Kullanım: python3 v8_master_rapor.py ../docs/v80/master_final
"""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def gosterge_envanteri():
    from nexora.v8 import egitim as E, kartlar as KR, parametre_zekasi as PZ
    karne = json.load(open(os.path.join(os.path.dirname(__file__), "nexora", "veri", "havuz_karne.json"), encoding="utf-8"))
    sira = {x["kod"]: x for x in karne["secim"]["siralama"]}; kap = PZ.kapsam()["kart"]
    hucre = {}
    for g, v in karne["gruplar"].items():
        for h in v.get("hucreler", []):
            for x in h.get("gostergeler") or []:
                hucre.setdefault(x["kod"], []).append(dict(grup=g, tf=h["tf"], hucre_durum=h["durum"], egitim_deger=x.get("deger"),
                                                           egitim_p=x.get("p"), elendi=x.get("elendi"), kume=x.get("kume"),
                                                           model_agirligi=x.get("agirlik")))
    out = []
    for k in KR.kartlar({}):
        kod = k["kod"]; pk = kap[kod]; kp = pk["kod_parametrik"]
        uzay = (E.OZ[kp][1] if kp in E.OZ else None)
        s = sira.get(kod, {})
        out.append(dict(kod=kod, ad=k.get("ad"), formul=k.get("formul"), formul_surum=k.get("kart_surum"), kaynak=k.get("kaynak"),
                        lisans=k.get("lisans"), varsayilan_parametre=k.get("parametre"), parametre_kapsami=pk["durum"],
                        parametrik_kod=kp, arama_araligi=uzay, parametrik_varsayilan=E.VARSAYILAN.get(kp) if kp else None,
                        optimize_edilmis_parametre="kayitta_yok (V4 gerçek eğitimi bekleniyor; varsayılan optimize sayılmaz)",
                        isinma_mum=k.get("isinma_mum"), gereken_veri=k.get("veri"), nedensellik=k.get("yeniden_cizim"),
                        available_at=k.get("available_at"), rol=k.get("rol"), etiket_aile=k.get("aile_ad") or k.get("aile"),
                        bagimsiz_veri_ailesi="eğitim verisinde hesaplanır (aile v3); 8.0.1 karnesinde kümeler: aşağıda 'hucreler'",
                        havuzda_8_0_1=bool(s.get("havuzda")), egitim_sirasi=s.get("sira"), egitim_puani=s.get("puan"),
                        kopya_8_0_1=s.get("kopya"), hucreler=hucre.get(kod, []),
                        dogrulama_performansi="kayitta_yok (karne gösterge başına doğrulama tutmuyor)",
                        canli_golge_performansi="kayitta_yok (gösterge başına canlı gölge ayrıştırması yok)",
                        durum="karantina/elendi" if any(h["elendi"] for h in hucre.get(kod, [])) else
                              ("havuzda" if s.get("havuzda") else "havuz_disi"),
                        kullanildigi_profiller="27 profilin tamamı (ortak havuz; profil başına seçim eğitimde)"))
    return dict(kaynak="kartlar.kartlar + havuz_karne.json 8.0.1 (2026-12-05 09:00 UTC) + parametre_zekasi", kart=len(out),
                havuzda=sum(1 for x in out if x["havuzda_8_0_1"]), gostergeler=out)


def kripton_envanteri():
    k = json.load(open(os.path.join(os.path.dirname(__file__), "nexora", "veri", "kripton_katalog.json"), encoding="utf-8"))
    oz = k["ozet"]; from collections import Counter
    durum = Counter(g.get("durum") for g in k["gostergeler"])
    return dict(ozet=oz, eksik=dict(kataloglanmamis_video=oz["kanal_video"] - oz["kataloglanan"],
                                    stratejiye_donusup_test_edilmeyen=oz["stratejiye_donusen"] - oz["strateji"],
                                    tespit_edilip_eklenmeyen=oz["gosterge_adi"] - oz["eklenen_gosterge"]),
                gosterge_durum=dict(durum),
                eklenmeyen=[dict(ad=g["ad"], kod=g.get("kod"), durum=g.get("durum"), neden=g.get("neden"))
                            for g in k["gostergeler"] if g.get("durum") not in ("eklendi", "mevcut", "eşdeğer")],
                altyazi=oz.get("altyazi"), kayitli_video=len(k["videolar"]),
                kural="yeni YouTube araştırması başlatılmadı; 70 göstergenin otomatik eklenmesi hedeflenmedi")


def uzun_tf():
    from nexora.v8 import veri_kapsami as VK
    out = []
    for dk in (60, 120, 180, 240):
        for parca in (26, 10, 5, 1):
            for isn in (400, 147):
                r = VK.orneklem(179, dk, dk, dk, isinma_bar=isn, parca=parca)
                out.append(dict(mum_dk=dk, parca=parca, isinma_bar=isn, dis_bagimsiz=r["dis_bagimsiz"], gel_bagimsiz=r["gel_bagimsiz"],
                                yeterli=r["dis_yeterli"]))
    return dict(tur="ANALİTİK TAHMİN (veri_kapsami.orneklem; gerçek eğitim sonucu değil)", gun=179, satirlar=out,
                not_="400 = eski ortak ısınma (arama uzayı üst sınırı), 147 = yeni taban; parça = kopuk veri parçası sayısı (BTC/ETH 26)")


def main(argv=None):
    hedef = (argv or sys.argv[1:] or [os.path.join(os.path.dirname(__file__), "..", "docs", "v80", "master_final")])[0]
    os.makedirs(hedef, exist_ok=True)
    from nexora.v8 import parametre_zekasi as PZ
    for ad, f in (("gosterge_envanteri.json", gosterge_envanteri), ("parametre_kapsami.json", PZ.kapsam),
                  ("kripton_envanteri.json", kripton_envanteri), ("uzun_tf_orneklem.json", uzun_tf)):
        with open(os.path.join(hedef, ad), "w", encoding="utf-8") as fh: json.dump(f(), fh, ensure_ascii=False, indent=1, default=str)
    print(hedef)


if __name__ == "__main__":
    main()
