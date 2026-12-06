"""124 gösterge kartını GERÇEK optimizasyon havuzuna bağlama (yalnız nedensel + formülü doğrulanmış yön oyları).

Neden önceden 12 aday vardı: egitim.OZELLIKLER yalnız parametresi aranabilen 12 vektörel aileyi içeriyordu; havuzun 121 yön oyu
artımlı `scalp_gosterge.Gostergeler` ile (yalnız kapanmış mum) hesaplanıyor ve eğitim hattına bağlı değildi.

Uygunluk (kart alanlarından, `kartlar.kartlar`):
  - rol = "yon" (kalite/bağlam 2 kart ve canlı-yalnız emir defteri OBI DIŞARIDA: geçmişi yok),
  - yeniden_cizim: kapanmış mum / teyit anında bilinir (geriye yazılmaz) — kartta açık,
  - formül sürümü 8.0.2 (doğrulanmış varyant) ve ÖLÇÜLMÜŞ ısınma (`isinma_mum["8.0.2"]`).
Kopya sinyaller: aileler YALNIZ geliştirme satırlarında `aile.veri_aileleri` (v2: ortalama bağlantı |ρ| ≥ 0,5 + kopya kısıtı |ρ| ≥ 0,8 + Meff) ile kurulur; her aile
TEK özellik olur (üyelerin ortalama oyu). Böylece kopya göstergeler ayrı bağımsız aile sayılmaz; kabul: aile ≥ 10 VE Meff ≥ 10.
Bu göstergelerin ayarları standart tanımlarıdır (karttaki formül); parametre araması egitim.OZELLIKLER'in 12 ailesinde kalır.
"""
import numpy as np

from nexora import gosterge_havuzu as GH
from nexora.scalp_gosterge import Gostergeler
from nexora.v8 import aile as AI

HAVUZ_SURUM = "v8-havuz-ozellik-2"
EKSIK = -9
FORMUL = "8.0.2"


def uygun_kartlar():
    from nexora.v8 import kartlar as KR
    out, red = [], {}
    for k in KR.kartlar({}):
        if k.get("rol") != "yon": red[k["kod"]] = "yön oyu değil (kalite/bağlam)"; continue
        if k.get("canli_yalniz"): red[k["kod"]] = "canlı-yalnız (lab arşivinde yok)"; continue
        yc = str(k.get("yeniden_cizim") or "")
        if not ("yok" in yc or "teyit anında bilinir" in yc or "geriye yazılmaz" in yc or "yalnız sinyal" in yc):
            red[k["kod"]] = f"yeniden çizim belirsiz: {yc}"; continue
        if not (k.get("isinma_mum") or {}).get(FORMUL): red[k["kod"]] = "ölçülmüş ısınma yok"; continue
        out.append(k["kod"])
    return [k for k in GH.YON_SIRA if k in set(out)], red


def oy_matrisi(bar, kodlar=None, surum=FORMUL):
    """bar: (n, 6) [t,o,h,l,c,v] UTC tam barlar. Artımlı, yalnız geçmiş → satır i yalnız bar[:i+1]'i görür. Dönüş (n, k) int8,
    veri yok = EKSIK."""
    kodlar = kodlar or uygun_kartlar()[0]
    g = Gostergeler(surum); V = np.full((len(bar), len(kodlar)), EKSIK, np.int8)
    for i, r in enumerate(bar):
        d = GH.oylar(g.ekle((int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5]), None)))
        for j, k in enumerate(kodlar):
            x = d.get(k)
            if x is not None: V[i, j] = int(np.sign(x))
    return V, kodlar


def aileler(V, kodlar, gel):
    """Yalnız geliştirme satırları (gel) ile veri güdümlü aile haritası (dondurulur)."""
    return AI.veri_aileleri(V[gel], kodlar, EKSIK)


def aile_ozellikleri(V, kodlar, harita):
    """Aile başına tek özellik: üyelerin (verisi olan) ortalama oyu; hiç veri yoksa 0. Dönüş (X, aile_adlari)."""
    adlar = sorted(set(harita.values())); X = np.zeros((len(V), len(adlar)))
    for j, a in enumerate(adlar):
        cols = [i for i, k in enumerate(kodlar) if harita.get(k) == a]          # veri_yok kartları haritada yok → özellik değil
        M = V[:, cols]; var = M != EKSIK
        s = np.where(var, M, 0).sum(1); n = var.sum(1)
        X[:, j] = np.divide(s, n, out=np.zeros(len(V)), where=n > 0)
    return X, adlar


def ozet():
    k, red = uygun_kartlar()
    return dict(surum=HAVUZ_SURUM, kart=124, uygun=len(k), disarida=red, formul=FORMUL,
                not_="kopya sinyal aynı aileye düşer; aile sayısı eğitim satırlarında hesaplanır")
