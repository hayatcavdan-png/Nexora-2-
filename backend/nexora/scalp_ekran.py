"""7.3/7.4 Scalping Master Robot — sunucu ekran verisi (grup kartı + detay sekmeleri). SALT OKUNUR: servis veritabanlarına yazmaz.
7.4: Kripton Gezegeni indikatör zekâsı sekmesi (katalog, göstergeler, stratejiler, eleme, kombinasyonlar, iddia sınaması, repaint).

Dürüstlük: her sayı veritabanından ya da karne dosyasından gelir; veri yoksa None ("—"). Sinyal skoru ile kazanma olasılığı ayrı alanlardır;
olasılık yalnızca karnede onaylı (örneklem dışı kanıtlı) hücre için verilir. Fiyatlar Hyperliquid'dir; Pocket Option sonucu değildir."""
import json, os, time

from nexora import komuta as K, scalp_lab
from nexora import scalp_master as M
from nexora.scalp_gosterge import AILELER, GOSTERGELER, REJIM_AD
from nexora import kripton_kapi
from nexora import scalp_kripton as KR
from nexora.scalp_strateji import KRIPTON, STRATEJI_ACIKLAMA, STRATEJILER, TEMEL, TERS, TF_SN, strateji_ad

KATALOG_YOL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "veri", "kripton_katalog.json")
_katalog = dict(mtime=None, v=None)
_GOSTERGE_AD = {k: a for k, a, *_ in GOSTERGELER}

SESSIZ_SN = 120
_karne = dict(stamp=None, v=None, identity={})


def karne():
    """Karne ve kimlik aynı baytlardan okunur."""
    stamp = M.scalp_karne_contract.stamp(M.KARNE_YOL)
    if stamp is None:
        _karne.update(stamp=None, v=None, identity={})
        return None
    if _karne["stamp"] != stamp:
        value, identity = M.scalp_karne_contract.load(M.KARNE_YOL, "master")
        _karne.update(stamp=stamp, v=value, identity=identity)
    return _karne["v"]


def katalog():
    """Kripton Gezegeni kanal kataloğu (depoda; herkese açık sayfalardan çıkarılmış alanlar)."""
    try: mt = os.path.getmtime(KATALOG_YOL)
    except OSError: return None
    if _katalog["mtime"] != mt:
        try:
            with open(KATALOG_YOL, encoding="utf-8") as f: _katalog.update(mtime=mt, v=json.load(f))
        except (OSError, ValueError): _katalog.update(mtime=mt, v=None)
    return _katalog["v"]


def _durum(c):
    return {r["k"]: r["v"] for r in K._q(c, "SELECT k, v FROM sm_durum")}


def _json(x):
    try: return json.loads(x) if x else None
    except ValueError: return None


