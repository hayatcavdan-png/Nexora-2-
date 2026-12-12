"""V27 E2: kapalı UTC dakika adaptörü + gece yarısı sürekliliği — YALNIZ sentetik yeniden oynatma.
Canlı doğrulanmış kaynak yok → canlı doğrulama BLOCKED. Model PIN ve 27 profil değişmez; emir/paper yok."""
import os, sys

import pytest

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(BURASI)); sys.path.insert(0, BURASI)
from nexora import indicator_bbo as BBO                                      # noqa: E402
from nexora import dogrulanmis_dakika as DD                                  # noqa: E402
from test_v26_bbo_offline import PIN, YOL, fiyat                             # noqa: E402

M = 60_000
GUN = 86_400_000
T0 = 1_765_000_000_000 // M * M


@pytest.fixture(scope="module")
def model():
    return BBO.load(YOL, PIN)


def _dakika(ad, t, k, akis="A", nesil="A-1", gec=0, trade_yok=False, quote_yok=False):
    """Tek dakikalık sentetik olaylar."""
    p = fiyat("BTC", k)
    if not quote_yok:
        ad.quote(t + 300, t + 450 + gec, p, p * 1.0001, 5.0, 4.0, akis=akis, nesil=nesil)
    if not trade_yok:
        for i, (taraf, sz) in enumerate((("B", 2.0), ("A", 1.5), ("B", 0.5))):
            ad.trade(t + 10_000 * (i + 1), t + 10_000 * (i + 1) + 100 + gec, tid=k * 10 + i, side=taraf, px=p, sz=sz,
                     akis=akis, nesil=nesil)


def _kanitli(t0, n, akis="A", nesil="A-1"):
    ad = DD.KapaliDakikaAdaptoru("BTC")
    ad.kapsama(t0 - M, t0 + (n + 1) * M + 5_000, akis=akis, nesil=nesil, kanallar=("trades", "bbo"))
    ad.saat(t0 - M, t0 + (n + 1) * M + 5_000, ok=True, sapma_ms=20)
    return ad


def test_kanitli_dakika_strict_satir_uretir(model):
    ad = _kanitli(T0, 1)
    _dakika(ad, T0, 0)
    satir, neden = ad.kapat(T0, now_ms=T0 + 62_500)
    assert neden == []
    assert satir["coverage_ok"] is True and satir["taker_complete"] is True
    assert satir["taker_buy_qty"] == 2.5 and satir["taker_sell_qty"] == 1.5 and satir["taker_count"] == 3
    assert satir["venue"] == "hyperliquid" and satir["product"] == "native_perpetual"
    assert satir["evidence"]["kapsam"] == "SYNTHETIC_REPLAY_ONLY" and satir["evidence"]["live_validated"] is False
    for k in ("paper_enabled", "orders_enabled", "financial_approval"):
        assert satir[k] is False
    o = BBO.ResearchFeed(model).push(satir, now_ms=T0 + 63_000)
    assert o["reason"] == "WARMUP"                                 # strict sözleşme geçti, yalnız ısınma


def test_tekrar_ve_sira_disi_trade():
    ad = _kanitli(T0, 1)
    p = fiyat("BTC", 0)
    ad.trade(T0 + 40_000, T0 + 40_100, tid=2, side="A", px=p, sz=1.0, akis="A", nesil="A-1")   # sıra dışı önce
    ad.trade(T0 + 5_000, T0 + 5_100, tid=1, side="B", px=p, sz=3.0, akis="A", nesil="A-1")
    ad.trade(T0 + 5_000, T0 + 5_100, tid=1, side="B", px=p, sz=3.0, akis="A", nesil="A-1")     # tekrar
    ad.quote(T0 + 200, T0 + 300, p, p * 1.0001, 5.0, 4.0, akis="A", nesil="A-1")
    satir, neden = ad.kapat(T0, now_ms=T0 + 62_500)
    assert neden == [] and satir["taker_count"] == 2 and satir["taker_buy_qty"] == 3.0
    assert ad.sayac["DUPLICATE_TRADE"] == 1


