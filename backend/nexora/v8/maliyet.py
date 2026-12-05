"""Madde 7: LAB ve PAPER için TEK maliyet sözleşmesi (HL / BTC / Scalping).

- HL perp: taker ücreti (kademe yalnız doğrulanmış hacim kademesiyle verilir; yoksa temel kademe), BOYUTA ÖZEL defter VWAP'ı
  (alışta ask, satışta bid seviyeleri boyut dolana dek yürünür; derinlik yetmezse fiyat BİLİNMİYOR), saatlik fonlama ORACLE
  fiyatıyla (her saat sınırında ödeme = −yön × adet × oracle × oran; tutma süresindeki bir saatin oranı / oracle'ı yoksa fonlama
  BİLİNMİYOR). Bilinmeyen maliyet asla 0 sayılmaz: sonuç `toplam=None` + `bilinmeyen` listesi.
- BTC spot: alış ve satış ücreti (oran + sabit ağ ücreti) ikisi de K/Z'ye girer (core.Paper kayıtlı pnl'i alış ücretini içermez;
  bkz. nexora.v8.btc_pnl).
- Scalping sabit vadeli ürün: kesin vade fiyatı, ödeme oranı, eşitlikte iade, doğrulanamayan vadede iade (void).
Lab'ın gidiş-dönüş yüzdesi (`gidis_donus_pct`) aynı sabitlerden türetilir; havuz_lab ve egitim bu modülden okur.
"""
from nexora import hl as _HL

HL_TAKER_PCT = _HL.TAKER_PCT                             # taraf başı %, temel kademe (hl.TAKER_PCT)
HL_KAYMA_PCT = round(_HL.UCRET_PCT - _HL.TAKER_PCT, 6)  # defter yokken taraf başı kayma / yarım makas varsayımı (%0,02)
BTC_TARAF_PCT = 0.10                                      # btc_trend.MALIYET (gidiş-dönüş %0,2) / 2
SAAT = 3600


def gidis_donus_pct(grup):
    """Lab maliyeti (gidiş-dönüş, %): PAPER'ın defter yokken kullandığı aynı taraf başı ücret + kayma."""
    if grup == "hl": return round(2 * (HL_TAKER_PCT + HL_KAYMA_PCT), 6)
    if grup == "btc": return round(2 * BTC_TARAF_PCT, 6)
    raise ValueError(f"gidiş-dönüş maliyeti yok: {grup} (Scalping sabit ödemeli; bkz. sc_sonuc)")


# ------------------------------------------------------------------------------------------------ HL
def defter_vwap(seviyeler, tutar_usd):
    """seviyeler: [(px, adet)] en iyiden başlayarak (alış için ask'lar, satış için bid'ler). Dönüş: (vwap, adet) ya da (None, neden)."""
    if tutar_usd <= 0: return None, "tutar ≤ 0"
    kalan = float(tutar_usd); adet = 0.0
    for px, sz in seviyeler:
        if px <= 0 or sz <= 0: return None, "bozuk defter seviyesi"
        al = min(kalan, px * sz); adet += al / px; kalan -= al
        if kalan <= 1e-9: return tutar_usd / adet, adet
    return None, f"defter derinliği yetersiz ({tutar_usd - kalan:.2f}/{tutar_usd:.2f} $)"


def defter_vwap_adet(seviyeler, adet):
    """Belirli ADEDİ kapatmak için VWAP (çıkış). Dönüş: (vwap, adet) ya da (None, neden)."""
    if adet <= 0: return None, "adet ≤ 0"
    kalan = float(adet); deger = 0.0
    for px, sz in seviyeler:
        if px <= 0 or sz <= 0: return None, "bozuk defter seviyesi"
        al = min(kalan, sz); deger += al * px; kalan -= al
        if kalan <= 1e-12: return deger / adet, adet
    return None, f"defter derinliği yetersiz ({adet - kalan:.6g}/{adet:.6g} adet)"


