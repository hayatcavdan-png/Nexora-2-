"""GENESIS araştırma özeti (salt okunur). Üretim sürümü c2793cbe ile GERİYE UYUMLU.

G12.1 eklemeleri (mevcut alanlar ve tür/anlamları aynen korunur; yalnız yeni anahtar eklenir):
  * root / simdi parametreleri (varsayılan: /opt/nexora-genesis, time.time()) — test edilebilirlik; çağrı biçimi `genesis_ozet()` aynı.
  * http_durumu: 200, veri bayatsa 503 (sunucu yönlendiricisi için öneri; founder yetki denetimi server.py'dedir, burada değil).
  * g12: isteğe bağlı g12_status.json varsa (≤64 KiB, activation=false, independent_validation=false zorunlu) eklenir; yoksa anahtar yok.
Anahtar, kullanıcı ya da gizli bilgi okunmaz/yazılmaz."""

LIMITLER = {"latest.json": 262144, "memory_status.json": 262144, "api_archive_summary.json": 65536, "g12_status.json": 65536}
BAYAT_SN = 150


def _oku(root, name):
    import json
    p = root / name
    with p.open("rb") as f:
        raw = f.read(LIMITLER[name] + 1)
    if len(raw) > LIMITLER[name]:
        raise ValueError("size")
    return json.loads(raw)


def genesis_ozet(root="/opt/nexora-genesis", simdi=None):
    import time
    from pathlib import Path
    root = Path(root)
    now = time.time() if simdi is None else simdi
    x = _oku(root, "latest.json")
    m = _oku(root, "memory_status.json")
    a = _oku(root, "api_archive_summary.json")
    if any(v.get("activation") is not False for v in (x, m, a)):
        raise ValueError("activation")
    if len(x["profiles"]) != 12:
        raise ValueError("profiles")
    ages = {"research": now - x["updated_utc"],
            "memory": now - m["updated_utc"]}
    stale = any(v < 0 or v > BAYAT_SN for v in ages.values())
    out = {
        "schema": 1,
        "mode": "RESEARCH_ONLY",
        "activation": False,
        "financial_approval": False,
        "independent_validation": False,
        "stale": stale,
        "ages": ages,
        "research": x,
        "memory": m,
        "archive": a
    }
    out["http_durumu"] = 503 if stale else 200
    if (root / "g12_status.json").exists():
        g = _oku(root, "g12_status.json")
        if not isinstance(g, dict) or g.get("activation") is not False or g.get("independent_validation") is not False:
            raise ValueError("g12_activation")
        out["g12"] = g
    return out
