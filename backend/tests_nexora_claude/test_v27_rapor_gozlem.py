"""V27 E5: üretim report_snapshot + nexora_observation_api + server.py yolları (izole; geçici dosya, 127.0.0.1).
report_snapshot yalnız rapor gösterimidir (TTL*3 bayat toleransı); kontrol kararlarında kullanılmadığı ayrıca
test_v27_tazelik.py'de doğrulanır."""
import functools, json, os, sys, tempfile, threading, time
import pytest

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(BURASI)); sys.path.insert(0, BURASI)
from test_v22_sunucu_e2e import ANAHTAR, _cagir                             # noqa: E402
import nexora_observation_api as noa                                         # noqa: E402
from nexora_claude import report_snapshot as rs                              # noqa: E402


# ---------- report_snapshot ----------
def _sahte_al(monkeypatch, body, ts):
    cagri = []

    def al(anahtar, sure, fn, bekle=8.0, now=None):
        cagri.append((anahtar, sure, bekle)); return body, ts, None
    monkeypatch.setattr(rs.arka_onbellek, "al", al)
    return cagri


def test_ttl_haritasi_uretimle_ayni():
    assert rs.TTL == {"/rapor": 60, "/hazirlik": 60, "/defter": 30, "/gecmis": 30, "/saglik": 5}


@pytest.mark.parametrize("yol", sorted(rs.TTL))
@pytest.mark.parametrize("yas_kat,beklenen", [(0, 200), (1, 200), (2.99, 200), (3.01, 503)])
def test_ttl3_siniri(monkeypatch, yol, yas_kat, beklenen):
    ttl = rs.TTL[yol]
    cagri = _sahte_al(monkeypatch, {"ok": 1}, time.time() - ttl * yas_kat)
    s, b = rs.read(yol, lambda: {"ok": 1})
    assert s == beklenen
    assert cagri == [(("report-snapshot", yol), ttl, 0.2)]          # anahtar yol başına; istek ≤0.2 sn bekler
    if beklenen == 503:
        assert b == {"hata": "veri hazırlanıyor", "hazirlaniyor": True}


@pytest.mark.parametrize("body,ts", [(None, time.time()), ({"x": 1}, None), (None, None)])
def test_govde_veya_zaman_yoksa_503(monkeypatch, body, ts):
    _sahte_al(monkeypatch, body, ts)
    assert rs.read("/rapor", dict)[0] == 503


def test_gelecek_zamanli_anlik_goruntu_503(monkeypatch):
    _sahte_al(monkeypatch, {"x": 1}, time.time() + 30)
    assert rs.read("/saglik", dict)[0] == 503


def test_bilinmeyen_yol_reddedilir():
    with pytest.raises(KeyError):
        rs.read("/nexora-robot", dict)


def test_gercek_onbellek_ilk_istekte_hesaplar():
    s, b = rs.read("/saglik", lambda: {"v27": "saglik"})
    deadline = time.time() + 3
    while s == 503 and time.time() < deadline:                     # 0.2 sn içinde bitmediyse sonraki istek görür
        time.sleep(0.05); s, b = rs.read("/saglik", lambda: {"v27": "saglik"})
    assert (s, b) == (200, {"v27": "saglik"})


# ---------- nexora_observation_api ----------
def _ozet(now, **degis):
    d = dict(schema="nexora.observation.v1", scope="DEVELOPMENT_PROXY_ONLY", financial_approval=False,
             paper_enabled=False, orders_enabled=False, generated_at_utc_ms=int(now * 1000))
    d.update(degis); return d


def _dosya(icerik):
    f = tempfile.NamedTemporaryFile("wb", suffix=".json", delete=False)
    f.write(icerik if isinstance(icerik, bytes) else json.dumps(icerik).encode()); f.close()
    return f.name


KAPALI = dict(financial_approval=False, paper_enabled=False, orders_enabled=False)


def test_gecerli_ozet_200():
    now = 1_800_000_000.0
    s, d = noa.snapshot(_dosya(_ozet(now)), now=now)
    assert s == 200 and d["scope"] == "DEVELOPMENT_PROXY_ONLY" and d["orders_enabled"] is False


@pytest.mark.parametrize("yas,beklenen", [(-6, 503), (-5, 200), (0, 200), (179, 200), (180, 200), (181, 503)])
def test_tazelik_sinirlari(yas, beklenen):
    now = 1_800_000_000.0
    s, d = noa.snapshot(_dosya(_ozet(now - yas)), now=now)
    assert s == beklenen
    if s == 503:
        assert {k: d[k] for k in KAPALI} == KAPALI


