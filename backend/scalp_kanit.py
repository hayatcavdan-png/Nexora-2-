"""G12.1 — Üretim kanıt anlık görüntüsü çözümleyicisi (SALT OKUNUR; dosya okur, rapor yazar; DB'ye ve servise dokunmaz).

Girdi: PRODUCTION_EVIDENCE.json (sunucudan alınmış TOPLAM sayılar: pencereler 15 dk … 7 gün, hesap×durum, geçersiz nedenleri,
coin×vade profilleri, WS hata sayaçları, strateji durumları, şemalar, kaynak SHA'ları).
Çıktı: makine okunur JSON (+ isteğe bağlı Markdown).

Sınırlar (rapora da yazılır): veri TOPLAMDIR; işlem başına zaman damgası yoktur → blok bootstrap / bağımlılık modeli kurulamaz,
yalnız bağımsızlık varsayan testler ve Holm düzeltmesi verilir; gölge işlemler aynı coin/zamanda çok stratejiden geldiği için
örnekler BAĞIMLIDIR (etkin örnek sayısı daha küçüktür) → p-değerleri iyimserdir. Ölçüm SABİT VADELİ PROXY'dir
(Pocket-Option benzeri 60/180/300 sn, ödeme 0.85); perpetual (kaldıraçlı vadeli) kâr/zarar ÖLÇÜLMEMİŞTİR. Kârlılık iddiası yoktur."""
import argparse, json, math, sys

from scalp_denetim import neden_grubu, wilson_alt

ODEME = 0.85
BASABAS = 1 / (1 + ODEME)
PENCERE_ADI = {"15": "15 dk", "30": "30 dk", "60": "1 sa", "180": "3 sa", "360": "6 sa", "1440": "24 sa", "10080": "7 gün"}
BAGLANTI_NEDEN = ("kesildi", "akış sağlıksız", "bayat")


def _hesap(rows):
    d = {}
    for hesap, durum, n in rows: d.setdefault(hesap, {})[durum] = d.setdefault(hesap, {}).get(durum, 0) + n
    return d


def oran(kaz, kay):
    n = kaz + kay
    return dict(n=n, kazanma=round(kaz / n, 4) if n else None, wilson_alt=round(wilson_alt(kaz, n), 4) if n else None)


def p_ust(kaz, n, p0=BASABAS):
    """Tek yönlü H1: oran > p0 (normal yaklaşım). Bağımsızlık varsayar → iyimser."""
    if n == 0: return 1.0
    z = (kaz / n - p0) / math.sqrt(p0 * (1 - p0) / n)
    return 0.5 * math.erfc(z / math.sqrt(2))


def holm(pler):
    """[(ad, p)] → {ad: (p_duzeltilmis, red)} α=0.05."""
    s = sorted(pler, key=lambda x: x[1]); m = len(s); out = {}; onceki = 0.0; dur = False
    for i, (ad, p) in enumerate(s):
        q = min(1.0, max(onceki, (m - i) * p)); onceki = q
        red = (not dur) and p <= 0.05 / (m - i)
        if not red: dur = True
        out[ad] = (round(q, 6), red)
    return out


def pencereler(ev):
    out = {}
    for w, v in sorted(ev["periods"].items(), key=lambda x: int(x[0])):
        g = _hesap(v["accounts"]).get("golge", {})
        kaz, kay, ber, gec = (g.get(k, 0) for k in ("kazandi", "kaybetti", "berabere", "gecersiz"))
        top = kaz + kay + ber + gec
        out[w] = dict(ad=PENCERE_ADI.get(w, w), dk=int(w), kazandi=kaz, kaybetti=kay, **oran(kaz, kay), berabere=ber, gecersiz=gec, sonuclanan=top,
                      gecersiz_orani=round(gec / top, 4) if top else None, acik=g.get("acik", 0),
                      hesaplar=sorted(_hesap(v["accounts"])), aktif_paper=_hesap(v["accounts"]).get("aktif", {}))
    return out


