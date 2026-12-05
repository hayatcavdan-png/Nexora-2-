"""P1-OVERFIT: iç içe kronolojik katlar, etiket aralığı purge + embargo, dış test fiziksel izolasyonu ve gelecek-değişmezlik testi.

  - Eğitim satırı i, doğrulama penceresi [v0, v1) ile etiket aralığı [t_i, t_i + vade) kesişiyorsa PURGE edilir.
  - Doğrulamadan sonra `embargo_sn` boyunca eğitim satırı alınmaz (otokorelasyon sızıntısı).
  - Eşik / ağırlık / eleme seçimleri yalnız iç katların katdışı sonuçlarıyla yapılır; dış dönem (dogrulama/test) seçimde okunmaz.
  - Kullanılmış dış dönemler (DOT_DATE_REGISTRY_V06 + 8.0.1 karne dönemleri) yeniden optimizasyona giremez.
"""
import calendar


def _ts(s):
    y, m, d = (int(x) for x in s.split("-")); return calendar.timegm((y, m, d, 0, 0, 0))


def kronolojik_katlar(t, n_kat, vade_sn, embargo_sn=0):
    """t: sıralı karar anları (liste/dizi). Dönüş: [(egitim_indeksleri, dogrulama_indeksleri)] — ileri yürüyen (expanding)
    pencere: kat k doğrulaması k. dilim, eğitim yalnız ÖNCEKİ dilimler (purge + embargo uygulanmış)."""
    n = len(t)
    if n_kat < 2 or n < n_kat * 2: return []
    sinir = [int(round(i * n / (n_kat + 1))) for i in range(n_kat + 2)]
    out = []
    for k in range(1, n_kat + 1):
        v_bas, v_bit = sinir[k], sinir[k + 1]
        v0 = t[v_bas]
        egitim = [i for i in range(v_bas) if t[i] + vade_sn <= v0 - embargo_sn]
        if egitim: out.append((egitim, list(range(v_bas, v_bit))))
    return out


def ic_secim(t, adaylar, puanla, n_kat, vade_sn, embargo_sn=0):
    """Her aday parametre için iç katlarda katdışı puan; en yüksek ORTANCA puanlı aday seçilir (tek kata aşırı uyum yok).
    puanla(aday, egitim_idx, dogrulama_idx) → puan ya da None (yetersiz). Dönüş: (aday, {aday: [puanlar]})."""
    katlar = kronolojik_katlar(t, n_kat, vade_sn, embargo_sn)
    sonuc = {}
    for a in adaylar:
        ps = [p for e, d in katlar if (p := puanla(a, e, d)) is not None]
        if len(ps) == len(katlar) and ps: sonuc[a] = ps
    if not sonuc: return None, {}
    ortanca = lambda v: sorted(v)[len(v) // 2]
    en = max(sonuc, key=lambda a: (ortanca(sonuc[a]), -adaylar.index(a)))
    return en, sonuc


def kullanilmis_dis_donemler(kayit):
    """DOT_DATE_REGISTRY_V06 benzeri kayıttan optimizasyona KAPALI [bas, bit) aralıkları (UTC epoch)."""
    out = []
    for p in kayit.get("prior") or []:
        if "outer" in p.get("use", "") and p.get("interval"):
            out.append((p.get("asset", "?"), _ts(p["interval"][0]), _ts(p["interval"][1]), p["stage"]))
    v6 = kayit.get("v06") or {}
    for ad, iv in v6.items():
        if "outer" in ad and isinstance(iv, list) and len(iv) == 2 and all(isinstance(x, str) for x in iv):
            out.append(("v06", _ts(iv[0]), _ts(iv[1]), ad))
    return out


def optimizasyon_izni(bas, bit, kapali):
    """[bas, bit) eğitim/optimizasyon penceresi kullanılmış bir dış dönemle kesişiyorsa (False, neden)."""
    for varlik, a, b, ad in kapali:
        if bas < b and a < bit: return False, f"kullanılmış dış dönemle kesişiyor: {varlik} {ad}"
    return True, None


def gelecek_degismezligi(seri, karar_fn, kesim, bozucu):
    """Gelecek girdileri değiştirince geçmiş kararlar değişmemeli. seri[:kesim] aynı, seri[kesim:] bozucu ile değişir.
    karar_fn(seri) → kesim'e kadar her adımın kararı (liste). Dönüş: farklı karar indeksleri (boş = geçti)."""
    a = karar_fn(seri)[:kesim]
    b = karar_fn(list(seri[:kesim]) + [bozucu(x) for x in seri[kesim:]])[:kesim]
    return [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