def grup(yol, now, yol_eski=None):
    from nexora import operasyon as O
    c = K._ro(yol)
    if c is None: return None
    try:
        dur = _durum(c)
        if "nakit" not in dur: return None
        aktif = K._q(c, "SELECT * FROM sm_islem WHERE hesap='aktif' ORDER BY id")
        bugun = K.gun_bas(now)
        sinyal_bugun = c.execute("SELECT COUNT(*) FROM sm_islem WHERE hesap='golge' AND karar_ts >= ?", (bugun,)).fetchone()[0]
    finally:
        c.close()
    acik = [x for x in aktif if x["durum"] in ("bekliyor", "acik")]
    kapali = [x for x in aktif if x["durum"] in ("kazandi", "kaybetti", "berabere", "gecersiz") and x["cikis_ts"]]
    acik_tutar = sum(x["tutar"] or 0 for x in acik)
    deger = dur["nakit"] + acik_tutar
    eg = O.Egri([(x["cikis_ts"], x["kz"] or 0.0) for x in kapali], deger, 0.0, now)
    karar = [x for x in kapali if x["durum"] in ("kazandi", "kaybetti")]
    kaz = sum(1 for x in karar if x["durum"] == "kazandi")
    gun_kz = sum(x["kz"] or 0 for x in kapali if x["cikis_ts"] >= bugun)
    gun_bas_deger = deger - gun_kz
    sinir = M.RISK["gunluk_zarar_pct"] * gun_bas_deger if gun_bas_deger > 0 else None
    bilesen = dict(acik=round(100 * len(acik) / M.RISK["maks_acik"]))
    if sinir: bilesen["gunluk_zarar"] = round(100 * max(0.0, acik_tutar - gun_kz) / sinir)
    skor = min(100, max(bilesen.values()))
    nabiz = dur.get("nabiz")
    likidite = _json(dur.get("likidite")) or {}
    uygun = [k for k, v in (likidite.get("coinler") or {}).items() if v.get("uygun")]
    if dur.get("durduruldu"): durum = "durduruldu"
    elif not nabiz or now - nabiz > SESSIZ_SN: durum = "baglanti_yok"
    else: durum = "calisiyor"
    return dict(
        kod="scalp", ad="Scalping", surum="7.4", durum=durum, sermaye=M.BASLANGIC, kullanilabilir=O._yuvarla(dur["nakit"]),
        deger=O._yuvarla(deger), gerceklesen_kz=O._yuvarla(eg.on[-1]), acik_kz=0.0,
        gunluk=O.donem(eg, now, now - bugun), haftalik=O.donem(eg, now, 7 * 86400), aylik=O.donem(eg, now, 30 * 86400),
        acik=len(acik), kapasite=M.RISK["maks_acik"], kapanan=len(karar), basari_pct=round(100 * kaz / len(karar), 1) if karar else None,
        risk=dict(skor=skor, seviye=O.seviye(skor), bilesen=bilesen), sinyal_bugun=sinyal_bugun, takip=len(uygun) * len(TF_SN),
        basabas_pct=round(100 * M.basabas(60), 2), odeme_pct=round(100 * M.ODEME[60]), sure_dk=None, vadeler_sn=list(TF_SN),
        veri_ts=nabiz, veri_yasi_sn=round(now - nabiz) if nabiz else None, kullanilan=O._yuvarla(acik_tutar), seri=O.seri(eg, now),
        _egri=eg, _yol=yol, _yol_eski=yol_eski,
        _acik=[_islem_satiri(x) for x in acik],
        _kapanan=[_islem_satiri(x) for x in sorted(kapali, key=lambda x: -x["cikis_ts"])[:20]])


def _islem_satiri(x):
    """Pozisyonlar sekmesi biçimi (diğer gruplarla ortak alanlar) + Scalping ayrıntısı."""
    return dict(id=x["id"], token=x["coin"], yon="LONG" if x["yon"] > 0 else "SHORT", yon_ad="YUKARI" if x["yon"] > 0 else "AŞAĞI",
                acilis_ts=x["giris_ts"] or x["karar_ts"], opened_ts=x["giris_ts"] or x["karar_ts"], closed_ts=x["cikis_ts"],
                giris_px=x["giris_px"], cikis_px=x["cikis_px"], buyukluk=x["tutar"], cost=x["tutar"], pnl=x["kz"] or 0.0, kz=x["kz"],
                tf=x["tf"], vade_ts=x["vade_ts"], durum=x["durum"], strateji=x["strateji"], strateji_ad=strateji_ad(x["strateji"]),
                skor=x["skor"], aile=x["aile"], olasilik=x["olasilik"], ev=x["ev"], rejim=x["rejim"], rejim_ad=REJIM_AD.get(x["rejim"]),
                kullanilan=[k for k in (x["kullanilan"] or "").split(",") if k],
                kullanilan_ad=[_GOSTERGE_AD.get(k, k) for k in (x["kullanilan"] or "").split(",") if k], gostergeler=_json(x["gostergeler"]),
                neden=x["neden"], sonuc_neden=x["sonuc_neden"])


