"""Madde 9: kapasite altyapısı — ortak feed + bar önbelleği ve SQLite geri basınçlı (backpressure) yazma kuyruğu.

- BarOnbellek: aynı 1 dk feed'inden türetilen tf-mumları (1/3/5/15/30/60/120/180/240 dk) profiller arasında PAYLAŞILIR. 27 profil
  = 3 grup × 9 bar; aynı veride her bar bir kez birleştirilir (9 kez, 27 değil). Anahtar = (feed kimliği, bar). Bayt sınırlı LRU.
- YazmaKuyrugu: üreticiler satırı kuyruğa koyar, toplu (executemany + tek COMMIT) yazılır. Kuyruk doluysa `koy` bekler
  (zaman aşımında False = geri basınç; satır KAYBOLMAZ, çağıran yeniden dener / yavaşlar). SQLite kilitliyse üstel geri çekilme.
"""
import collections, hashlib, queue, sqlite3, threading, time

import numpy as np


def feed_kimligi(m1):
    """1 dk feed'in içerik kimliği (t, c, v özetinden; aynı veri → aynı anahtar)."""
    h = hashlib.sha256()
    for k in ("t", "c", "v"):
        a = np.ascontiguousarray(m1[k]); h.update(k.encode()); h.update(str(a.shape).encode()); h.update(a.tobytes())
    return h.hexdigest()[:16]


def _boyut(o):
    return sum(v.nbytes for v in o.values() if hasattr(v, "nbytes"))


class BarOnbellek:
    def __init__(self, maks_bayt=256 * 1024 * 1024):
        self.maks = int(maks_bayt); self.d = collections.OrderedDict(); self.bayt = 0
        self.isabet = self.iska = self.atilan = 0; self.kilit = threading.Lock()

    def al(self, m1, bar, uret, kimlik=None):
        """(feed, bar) için birleşik mumlar; yoksa uret(m1, bar) bir kez çağrılır. Dönen sözlük paylaşılır: SALT OKUNUR kullanın."""
        k = (kimlik or feed_kimligi(m1), int(bar))
        with self.kilit:
            if k in self.d:
                self.d.move_to_end(k); self.isabet += 1; return self.d[k]
        o = uret(m1, bar)
        for v in o.values():
            if hasattr(v, "flags"): v.flags.writeable = False             # paylaşılan önbellek değiştirilemez
        with self.kilit:
            if k not in self.d:
                self.iska += 1; self.d[k] = o; self.bayt += _boyut(o)
                while self.bayt > self.maks and len(self.d) > 1:
                    _, eski = self.d.popitem(last=False); self.bayt -= _boyut(eski); self.atilan += 1
            return self.d[k]

    def rapor(self):
        return dict(kayit=len(self.d), bayt=self.bayt, maks_bayt=self.maks, isabet=self.isabet, iska=self.iska, atilan=self.atilan)


class YazmaKuyrugu:
    """Tek yazıcı iş parçacığı; toplu yazım; sınırlı kuyruk (geri basınç)."""

    def __init__(self, yol, sql, maks=1000, toplu=200, bekle_sn=0.05):
        self.yol, self.sql, self.toplu, self.bekle = yol, sql, int(toplu), float(bekle_sn)
        self.q = queue.Queue(maxsize=int(maks)); self.dur = threading.Event()
        self.yazilan = self.geri_basinc = self.kilit_tekrar = self.toplu_sayi = 0; self.en_cok_kuyruk = 0; self.hata = None
        self.t = threading.Thread(target=self._dongu, daemon=True); self.t.start()

    def koy(self, satir, zaman_asimi=1.0):
        """True: kuyruğa alındı. False: kuyruk dolu (geri basınç) — satır alınmadı, çağıran yeniden dener."""
        if self.hata: raise self.hata
        try:
            self.q.put(satir, timeout=zaman_asimi)
        except queue.Full:
            self.geri_basinc += 1; return False
        self.en_cok_kuyruk = max(self.en_cok_kuyruk, self.q.qsize()); return True

    def _yaz(self, db, parti):
        gecikme = 0.01
        while True:
            try:
                db.execute("BEGIN IMMEDIATE"); db.executemany(self.sql, parti); db.execute("COMMIT"); return
            except sqlite3.OperationalError as e:
                if "locked" not in str(e) and "busy" not in str(e): raise
                if db.in_transaction: db.execute("ROLLBACK")
                self.kilit_tekrar += 1; time.sleep(gecikme); gecikme = min(gecikme * 2, 1.0)

    def _dongu(self):
        db = sqlite3.connect(self.yol, timeout=0.05, isolation_level=None)
        try:
            try:
                db.execute("PRAGMA journal_mode=WAL")              # kalıcı ayar; dosya o an kilitliyse oluşturanın ayarı geçerli
            except sqlite3.OperationalError:
                pass
            while not (self.dur.is_set() and self.q.empty()):
                parti = []
                try:
                    parti.append(self.q.get(timeout=self.bekle))
                    while len(parti) < self.toplu: parti.append(self.q.get_nowait())
                except queue.Empty:
                    pass
                if parti:
                    self._yaz(db, parti); self.yazilan += len(parti); self.toplu_sayi += 1
        except Exception as e:                                     # yazıcı hatası saklanır; koy() / kapat() yükseltir
            self.hata = e
        finally:
            db.close()

    def kapat(self, zaman_asimi=30):
        self.dur.set(); self.t.join(zaman_asimi)
        if self.hata: raise self.hata
        return self.rapor()

    def rapor(self):
        return dict(yazilan=self.yazilan, toplu=self.toplu_sayi, geri_basinc=self.geri_basinc, kilit_tekrar=self.kilit_tekrar,
                    en_cok_kuyruk=self.en_cok_kuyruk, kuyruk_siniri=self.q.maxsize)