@pytest.mark.parametrize("degis", [
    dict(schema="nexora.observation.v2"), dict(scope="PRODUCTION"), dict(financial_approval=True),
    dict(paper_enabled=None), dict(orders_enabled="false"), dict(generated_at_utc_ms=1.8e12),
    dict(generated_at_utc_ms=True), dict(generated_at_utc_ms="1800000000000"),
], ids=["schema", "scope", "financial", "paper_none", "orders_str", "ts_float", "ts_bool", "ts_str"])
def test_sozlesme_ihlali_503(degis):
    now = 1_800_000_000.0
    s, d = noa.snapshot(_dosya(_ozet(now, **degis)), now=now)
    assert s == 503 and {k: d[k] for k in KAPALI} == KAPALI


def test_eksik_zaman_alani_503():
    now = 1_800_000_000.0
    d = _ozet(now); d.pop("generated_at_utc_ms")
    assert noa.snapshot(_dosya(d), now=now)[0] == 503


@pytest.mark.parametrize("icerik", [b"", b"{bozuk", b"[1,2]", b"null", b'"metin"'])
def test_bozuk_dosya_503(icerik):
    assert noa.snapshot(_dosya(icerik), now=1_800_000_000.0)[0] == 503


def test_dosya_yok_503():
    assert noa.snapshot("/nonexistent/v27/summary.json")[0] == 503


def test_boyut_siniri():
    now = 1_800_000_000.0
    d = _ozet(now, dolgu="")
    taban = len(json.dumps(d).encode())
    d["dolgu"] = "x" * (noa.MAX_BYTES - taban)
    assert len(json.dumps(d).encode()) == noa.MAX_BYTES
    assert noa.snapshot(_dosya(d), now=now)[0] == 200
    d["dolgu"] += "x"
    assert noa.snapshot(_dosya(d), now=now)[0] == 503


# ---------- server.py yolları ----------
@pytest.fixture
def sunucu(monkeypatch):
    eski = os.getcwd()
    for k in ("NEXORA_API_KEY", "NEXORA_DB", "NEXORA_KONTROL_ZINCIRI", "NEXORA_CLAUDE_DB", "NEXORA_GELISTIRME_MODEL_HASH",
              "NEXORA_HOST", "NEXORA_ROBOT_MOTOR", "NEXORA_ORTAM"):
        monkeypatch.delenv(k, raising=False)
    import robot_e2e_sunucu
    from nexora_claude import sunucu_baglama
    sunucu_baglama.sifirla()
    srv = robot_e2e_sunucu.kur(ANAHTAR, tempfile.mkdtemp(prefix="nx_v27_"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown(); srv.server_close(); sunucu_baglama.sifirla(); os.chdir(eski)
    for k in ("NEXORA_KONTROL_ZINCIRI", "NEXORA_CLAUDE_DB", "NEXORA_GELISTIRME_MODEL_HASH", "NEXORA_HOST",
              "NEXORA_ROBOT_MOTOR", "NEXORA_ORTAM"):
        os.environ.pop(k, None)


def test_gozlem_yolu_yetki_ve_parametre(sunucu, monkeypatch):
    yol = _dosya(_ozet(time.time()))
    monkeypatch.setattr(noa, "snapshot", functools.partial(noa.snapshot, path=yol))
    assert _cagir(sunucu, "/nexora-gozlem", anahtar=None)[0] == 401
    assert _cagir(sunucu, "/nexora-gozlem", anahtar="yanlis-anahtar")[0] == 401
    assert _cagir(sunucu, "/nexora-gozlem?x=1")[0] == 400
    s, d = _cagir(sunucu, "/nexora-gozlem")
    assert s == 200 and d["schema"] == "nexora.observation.v1" and d["orders_enabled"] is False


def test_gozlem_yolu_ozet_yoksa_503_kapali(sunucu, monkeypatch):
    monkeypatch.setattr(noa, "snapshot", functools.partial(noa.snapshot, path="/nonexistent/v27.json"))
    s, d = _cagir(sunucu, "/nexora-gozlem")
    assert s == 503 and {k: d[k] for k in KAPALI} == KAPALI


def test_rapor_yollari_snapshot_uzerinden(sunucu, monkeypatch):
    goren = []

    def oku(yol, compute):
        goren.append(yol); return 503, {"hata": "veri hazırlanıyor", "hazirlaniyor": True}
    monkeypatch.setattr(rs, "read", oku)
    for yol in ("/rapor", "/gecmis", "/defter", "/saglik"):
        s, d = _cagir(sunucu, yol)
        assert s == 503 and d["hazirlaniyor"] is True, yol
    assert goren == ["/rapor", "/gecmis", "/defter", "/saglik"]
    assert _cagir(sunucu, "/rapor", anahtar=None)[0] == 401
