"""P2-CARDS: yapılandırılmış gösterge kartı — formül sürümü, varyant, ÖLÇÜLMÜŞ ısınma, yeniden çizim, veri gereksinimi, durum.

Isınma sabit yazılmaz: sentetik kesintisiz 1 dk mumlarla her sürümde göstergenin ilk oy verdiği mum sayısı ölçülür (önbellekli).
Kart, gösterge onayı ANLAMINA GELMEZ: `durum` yalnız "tanımlı" / "canlı veri" / "kalite"dir; model durumu profil kaydındadır."""
import functools, math, random

from nexora.v8 import FORMUL_ESKI, FORMUL_YENI

# 8.0.2'de formülü / geçerlilik kuralı değişenler (8.0.1 karne modelleri eski sürümle okunmaya devam eder)
VARYANT = dict(
    trix=("log farkı (8.0.1)", "100·(EMA³/EMA³[1] − 1), fiyat üzerinde (TradingView / StockCharts)"),
    rwi=("tek pencere (8.0.1)", "Poulos: n = 2..14 en büyük, ATR_n·√n ile normalize"),
    kvo=("basitleştirilmiş hacim kuvveti (8.0.1)", "StockCharts hacim kuvveti (trend, cm, dm)"),
    mcginley=("sabit k (8.0.1)", "k = max(1, 14·(c/MD)⁴), bozulursa geçersiz"),
    psy=("eşit kapanış yukarı (8.0.1)", "eşit kapanış yarım sayılır"),
    vstop=("eşitlikte yön değişir (8.0.1)", "eşitlikte yön korunur"),
    connors_rsi=("percentrank eşitlikte alt (8.0.1)", "percentrank orta sıra (midrank)"),
    vwap=("oturum başı bilinmiyorsa da hesaplanır (8.0.1)", "yalnız UTC gün başından boşluksuz oturumda"),
    vwap_hafta=("eksik haftada da hesaplanır (8.0.1)", "yalnız tam UTC haftası"),
    pivot=("eksik günde de (8.0.1)", "yalnız önceki UTC günü tam ve boşluksuzsa"),
    onceki_gun=("eksik günde de (8.0.1)", "yalnız önceki UTC günü tam ve boşluksuzsa"),
    gun_acilis=("gün başı görülmese de (8.0.1)", "yalnız UTC gün başı görüldüyse"),
    hafta_acilis=("hafta başı görülmese de (8.0.1)", "yalnız UTC hafta başı görüldüyse"),
    dpo=("TradingView ortalanmamış (tv_noncentered)", "değişmedi (varyant kayıtlı: tv_noncentered, c − SMA20[11]); "
         "available_at = mum kapanışı; ortalanmış klasik DPO geleceği kullanır, canlıda kullanılamaz"),
)
DUZ_NOT = "8.0.2: düz (değişmeyen) pencerede bütün yön oyları 0 — sayısal gürültü sahte yön üretmez (P1-FLAT)"


def _mumlar(n, tohum=11, tf=60, t0=1_795_996_800):          # t0: pazartesi 00:00 UTC (gün ve hafta başı)
    r = random.Random(tohum); c = 100.0; out = []
    for i in range(n):
        o = c; c = max(1.0, c * (1 + r.gauss(0, 0.002))); h = max(o, c) * (1 + abs(r.gauss(0, 0.0008)))
        l = min(o, c) * (1 - abs(r.gauss(0, 0.0008))); v = r.uniform(5, 50)
        out.append((t0 + i * tf, o, h, l, c, v, v * r.uniform(0.3, 0.7)))
    return out


@functools.lru_cache(maxsize=4)
def olculen_isinma(surum, n=3000):
    """{kod: ilk oy verdiği mum sırası (1 tabanlı) ya da None (n mumda hiç)} — UTC gün sınırından başlayan kesintisiz 1 dk seri."""
    from nexora import gosterge_havuzu as GH
    from nexora.scalp_gosterge import Gostergeler
    gs = Gostergeler(surum=surum); ilk = {}
    for i, m in enumerate(_mumlar(n), 1):
        for k, v in GH.oylar(gs.ekle(m)).items():
            if v is not None and k not in ilk: ilk[k] = i
    return {k: ilk.get(k) for k in GH.OY}


LISANS = ("NEXORA özgün Python uygulaması (yayımlanmış formül tanımından; üçüncü taraf kaynak kodu kopyalanmadı). "
          "Formül tanımı kod lisansı değildir.")
TIP = dict(yon="yön oyu (−1/0/+1)", kalite="kalite/bağlam (yön oyu vermez, ≥10 sayımına girmez)",
           canli="canlı-yalnız (emir defteri; lab arşivinde yok)")


@functools.lru_cache(maxsize=1)
def dot_eslesme():
    import json, os
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "veri", "v8_dot_gosterge_eslesme.json"),
                  encoding="utf-8") as f: return json.load(f)
    except (OSError, ValueError):
        return dict(eslesme={})


def _parametre(ad):
    """Adın parantez içindeki sabit parametreleri (ör. 'MACD (12, 26, 9)' → '12, 26, 9'); yoksa None."""
    import re
    m = re.search(r"\(([^()]*)\)", ad or ""); return m.group(1) if m else None


def kartlar(karne=None, olc=True):
    from nexora import gosterge_havuzu as GH
    tem = {k["kod"]: k for k in GH.kartlar(karne)}
    i1 = olculen_isinma(FORMUL_ESKI) if olc else {}; i2 = olculen_isinma(FORMUL_YENI) if olc else {}
    out = []
    for kod, k in tem.items():
        v = VARYANT.get(kod)
        out.append(dict(k, kart_surum="v8-kart-1",
                        formul=dict(varsayilan=FORMUL_ESKI, yeni=FORMUL_YENI, degisti=bool(v) and kod != "dpo",
                                    eski_tanim=v[0] if v else None, yeni_tanim=v[1] if v else None),
                        isinma_mum={FORMUL_ESKI: i1.get(kod), FORMUL_YENI: i2.get(kod)},
                        durum="canlı veri" if k["canli_yalniz"] else "kalite" if k["rol"] == "kalite" else "tanımlı",
                        onay_anlami=False, duz_pencere=DUZ_NOT if k["rol"] == "yon" else None,
                        tip=TIP.get(k["rol"], k["rol"]), lisans=LISANS, parametre=_parametre(k["ad"]),
                        available_at="mum kapanışı (t + tf); karar ancak çapalı kafeste ≥ CAPA_W tam mumdan sonra (zaman.CapaliOzellik)",
                        isinma_capali_mum=_capa_w(), veri_uygunlugu=("yalnız canlı emir defteri" if k["canli_yalniz"] else
                                                                     f"kapanmış OHLCV ({k['veri']}); boşlukta durum geçersiz"),
                        dot=dot_eslesme().get("eslesme", {}).get(kod)))
    return out


def _capa_w():
    from nexora.v8.zaman import CAPA_W
    return CAPA_W

    return out


def ozet(karne=None):
    k = kartlar(karne)
    return dict(toplam=len(k), degisen=[x["kod"] for x in k if x["formul"]["degisti"]],
                isinma_olculmedi=[x["kod"] for x in k if x["rol"] == "yon" and x["isinma_mum"][FORMUL_YENI] is None],
                isinma_notu="ölçüm: pazartesi 00:00 UTC'den 3000 kesintisiz 1 dk mum; bu pencerede oy vermeyen gösterge None "
                            "(uydurulmaz). Canlıda boşluk sonrası ısınma baştan başlar.",
                en_uzun_isinma=max((x["isinma_mum"][FORMUL_YENI] or 0) for x in k))
