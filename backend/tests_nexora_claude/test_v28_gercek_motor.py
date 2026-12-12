"""V28: gerçek motor ve kalan entegrasyonlar.
- Gözlem (NEXORA_OBSERVATION) örnekleri geçerli mum / finansal onay sayılmaz (WAIT, bayraklar false, provisional true).
- /sistem üretim panel.saglik(ayrinti=False) ile hafif; /kripton-arsiv yalnız kurucu, salt okunur; robot durumu değişmez.
- CoinMotor(canli=...) üretim kaynağı (nexora/scalp_gosterge.Gostergeler(canli=)) yoksa görünür BLOCKED.
Geçici dizin, 127.0.0.1, sentetik veri; üretim yok, emir yok, eğitim yok."""
import inspect
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nexora.dogrulanmis_dakika import GeceYarisiSurekliFeed, gozlem_reddi  # noqa: E402
from nexora.indicator_bbo import ResearchFeed  # noqa: E402

ANAHTAR = "v28-test-anahtari-0123456789"
T0 = 1_765_411_200_000          # sentetik UTC dakika başı (ms)


def _gozlem(t, **ek):
    """Üretim gözlem örneğinin ŞEKLİ (sentetik değerler): karar WAIT, tüm onay bayrakları false, provisional true."""
    r = dict(asset="BTC", minute_start_utc_ms=t, quote_event_ms=t + 500, quote_receive_ms=t + 700,
             finalized_receive_ms=t + 62_500, generation=1, venue="hyperliquid", product="native_perpetual",
             best_bid=100.0, best_ask=100.1, top_bid_qty=1.0, top_ask_qty=1.0, taker_buy_qty=1.0, taker_sell_qty=1.0,
             taker_count=2.0, decision="WAIT", financial_approval=False, paper_enabled=False, orders_enabled=False,
             coverage_ok=False, taker_complete=False, canonical_ohlcv=False, provisional=True)
    r.update(ek)
    return r


# ---------------------------------------------------------------- gözlem semantiği
def test_uretim_bicimli_gozlem_researchfeed_icin_mum_degil():
    f = ResearchFeed(model=None)
    for i in range(30):
        t = T0 + i * 60_000
        o = f.push(_gozlem(t), now_ms=t + 63_000)
        assert o["reason"] == "COVERAGE_CONTRACT" and o["features"] is None
        assert o["decision"] == "WAIT" and o["financial_approval"] is False and o["orders_enabled"] is False
    assert len(f.buffers["BTC"]) == 0                  # 30 gözlem sonrası bile ısınma tamponu boş


@pytest.mark.parametrize("bayrak", [dict(provisional=True), dict(canonical_ohlcv=False),
                                    dict(financial_approval=True), dict(paper_enabled=True), dict(orders_enabled=True)])
def test_kapsama_true_olsa_bile_gozlem_isaretli_satir_reddedilir(bayrak):
    """Kapsama alanları true'ya çevrilmiş olsa bile gözlem/geçici işaretli satır mum değildir (ResearchFeed bu alanlara bakmaz)."""
    satir = dict(_gozlem(T0, coverage_ok=True, taker_complete=True, provisional=False, canonical_ohlcv=True), **bayrak)
    assert gozlem_reddi(satir) is not None
    f = GeceYarisiSurekliFeed(model=None)
    o = f.push(satir, now_ms=T0 + 63_000)
    assert o["reason"] == "OBSERVATION_NOT_CANDLE" and o["features"] is None and o["financial_approval"] is False
    assert len(f.buffers["BTC"]) == 0


def test_adaptor_satiri_gozlem_reddine_takilmaz():
    """V27 KapaliDakikaAdaptoru satırında provisional/canonical alanı yok → koruma uygulanmaz (V27 davranışı korunur)."""
    satir = _gozlem(T0, coverage_ok=True, taker_complete=True)
    for k in ("provisional", "canonical_ohlcv"): satir.pop(k)
    assert gozlem_reddi(satir) is None
    assert GeceYarisiSurekliFeed(model=None).push(satir, now_ms=T0 + 63_000)["reason"] == "WARMUP"


def test_gozlem_satiri_karar_ve_onay_vermez_tum_cikislar():
    for bayrak in (dict(), dict(provisional=False, canonical_ohlcv=True)):
        o = GeceYarisiSurekliFeed(model=None).push(_gozlem(T0, **bayrak), now_ms=T0 + 63_000)
        assert o["decision"] == "WAIT" and not o["financial_approval"] and not o["paper_enabled"] and not o["orders_enabled"]


# ---------------------------------------------------------------- /sistem, /kripton-arsiv
def _cagir(base, yol, govde=None, anahtar=ANAHTAR):
    h = {"X-API-Key": anahtar} if anahtar else {}
    req = urllib.request.Request(base + yol, data=None if govde is None else json.dumps(govde).encode(), headers=h,
                                 method="GET" if govde is None else "POST")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


