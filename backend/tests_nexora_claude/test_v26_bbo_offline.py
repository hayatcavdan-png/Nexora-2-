"""V26: BBO araştırma modeli (models_bbo.json, PIN f55c3ebd…9235, kapsam BBO_DELAYED_DEVELOPMENT_ONLY) — yalnız ÇEVRİMDIŞI
fikstür/yeniden oynatma. Ağ yok, eğitim yok, emir yok. Model değiştirilmez; yalnız okunur.
Tek test ikizi: WS bağlantı yöneticisinin (akis_baglanti) yerine geçen _SahteYonetici (canlı toplayıcı bu ortamda yok)."""
import hashlib, importlib, json, math, os, queue, shutil, sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from nexora import indicator_bbo as BBO                                      # noqa: E402
from nexora import indicator_observer as OBS                                 # noqa: E402

PIN = "f55c3ebd0ae0b5140b1e188725cef7e348e65d729784f372173beafc5a249235"
M = 60000
T0 = 1_765_000_020_000 // M * M + 10 * M
YOL = os.path.join(os.path.dirname(BBO.__file__), "research_models", "models_bbo.json")


def fiyat(a, k):
    taban = {"BTC": 100_000.0, "ETH": 3_000.0, "SOL": 150.0}[a]
    return taban * (1 + 0.002 * math.sin(k * 0.7 + len(a)) + 0.0004 * k)


def satir(a, k, *, t=None, nesil=1, now=None, **ek):
    t = T0 + k * M if t is None else t
    p = fiyat(a, k)
    r = dict(asset=a, minute_start_utc_ms=t, quote_event_ms=t + 500, quote_receive_ms=t + 700,
             finalized_receive_ms=t + 62_500, generation=nesil, coverage_ok=True, taker_complete=True,
             venue="hyperliquid", product="native_perpetual", best_bid=p, best_ask=p * 1.0001, top_bid_qty=5.0 + k % 3,
             top_ask_qty=4.0 + k % 2, taker_buy_qty=10.0 + (k % 5), taker_sell_qty=9.0 + (k % 4), taker_count=float(20 + k % 7))
    r.update(ek)
    return r, (t + 63_000 if now is None else now)


@pytest.fixture(scope="module")
def model():
    return BBO.load(YOL, PIN)


# --- model sözleşmesi ------------------------------------------------------------------------------------------------
def test_model_pin_kapsam_ve_27_profil(model):
    assert hashlib.sha256(open(YOL, "rb").read()).hexdigest() == PIN == OBS.PIN
    assert model["scope"] == "BBO_DELAYED_DEVELOPMENT_ONLY" and len(model["profiles"]) == 27
    assert set(model["profiles"]) == {f"{a}:{h}" for a in ("BTC", "ETH", "SOL") for h in BBO.HORIZONS}
    import nexora_robot
    assert nexora_robot.PIN == PIN                                # motor aynı modeli bekler


def test_degistirilmis_model_reddedilir(tmp_path):
    kopya = tmp_path / "m.json"; shutil.copy(YOL, kopya)
    m = json.loads(kopya.read_text()); m["scope"] = "LIVE"
    kopya.write_text(json.dumps(m))
    with pytest.raises(ValueError, match="MODEL_HASH"):
        BBO.load(str(kopya), PIN)
    sha = hashlib.sha256(kopya.read_bytes()).hexdigest()          # hash uysa bile kapsam dışı → CONTRACT
    with pytest.raises(ValueError, match="CONTRACT"):
        BBO.load(str(kopya), sha)


# --- ResearchFeed: 21 mum ısınma, bayraklar, zaman, boşluk, izolasyon -------------------------------------------------
def test_21_mum_isinma_ve_bayraklar_kapali(model):
    f = BBO.ResearchFeed(model)
    for k in range(20):
        r, now = satir("BTC", k)
        o = f.push(r, now_ms=now)
        assert o["reason"] == "WARMUP" and o["features"] is None
        assert (o["decision"], o["paper_enabled"], o["orders_enabled"], o["financial_approval"]) == ("WAIT", False, False, False)
    r, now = satir("BTC", 20)
    o = f.push(r, now_ms=now)
    assert o["reason"] == "RESEARCH_ONLY_NO_LIVE_COLLECTOR_OR_FINANCIAL_APPROVAL" and o["decision"] == "WAIT"
    assert (o["paper_enabled"], o["orders_enabled"], o["financial_approval"]) == (False, False, False)
    assert set(o["profiles"]) == set(BBO.HORIZONS) and set(o["features"]) == set(BBO.FEATURES)
    assert all(0 < p["proxy_probability_up"] < 1 and p["proxy_direction"] in ("LONG", "SHORT", "HOLD") for p in o["profiles"].values())
    assert o["earliest_entry_proxy_ms"] == r["minute_start_utc_ms"] + 2 * M


def _isit(f, a, n=21, k0=0, **ek):
    o = None
    for k in range(k0, k0 + n):
        r, now = satir(a, k, **ek)
        o = f.push(r, now_ms=now)
    return o


