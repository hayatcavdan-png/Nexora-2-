"""Madde 7: v8 üç grup (HL / BTC / Scalping) için ORTAK ATOMİK portföy kontrolü.

Tek giriş noktası `Portfoy.giris`: her yeni v8 pozisyonu SQLite `BEGIN IMMEDIATE` işlemi içinde (süreçler arası tek yazıcı) şu
sırayla denetlenir ve kabul edilirse aynı işlemde REZERVE edilir:
    kill switch → mükerrer anahtar → açık işlemde parametre kilidi → nexora.v8.risk.kontrol (işlem / grup / toplam /
    korelasyonlu küme riski, martingale yok) → günlük zarar sınırı (açık riskler en kötü durumda kayıp sayılır)
Durum diskte: yeniden başlatmada açık pozisyonlar, kill switch ve limitler aynen geri gelir (restart). Pozisyonu açan yazım
başarısız olursa `geri_al` rezervasyonu iptal eder (rollback). Limitler yalnız SIKILAŞTIRILABİLİR; açık işlem varken limit /
parametre değişmez. Olay günlüğü (v8p_olay) yalnız eklenir. Bu modül emir açmaz; üretim veritabanına yazmaz (kendi dosyası).
"""
import json, os, sqlite3, time
from dataclasses import asdict

from nexora.v8 import risk as R

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VARSAYILAN_YOL = os.path.join(KOK, "veri", "v8_portfoy.db")
GUNLUK_ZARAR_PCT = 0.03                   # scalp_master.RISK ile aynı; toplam_pct'den sıkı olmamalı
GUN_SN = 86400
GRUPLAR = ("hl", "btc", "scalping")
KILL_ONAY = "KILL_KALDIR_ONAY"

SEMA = """
CREATE TABLE IF NOT EXISTS v8p_poz(anahtar TEXT PRIMARY KEY, grup TEXT NOT NULL, coin TEXT NOT NULL, yon INTEGER NOT NULL,
  tutar REAL NOT NULL, param_hash TEXT, ac_ts REAL NOT NULL, durum TEXT NOT NULL DEFAULT 'acik', kz REAL, kapa_ts REAL);
CREATE INDEX IF NOT EXISTS v8p_poz_durum ON v8p_poz(durum);
CREATE TABLE IF NOT EXISTS v8p_ayar(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS v8p_olay(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, tur TEXT, anahtar TEXT, ayrinti TEXT);
"""


class _Islem:
    """BEGIN IMMEDIATE … COMMIT / ROLLBACK (süreçler arası yazma kilidi)."""

    def __init__(self, db): self.db = db

    def __enter__(self):
        self.db.execute("BEGIN IMMEDIATE"); return self.db

    def __exit__(self, tur, *_):
        self.db.execute("COMMIT" if tur is None else "ROLLBACK"); return False