def _hucre_istat(c, hesap):
    out = {}
    for r in K._q(c, "SELECT * FROM sm_ozet WHERE hesap=?", (hesap,)):
        n = r["kazandi"] + r["kaybetti"]; a, u = scalp_lab.wilson(r["kazandi"], n)
        out[(r["strateji"], r["tf"])] = dict(n=n, kazanan=r["kazandi"], berabere=r["berabere"], gecersiz=r["gecersiz"], kz=round(r["kz"], 2),
                                             oran_pct=round(100 * r["kazandi"] / n, 2) if n else None,
                                             ci_alt=round(100 * a, 2) if n else None, ci_ust=round(100 * u, 2) if n else None)
    return out


def _islem_engelleri(dur, karne_verisi, model_rows):
    saglik = _json(dur.get("saglik")) or {}
    teshis = saglik.get("karar_teshis") or {}
    sayaclar = teshis.get("karar") or {}
    roller = {(r["tf"], r["tur"]) for r in model_rows}
    modeller = (karne_verisi or {}).get("modeller") or {}
    kimlik = saglik.get("karne_kimligi") or {}
    motor_sha = (kimlik.get("master") or {}).get("sha256")
    panel_sha = _karne["identity"].get("sha256")
    global_cells = {(h["strateji"], h["tf"]) for h in (karne_verisi or {}).get("hucreler", [])}
    combination = {(h["strateji"], h["tf"]) for h in
                   ((karne_verisi or {}).get("kripton") or {}).get("kombo_hucreleri", []) if h.get("golge")}
    approved = M.onayli_hucreler(karne_verisi)
    labels = {
        "VETO_KARNE": "Karne finansal onayı yok",
        "VETO_KARNE_KIMLIK": "Karne dosyası değişti, motor yeniden yüklemeli",
        "VETO_SKOR_MIN": "Minimum skor karşılanmadı",
        "VETO_KARANTINA": "Hücre karantinada",
        "VETO_CANLI_TEYIT": "Canlı gölge örneklemi yetersiz",
        "VETO_BASABAS": "Canlı sonuç başa baş altında",
        "VETO_RISK": "Risk limiti",
        "VETO_MANUEL_DURDURMA": "Manuel durdurma",
        "VETO_EV": "Beklenen getiri şartı karşılanmadı",
    }
    return dict(
        odeme_modeli="fixed_expiry",
        kapsama=dict(global_hucre=len(global_cells), arsiv_kombinasyon=len(combination),
                     tarihsel_gorunum=len(global_cells | combination),
                     global_onayli=sum((s, tf, None) in approved for s, tf in global_cells)),
        veto_nedenleri=[dict(kod=k, ad=label, n=sayaclar.get(k, 0) if teshis.get("bas") is not None else None)
                        for k, label in labels.items()],
        manuel_durdurma=bool(dur["durduruldu"]) if "durduruldu" in dur else None,
        manuel_durdurma_ts=dur.get("durdur_ts"),
        karne_vetosu=sayaclar.get("VETO_KARNE", 0) if teshis.get("bas") is not None else None,
        sayac_bas=teshis.get("bas"),
        sayac_nabiz=dur.get("nabiz"),
        karne_kimligi=saglik.get("karne_kimligi"),
        panel_karne_sha256=panel_sha,
        motor_karne_yenileme_gerekli=saglik.get("karne_degisti"),
        karne_kimligi_eslesiyor=(panel_sha == motor_sha) if panel_sha and motor_sha else None,
        model_vadeleri=[
            dict(tf=tf, karne=bool(modeller.get(str(tf))) if karne_verisi else None,
                 aktif_kayit=(tf, "aktif") in roller, golge_kayit=(tf, "golge") in roller)
            for tf in TF_SN
        ],
    )