def test_dakika_boslugu_isinmayi_sifirlar(model):
    f = BBO.ResearchFeed(model)
    assert _isit(f, "ETH")["features"] is not None
    r, now = satir("ETH", 22)                                     # 21. dakika atlandı
    assert f.push(r, now_ms=now)["reason"] == "WARMUP"
    assert _isit(f, "ETH", n=20, k0=23)["features"] is not None   # 1 + 20 = 21 yeni mum


@pytest.mark.parametrize("bozuk,neden", [
    ({"quote_event_ms": "T+2001"}, "TIME_CONTRACT"),
    ({"finalized_receive_ms": "T+61999"}, "TIME_CONTRACT"),
    ({"now": "T+120000"}, "TIME_CONTRACT"),                        # bayat: dakika kapanışından >1 dk sonra
    ({"minute_start_utc_ms": "T+1"}, "TIME_CONTRACT"),             # dakika sınırında değil
    ({"coverage_ok": False}, "COVERAGE_CONTRACT"),
    ({"taker_complete": False}, "COVERAGE_CONTRACT"),
    ({"venue": "binance"}, "COVERAGE_CONTRACT"),
    ({"best_bid": 101.0, "best_ask": 100.0}, "FEATURE_INVALID"),   # çapraz kitap
    ({"taker_count": 2.5}, "FEATURE_INVALID"),
    ({"best_bid": float("nan")}, "FEATURE_INVALID"),
])
def test_zaman_ve_veri_sozlesmesi_ihlali_tamponu_temizler(model, bozuk, neden):
    f = BBO.ResearchFeed(model)
    _isit(f, "SOL", n=10)
    r, now = satir("SOL", 10)
    t = r["minute_start_utc_ms"]
    for k, v in bozuk.items():
        if isinstance(v, str) and v.startswith("T+"):
            v = t + int(v[2:])
        if k == "now":
            now = v
        else:
            r[k] = v
    o = f.push(r, now_ms=now)
    assert o["reason"] == neden and o["decision"] == "WAIT" and o["orders_enabled"] is False
    assert len(f.buffers["SOL"]) == 0


def test_monotonluk_ve_nesil(model):
    f = BBO.ResearchFeed(model)
    _isit(f, "BTC", n=5)
    r, now = satir("BTC", 3)
    assert f.push(r, now_ms=now)["reason"] == "NON_MONOTONIC"     # geriye giden dakika
    f2 = BBO.ResearchFeed(model)
    _isit(f2, "BTC", n=5, nesil=2)
    r, now = satir("BTC", 5, nesil=1)
    assert f2.push(r, now_ms=now)["reason"] == "NON_MONOTONIC"    # eski nesil
    f3 = BBO.ResearchFeed(model)
    _isit(f3, "BTC", n=5)
    r, now = satir("BTC", 5, nesil=2)                             # yeni nesil: süreklilik kanıtı yok → yeniden ısınma
    assert f3.push(r, now_ms=now)["reason"] == "WARMUP" and len(f3.buffers["BTC"]) == 1


def test_btc_eth_sol_izolasyonu(model):
    f = BBO.ResearchFeed(model)
    for k in range(21):                                           # iç içe akış
        for a in ("BTC", "ETH", "SOL"):
            r, now = satir(a, k)
            f.push(r, now_ms=now)
    assert all(len(f.buffers[a]) == 21 for a in ("BTC", "ETH", "SOL"))
    r, now = satir("ETH", 21, coverage_ok=False)                  # ETH bozulur
    assert f.push(r, now_ms=now)["reason"] == "COVERAGE_CONTRACT"
    assert len(f.buffers["ETH"]) == 0 and len(f.buffers["BTC"]) == 21 and len(f.buffers["SOL"]) == 21
    r, now = satir("BTC", 21)
    assert f.push(r, now_ms=now)["features"] is not None          # BTC etkilenmez
    assert f.push({"asset": "DOGE"}, now_ms=now)["reason"] == "ASSET_UNSUPPORTED"


