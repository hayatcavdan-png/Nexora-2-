"""Bounded, single-read identity for the actual karne consumed by Master."""
import hashlib
import json
import math
import os

SPECS = {"master": ("nexora.scalp-karne.legacy", "7.3.0"),
         "havuz": ("nexora.havuz-karne.legacy", "8.0.1")}
MAX_BYTES = 4 * 1024 * 1024


def finite(x):
    return (type(x) is int and x.bit_length() <= 1023) or (type(x) is float and math.isfinite(x))


def score_allowed(cell, score):
    minimum = cell.get("skor_min")
    return (minimum is None or finite(minimum) and 0 <= minimum <= 100 and (
        minimum == 0 or finite(score) and score >= minimum))


def _approval(cell):
    test = cell.get("test")
    return isinstance(test, dict) and finite(test.get("ci_alt")) and 0 < test["ci_alt"] <= 100


def _approved_score(cell):
    minimum = cell.get("skor_min")
    return finite(minimum) and 0 <= minimum <= 100


def _valid(doc, kind):
    if type(doc) is not dict or doc.get("surum") != SPECS[kind][1]:
        return False
    if kind == "master":
        combos = doc.get("kripton", {})
        if type(combos) is not dict or type(doc.get("modeller")) is not dict:
            return False
        sections = (doc.get("hucreler"), doc.get("coin_hucreleri"), combos.get("kombo_hucreleri", []))
        for i, cells in enumerate(sections):
            if type(cells) is not list:
                return False
            for row in cells:
                if (type(row) is not dict or type(row.get("strateji")) is not str
                        or row.get("tf") not in (60, 180, 300) or type(row.get("onay")) is not bool
                        or row.get("coin") is not None and type(row.get("coin")) is not str):
                    return False
                if row["onay"] and (not _approval(row) or i < 2 and not _approved_score(row)):
                    return False
    else:
        groups = doc.get("gruplar")
        scalp = groups.get("scalping") if isinstance(groups, dict) else None
        cells = scalp.get("hucreler") if isinstance(scalp, dict) else None
        if type(cells) is not list:
            return False
        for row in cells:
            if (type(row) is not dict or row.get("tf") not in (60, 180, 300)
                    or row.get("durum") not in ("onay", "golge", "elendi")
                    or row["durum"] in ("onay", "golge") and type(row.get("model")) is not dict
                    or row["durum"] == "onay" and not _approval(row)):
                return False
    return True


def stamp(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_dev, st.st_ino, st.st_mtime_ns, st.st_size


def load(path, kind):
    meta = dict(schema=SPECS[kind][0], validator_version=1, status="unavailable",
                version=None, sha256=None)
    try:
        with open(path, "rb") as source:
            raw = source.read(MAX_BYTES + 1)
    except OSError:
        return None, meta
    if len(raw) > MAX_BYTES:
        return None, dict(meta, status="too_large")
    digest = hashlib.sha256(raw).hexdigest()
    try:
        doc = json.loads(raw)
    except (ValueError, RecursionError):
        return None, dict(meta, status="invalid_json", rejected_sha256=digest)
    if not _valid(doc, kind):
        return None, dict(meta, status="unsupported_schema", rejected_sha256=digest)
    return doc, dict(meta, status="loaded", version=doc["surum"], sha256=digest)