def detay(g, now, kripton_tam=False):
    """Scalping detay sekmeleri. g: grup() çıktısı (iç alanlarıyla).
    NATIVE V2: Kripton pasifken ana yanıtta Kripton yalnız kısa durum kaydıdır; Kripton/kombinasyon strateji satırları ve Kripton'a özgü
    göstergeler ana listelerde yer almaz. Tam arşiv yalnız isteğe bağlı: kripton_arsiv() (kripton_tam=True)."""
    c = K._ro(g["_yol"])
    if c is None: return {}
    try:
        dur = _durum(c)
        gecmis = K._q(c, "SELECT * FROM sm_islem WHERE hesap='aktif' AND durum IN ('kazandi','kaybetti','berabere','gecersiz') "
                         "ORDER BY id DESC LIMIT 60")
        # gölge tablosu büyük (günde ~30 bin satır): karar zamanı indeksinden geriye doğru yürünür, ilk 60 sonuçlanan alınır
        golge_gecmis = K._q(c, "SELECT * FROM sm_islem INDEXED BY sm_islem_karar WHERE hesap='golge' AND durum IN "
                               "('kazandi','kaybetti','berabere','gecersiz') ORDER BY karar_ts DESC LIMIT 60")
        golge_acik = c.execute("SELECT COUNT(*) FROM sm_islem WHERE hesap='golge' AND durum IN ('bekliyor','acik')").fetchone()[0]
        golge = _hucre_istat(c, "golge"); aktif = _hucre_istat(c, "aktif")
        durumlar = {(r["strateji"], r["tf"]): r for r in K._q(c, "SELECT * FROM sm_strateji")}
        olaylar = K._q(c, "SELECT ts, tur, metin FROM sm_olay ORDER BY id DESC LIMIT 30")
        modeller = K._q(c, "SELECT * FROM sm_model")
        golge7 = {(r["strateji"], r["tf"]): (r["k"] or 0, r["n"] or 0) for r in K._q(
            c, "SELECT strateji, tf, SUM(kazandi) k, SUM(kazandi + kaybetti) n FROM sm_saat WHERE hesap='golge' AND saat >= ? "
               "GROUP BY strateji, tf", (now - 7 * 86400,))}
    finally:
        c.close()
    kr = karne() or {}
    hucre = {(h["strateji"], h["tf"]): h for h in kr.get("hucreler", [])}
    krl = kr.get("kripton") or {}
    kombo = {(h["strateji"], h["tf"]): h for h in krl.get("kombo_hucreleri", [])}
    kombo_kodlar = sorted({h["strateji"] for h in krl.get("kombo_hucreleri", []) if h.get("golge")})
    ters = {(h["strateji"], h["tf"]): h for h in kr.get("ters_hipotez", [])}
    radar = _json(dur.get("radar")) or {}
    tam = kripton_tam or kripton_kapi.aktif()
    if not tam:
        radar["firsat"] = [f for f in radar.get("firsat") or []
                           if f.get("strateji") in TEMEL or f.get("strateji") == M.HAVUZ]
    for f in radar.get("firsat") or []:
        f["strateji_ad"] = strateji_ad(f["strateji"]); f["rejim_ad"] = REJIM_AD.get(f.get("rejim"))
    saglik = _json(dur.get("saglik")) or {}
    # stratejiler: backtest karnesi + canlı gölge + durum
    strat = []
    for s in list(STRATEJILER) + [t + "_ters" for t in TERS] + kombo_kodlar:
        for tf in TF_SN:
            if s.startswith("kk:") and (s, tf) not in kombo: continue
            h = hucre.get((s, tf)) or ters.get((s, tf)) or kombo.get((s, tf)) or {}
            d = durumlar.get((s, tf))
            k7, n7 = golge7.get((s, tf), (0, 0))
            strat.append(dict(strateji=s, ad=strateji_ad(s), aciklama=STRATEJI_ACIKLAMA.get(s) or (KR.kombo_ad(s) if s.startswith("kk:") else None),
                              tf=tf, ters=s.endswith("_ters"),
                              kaynak="kombinasyon" if s.startswith("kk:") else "kripton" if s in KRIPTON else "temel",
                              backtest=dict(skor_min=h.get("skor_min"), dogrulama=_kisa(h.get("dogrulama")), test=_kisa(h.get("test")),
                                            wf=_kisa(h.get("wf")), onay=bool(h.get("onay")), neden=h.get("neden"),
                                            rejim=h.get("rejim_test")) if h else None,
                              golge=golge.get((s, tf)), golge_7g=dict(n=n7, oran_pct=round(100 * k7 / n7, 2) if n7 else None),
                              aktif=aktif.get((s, tf)), durum=d["durum"] if d else "izlemede", durum_neden=d["neden"] if d else None,
                              basabas_pct=round(100 * M.basabas(tf), 2)))
    mod = {}
    for r in modeller:
        m = _json(r["metrik"]) or {}
        mod.setdefault(str(r["tf"]), {})[r["tur"]] = dict(n=r["n"], ts=r["ts"], gozlem=m.get("n"),
                                                          ll_iyilesme_pct=round(100 * (1 - m["ll_golge"] / m["ll_aktif"]), 3) if m.get("ll_aktif") else None,
                                                          sinyal_n=m.get("sinyal_n"), sinyal_oran_pct=round(100 * m["sinyal_kaz"] / m["sinyal_n"], 2) if m.get("sinyal_n") else None)
    for tf, m in (kr.get("modeller") or {}).items():
        mod.setdefault(tf, {})["karne"] = dict(esik=m.get("esik"), egitim_n=m.get("egitim_n"))
    ana = strat if tam else [x for x in strat if x["kaynak"] == "temel"]          # NATIVE V2: karar ekranı Kripton'suz
    gunluk = g.get("gunluk") or {}
    gun_kz = gunluk.get("kz") or 0.0
    portfoy = kr.get("portfoy")
    return dict(
        scalp=dict(
            surum="7.4", paper=True, uyari="PAPER ölçüm · Hyperliquid fiyatı · Pocket Option'daki gerçek sonuç değildir · kâr garantisi yoktur",
            durum_metni=_durum_metni(kr, strat),
            genel=dict(aktif_izinli=sum(1 for x in strat if x["backtest"] and x["backtest"]["onay"] and x["durum"] != "karantina"),
                       onayli_hucre=sum(1 for h in kr.get("hucreler", []) if h.get("onay")), hucre=len(kr.get("hucreler", [])),
                       golge_acik=golge_acik, golge_toplam=sum(v["n"] for v in golge.values()), saglik=saglik,
                       likidite=_json(dur.get("likidite")), son_saatlik=dur.get("son_saatlik"),
                       islem_engelleri=_islem_engelleri(dur, kr, modeller),
                       basabas={str(tf): round(100 * M.basabas(tf), 2) for tf in TF_SN}, odeme={str(tf): M.ODEME[tf] for tf in TF_SN}),
            radar=radar, acik=g["_acik"], gecmis=[_islem_satiri(x) for x in gecmis], golge_gecmis=[_islem_satiri(x) for x in golge_gecmis],
            gostergeler=dict(kutuphane=[dict(kod=k, ad=a, aile=f, aile_ad=AILELER[f], veri=v, canli_yalniz=cy) for k, a, f, v, cy in GOSTERGELER
                                        if tam or k not in kripton_kapi.BAGIMLI_KARTLAR],
                             canli=_json(dur.get("gostergeler"))),
            stratejiler=ana, ogrenme=dict(modeller=mod, olaylar=olaylar,
                                          karantina=[x for x in ana if x["durum"] == "karantina"],
                                            kurallar=dict(canli_teyit_n=M.CANLI_TEYIT_N, karantina_n=M.KARANTINA_N, yz_terfi_n=M.YZ_TERFI_N)),
            kripton=kripton(kr, strat) if tam else kripton_ozet(kr),
            risk=dict(kurallar=M.RISK, gun_kz=gun_kz, acik_risk=g.get("kullanilan"), gun_sinir=round(M.RISK["gunluk_zarar_pct"] * ((g.get("deger") or 0) - gun_kz), 2),
                      portfoy=portfoy, kalibrasyon=kr.get("kalibrasyon"),
                      karne=dict(donem=kr.get("donem"), kaynak=kr.get("kaynak"), toplam_simule=kr.get("toplam_simule"),
                                 coin_hucre=len(kr.get("coin_hucreleri", [])), coin_onayli=sum(1 for h in kr.get("coin_hucreleri", []) if h.get("onay"))))),
        arsiv=_arsiv(g.get("_yol_eski"), now))


