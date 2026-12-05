"""8.0 İndikatör Havuzu ekranı (/havuz, yalnız kurucu). Karne (havuz_lab.py) + canlı gölge ölçümleri. Örnek veri YOK:
karne ya da ölçüm yoksa ilgili alan boş döner ve uygulama "—" / "Veri alınamadı" gösterir."""
import json, os, sqlite3, time

from nexora import gosterge_havuzu as GH, havuz_golge as HG
from nexora.gosterge_havuzu import GOSTERGE_AD

DURUM_AD = dict(onay="Onaylı", golge="Gölgede ölçülüyor", elendi="Elendi", karantina="Karantina (kullanılmış dış dönem)")


def _vade_ad(sn):
    sn = int(sn)
    return f"{sn // 60} dk" if sn < 3600 else f"{sn // 3600} saat" if sn < 86400 else f"{sn // 86400} gün"


def _ozet_olcum(o, olcut):
    if not o: return None
    if olcut == "ikili":
        return dict(n=o.get("n"), oran=o.get("oran"), ci_alt=o.get("ci_alt"), ev=o.get("ev"))
    return dict(n=o.get("n"), donem=o.get("donem"), ort=o.get("ort"), alt=o.get("alt"), isabet=o.get("isabet"), degisim=o.get("degisim"))


def _hucre(h):
    olcut = h.get("olcut")
    return dict(tf=h["tf"], vade_sn=h["vade_sn"], ad=f"{_vade_ad(h['tf'])} mum → {_vade_ad(h['vade_sn'])}", durum=h.get("durum"),
                durum_ad=DURUM_AD.get(h.get("durum"), h.get("durum")), neden=h.get("neden"), olcut=olcut,
                esik=(h.get("model") or {}).get("esik"), okunan_ort=h.get("okunan_ort"), okunan_min=h.get("okunan_min"),
                aylik_olumlu=h.get("aylik_olumlu"), donem=h.get("donem"),
                kumeler=[dict(ad=k["ad"], agirlik=k["agirlik"], uyeler=[GOSTERGE_AD.get(u, u) for u in k["uyeler"]])
                         for k in sorted(h.get("kumeler") or [], key=lambda x: -abs(x["agirlik"]))],
                elenen=sum(1 for r in h.get("gostergeler") or [] if r.get("elendi")),
                egitim=_ozet_olcum(h.get("egitim"), olcut), dogrulama=dict(_ozet_olcum(h.get("dogrulama"), olcut) or {},
                                                                            p_holm=(h.get("dogrulama") or {}).get("p_holm")) if h.get("dogrulama") else None,
                test=_ozet_olcum(h.get("test"), olcut))


def scalp_canli(yol=None):
    """Scalping'de 'havuz' stratejisinin canlı gölge sonuçları (Master'ın özet sayaçları; ayrıntı tablosu taranmaz)."""
    yol = yol or os.getenv("SCALP_MASTER_DB", "nexora_scalp_master.db")
    if not os.path.exists(yol): return None
    db = sqlite3.connect(f"file:{yol}?mode=ro", uri=True, timeout=10)
    try:
        rows = db.execute("SELECT tf, kazandi, kaybetti FROM sm_ozet WHERE hesap='golge' AND strateji='havuz'").fetchall()
    except sqlite3.Error:
        return None
    finally:
        db.close()
    return [dict(tf=tf, ad=_vade_ad(tf), kazandi=k, kaybetti=l, n=k + l, oran=round(100 * k / (k + l), 2) if k + l else None)
            for tf, k, l in sorted(rows)]


