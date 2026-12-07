"""Arşiv kapsamı ve örneklem yeterliliği — bilimsel hesap (güvenlik şartları DÜŞÜRÜLMEZ).

1) Neden 1.576.425 mumun yalnız 323.903'ü geliştirmede: V06 geliştirme penceresi `v8_tarih_defteri.json` → 2025-11-18..2026-02-01
   (75 gün). 75 × 1440 × 3 coin = 324.000 dk; eksik dakikalar düşülünce 323.903. Diğer tarihler ya önceki DIŞ (outer) testlerdi
   ya da hiç kullanılmadı.
2) Ek kullanılabilir eğitim verisi: arşiv aralığından, defterdeki BÜTÜN dış pencereler (varlık ayrımı yapmadan, kurala göre
   "black out across assets") çıkarılır; kalan = geliştirmeye eklenebilir (önceki dış testlerin bağımsızlığı korunur, o tarihler
   ne eğitime ne optimizasyona girer). Önceki GELİŞTİRME pencereleri (V04/V05 BTC) yeniden eğitimde kullanılabilir — test değildi.
3) Yeni bağımsız dış test: yalnız arşivin SONRASI (hiç görülmemiş tarih) ve strateji dondurulduktan sonra.
4) Örneklem: tam bar − ısınma − etiket olgunlaşması (ufuk) − dış blok (%20); örtüşen etiketler yüzünden etkin örnek ≈ bağımsız
   (örtüşmeyen) karar sayısı = n / max(ufuk_bar, karar_bar). Kabul eşiği IST.EN_AZ_ETKIN (100) dış blokta.
"""
import datetime as dt
import json, os

GUN = 86400
VERI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "veri")


def _ts(s): return int(dt.datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=dt.timezone.utc).timestamp())
def _gun(a, b): return (b - a) / GUN


def defter(yol=None):
    with open(yol or os.path.join(VERI, "v8_tarih_defteri.json"), encoding="utf-8") as f: return json.load(f)


def dis_pencereler(d):
    """Defterdeki bütün dış / test pencereleri (tüm varlıklar) — birleşik, sıralı [(bas, bit)]."""
    p = [(_ts(x["interval"][0]), _ts(x["interval"][1])) for x in d.get("prior", []) if "interval" in x and "outer" in x["use"]]
    p += [(_ts(v[0]), _ts(v[1])) for k, v in (d.get("v06") or {}).items() if "outer" in k and isinstance(v, list)]
    return _birlestir(p)


def gelistirme_pencereleri(d):
    p = [(_ts(x["interval"][0]), _ts(x["interval"][1])) for x in d.get("prior", []) if "interval" in x and x["use"] == "development"]
    v = (d.get("v06") or {}).get("development")
    if v: p.append((_ts(v[0]), _ts(v[1])))
    return _birlestir(p)


def _birlestir(p):
    out = []
    for a, b in sorted(p):
        if out and a <= out[-1][1]: out[-1] = (out[-1][0], max(out[-1][1], b))
        else: out.append((a, b))
    return out


def _cikar(aralik, kesik):
    out = [aralik]
    for a, b in kesik:
        yeni = []
        for x, y in out:
            if b <= x or a >= y: yeni.append((x, y)); continue
            if x < a: yeni.append((x, a))
            if b < y: yeni.append((b, y))
        out = yeni
    return out


def kapsam(arsiv_bas="2025-11-18", arsiv_bit="2026-11-18", coin=3, d=None):
    """Dönüş: dict(v06_gelistirme_gun, kullanilabilir[(bas,bit,gün)], ek_gun, dis_gun, yeni_dis_baslangic)."""
    d = d or defter(); A = (_ts(arsiv_bas), _ts(arsiv_bit))
    dis = [(max(a, A[0]), min(b, A[1])) for a, b in dis_pencereler(d) if b > A[0] and a < A[1]]
    serbest = _cikar(A, dis)
    v06 = (d["v06"]["development"][0], d["v06"]["development"][1])
    v06g = _gun(_ts(v06[0]), _ts(v06[1]))
    fmt = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d")
    kul = [(fmt(a), fmt(b), round(_gun(a, b), 2)) for a, b in serbest]
    toplam = sum(x[2] for x in kul)
    return dict(arsiv=[arsiv_bas, arsiv_bit], arsiv_gun=_gun(*A), v06_gelistirme=list(v06), v06_gelistirme_gun=v06g,
                v06_gelistirme_dk_3coin=int(v06g * 1440 * coin),
                dis_pencereler=[(fmt(a), fmt(b), round(_gun(a, b), 2)) for a, b in dis], dis_gun=round(sum(_gun(a, b) for a, b in dis), 2),
                kullanilabilir=kul, kullanilabilir_gun=round(toplam, 2), ek_gun=round(toplam - v06g, 2),
                ek_dk_3coin=int((toplam - v06g) * 1440 * coin), yeni_dis_baslangic=arsiv_bit,
                kural="dış pencereler (tüm varlıklar) eğitim/optimizasyona girmez; yeni dış test yalnız arşiv sonrası tarih")


def orneklem(gun, mum_dk, ufuk_dk, karar_dk, isinma_bar=147, dis_oran=0.2, bosluk_orani=0.0, parca=1):
    """Bir profilin beklenen örneklemi. parca: kapsam kaç kopuk parçadan oluşuyor (her parçada ısınma + etiket kaybı ayrı)."""
    bar = int(gun * 1440 / mum_dk * (1 - bosluk_orani))
    ufuk_bar = max(1, round(ufuk_dk / mum_dk)); karar_bar = max(1, round(karar_dk / mum_dk))
    etiketli = max(0, bar - parca * (isinma_bar + ufuk_bar))
    karar = etiketli // karar_bar
    dis = int(karar * dis_oran); gel = karar - dis
    adim = max(ufuk_bar, karar_bar) // karar_bar or 1
    return dict(mum_dk=mum_dk, bar=bar, ufuk_bar=ufuk_bar, karar_bar=karar_bar, isinma_bar=isinma_bar, karar=karar,
                gelistirme=gel, dis=dis, dis_bagimsiz=dis // adim, gel_bagimsiz=gel // adim,
                dis_yeterli=dis // adim >= 100)