def kripton_ozet(kr):
    """NATIVE V2: pasifte ana ekrana giden tek Kripton kaydı (arşiv içeriği yok; sayılar koddan / karneden)."""
    return dict(durum=kripton_kapi.durum(), durum_aciklama=kripton_kapi.DURUM_ACIKLAMA, finansal_etki="ÖLÇÜLMEDİ", arsiv_yolu="/kripton-arsiv",
                strateji_sayisi=len(KRIPTON), kombinasyon_sayisi=len(((kr or {}).get("kripton") or {}).get("kombo_hucreleri") or []),
                ozgu_gosterge_sayisi=len(kripton_kapi.OZGU_GOSTERGELER))


def kripton_arsiv(g, now):
    """NATIVE V2: isteğe bağlı Kripton araştırma arşivi (GET /kripton-arsiv). Karar yolunu etkilemez; yalnız okur."""
    d = detay(g, now, kripton_tam=True).get("scalp") or {}
    return dict(kripton=d.get("kripton"), stratejiler=[x for x in d.get("stratejiler") or [] if x["kaynak"] != "temel"],
                durum=kripton_kapi.durum(), finansal_etki="ÖLÇÜLMEDİ")


def kripton(kr, strat):
    """Kripton Gezegeni indikatör zekâsı: katalog özeti, göstergeler (ayarlarıyla, kaynak erişimi), video stratejileri (1/3/5 dk karne +
    canlı gölge + ters sinyale kadar tut), tek gösterge eleme, kombinasyon geliştirme, iddia sınaması, yeniden çizim denetimi."""
    krl = (kr or {}).get("kripton") or {}
    kat = katalog() or {}
    hucre = {(h["strateji"], h["tf"]): h for h in (kr or {}).get("hucreler", [])}
    satir = {(x["strateji"], x["tf"]): x for x in strat}
    sar = {x["strateji"]: x.get("ters_sinyale_kadar") for x in krl.get("ters_sinyal") or []}
    stratejiler = []
    for s in KRIPTON:
        d = KR.KRIPTON_STRATEJILER[s]
        vadeler = []
        for tf in TF_SN:
            h = hucre.get((s, tf)) or {}; x = satir.get((s, tf)) or {}
            vadeler.append(dict(tf=tf, test=_kisa(h.get("test")), dogrulama=_kisa(h.get("dogrulama")), onay=bool(h.get("onay")),
                                neden=h.get("neden"), golge=x.get("golge"), durum=x.get("durum"), basabas_pct=round(100 * M.basabas(tf), 2)))
        stratejiler.append(dict(strateji=s, ad=d["ad"], olay=KR.atom_ad(d["olay"]), suzgec=[KR.atom_ad(a) for a in d["suzgec"]],
                                gostergeler=[dict(kod=k, ad=_GOSTERGE_AD.get(k, k)) for k in
                                             sorted({g for a in [d["olay"]] + d["suzgec"] for g in KR.atom_gostergeler(a)})],
                                videolar=d["videolar"], video_tf=d.get("video_tf"), iddia=d.get("iddia"), not_=d.get("not_"),
                                vadeler=vadeler, ters_sinyale_kadar=sar.get(s)))
    kombolar = []
    for h in krl.get("kombo_hucreleri") or []:
        x = satir.get((h["strateji"], h["tf"])) or {}
        kombolar.append(dict(strateji=h["strateji"], ad=KR.kombo_ad(h["strateji"]), tf=h["tf"], durum=h.get("durum"), onay=bool(h.get("onay")),
                             neden=h.get("neden"), gostergeler=[dict(kod=k, ad=_GOSTERGE_AD.get(k, k)) for k in h.get("gostergeler") or []],
                             egitim=_kisa(h.get("egitim")), dogrulama=_kisa(h.get("dogrulama")), test=_kisa(h.get("test")),
                             aylik_oos=h.get("aylik_oos"), golge=x.get("golge"), canli_durum=x.get("durum")))
    tekler = [dict(atom=t["atom"], ad=t["ad"], tf=t["tf"], egitim=_kisa(t.get("egitim")), dogrulama=_kisa(t.get("dogrulama")),
                   test=_kisa(t.get("test")), elendi=t.get("elendi"), ters_aday=t.get("ters_aday"), neden=t.get("neden"))
              for t in krl.get("tekler") or []]
    return dict(
        durum=kripton_kapi.durum(), durum_aciklama=kripton_kapi.DURUM_ACIKLAMA, finansal_etki="ÖLÇÜLMEDİ",
        kanal="@kriptongezegeni", katalog=kat.get("ozet"), videolar=kat.get("videolar"), gosterge_kaynak=kat.get("gostergeler"),
        gostergeler=[dict(kod=k, ad=a, aile=f, aile_ad=AILELER[f], veri=v, not_=n) for k, a, f, v, n in KR.KRIPTON_GOSTERGELER],
        stratejiler=stratejiler, tekler=tekler, kombolar=kombolar, denenen=krl.get("denenen"), kurallar=krl.get("kurallar"),
        iddialar=krl.get("iddialar"), repaint=krl.get("repaint"), uretim_ts=krl.get("uretim_ts"),
        uyari="Kanalın iddiaları bağımsız 365 günlük veriyle sınanmıştır; videodaki sözlü ayrıntılar (altyazı oturum gerektirdiği için) "
              "okunamadı. Ücretli/VIP sistemler ve kapalı kaynak kodlar kullanılmadı. Kâr garantisi yoktur.")