def v8_ozet(karne):
    """8.0.2 ek alanı (Android 27 profil bölümü). Mevcut alanlar değişmez. Hata olursa ekran düşmez, nedeni yazılır."""
    try:
        from nexora.v8 import DURUMLAR, profiller as PR, sozlesme as SOZ
        p = PR.ozet(karne)
        return dict(var=True, durum_surum=p["surum"], durumlar=list(DURUMLAR), sayac=p["sayac"], onayli=p["onayli"],
                    profiller=[{k: x[k] for k in ("id", "grup", "grup_ad", "mum_dk", "tahmin_ufku_dk", "karar_sikligi_dk", "vade_dk",
                                                  "hizalama", "durum", "neden", "pilot", "aday")} |
                               dict(sozlesme_esit=x["urun"]["esit"], eski_model=(x["eski_model"] or {}).get("durum"),
                                    bagimsiz_aile=(x["eski_model"] or {}).get("bagimsiz_aile")) | profil_baglari(x["id"])
                               for x in p["profiller"]],
                    portfoy=portfoy_ozet(),
                    sozlesmeler={k: dict(kod=v.kod, durum=v.durum()[0], neden=v.durum()[1], hash=v.hash()) for k, v in SOZ.HEPSI.items()},
                    kurallar=p["kural"], karne_formul=(karne or {}).get("formul_surum", "8.0.1"), otomatik_paper=False)
    except Exception as e:                                       # pragma: no cover — ekran hiçbir koşulda düşmesin
        return dict(var=False, hata=f"{type(e).__name__}: {str(e)[:120]}")


VERI_KLASORU = os.path.join(os.path.dirname(os.path.abspath(__file__)), "veri")


def _json(yol):
    try:
        with open(yol, encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError):
        return None


def profil_baglari(pid, egitim_dir=None, usta_dir=None):
    """Profil kartı bağları (SALT OKUNUR): son eğitim artefaktı (v8_egitim CLI), Master AI iş durumu (v8_ajan --usta giden/) ve
    risk / model durumu. Dosya yoksa alan None — uygulama durum üretmez; PAPER izni her zaman False."""
    e = _json(os.path.join(egitim_dir or os.getenv("NEXORA_V8_EGITIM_DIR") or os.path.join(VERI_KLASORU, "v8_egitim"), f"{pid}.json"))
    u = _json(os.path.join(usta_dir or os.getenv("NEXORA_V8_USTA_DIR") or os.path.join(VERI_KLASORU, "v8_usta"), "giden", f"{pid}.json"))
    egitim = None if not e else dict(
        kanit_turu=e.get("kanit_turu"), model=(e.get("model") or {}).get("tur"), model_hash=e.get("model_hash"),
        gosterge=len(e.get("gostergeler") or []), aile=len(e.get("aileler") or []), parametre=e.get("parametre"),
        holdout_dlog=(e.get("holdout") or {}).get("dlog"), holdout_ev=(e.get("holdout") or {}).get("ev"),
        motor=(e.get("arama") or {}).get("motor"), deneme=(e.get("arama") or {}).get("deneme"),
        aktivasyon=bool((e.get("aktivasyon") or {}).get("izin")), aktivasyon_neden=((e.get("aktivasyon") or {}).get("neden") or [])[:3])
    ad = (u or {}).get("adimlar") or {}
    ajan = None if not u else dict(ozet=u.get("ozet"), hata=u.get("hata") or {}, denetim=(ad.get("denetim") or {}).get("karar"),
                                   golge_etiket=(ad.get("golge") or {}).get("olgun_etiket_bu_model"),
                                   sampiyon=(ad.get("risk") or {}).get("sampiyon"))
    return dict(egitim=egitim, ajan=ajan, risk=dict(paper_izni=False, otomatik_terfi=False,
                                                    neden="yeni PAPER aktivasyonu ayrı manuel onay + bağımsız kanıt ister"))


def portfoy_ozet(yol=None):
    """Ortak v8 portföyü (salt okunur; dosya yoksa oluşturulmaz)."""
    from nexora.v8 import portfoy as PF
    yol = yol or os.getenv("NEXORA_V8_PORTFOY") or PF.VARSAYILAN_YOL
    if not os.path.exists(yol): return dict(var=False, kill=None, acik=0)
    k = sqlite3.connect(f"file:{yol}?mode=ro", uri=True)
    try:
        acik = k.execute("SELECT grup, COUNT(*), COALESCE(SUM(tutar),0) FROM v8p_poz WHERE durum='acik' GROUP BY grup").fetchall()
        kill = (k.execute("SELECT v FROM v8p_ayar WHERE k='kill'").fetchone() or [None])[0]
    finally:
        k.close()
    return dict(var=True, kill=kill == "1", acik=sum(r[1] for r in acik), gruplar={r[0]: dict(acik=r[1], risk=round(r[2], 4)) for r in acik})


