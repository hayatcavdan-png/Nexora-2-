"""V25: uygulamanın 8.0.5'ten beri çağırdığı GET /genesis (GENESIS araştırma özeti) gerçek server.py'de, salt okunur, yalnız kurucu."""
import json, os, shutil, sys, time
import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_v22_sunucu_e2e import _cagir, sunucu                     # noqa: E402,F401

FIX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests", "fixtures", "genesis")


def _kok(tmp_path, taze=True):
    for f in ("latest.json", "memory_status.json", "api_archive_summary.json"):
        shutil.copy(os.path.join(FIX, f), tmp_path / f)
    if taze:
        for f in ("latest.json", "memory_status.json"):
            d = json.loads((tmp_path / f).read_text()); d["updated_utc"] = time.time() - 5
            (tmp_path / f).write_text(json.dumps(d))
    return tmp_path


def test_genesis_taze_ozet_kurucuya_200(sunucu, tmp_path, monkeypatch):
    monkeypatch.setenv("NEXORA_GENESIS_ROOT", str(_kok(tmp_path)))
    s, r = _cagir(sunucu, "/genesis")
    assert s == 200 and r["mode"] == "RESEARCH_ONLY" and r["activation"] is False and r["financial_approval"] is False
    assert len(r["research"]["profiles"]) == 12 and "memory" in r and "archive" in r and "http_durumu" not in r


def test_genesis_bayat_veri_503_ve_isaretli(sunucu, tmp_path, monkeypatch):
    monkeypatch.setenv("NEXORA_GENESIS_ROOT", str(_kok(tmp_path, taze=False)))
    s, r = _cagir(sunucu, "/genesis")
    assert s == 503 and r["stale"] is True and r["mode"] == "RESEARCH_ONLY"


def test_genesis_kaynak_yoksa_kodlu_503(sunucu, tmp_path, monkeypatch):
    monkeypatch.setenv("NEXORA_GENESIS_ROOT", str(tmp_path / "yok"))
    s, r = _cagir(sunucu, "/genesis")
    assert s == 503 and r["error_code"] == "GENESIS_SOURCE_MISSING" and r["activation"] is False


def test_genesis_etkinlestirme_iddiasi_reddedilir(sunucu, tmp_path, monkeypatch):
    k = _kok(tmp_path); d = json.loads((k / "latest.json").read_text()); d["activation"] = True
    (k / "latest.json").write_text(json.dumps(d))
    monkeypatch.setenv("NEXORA_GENESIS_ROOT", str(k))
    s, r = _cagir(sunucu, "/genesis")
    assert s == 503 and r["error_code"].startswith("GENESIS_INVALID")


def test_genesis_kimliksiz_401(sunucu):
    s, _ = _cagir(sunucu, "/genesis", anahtar=None)
    assert s == 401