@pytest.fixture
def sunucu(monkeypatch):
    eski = os.getcwd(); eski_ortam = dict(os.environ); eski_server = sys.modules.get("server")
    for k in ("NEXORA_API_KEY", "NEXORA_DB", "NEXORA_KONTROL_ZINCIRI", "NEXORA_CLAUDE_DB", "NEXORA_GELISTIRME_MODEL_HASH",
              "NEXORA_HOST", "NEXORA_ROBOT_MOTOR", "NEXORA_ORTAM", "NEXORA_KRIPTON", "SCALP_MASTER_DB", "SCALP_DB"):
        monkeypatch.delenv(k, raising=False)
    import robot_e2e_sunucu
    from nexora_claude import sunucu_baglama
    sunucu_baglama.sifirla()
    kok = tempfile.mkdtemp(prefix="nx_v28_")
    srv = robot_e2e_sunucu.kur(ANAHTAR, kok)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown(); srv.server_close(); sunucu_baglama.sifirla(); os.chdir(eski)
    os.environ.clear(); os.environ.update(eski_ortam)              # kur() os.environ.update ile yazar: tam geri yükleme
    if eski_server is None: sys.modules.pop("server", None)
    else: sys.modules["server"] = eski_server


def _robotlar(base):
    r = _cagir(base, "/nexora-robot")[1]["robots"]
    return {g: (r[g]["running"], r[g].get("worker_state")) for g in r}


def test_sistem_hafif_panel_kurucu_ve_cache(sunucu):
    once = _robotlar(sunucu)
    s, d = _cagir(sunucu, "/sistem")
    assert s == 200 and "panel" in d and "yavas_istekler" in d
    assert d["panel"]["karar_izi"] is None                  # üretim panel.py ayrinti=False: karar_izi ve tracker okunmaz
    assert _cagir(sunucu, "/sistem", anahtar=None)[0] == 401
    assert _cagir(sunucu, "/sistem", anahtar="yanlis-anahtar-000000000")[0] == 401
    assert _robotlar(sunucu) == once                        # GET robot durumunu değiştirmez (STOP/çalışma aynı)
    import server
    assert "/sistem" not in server.H.UYE_GET and server.ONBELLEK_SN["/sistem"] == 15


def test_kripton_arsiv_kurucu_salt_okunur_veri_yoksa_404(sunucu):
    once = _robotlar(sunucu)
    assert _cagir(sunucu, "/kripton-arsiv", anahtar=None)[0] == 401
    s, d = _cagir(sunucu, "/kripton-arsiv")
    assert s == 404 and d == {"hata": "veri yok"}           # geçici dizinde scalp DB yok → uydurma arşiv yok
    assert _robotlar(sunucu) == once
    assert not any(os.path.exists(f) for f in ("nexora_scalp_master.db", "nexora_scalp.db"))   # GET DB oluşturmaz
    import server
    assert "/kripton-arsiv" not in server.H.UYE_GET


def test_kripton_varsayilan_pasif_ve_lab_bayraksiz_reddeder(monkeypatch):
    from nexora import kripton_kapi
    monkeypatch.delenv("NEXORA_KRIPTON", raising=False)
    assert not kripton_kapi.aktif() and kripton_kapi.durum() == "PASIF_ARSIV"
    with pytest.raises(SystemExit):
        kripton_kapi.lab_kapisi(["scalp_lab_kripton.py"])   # bayraksız laboratuvar çalışmaz (betik ÇALIŞTIRILMAZ)
    assert not kripton_kapi.arastirma_modu()


# ---------------------------------------------------------------- CoinMotor(canli=...)
def _gostergeler_canli_var():
    from nexora.scalp_gosterge import Gostergeler
    return "canli" in inspect.signature(Gostergeler.__init__).parameters


@pytest.mark.skipif(not _gostergeler_canli_var(),
                    reason="BLOCKED (V28): üretim nexora/scalp_gosterge.py (Gostergeler(canli=...)) kaynağı yok; "
                           "üretim scalp_motor.CoinMotor(canli=True) ve scalp_takip.Coin bu kaynak gelmeden kurulamaz. "
                           "Anlamı bilinmediği için uydurulmadı.")
def test_uretim_coin_motor_canli_kurulur():
    from nexora.scalp_motor import CoinMotor
    assert "canli" in inspect.signature(CoinMotor.__init__).parameters
    CoinMotor("BTC", canli=True)


def test_uretim_scalp_takip_canli_motor_istedigi_kanitlanir():
    """Engelin kanıtı: üretim scalp_takip CoinMotor(..., canli=True) çağırır; depodaki Gostergeler bunu desteklemez."""
    yol = os.path.join(os.path.dirname(__file__), "..", "uretim_referans", "scalp_takip.py")
    kaynak = open(yol, encoding="utf-8").read()
    assert kaynak.count("canli=True") == 2
    if not _gostergeler_canli_var():
        from nexora.scalp_motor import CoinMotor
        with pytest.raises(TypeError):
            CoinMotor("BTC", canli=True)
