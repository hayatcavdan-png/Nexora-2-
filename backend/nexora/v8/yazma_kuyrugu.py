"""Kapanış görevi 9: SQLite geri basınçlı (backpressure) yazma kuyruğu.

Üreticiler satırı kuyruğa koyar; tek yazıcı iş parçacığı toplu yazar (executemany + tek COMMIT). Kuyruk doluysa `koy` bekler,
zaman aşımında False döner (geri basınç): satır alınmamıştır, KAYBOLMAZ — çağıran yavaşlar / yeniden dener. Dosya başka bir
bağlantı tarafından kilitliyse üstel geri çekilmeyle yeniden denenir. Yazıcı hatası yutulmaz: koy() / kapat() yükseltir.

Kapanış (master komut §20-8,9): kapat() sonrası koy() REDDEDİLİR (kapanmış kuyruğa alınıp yazıcı çıktıktan sonra kaybolan satır
yok; kontrol + put tek kilit altında). kapat() zaman aşımında yazıcı hâlâ çalışıyorsa sessizce rapor DÖNMEZ: KapanisZamanAsimi
yükselir, kabul edilmiş ama diske yazılmamış satır sayısı (`bekleyen`) bildirilir; yazıcı arka planda boşaltmaya devam eder.
"""
import queue, sqlite3, threading, time


class KapanisZamanAsimi(TimeoutError):
    """Kapanış süresinde kabul edilen satırların hepsi diske yazılamadı (bekleyen > 0)."""


class YazmaKuyrugu:
    """Tek yazıcı iş parçacığı; toplu yazım; sınırlı kuyruk (geri basınç)."""

    def __init__(self, yol, sql, maks=1000, toplu=200, bekle_sn=0.05):
        self.yol, self.sql, self.toplu, self.bekle = yol, sql, int(toplu), float(bekle_sn)
        self.q = queue.Queue(maxsize=int(maks)); self.dur = threading.Event()
        self.yazilan = self.geri_basinc = self.kilit_tekrar = self.toplu_sayi = 0; self.en_cok_kuyruk = 0; self.hata = None
        self.kabul = 0; self._kapali = False; self._kilit = threading.Lock()
        self.t = threading.Thread(target=self._dongu, daemon=True); self.t.start()

    def koy(self, satir, zaman_asimi=1.0):
        """True: kuyruğa alındı. False: kuyruk dolu (geri basınç) — satır alınmadı, çağıran yeniden dener."""
        if self.hata: raise self.hata
        son = time.monotonic() + float(zaman_asimi)
        while True:
            with self._kilit:                                   # kapalılık kontrolü + kabul tek kilit altında (kilit beklenmez)
                if self._kapali: raise RuntimeError("yazma kuyruğu kapalı: satır alınmadı")
                try:
                    self.q.put_nowait(satir); self.kabul += 1; break
                except queue.Full:
                    pass
            kalan = son - time.monotonic()
            if kalan <= 0:
                self.geri_basinc += 1; return False
            time.sleep(min(0.002, kalan))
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
        with self._kilit:
            self._kapali = True; self.dur.set()
        self.t.join(zaman_asimi)
        if self.hata: raise self.hata
        if self.t.is_alive():
            raise KapanisZamanAsimi(f"yazıcı {zaman_asimi} sn içinde bitmedi: {self.bekleyen()} kabul edilmiş satır henüz diskte değil")
        if self.bekleyen(): raise KapanisZamanAsimi(f"{self.bekleyen()} kabul edilmiş satır yazılmadı")
        return self.rapor()

    def bekleyen(self):
        return self.kabul - self.yazilan

    def rapor(self):
        return dict(yazilan=self.yazilan, kabul=self.kabul, bekleyen=self.bekleyen(), toplu=self.toplu_sayi, geri_basinc=self.geri_basinc, kilit_tekrar=self.kilit_tekrar,
                    en_cok_kuyruk=self.en_cok_kuyruk, kuyruk_siniri=self.q.maxsize)