def _kisa(k):
    if not k: return None
    return {a: k.get(a) for a in ("n", "oran_pct", "ci_alt", "ci_ust", "net", "pf", "ev", "maks_dusus", "en_uzun_seri", "p_holm", "gecti") if a in k}


def _durum_metni(kr, strat):
    if not kr: return "Backtest karnesi bulunamadı: aktif işlem açılmaz, yalnızca gölgede ölçüm yapılır."
    onay = [x for x in strat if x["backtest"] and x["backtest"]["onay"]]
    if not onay:
        return ("Aktif işlem yok: 365 günlük backtestte hiçbir strateji × vade, başa başın (%54,05) üstünde olduğunu örneklem dışında "
                "kanıtlayamadı. Robot bütün sinyalleri gölgede (sermayesiz) ölçmeye devam ediyor.")
    return f"{len(onay)} hücre backtestte onaylı; aktif işlem için canlı gölgede {M.CANLI_TEYIT_N} işlemlik teyit gerekir."


def _arsiv(yol, now):
    if not yol: return None
    from nexora import operasyon as O
    try: g = O.grup_scalp_71(yol, now)
    except Exception: return None
    if g is None: return None
    return dict(stratejiler=g.get("_stratejiler"), robot=g.get("_robot"), deger=g.get("deger"), kapanan=g.get("kapanan"),
                basari_pct=g.get("basari_pct"), gerceklesen_kz=g.get("gerceklesen_kz"), acik=g.get("acik"),
                not_="7.1 motoru ve Pocket Robot arşivde: yeni işlem açmaz; kayıtlar silinmedi.")