def dilimler(ev):
    """İç içe pencerelerden ÖRTÜŞMEYEN dilimler (ör. 6-24 sa) ve saat başına oranlar: zaman dağılımı / periyodiklik göstergesi."""
    w = sorted(ev["periods"], key=int); P = pencereler(ev); E = ev.get("ws_errors", {}); out = []; once = None
    for k in w:
        a = P[k]; e = E.get(k, {})
        if once is None:
            d = dict(bas_dk=0, son_dk=int(k), sonuclanan=a["sonuclanan"], gecersiz=a["gecersiz"], kaz=a["kazandi"],
                     n=a["n"], ws=e.get("bağlantı hatası"))
        else:
            b = P[once]; eb = E.get(once, {})
            ws = (e.get("bağlantı hatası") - eb.get("bağlantı hatası")) if (k in E and once in E) else None
            d = dict(bas_dk=int(once), son_dk=int(k), sonuclanan=a["sonuclanan"] - b["sonuclanan"], gecersiz=a["gecersiz"] - b["gecersiz"],
                     kaz=a["kazandi"] - b["kazandi"], n=a["n"] - b["n"], ws=ws)
        sa = (d["son_dk"] - d["bas_dk"]) / 60
        d.update(saat=round(sa, 2), sonuc_saat=round(d["sonuclanan"] / sa, 1), gecersiz_orani=round(d["gecersiz"] / d["sonuclanan"], 4) if d["sonuclanan"] else None,
                 ws_hata_saat=round(d["ws"] / sa, 2) if d["ws"] is not None else None, kazanma=round(d["kaz"] / d["n"], 4) if d["n"] else None)
        out.append(d); once = k
    return out


def esit_donem(ev):
    """Son 24 saat ile ÖNCEKİ 6 günün gün başına ortalaması (eşit uzunluk = 1 gün; örtüşmez)."""
    P = pencereler(ev)
    if "1440" not in P or "10080" not in P: return None
    a, b = P["1440"], P["10080"]
    kaz_a = a["kazandi"]; kaz_b = b["kazandi"] - kaz_a; n_b = b["n"] - a["n"]
    gec_b = b["gecersiz"] - a["gecersiz"]; son_b = b["sonuclanan"] - a["sonuclanan"]
    p = (kaz_a + kaz_b) / (a["n"] + n_b); se = math.sqrt(p * (1 - p) * (1 / a["n"] + 1 / n_b))
    z = (kaz_a / a["n"] - kaz_b / n_b) / se if se else 0.0
    return dict(son_24s=dict(n=a["n"], kazanma=a["kazanma"], gecersiz_orani=a["gecersiz_orani"], sonuclanan=a["sonuclanan"]),
                onceki_6g_gunluk=dict(n=round(n_b / 6), kazanma=round(kaz_b / n_b, 4), gecersiz_orani=round(gec_b / son_b, 4),
                                      sonuclanan=round(son_b / 6)),
                fark_z=round(z, 2), p_iki_yonlu=round(math.erfc(abs(z) / math.sqrt(2)), 4),
                not_="toplamlar bağımsızlık varsayar; gün içi örüntü ve bağımlı örnekler nedeniyle p iyimser")


def profiller(ev, pencere="10080", min_n=30):
    rows = ev["periods"][pencere]["profiles"]; d = {}
    for coin, tf, hesap, durum, n in rows:
        if hesap != "golge": continue
        d.setdefault((coin, tf), {})[durum] = n
    out = []
    for (coin, tf), v in sorted(d.items()):
        kaz, kay, gec, ber = v.get("kazandi", 0), v.get("kaybetti", 0), v.get("gecersiz", 0), v.get("berabere", 0)
        top = kaz + kay + gec + ber; o = oran(kaz, kay)
        out.append(dict(coin=coin, tf=tf, **o, gecersiz=gec, berabere=ber, gecersiz_orani=round(gec / top, 4) if top else None,
                        p_basabas_ustu=p_ust(kaz, kaz + kay) if o["n"] >= min_n else None))
    test = [(f"{p['coin']}/{p['tf']}", p["p_basabas_ustu"]) for p in out if p["p_basabas_ustu"] is not None]
    H = holm(test)
    for p in out:
        k = f"{p['coin']}/{p['tf']}"
        p["holm_p"], p["basabas_ustu_anlamli"] = H.get(k, (None, False))
        if p["p_basabas_ustu"] is not None: p["p_basabas_ustu"] = round(p["p_basabas_ustu"], 6)
    return out, len(test)