def ekran(now=None, karne=None, havuz_db=None, scalp_db=None):
    now = now or time.time()
    karne = GH.karne_yukle() if karne is None else karne
    gruplar = []
    lab = {}                                          # gösterge → [{grup, vade, isabet, elendi, küme, ağırlık}]
    for kod, G in ((karne or {}).get("gruplar") or {}).items():
        hs = G.get("hucreler") or []
        gruplar.append(dict(kod=kod, ad=G.get("ad"), aciklama=G.get("aciklama"), olcut=G.get("olcut"), hucreler=[_hucre(h) for h in hs]))
        for h in hs:
            for r in h.get("gostergeler") or []:
                lab.setdefault(r["kod"], []).append(dict(grup=G.get("ad"), grup_kod=kod, hucre_durum=h.get("durum"), vade=_vade_ad(h["tf"]), isabet=r.get("deger"), n=r.get("n"),
                                                         elendi=bool(r.get("elendi")), neden=r.get("neden"), kume=r.get("kume"),
                                                         agirlik=r.get("agirlik")))
    kart = []
    for k in GH.kartlar(karne):
        L = lab.get(k["kod"]) or []
        kart.append(dict(k, lab=L, kullanilan_hucre=sum(1 for x in L if not x["elendi"] and x["kume"]), elenen_hucre=sum(1 for x in L if x["elendi"])))
    golge = HG.ozet(havuz_db, now)
    sayac = {d: sum(1 for G in gruplar for h in G["hucreler"] if h["durum"] == d) for d in DURUM_AD}
    if not sayac["karantina"]: del sayac["karantina"]       # 8.0.1 karnesinde alan yok (ekran sözleşmesi değişmez)
    secilen, _ = GH.secim(karne)
    sec = (karne or {}).get("secim") or {}
    return dict(surum="8.0.1", mod="PAPER", karne_var=bool(karne), karne_uretim=(karne or {}).get("uretim"),
                en_az_gosterge=GH.EN_AZ_GOSTERGE, gosterge_sayisi=len(kart), yon_oyu=len(GH.YON_SIRA), hucre_sayac=sayac,
                havuz_boyu=GH.HAVUZ_BOYU, aday_sayisi=len(GH.YON_SIRA), secilen_sayisi=None if secilen is None else len(secilen),
                secim=dict(yontem=sec.get("yontem"), donem=sec.get("donem")) if secilen else None,
                kartlar=kart, gruplar=gruplar, v8=v8_ozet(karne),
                canli=dict(scalping=scalp_canli(scalp_db), btc=golge.get("btc"), hl=golge.get("hl"), servis_var=golge.get("var"),
                           nabiz=golge.get("nabiz"), veri_yasi_sn=golge.get("veri_yasi_sn"), son_hata=golge.get("son_hata")),
                kurallar=[
                    f"Havuz: {len(GH.YON_SIRA)} aday gösterge yalnız EĞİTİM verisiyle sıralanır; en iyi {GH.HAVUZ_BOYU} tanesi havuza "
                    "girer. Eğitimde oyu aynı olan iki gösterge (kopya) tek sayılır. Doğrulama ve test dönemleri seçime girmez; "
                    "seçimden sonra sınanır.",
                    f"Her kararda havuzdaki göstergelerden en az {GH.EN_AZ_GOSTERGE} tanesinin verisi okunur; daha azsa karar verilmez.",
                    "Aynı bilgiyi veren göstergeler (eğitim verisinde oy korelasyonu ≥ 0,6) tek küme oyu kullanır; bağımsız teyit gibi sayılmaz.",
                    "Tek başına bilgi taşımayan gösterge elenir. Küme ağırlıkları ve eşik yalnız eğitim verisiyle belirlenir; eksi ağırlık ters yön demektir.",
                    "Onay: doğrulamada Holm düzeltmeli anlamlılık + dokunulmamış testte alt sınır eşiği + test aylarının en az %60'ı olumlu.",
                    "Scalping: onaylı hücre ve canlı gölgede ≥ 100 işlemlik teyit olmadan aktif PAPER işlem açılmaz.",
                    "BTC ve Hyperliquid: havuz yalnızca gölgede ölçülür (laboratuvarda elenen hücre de canlıda ölçülmeye devam eder); "
                    "o grupların motor kararları değişmez. Gerçek para yok."])
