"""V27 E3: HL funding eşleştirme + net PnL. Decimal; sentetik olaylar. Gerçek funding kaynağı depoda YOK →
üretim yolu her zaman FUNDING_UNKNOWN; net PnL hiçbir koşulda 'doğrulanmış' sayılmaz."""
import os, sys
from decimal import Decimal as D

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nexora_claude import funding_eslestirme as F                           # noqa: E402
from nexora_claude import muhasebe                                         # noqa: E402

H = 3_600_000
T = 1_765_000_000_000 // H * H                                             # saat başı
SENTETIK = {"tur": "EXCHANGE_FUNDING_HISTORY", "sentetik": True}


def olay(i, rate="0.0001", oracle="100", asset="BTC", **ek):
    return dict(asset=asset, time_ms=T + i * H, oracle_px=oracle, rate=rate, **ek)


def esle(olaylar, yon="LONG", miktar="2", giris=T - 1, cikis=T + 3 * H - 1, kanit=SENTETIK, asset="BTC"):
    return F.funding_eslestir(asset=asset, yon=yon, miktar=miktar, giris_ms=giris, cikis_ms=cikis,
                              olaylar=olaylar, kaynak_kaniti=kanit)


def test_kaynak_yoksa_unknown_sifir_degil():
    for kanit, olaylar in ((None, [olay(0)]), (SENTETIK, None), ({"tur": "TAHMIN"}, [olay(0)])):
        r = esle(olaylar, kanit=kanit)
        assert r.durum == "FUNDING_UNKNOWN" and r.nakit is None and r.neden == "NO_FUNDING_SOURCE"
    assert F.GERCEK_KAYNAK_BAGLI is False


def test_uc_saat_long_odeme_isareti():
    r = esle([olay(0), olay(1), olay(2)])
    assert r.durum == "FUNDING_MATCHED" and r.beklenen == (T, T + H, T + 2 * H) and r.eksik == ()
    assert r.nakit == D("-0.06")                                   # -1·2·100·0.0001 ×3: pozitif oran → long öder
    assert r.nakit == muhasebe.funding_nakit("LONG", "2", [("100", "0.0001")] * 3)
    assert r.kaynak_dogrulanmis is False


def test_short_alir_negatif_oran_tersine():
    assert esle([olay(i) for i in range(3)], yon="SHORT").nakit == D("0.06")
    assert esle([olay(i, rate="-0.0002") for i in range(3)], yon="SHORT").nakit == D("-0.12")
    assert esle([olay(i, rate="-0.0002") for i in range(3)], yon="LONG").nakit == D("0.12")


@pytest.mark.parametrize("giris,cikis,beklenen", [
    (T, T + H, (T,)),                         # girişte saat başı dahil
    (T + 1, T + H, ()),                       # tam çıkış anı hariç: [giriş, çıkış)
    (T + 1, T + H + 1, (T + H,)),
    (T - H, T, (T - H,)),
])
def test_zaman_penceresi(giris, cikis, beklenen):
    olaylar = [olay(i) for i in range(-1, 2)]
    r = esle(olaylar, giris=giris, cikis=cikis)
    assert r.beklenen == beklenen and r.durum == "FUNDING_MATCHED"
    assert r.nakit == D("-0.02") * len(beklenen)                   # beklenen saat yoksa kanıtlı 0


def test_eksik_saat_unknown():
    r = esle([olay(0), olay(2)])
    assert r.durum == "FUNDING_UNKNOWN" and r.nakit is None and r.eksik == (T + H,) and r.neden == "MISSING_EVENT"


def test_hic_olay_yoksa_unknown_bos_liste_sifir_sayilmaz():
    r = esle([])
    assert r.durum == "FUNDING_UNKNOWN" and r.nakit is None and len(r.eksik) == 3


def test_ayni_olay_tekrari_bir_kez_sayilir():
    r = esle([olay(0), olay(0), olay(1), olay(2), olay(2)])
    assert r.durum == "FUNDING_MATCHED" and r.nakit == D("-0.06") and r.tekrar == 2


def test_celisen_tekrar_unknown():
    r = esle([olay(0), olay(0, rate="0.0003"), olay(1), olay(2)])
    assert r.durum == "FUNDING_UNKNOWN" and r.neden == "CONFLICTING_EVENT"


def test_baska_varlik_ve_pencere_disi_yok_sayilir():
    r = esle([olay(0), olay(1), olay(2), olay(1, asset="ETH"), olay(7)])
    assert r.durum == "FUNDING_MATCHED" and r.nakit == D("-0.06") and r.yok_sayilan == 2