def gecersiz_gruplari(ev, pencere="10080"):
    g = {}
    for neden, n in ev["periods"][pencere]["invalid"]: g[neden_grubu(neden)] = g.get(neden_grubu(neden), 0) + n
    top = sum(g.values()) or 1
    baglanti = sum(n for k, n in g.items() if any(x in k for x in BAGLANTI_NEDEN))
    return dict(gruplar=dict(sorted(g.items(), key=lambda x: -x[1])), toplam=sum(g.values()),
                baglanti_kaynakli=baglanti, baglanti_payi=round(baglanti / top, 4),
                giris_alinamadi=sum(n for k, n in g.items() if "giriş" in k))


def stratejiler(ev):
    S = ev.get("strategies", []); say = {}
    for s in S: say[s[2]] = say.get(s[2], 0) + 1
    izlenen = [dict(strateji=s[0], tf=s[1], durum=s[2], neden=s[3], ts=s[4]) for s in S if s[2] != "karantina"]
    return dict(durum_sayilari=say, izlenen=izlenen, toplam=len(S),
                kanit_durumu=dict(ev.get("strategy_states", [])), ayrinti="yalnız durum ve gerekçe metni; işlem bazlı ayrıntı kanıtta YOK")


def sema_kontrol(ev, sema_sql=None):
    if sema_sql is None:
        from nexora.scalp_master import SEMA as sema_sql
    import sqlite3
    c = sqlite3.connect(":memory:"); c.executescript(sema_sql)
    out = {}
    for t, kol in ev.get("schemas", {}).items():
        bek = [r[1] for r in c.execute(f"PRAGMA table_info({t})")]
        ure = [r[1] for r in kol]
        out[t] = dict(ok=bek == ure, eksik=[x for x in bek if x not in ure], fazla=[x for x in ure if x not in bek])
    return out


def paper_engelleri(ev):
    st = stratejiler(ev); P = pencereler(ev)
    e = ["BAGIMSIZ_DIS_TEST_YOK"]
    if not ev.get("activation"): e.append("AKTIVASYON_KAPALI")
    if st["durum_sayilari"].get("karantina"): e.append(f"KARANTINA:{st['durum_sayilari']['karantina']}")
    if all(not v["aktif_paper"] for v in P.values()): e.append("AKTIF_PAPER_ISLEM_YOK")
    if P.get("10080", {}).get("kazanma") is not None and P["10080"]["kazanma"] < BASABAS: e.append("GENEL_GOLGE_BASABAS_ALTI")
    return e


def coz(ev):
    pr, m = profiller(ev)
    anlamli = [f"{p['coin']}/{p['tf']}" for p in pr if p["basabas_ustu_anlamli"]]
    return dict(salt_okunur=True, olcum_turu="SABIT_VADE_PROXY", perpetual="OLCULMEDI", basabas=round(BASABAS, 4), odeme=ODEME,
                kaynak_sha=ev.get("source_hashes"), sema=sema_kontrol(ev), pencereler=pencereler(ev), dilimler=dilimler(ev),
                ws_hatalari=ev.get("ws_errors"), esit_donem=esit_donem(ev), gecersiz=gecersiz_gruplari(ev),
                profiller=pr, coklu_test=dict(yontem="Holm", test_sayisi=m, anlamli=anlamli, alfa=0.05,
                                             uyari="bağımlı örnekler; anlamlılık kârlılık kanıtı değildir"),
                stratejiler=stratejiler(ev), acik_hesaplar=ev.get("open_accounts"), paper_engelleri=paper_engelleri(ev),
                karar="WAIT", bayraklar=dict(orders_submitted=False, auto_paper_activation=False, production_changed=False))


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("kanit"); a.add_argument("--out", required=True)
    o = a.parse_args(argv)
    with open(o.kanit, encoding="utf-8") as f: ev = json.load(f)
    r = coz(ev)
    with open(o.out, "w", encoding="utf-8") as f: json.dump(r, f, ensure_ascii=False, indent=1)
    p = r["pencereler"]
    print(f"7 gün: n={p['10080']['n']} kazanma={p['10080']['kazanma']} (başa baş {r['basabas']}); geçersiz oranı {p['10080']['gecersiz_orani']}; "
          f"Holm sonrası başa baş üstü anlamlı profil: {len(r['coklu_test']['anlamli'])}/{r['coklu_test']['test_sayisi']}; karar {r['karar']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
