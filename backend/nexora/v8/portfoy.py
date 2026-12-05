"""Kapanış görevi 7 (AUDIT-09): ORTAK ATOMİK PORTFÖY KAPISI — üç grubun (HL, BTC, Scalping) v8 giriş yolları tek kapıdan geçer.

  - Durum SQLite'tadır (yeniden başlatmada kaybolmaz). Her rezervasyon `BEGIN IMMEDIATE` içinde okunur-kontrol edilir-yazılır:
    iki süreç aynı anda limiti aşamaz (yarış yok).
  - Kontroller: kill switch, işlem / grup / toplam açık risk, korelasyonlu küme, günlük zarar limiti (UTC günü; gerçekleşen
    zarar), aynı (grup, coin, yön, karar anahtarı) için mükerrer giriş, açık işlem varken parametre kilidi (parametre hash'i).
  - Limitler yalnız SIKILAŞTIRILABİLİR (risk.limit_degisikligi). Martingale yok: tutar temel boyutu aşamaz.
  - rezerve → (işlem açıldı) onayla | (açılamadı) geri_al ; kapanışta kapat(gerceklesen_kz). Geri alınan rezervasyon riski serbest
    bırakır; kayıt silinmez (olay defteri yalnız eklenir).
  - Emir göndermez; bağlı PAPER/canlı motor çağırmaz. Mevcut eski motorların kendi korumaları değişmez.
"""
import json, sqlite3, time

from nexora.v8 import risk as R

SEMA = """
CREATE TABLE IF NOT EXISTS pf_poz(id INTEGER PRIMARY KEY AUTOINCREMENT, anahtar TEXT UNIQUE, grup TEXT, coin TEXT, yon INTEGER,
  tutar REAL, durum TEXT, param_hash TEXT, ac_ts REAL, kapa_ts REAL, kz REAL);
CREATE TABLE IF NOT EXISTS pf_ayar(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS pf_olay(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, tur TEXT, anahtar TEXT, not_ TEXT);
"""
GUN = 86400


class PortfoyKapisi:
    def __init__(self, yol, deger, sinir=R.Sinir(), gunluk_zarar_pct=0.02, rho=None, saat=time.time):
        self.db = sqlite3.connect(yol, timeout=30, isolation_level=None); self.db.row_factory = sqlite3.Row
        self.db.executescript(SEMA)
        self.deger, self.rho, self.saat, self.gunluk_zarar_pct = float(deger), rho, saat, float(gunluk_zarar_pct)
        kayitli = self._ayar("sinir")
        if kayitli: sinir = R.limit_degisikligi(R.Sinir(**kayitli), sinir)        # restart: kayıtlı limitten gevşek olamaz
        self.sinir = sinir; self._ayar_yaz("sinir", R.sozluk(sinir))

    # -- ayar
    def _ayar(self, k):
        r = self.db.execute("SELECT v FROM pf_ayar WHERE k=?", (k,)).fetchone(); return json.loads(r[0]) if r else None

    def _ayar_yaz(self, k, v):
        self.db.execute("INSERT OR REPLACE INTO pf_ayar VALUES(?,?)", (k, json.dumps(v)))

    def _olay(self, tur, anahtar, not_=None):
        self.db.execute("INSERT INTO pf_olay(ts, tur, anahtar, not_) VALUES(?,?,?,?)", (self.saat(), tur, anahtar, not_))

    def kill_switch(self, acik, kim, neden=""):
        if not kim: raise ValueError("kill switch için kim gerekli")
        self._ayar_yaz("kill", dict(acik=bool(acik), kim=kim, neden=neden, ts=self.saat())); self._olay("kill" if acik else "kill_kaldir", None, kim)

    def limit_sikilastir(self, yeni):
        self.sinir = R.limit_degisikligi(self.sinir, yeni); self._ayar_yaz("sinir", R.sozluk(self.sinir))

    # -- okuma
    def acik(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM pf_poz WHERE durum IN ('rezerve','acik')")]

    def gunluk_kz(self, now=None):
        now = now or self.saat(); g = now - now % GUN
        return float(self.db.execute("SELECT COALESCE(SUM(kz), 0) FROM pf_poz WHERE durum='kapandi' AND kapa_ts>=?", (g,)).fetchone()[0])

    # -- yazma (atomik)
    def rezerve(self, anahtar, grup, coin, yon, tutar, param_hash=None, temel_tutar=None):
        """Dönüş: (izin, neden). İzin varsa satır 'rezerve' yazılır. Tek işlemde (BEGIN IMMEDIATE) okunur ve yazılır."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            izin, neden = self._kontrol(anahtar, grup, coin, yon, tutar, param_hash, temel_tutar)
            if izin:
                self.db.execute("INSERT INTO pf_poz(anahtar, grup, coin, yon, tutar, durum, param_hash, ac_ts) VALUES(?,?,?,?,?,?,?,?)",
                                (anahtar, grup, coin, int(yon), float(tutar), "rezerve", param_hash, self.saat()))
            self._olay("rezerve" if izin else "red", anahtar, neden)
            self.db.execute("COMMIT"); return izin, neden
        except Exception:
            self.db.execute("ROLLBACK"); raise

    def _kontrol(self, anahtar, grup, coin, yon, tutar, param_hash, temel_tutar):
        k = self._ayar("kill")
        if k and k.get("acik"): return False, f"kill switch açık ({k.get('kim')}: {k.get('neden')})"
        if self.db.execute("SELECT 1 FROM pf_poz WHERE anahtar=?", (anahtar,)).fetchone(): return False, "mükerrer giriş (aynı karar anahtarı)"
        acik = self.acik()
        if any(p["grup"] == grup and p["coin"] == coin and p["yon"] == int(yon) for p in acik):
            return False, "aynı grup/coin/yönde açık pozisyon var (mükerrer)"
        ayni = [p for p in acik if p["grup"] == grup and p["param_hash"] and param_hash and p["param_hash"] != param_hash]
        if ayni: return False, f"{len(ayni)} açık işlem farklı parametreyle açık: parametre kilidi"
        if -self.gunluk_kz() >= self.gunluk_zarar_pct * self.deger: return False, f"günlük zarar limiti (%{100 * self.gunluk_zarar_pct:g}) doldu"
        return R.kontrol([dict(grup=p["grup"], coin=p["coin"], yon=p["yon"], tutar=p["tutar"]) for p in acik],
                         dict(grup=grup, coin=coin, yon=int(yon), tutar=float(tutar)), self.deger, self.sinir, self.rho, temel_tutar)

    def onayla(self, anahtar):
        n = self.db.execute("UPDATE pf_poz SET durum='acik' WHERE anahtar=? AND durum='rezerve'", (anahtar,)).rowcount
        self._olay("acildi", anahtar); return bool(n)

    def geri_al(self, anahtar, neden=""):
        n = self.db.execute("UPDATE pf_poz SET durum='geri_alindi', kapa_ts=? WHERE anahtar=? AND durum='rezerve'",
                            (self.saat(), anahtar)).rowcount
        self._olay("geri_al", anahtar, neden); return bool(n)

    def kapat(self, anahtar, kz):
        n = self.db.execute("UPDATE pf_poz SET durum='kapandi', kapa_ts=?, kz=? WHERE anahtar=? AND durum='acik'",
                            (self.saat(), float(kz), anahtar)).rowcount
        self._olay("kapandi", anahtar, str(kz)); return bool(n)

    def kontrol_sanal(self, grup, coin, yon, tutar):
        """Yazmadan kontrol (ajanlar için)."""
        return self._kontrol(f"sanal:{time.time_ns()}", grup, coin, yon, tutar, None, None)