def test_saat_basi_olmayan_zaman_unknown():
    r = esle([olay(0), dict(olay(1), time_ms=T + H + 5), olay(2)])
    assert r.durum == "FUNDING_UNKNOWN" and r.neden == "INVALID_EVENT"


@pytest.mark.parametrize("szi,neden", [("2", None), ("-2", "POSITION_MISMATCH"), ("1.5", "POSITION_MISMATCH")])
def test_pozisyon_eslesmesi(szi, neden):
    r = esle([olay(i, szi=szi) for i in range(3)])
    assert r.neden == neden and (r.durum == "FUNDING_MATCHED") is (neden is None)


@pytest.mark.parametrize("usdc,neden", [("-0.02", None), ("-0.0200001", None), ("-0.03", "AMOUNT_MISMATCH"),
                                        ("0.02", "AMOUNT_MISMATCH")])
def test_borsa_tutari_eslesmesi(usdc, neden):
    assert esle([olay(i, usdc=usdc) for i in range(3)]).neden == neden


@pytest.mark.parametrize("bozuk", [dict(rate=0.0001), dict(oracle_px="-1"), dict(rate="nan"), dict(time_ms=1.5),
                                   dict(oracle_px=True), dict(asset=None)])
def test_float_ve_bozuk_deger_unknown(bozuk):
    r = esle([dict(olay(0), **bozuk), olay(1), olay(2)])
    assert r.durum == "FUNDING_UNKNOWN" and r.neden == "INVALID_EVENT"


def test_gecersiz_pozisyon_girdisi():
    with pytest.raises(muhasebe.MuhasebeHatasi):
        esle([], yon="FLAT")
    with pytest.raises(muhasebe.MuhasebeHatasi):
        esle([], miktar="0")
    with pytest.raises(muhasebe.MuhasebeHatasi):
        esle([], giris=T + H, cikis=T)


# ---------------- net PnL ----------------
def test_net_pnl_ucretler_ayri_ve_funding_dahil():
    f = esle([olay(0), olay(1), olay(2)], miktar="2")
    r = F.net_pnl("LONG", "200", "100", "110", "10", "10", f)
    assert r.ucret_giris == D("0.2") and r.ucret_cikis == D("0.22") and r.ucret_giris + r.ucret_cikis == r.ucret
    assert r.brut == D("20") and r.funding == D("-0.06") and r.net == D("19.52")
    assert r.durum == "NET_KNOWN" and r.net_dogrulandi is False


def test_net_pnl_funding_bilinmiyorsa_net_yok():
    r = F.net_pnl("SHORT", "200", "100", "90", "10", "10", esle([olay(0)], yon="SHORT", miktar="2"))
    assert r.durum == "FUNDING_UNKNOWN" and r.net is None and r.funding is None and r.net_dogrulandi is False
    assert r.proxy_funding_haric == r.brut - r.ucret == D("20") - D("0.2") - D("0.18")


def test_net_pnl_miktar_veya_yon_uyusmazligi_reddedilir():
    with pytest.raises(muhasebe.MuhasebeHatasi):
        F.net_pnl("LONG", "200", "100", "110", "10", "10", esle([olay(i) for i in range(3)], miktar="3"))
    with pytest.raises(muhasebe.MuhasebeHatasi):
        F.net_pnl("SHORT", "200", "100", "110", "10", "10", esle([olay(i) for i in range(3)], miktar="2"))


def test_cagiran_beyani_dogrulanmis_saymaz():
    """İnceleme (MEDIUM): çağıranın 'sentetik: False' beyanı yeterli değildir; gerçek kaynak bağlı değilken
    net PnL asla doğrulanmış sayılmaz."""
    gercek = {"tur": "EXCHANGE_FUNDING_HISTORY", "sentetik": False}
    r = esle([olay(i) for i in range(3)], kanit=gercek)
    assert r.durum == "FUNDING_MATCHED" and r.kaynak_dogrulanmis is False
    n = F.net_pnl("LONG", "200", "100", "110", "10", "10", r)
    assert n.net_dogrulandi is False and n.durum == "NET_KNOWN"


def test_gercek_kaynak_bagliysa_bayrak(monkeypatch):
    monkeypatch.setattr(F, "GERCEK_KAYNAK_BAGLI", True)
    r = esle([olay(i) for i in range(3)], kanit={"tur": "EXCHANGE_FUNDING_HISTORY", "sentetik": False})
    assert r.kaynak_dogrulanmis is True
    assert esle([olay(i) for i in range(3)]).kaynak_dogrulanmis is False      # sentetik kanıt yine doğrulanmamış