def test_utc_gece_yarisi_isinmayi_sifirlar_bulgu(model):
    """BULGU-V26-BBO: ResearchFeed süreklilik anahtarına gün eklediğinden (t-60000, day, gen) UTC 00:00'da tampon
    sıfırlanır → her gün 00:00–00:20 arası araştırma çıktısı WARMUP. Davranış belgelenir; değiştirilmedi."""
    f = BBO.ResearchFeed(model)
    gun = (T0 // 86_400_000 + 1) * 86_400_000
    o = None
    for i in range(21, 0, -1):
        r, now = satir("BTC", i, t=gun - i * M)
        o = f.push(r, now_ms=now)
    assert o["features"] is not None
    r, now = satir("BTC", 0, t=gun)
    assert f.push(r, now_ms=now)["reason"] == "WARMUP"


def test_yeniden_oynatma_deterministik(model):
    def oynat():
        f = BBO.ResearchFeed(model)
        out = []
        for k in range(25):
            for a in ("BTC", "ETH", "SOL"):
                r, now = satir(a, k)
                out.append(json.dumps(f.push(r, now_ms=now), sort_keys=True))
        return out
    assert oynat() == oynat()


# --- Gözlemci → motor uçtan uca çevrimdışı yeniden oynatma ------------------------------------------------------------
class _Hat:
    def __init__(self):
        self.nesil = 1
        self.abonelik = {(k, a): 1 for k in ("trades", "bbo") for a in ("BTC", "ETH", "SOL")}

    def kapsar(self, a, mono, taze):
        return (True, None)


class _SahteYonetici:
    """TEST İKİZİ: akis_baglanti.AkisYoneticisi yerine; yalnız gözlemcinin okuduğu alanlar."""
    def __init__(self):
        self.b = {"A": _Hat()}; self.bbo_taze_sn = 5; self.q = queue.Queue()

    def mono(self):
        return 0.0


def _gozlemci_oynat(dakika):
    cikti = []
    ob = OBS.Observer(emit=cikti.append)
    y = _SahteYonetici()
    now = T0 - 30_000
    ob.observe(y, [], now_ms=now, clock_ok=True)                  # kapsam: bir sonraki dakikadan başlar
    while now < T0 + (dakika - 1) * M + 63_000:                   # tek sürekli saat, 1 sn sorgu aralığı
        now += 1000
        batch = []
        if now % M == 1000 and now - 1000 < T0 + dakika * M:      # her dakikanın başında BBO ve işlemler
            t = now - 1000; k = (t - T0) // M
            for i, a in enumerate(("BTC", "ETH", "SOL")):
                p = fiyat(a, k)
                batch.append((None, {"channel": "bbo", "data": {"coin": a, "time": t + 500,
                              "bbo": [{"px": str(p), "sz": "5"}, {"px": str(p * 1.0001), "sz": "4"}]}}, (now - 200) / 1000, False))
                batch.append((None, {"channel": "trades", "data": [
                    {"coin": a, "time": t + 600, "tid": k * 10 + i, "side": "B", "px": str(p), "sz": str(1 + k % 3)},
                    {"coin": a, "time": t + 700, "tid": k * 10 + i + 5, "side": "A", "px": str(p * 1.00005), "sz": "1"}]},
                    (now - 100) / 1000, False))
        ob.observe(y, batch, now_ms=now, clock_ok=True)
    return cikti, now


def test_gozlemci_satirlari_motor_sozlesmesine_uyar_ve_isinma(tmp_path, monkeypatch):
    satirlar, son = _gozlemci_oynat(25)
    btc = [r for r in satirlar if r["asset"] == "BTC"]
    assert len(btc) >= 22, len(btc)
    assert all(r["decision"] == "WAIT" and not r["orders_enabled"] and not r["paper_enabled"] and not r["financial_approval"]
               and r["model_sha256"] == PIN and r["coverage_ok"] is False for r in satirlar)
    assert btc[0]["proxy_profiles"] == {} and btc[0]["model_unavailable_reason"] == "WARMUP"
    ilk = next(i for i, r in enumerate(btc) if r["proxy_profiles"])
    assert btc[ilk]["model_history_minutes"] == 21 and set(btc[ilk]["proxy_profiles"]) == {str(h) for h in BBO.HORIZONS}
    sys.modules.pop("nexora_robot", None)
    monkeypatch.setenv("NEXORA_ROBOT_DB", str(tmp_path / "r.sqlite3"))
    R = importlib.import_module("nexora_robot")
    try:
        assert all(R.quote(r) for r in satirlar)                  # GERÇEK motor her satırı geçerli kabul eder
        with R.tx(R.DB) as c:
            R.process(c, satirlar[-30:], son)
            s = R.get(c, "hl")
        assert s["worker_ok"] is True and s["model"]["BTC"]["minute"] == btc[-1]["minute_start_utc_ms"]
    finally:
        sys.modules.pop("nexora_robot", None)


def test_gozlemci_satiri_strict_researchfeed_tarafindan_reddedilir(model):
    """Canlı DOĞRULANMIŞ toplayıcı yok: gözlemci coverage_ok/taker_complete'i asla true yapmaz → ResearchFeed
    COVERAGE_CONTRACT ile reddeder. (Eksik kaynak: doğrulanmış dakika özeti üreten toplayıcı.)"""
    satirlar, _ = _gozlemci_oynat(3)
    assert satirlar
    f = BBO.ResearchFeed(model)
    for r in satirlar:
        assert f.push(r, now_ms=r["finalized_receive_ms"])["reason"] == "COVERAGE_CONTRACT"


def test_gozlemci_sorgu_boslugunda_nesil_artar_ve_saat_guvenilmezse_kapsam_duser():
    ob = OBS.Observer(emit=lambda r: None); y = _SahteYonetici()
    ob.observe(y, [], now_ms=T0 - 30_000, clock_ok=True)
    g0 = ob.generation
    ob.observe(y, [], now_ms=T0 - 30_000 + 10_000, clock_ok=True)    # 3 sn'den uzun sorgu boşluğu
    assert ob.generation == g0 + 1 and ob.counts.get("EMITTED", 0) == 0
    ob.observe(y, [], now_ms=T0 - 30_000 + 11_000, clock_ok=False)   # saat güvenilmez → kapsam düşer
    assert not ob.states
