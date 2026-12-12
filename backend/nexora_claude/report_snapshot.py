"""Bounded snapshots for expensive owner reports."""
import time

from nexora import arka_onbellek

TTL = {"/rapor": 60, "/hazirlik": 60, "/defter": 30, "/gecmis": 30, "/saglik": 5}


def read(path, compute):
    ttl = TTL[path]
    body, ts, _ = arka_onbellek.al(("report-snapshot", path), ttl, compute, bekle=0.2)
    if body is not None and ts is not None and 0 <= time.time() - ts <= ttl * 3:
        return 200, body
    return 503, {"hata": "veri hazırlanıyor", "hazirlaniyor": True}