class Portfoy:
    def __init__(self, yol=None, sinir=None, gunluk_zarar_pct=GUNLUK_ZARAR_PCT, saat=time.time):
        self.yol = yol or os.getenv("NEXORA_V8_PORTFOY") or VARSAYILAN_YOL
        if self.yol != ":memory:": os.makedirs(os.path.dirname(os.path.abspath(self.yol)), exist_ok=True)
        self.saat = saat
        self.db = sqlite3.connect(self.yol, timeout=30, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        if self.yol != ":memory:": self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SEMA)
        with _Islem(self.db):
            if self._ayar("sinir") is None:                     # ilk kurulum; sonraki açılışlarda diskteki (sıkılaşmış) limit geçerli
                self._ayar_yaz("sinir", json.dumps(asdict(sinir or R.Sinir())))
                self._ayar_yaz("gunluk_zarar_pct", repr(float(gunluk_zarar_pct)))
                self._ayar_yaz("kill", "0")
            elif sinir is not None and sinir != self.sinir():
                self._sinir_degis(sinir)

    # -- altyapı
    def _ayar(self, k):
        r = self.db.execute("SELECT v FROM v8p_ayar WHERE k=?", (k,)).fetchone()
        return r[0] if r else None

    def _ayar_yaz(self, k, v):
        self.db.execute("INSERT OR REPLACE INTO v8p_ayar(k, v) VALUES(?,?)", (k, str(v)))

    def _olay(self, tur, anahtar=None, **ayrinti):
        self.db.execute("INSERT INTO v8p_olay(ts, tur, anahtar, ayrinti) VALUES(?,?,?,?)",
                        (self.saat(), tur, anahtar, json.dumps(ayrinti, ensure_ascii=False, default=str)))

    # -- okuma
    def sinir(self):
        return R.Sinir(**json.loads(self._ayar("sinir")))

    def gunluk_zarar_pct(self):
        return float(self._ayar("gunluk_zarar_pct"))

    def kill_acik(self):
        return self._ayar("kill") == "1"

    def acik(self, grup=None):
        q = "SELECT * FROM v8p_poz WHERE durum='acik'" + (" AND grup=?" if grup else "")
        return [dict(r) for r in self.db.execute(q, (grup,) if grup else ())]

    def gun_kz(self, now=None):
        bas = (now or self.saat()) // GUN_SN * GUN_SN
        return float(self.db.execute("SELECT COALESCE(SUM(kz),0) FROM v8p_poz WHERE durum='kapali' AND kapa_ts>=?", (bas,)).fetchone()[0])

    def olaylar(self, n=50):
        return [dict(r) for r in self.db.execute("SELECT * FROM v8p_olay ORDER BY id DESC LIMIT ?", (n,))]

    def durum(self):
        a = self.acik()
        return dict(kill=self.kill_acik(), sinir=asdict(self.sinir()), gunluk_zarar_pct=self.gunluk_zarar_pct(), acik=len(a),
                    acik_risk=round(sum(p["tutar"] for p in a), 6), gun_kz=round(self.gun_kz(), 6),
                    gruplar={g: sum(1 for p in a if p["grup"] == g) for g in GRUPLAR})

    # -- giriş / çıkış
    def giris(self, grup, coin, yon, tutar, anahtar, deger, param_hash=None, rho=None, temel_tutar=None):
        """Atomik denetim + rezervasyon. Dönüş: (izin, neden). İzin verilirse pozisyon 'acik' olarak yazılmıştır."""
        if grup not in GRUPLAR: return False, f"bilinmeyen grup {grup}"
        if yon not in (-1, 1): return False, "yön ±1 olmalı"
        now = self.saat()
        with _Islem(self.db):
            red = self._denetle(grup, coin, yon, float(tutar), anahtar, float(deger), param_hash, rho, temel_tutar, now)
            if red:
                self._olay("red", anahtar, grup=grup, coin=coin, neden=red)
                return False, red
            self.db.execute("INSERT INTO v8p_poz(anahtar, grup, coin, yon, tutar, param_hash, ac_ts) VALUES(?,?,?,?,?,?,?)",
                            (anahtar, grup, coin, int(yon), float(tutar), param_hash, now))
            self._olay("giris", anahtar, grup=grup, coin=coin, yon=yon, tutar=tutar, param_hash=param_hash)
        return True, None

    def _denetle(self, grup, coin, yon, tutar, anahtar, deger, param_hash, rho, temel_tutar, now):
        if self.kill_acik(): return "kill switch açık"
        if self.db.execute("SELECT 1 FROM v8p_poz WHERE anahtar=?", (anahtar,)).fetchone(): return "mükerrer giriş (aynı anahtar)"
        acik = self.acik()
        if any(p["grup"] == grup and p["coin"] == coin and p["param_hash"] != param_hash for p in acik):
            return "parametre kilidi: aynı grup/coin'de farklı parametreyle açık işlem var"
        ok, neden = R.kontrol([dict(grup=p["grup"], coin=p["coin"], yon=p["yon"], tutar=p["tutar"]) for p in acik],
                              dict(grup=grup, coin=coin, yon=yon, tutar=tutar), deger, self.sinir(), rho, temel_tutar)
        if not ok: return neden
        if self.gun_kz(now) - sum(p["tutar"] for p in acik) - tutar < -self.gunluk_zarar_pct() * deger - 1e-12:
            return f"günlük zarar sınırı %{100 * self.gunluk_zarar_pct():g} (açık riskler dahil)"
        return None

    def kapat(self, anahtar, kz):
        """Gerçekleşen sonuç. Yalnız açık pozisyon kapanır (ikinci kapanış etkisiz). Dönüş: kapandı mı."""
        with _Islem(self.db):
            c = self.db.execute("UPDATE v8p_poz SET durum='kapali', kz=?, kapa_ts=? WHERE anahtar=? AND durum='acik'",
                                (float(kz), self.saat(), anahtar))
            if c.rowcount: self._olay("kapat", anahtar, kz=kz)
        return bool(c.rowcount)

    def geri_al(self, anahtar, neden):
        """Rollback: rezervasyondan sonra pozisyon gerçekten açılamadıysa (yazım hatası, geçersiz giriş) kaydı iptal eder."""
        with _Islem(self.db):
            c = self.db.execute("UPDATE v8p_poz SET durum='iptal', kz=0, kapa_ts=? WHERE anahtar=? AND durum='acik'",
                                (self.saat(), anahtar))
            if c.rowcount: self._olay("geri_al", anahtar, neden=neden)
        return bool(c.rowcount)

    # -- yönetim
    def kill(self, neden):
        with _Islem(self.db):
            self._ayar_yaz("kill", "1"); self._olay("kill", None, neden=neden)

    def kill_kaldir(self, onay):
        """Kill switch yalnız açık onay metniyle kaldırılır (otomatik kaldırma yok)."""
        if onay != KILL_ONAY: raise ValueError("kill switch yalnız açık onay metniyle kaldırılır")
        with _Islem(self.db):
            self._ayar_yaz("kill", "0"); self._olay("kill_kaldir", None)

    def _sinir_degis(self, yeni):
        R.parametre_kilidi(self.acik(), self.sinir(), yeni)
        R.limit_degisikligi(self.sinir(), yeni)
        self._ayar_yaz("sinir", json.dumps(asdict(yeni))); self._olay("sinir", None, yeni=asdict(yeni))

    def sinir_degistir(self, yeni):
        """Limit değişimi: açık işlem varken yok, yalnız sıkılaştırma (ValueError)."""
        with _Islem(self.db):
            self._sinir_degis(yeni)

    def kapat_baglanti(self):
        self.db.close()


__all__ = ["Portfoy", "GUNLUK_ZARAR_PCT", "VARSAYILAN_YOL", "KILL_ONAY"]