@pytest.mark.parametrize("senaryo,beklenen", [
    ("acik_mum", "OPEN_CANDLE"),
    ("son_tarih", "FINALIZATION_DEADLINE"),
    ("kapsama_boslugu", "COVERAGE_GAP"),
    ("abonelik_eksik", "COVERAGE_GAP"),
    ("cift_akis", "DUAL_STREAM"),
    ("yeniden_baglanti", "RECONNECT"),
    ("taker_yok", "TAKER_MISSING"),
    ("quote_yok", "QUOTE_MISSING"),
    ("gec_olay", "LATE_EVENT"),
    ("saat_guvensiz", "CLOCK_UNTRUSTED"),
    ("saat_sapmasi", "CLOCK_UNTRUSTED"),
    ("saat_kaniti_yok", "CLOCK_UNTRUSTED"),
    ("olay_alimdan_ileri", "CLOCK_SKEW"),
])
def test_reddedilen_dakikalar(senaryo, beklenen):
    ad = DD.KapaliDakikaAdaptoru("BTC")
    bas, son = T0 - M, T0 + 2 * M
    if senaryo == "kapsama_boslugu":
        ad.kapsama(bas, T0 + 30_000, akis="A", nesil="A-1", kanallar=("trades", "bbo"))
        ad.kapsama(T0 + 31_000, son, akis="A", nesil="A-1", kanallar=("trades", "bbo"))
    elif senaryo == "abonelik_eksik":
        ad.kapsama(bas, son, akis="A", nesil="A-1", kanallar=("bbo",))
    else:
        ad.kapsama(bas, son, akis="A", nesil="A-1", kanallar=("trades", "bbo"))
    if senaryo == "saat_guvensiz":
        ad.saat(bas, son, ok=False, sapma_ms=0)
    elif senaryo == "saat_sapmasi":
        ad.saat(bas, son, ok=True, sapma_ms=900)
    elif senaryo != "saat_kaniti_yok":
        ad.saat(bas, son, ok=True, sapma_ms=10)
    _dakika(ad, T0, 0, trade_yok=senaryo == "taker_yok", quote_yok=senaryo == "quote_yok",
            gec=2_500 if senaryo == "gec_olay" else 0)
    p = fiyat("BTC", 0)
    if senaryo == "cift_akis":
        ad.kapsama(bas, son, akis="B", nesil="B-1", kanallar=("trades", "bbo"))
        ad.trade(T0 + 50_000, T0 + 50_100, tid=999, side="B", px=p, sz=1.0, akis="B", nesil="B-1")
    if senaryo == "yeniden_baglanti":
        ad.kopma(T0 + 20_000, akis="A")
    if senaryo == "olay_alimdan_ileri":
        ad.trade(T0 + 50_000, T0 + 49_000, tid=998, side="B", px=p, sz=1.0, akis="A", nesil="A-1")
    now = {"acik_mum": T0 + 61_000, "son_tarih": T0 + 120_000}.get(senaryo, T0 + 62_500)
    satir, neden = ad.kapat(T0, now_ms=now)
    assert satir is None and beklenen in neden, neden


def test_celisen_tekrar_trade_dakikayi_reddeder():
    """İnceleme (MEDIUM): aynı tid farklı taraf/büyüklükle gelirse dakika kanıtsızdır."""
    ad = _kanitli(T0, 1)
    _dakika(ad, T0, 0)
    ad.trade(T0 + 10_000, T0 + 10_100, tid=0, side="A", px=fiyat("BTC", 0), sz=9.0, akis="A", nesil="A-1")
    satir, neden = ad.kapat(T0, now_ms=T0 + 62_500)
    assert satir is None and "CONFLICTING_TRADE" in neden


def test_acik_kova_siniri_fail_closed():
    """İnceleme (LOW): çöp/gelecek olay zamanları sınırsız kova açamaz; taşma sonraki kapanışı reddeder."""
    ad = _kanitli(T0, 1)
    p = fiyat("BTC", 0)
    for i in range(DD.MAX_ACIK_DAKIKA + 50):
        ad.trade(T0 + (i + 5) * M, T0 + (i + 5) * M, tid=i, side="B", px=p, sz=1.0, akis="A", nesil="A-1")
    assert len(ad.dakikalar) <= DD.MAX_ACIK_DAKIKA
    _dakika(ad, T0, 0)
    satir, neden = ad.kapat(T0, now_ms=T0 + 62_500)
    assert satir is None and "BUCKET_OVERFLOW" in neden