# TURBO V6: summary does not build history, catalog, models or archive.
def turbo_ozet_detay(g, now):
    c = K._ro(g['_yol'])
    if c is None:
        return {}
    try:
        dur = _durum(c)
        golge_acik = c.execute("SELECT COUNT(*) FROM sm_islem WHERE hesap='golge' AND durum IN ('bekliyor','acik')").fetchone()[0]
        golge = _hucre_istat(c, 'golge')
        durumlar = {(r['strateji'], r['tf']): r for r in K._q(c, 'SELECT * FROM sm_strateji')}
        modeller = K._q(c, 'SELECT tf, tur FROM sm_model')
    finally:
        c.close()
    aktif = {}
    golge7 = {}
    kr = karne() or {}
    hucre = {(h['strateji'], h['tf']): h for h in kr.get('hucreler', [])}
    krl = kr.get('kripton') or {}
    kombo = {(h['strateji'], h['tf']): h for h in krl.get('kombo_hucreleri', [])}
    kombo_kodlar = sorted({h['strateji'] for h in krl.get('kombo_hucreleri', []) if h.get('golge')})
    ters = {(h['strateji'], h['tf']): h for h in kr.get('ters_hipotez', [])}
    saglik = _json(dur.get('saglik')) or {}
    strat = []
    for s in list(STRATEJILER) + [t + '_ters' for t in TERS] + kombo_kodlar:
        for tf in TF_SN:
            if s.startswith('kk:') and (s, tf) not in kombo:
                continue
            h = hucre.get((s, tf)) or ters.get((s, tf)) or kombo.get((s, tf)) or {}
            d = durumlar.get((s, tf))
            k7, n7 = golge7.get((s, tf), (0, 0))
            strat.append(dict(strateji=s, ad=strateji_ad(s), aciklama=STRATEJI_ACIKLAMA.get(s) or (KR.kombo_ad(s) if s.startswith('kk:') else None), tf=tf, ters=s.endswith('_ters'), kaynak='kombinasyon' if s.startswith('kk:') else 'kripton' if s in KRIPTON else 'temel', backtest=dict(skor_min=h.get('skor_min'), dogrulama=_kisa(h.get('dogrulama')), test=_kisa(h.get('test')), wf=_kisa(h.get('wf')), onay=bool(h.get('onay')), neden=h.get('neden'), rejim=h.get('rejim_test')) if h else None, golge=golge.get((s, tf)), golge_7g=dict(n=n7, oran_pct=round(100 * k7 / n7, 2) if n7 else None), aktif=aktif.get((s, tf)), durum=d['durum'] if d else 'izlemede', durum_neden=d['neden'] if d else None, basabas_pct=round(100 * M.basabas(tf), 2)))
    gunluk = g.get('gunluk') or {}
    gun_kz = gunluk.get('kz') or 0.0
    portfoy = kr.get('portfoy')
    return dict(scalp=dict(surum='7.4', paper=True, uyari="PAPER ölçüm · Hyperliquid fiyatı · Pocket Option'daki gerçek sonuç değildir · kâr garantisi yoktur", durum_metni=_durum_metni(kr, strat), genel=dict(aktif_izinli=sum((1 for x in strat if x['backtest'] and x['backtest']['onay'] and (x['durum'] != 'karantina'))), onayli_hucre=sum((1 for h in kr.get('hucreler', []) if h.get('onay'))), hucre=len(kr.get('hucreler', [])), golge_acik=golge_acik, golge_toplam=sum((v['n'] for v in golge.values())), saglik=saglik, likidite=_json(dur.get('likidite')), son_saatlik=dur.get('son_saatlik'), islem_engelleri=_islem_engelleri(dur, kr, modeller), basabas={str(tf): round(100 * M.basabas(tf), 2) for tf in TF_SN}, odeme={str(tf): M.ODEME[tf] for tf in TF_SN}), risk=dict(kurallar=M.RISK, gun_kz=gun_kz, acik_risk=g.get('kullanilan'), gun_sinir=round(M.RISK['gunluk_zarar_pct'] * ((g.get('deger') or 0) - gun_kz), 2), portfoy=portfoy, kalibrasyon=kr.get('kalibrasyon'), karne=dict(donem=kr.get('donem'), kaynak=kr.get('kaynak'), toplam_simule=kr.get('toplam_simule'), coin_hucre=len(kr.get('coin_hucreleri', [])), coin_onayli=sum((1 for h in kr.get('coin_hucreleri', []) if h.get('onay')))))))
