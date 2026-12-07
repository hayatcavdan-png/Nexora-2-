"""Paylaşımlı gösterge önbelleği (27 profil + yeniden başlatma): aynı (veri hash'i, mum_dk, gösterge, parametre) bir kez hesaplanır.

Depo: DuckDB (kuruluysa; analitik, tek dosya) yoksa SQLite — hangisinin kullanıldığı `motor` alanında açıkça yazılır.
Değer float64 dizi baytıdır; anahtar SHA-256. Bozuk/uzunluğu tutmayan kayıt kullanılmaz, yeniden hesaplanır.
"""
import hashlib, json, os, sqlite3

import numpy as np

ONBELLEK_SURUM = "v8-gosterge-onbellek-1"


def veri_hash(a):
    h = hashlib.sha256()
    for k in ("t", "o", "h", "l", "c", "v"): h.update(np.ascontiguousarray(a[k]).tobytes())
    return h.hexdigest()


class Onbellek:
    def __init__(self, yol):
        os.makedirs(os.path.dirname(os.path.abspath(yol)), exist_ok=True)
        try:
            import duckdb
            self.motor = f"duckdb {duckdb.__version__}"; self.db = duckdb.connect(yol + ".duckdb")
            self.db.execute("CREATE TABLE IF NOT EXISTS g(anahtar VARCHAR PRIMARY KEY, n BIGINT, deger BLOB, meta VARCHAR)")
            self._duck = True
        except ImportError:
            self.motor = "sqlite3 (duckdb kurulu değil)"; self.db = sqlite3.connect(yol + ".sqlite")
            self.db.execute("CREATE TABLE IF NOT EXISTS g(anahtar TEXT PRIMARY KEY, n INTEGER, deger BLOB, meta TEXT)")
            self._duck = False
        self.isabet = self.hesap = 0

    @staticmethod
    def anahtar(vh, mum_dk, kod, p):
        return hashlib.sha256(json.dumps([ONBELLEK_SURUM, vh, int(mum_dk), kod, p], sort_keys=True).encode()).hexdigest()

    def al(self, a, vh, mum_dk, kod, p, f):
        k = self.anahtar(vh, mum_dk, kod, p); n = len(a["c"])
        r = self.db.execute("SELECT n, deger FROM g WHERE anahtar=?", [k]).fetchone()
        if r and int(r[0]) == n and len(r[1]) == 8 * n:
            self.isabet += 1; return np.frombuffer(bytes(r[1]), dtype=np.float64).copy()
        x = np.asarray(f(a, p), dtype=np.float64); self.hesap += 1
        self.db.execute("DELETE FROM g WHERE anahtar=?", [k])
        self.db.execute("INSERT INTO g VALUES(?,?,?,?)", [k, n, x.tobytes(), json.dumps(dict(kod=kod, p=p, mum_dk=mum_dk))])
        if not self._duck: self.db.commit()
        return x

    def X(self, a, mum_dk, secim):
        from nexora.v8 import egitim as E
        vh = veri_hash(a)
        if not secim: return np.zeros((len(a["c"]), 0))
        return np.column_stack([np.nan_to_num(self.al(a, vh, mum_dk, k, p, E.OZ[k][2]), nan=0.0) for k, p in secim])

    def ozet(self):
        return dict(surum=ONBELLEK_SURUM, motor=self.motor, isabet=self.isabet, hesap=self.hesap)

    def kapat(self): self.db.close()