def test_kapanmis_dakikaya_gec_olay_iptal_uretir():
    ad = _kanitli(T0, 2)
    _dakika(ad, T0, 0)
    assert ad.kapat(T0, now_ms=T0 + 62_500)[0] is not None
    p = fiyat("BTC", 0)
    ad.trade(T0 + 59_000, T0 + 63_000, tid=7777, side="B", px=p, sz=1.0, akis="A", nesil="A-1")
    assert ad.iptaller == [dict(minute_start_utc_ms=T0, reason="LATE_AFTER_CLOSE")]
    _dakika(ad, T0 + M, 1)
    satir, neden = ad.kapat(T0 + M, now_ms=T0 + M + 62_500)
    assert satir is None and "PREVIOUS_MINUTE_INVALIDATED" in neden   # zincir kanıtsız devam etmez


def test_kapatma_sirasi_geri_gidemez():
    ad = _kanitli(T0, 3)
    _dakika(ad, T0 + M, 1)
    assert ad.kapat(T0 + M, now_ms=T0 + M + 62_500)[0] is not None
    assert "NON_MONOTONIC" in ad.kapat(T0, now_ms=T0 + M + 63_000)[1]


def test_gecersiz_girdi():
    ad = _kanitli(T0, 1)
    with pytest.raises(ValueError):
        ad.trade(T0, T0 + 10, tid=1, side="X", px=1.0, sz=1.0, akis="A", nesil="A-1")
    with pytest.raises(ValueError):
        ad.quote(T0, T0 + 10, 101.0, 100.0, 1.0, 1.0, akis="A", nesil="A-1")   # çapraz kitap
    with pytest.raises(ValueError):
        ad.kapat(T0 + 1, now_ms=T0 + 70_000)                                     # dakika sınırı değil
    with pytest.raises(ValueError):
        DD.KapaliDakikaAdaptoru("DOGE")


# ---------------- UTC gece yarısı sürekliliği ----------------
def _oynat(feed, ad, t_bas, n, atla=()):
    cikti = []
    for i in range(n):
        t = t_bas + i * M
        if i in atla:
            continue
        _dakika(ad, t, i)
        satir, neden = ad.kapat(t, now_ms=t + 62_500)
        assert neden == [], (i, neden)
        cikti.append((t, feed.push(satir, now_ms=t + 63_000)))
    return cikti


def test_gece_yarisi_dogrulanmis_ardisik_mumlar_korunur(model):
    gun = (T0 // GUN + 1) * GUN
    bas = gun - 22 * M                                             # 22 mum gece yarısından önce, 5 sonra
    feed = DD.GeceYarisiSurekliFeed(model)
    cikti = _oynat(feed, _kanitli(bas, 27), bas, 27)
    gy = dict(cikti)[gun]
    assert gy["features"] is not None and gy["reason"].startswith("RESEARCH_ONLY")
    assert all(o["features"] is not None for t, o in cikti if t >= gun)
    taban = BBO.ResearchFeed(model)                                # karşılaştırma: taban sınıf gece yarısı sıfırlar
    cikti_t = _oynat(taban, _kanitli(bas, 27), bas, 27)
    assert dict(cikti_t)[gun]["reason"] == "WARMUP"


def test_gece_yarisinda_bosluk_isinmaya_doner(model):
    gun = (T0 // GUN + 1) * GUN
    bas = gun - 22 * M
    feed = DD.GeceYarisiSurekliFeed(model)
    cikti = dict(_oynat(feed, _kanitli(bas, 27), bas, 27, atla={22}))   # tam 00:00 eksik
    assert cikti[gun + M]["reason"] == "WARMUP"


def test_gece_yarisinda_nesil_degisirse_isinma(model):
    gun = (T0 // GUN + 1) * GUN
    feed = DD.GeceYarisiSurekliFeed(model)
    ad = _kanitli(gun - 22 * M, 23)
    cikti = dict(_oynat(feed, ad, gun - 22 * M, 22))
    assert cikti[gun - M]["features"] is not None
    _dakika(ad, gun, 22)
    satir, _ = ad.kapat(gun, now_ms=gun + 62_500)
    satir = dict(satir, generation=satir["generation"] + 1)
    assert feed.push(satir, now_ms=gun + 63_000)["reason"] == "WARMUP"


def test_model_ve_esik_degismedi(model):
    assert len(model["profiles"]) == 27
    assert DD.GeceYarisiSurekliFeed.__mro__[1] is BBO.ResearchFeed
