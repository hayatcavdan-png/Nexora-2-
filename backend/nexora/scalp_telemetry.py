"""Decision counts by complete UTC minute, written in the caller's transaction."""
SCHEMA = """
CREATE TABLE IF NOT EXISTS sm_karar_dakika(
  dakika INTEGER NOT NULL, kod TEXT NOT NULL, adet INTEGER NOT NULL CHECK(adet > 0),
  PRIMARY KEY(dakika, kod)
) WITHOUT ROWID;
"""


def kaydet(db, ts, counts):
    minute = int(ts // 60) * 60
    db.executemany(
        "INSERT INTO sm_karar_dakika VALUES (?, ?, ?) "
        "ON CONFLICT(dakika, kod) DO UPDATE SET adet=adet+excluded.adet",
        ((minute, code, count) for code, count in counts.items() if count > 0),
    )


def pencere(db, start, end):
    """Aligned half-open interval. Caller must display coverage alongside counts."""
    if start >= end or start % 60 or end % 60:
        raise ValueError("UTC dakika sınırları gerekli")
    first, last = db.execute(
        "SELECT MIN(dakika), MAX(dakika) FROM sm_karar_dakika"
    ).fetchone()
    counts = dict(db.execute(
        "SELECT kod, SUM(adet) FROM sm_karar_dakika "
        "WHERE dakika >= ? AND dakika < ? GROUP BY kod",
        (start, end),
    ))
    return dict(first_observed_minute=first, last_observed_minute=last, counts=counts)


def buda(db, cutoff):
    db.execute("DELETE FROM sm_karar_dakika WHERE dakika < ?", (int(cutoff // 60) * 60,))