def fonlama(oranlar, oracle, giris_ts, cikis_ts, yon, adet):
    """HL saatlik fonlama: (giris, cikis] aralığındaki her saat sınırında −yön × adet × oracle[h] × oran[h] (pozitif oran: long
    öder). oranlar / oracle: {saat_ts: değer}. Bir saat eksikse (None, neden) — 0 varsayılmaz."""
    h = (int(giris_ts) // SAAT + 1) * SAAT; top = 0.0; eksik = 0
    while h <= cikis_ts:
        r, o = oranlar.get(h), oracle.get(h)
        if r is None or o is None: eksik += 1
        else: top += -yon * adet * o * r
        h += SAAT
    if eksik: return None, f"{eksik} saatin fonlama oranı / oracle fiyatı yok"
    return top, None


def hl_islem(yon, tutar_usd, giris_defter, cikis_defter, fon_oran, fon_oracle, giris_ts, cikis_ts, taker_pct=None):
    """HL perp pozisyonunun ücret + boyuta özel VWAP + fonlama dahil K/Z'si. giris_defter / cikis_defter: ilgili taraf seviyeleri
    (long: giriş ask, çıkış bid; short: giriş bid, çıkış ask). taker_pct: doğrulanmış kademe (yoksa temel kademe)."""
    t = HL_TAKER_PCT if taker_pct is None else float(taker_pct)
    gpx, adet = defter_vwap(giris_defter or [], tutar_usd)
    if gpx is None: return dict(toplam=None, bilinmeyen=[f"giriş fiyatı: {adet}"])
    bilinmeyen = []
    cpx, cneden = defter_vwap_adet(cikis_defter or [], adet)
    if cpx is None: bilinmeyen.append(f"çıkış fiyatı: {cneden}")
    fon, fneden = fonlama(fon_oran, fon_oracle, giris_ts, cikis_ts, yon, adet)
    if fon is None: bilinmeyen.append(f"fonlama: {fneden}")
    out = dict(giris_vwap=gpx, adet=adet, giris_ucret=tutar_usd * t / 100, taker_pct=t, kademe_dogrulandi=taker_pct is not None,
               cikis_vwap=cpx, fonlama=fon, bilinmeyen=bilinmeyen, toplam=None)
    if cpx is not None:
        out["cikis_ucret"] = adet * cpx * t / 100
        out["brut"] = yon * adet * (cpx - gpx)
        if not bilinmeyen: out["toplam"] = out["brut"] - out["giris_ucret"] - out["cikis_ucret"] + fon
    return out


# ------------------------------------------------------------------------------------------------ BTC
def btc_islem(alis_usd, satis_usd, oran_pct=BTC_TARAF_PCT, ag_ucreti_usd=0.0):
    """Spot uzun: K/Z = satış − alış − alış ücreti − satış ücreti (iki bacak da)."""
    au = alis_usd * oran_pct / 100 + ag_ucreti_usd; su = satis_usd * oran_pct / 100 + ag_ucreti_usd
    return dict(alis_ucreti=au, satis_ucreti=su, toplam=satis_usd - alis_usd - au - su)


# ------------------------------------------------------------------------------------------------ Scalping
def sc_sonuc(yon, giris_px, vade_px, tutar, odeme):
    """Sabit vadeli ürün: (durum, kz, iade). vade_px None → void (tam iade); eşit → berabere (iade); doğru yön → tutar × ödeme."""
    if vade_px is None or giris_px is None: return "gecersiz", 0.0, tutar
    if vade_px == giris_px: return "berabere", 0.0, tutar
    if (vade_px > giris_px) == (yon > 0): return "kazandi", round(tutar * odeme, 6), round(tutar * (1 + odeme), 6)
    return "kaybetti", -tutar, 0.0


def sozluk():
    return dict(surum="v8-maliyet-1",
                hl=dict(taker_pct=HL_TAKER_PCT, kayma_pct=HL_KAYMA_PCT, gidis_donus_pct=gidis_donus_pct("hl"),
                        fonlama="saatlik, oracle fiyatı; eksik saat → bilinmiyor", kademe="yalnız doğrulanmış kademe; yoksa temel"),
                btc=dict(taraf_pct=BTC_TARAF_PCT, gidis_donus_pct=gidis_donus_pct("btc"), alis_ucreti="K/Z'ye dahil"),
                scalping=dict(kural="sabit ödeme; eşitlik iade; doğrulanamayan vade iade",
                              paper_on_kosulu="ürün + maliyet doğrulanmış sözleşme (yoksa DATA_BLOCKED)"))
