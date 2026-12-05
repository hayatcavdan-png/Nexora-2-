"""Şampiyon – aday (Champion–Challenger): gecikmeli OLGUN etiket, model hash, sürüklenme, gölge, MANUEL onay kapısı, geri alma.

  - Tahmin yazılırken nedensel zaman (karar anı, etiketin bilineceği an) kaydedilir; etiket label_available_at'ten önce YAZILAMAZ.
  - Karşılaştırma yalnız iki modelin AYNI karar anlarındaki olgun etiketleriyle (eşleştirilmiş) yapılır; log-loss farkı blok
    bootstrap ile (istatistik.blok_ci) ve etkin örneklemle kabul edilir.
  - Sürüklenme: adayın tahmin dağılımında PSI (ilk yarı ↔ son yarı). PSI ≥ 0,25 → aday terfi edemez, inceleme gerekir.
  - Terfi otomatik DEĞİLDİR: kabul + manuel onay kaydı (kim, ne zaman, hangi hash) gerekir. Önceki şampiyon saklanır; geri_al bir
    adımda eski şampiyonu geri getirir. Olay defteri yalnız eklenir (silinmez).
"""
import json, math, sqlite3

from nexora.v8 import istatistik as IST

SEMA = """
CREATE TABLE IF NOT EXISTS v8_model(model_hash TEXT PRIMARY KEY, profil TEXT, rol TEXT, artefakt TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS v8_tahmin(model_hash TEXT, profil TEXT, karar_at REAL, etiket_at REAL, p REAL, y INTEGER,
  PRIMARY KEY(model_hash, profil, karar_at));
CREATE TABLE IF NOT EXISTS v8_olay(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, profil TEXT, tur TEXT, model_hash TEXT, kim TEXT, not_ TEXT);
CREATE TABLE IF NOT EXISTS v8_onay(profil TEXT, model_hash TEXT, kim TEXT, ts REAL, PRIMARY KEY(profil, model_hash));
"""
PSI_ESIK = 0.25
EN_AZ_ESLESME = 100


class Kayit:
    def __init__(self, db):
        self.db = db if isinstance(db, sqlite3.Connection) else sqlite3.connect(db)
        self.db.row_factory = sqlite3.Row; self.db.executescript(SEMA)

    def _olay(self, now, profil, tur, mh, kim=None, not_=None):
        self.db.execute("INSERT INTO v8_olay(ts, profil, tur, model_hash, kim, not_) VALUES(?,?,?,?,?,?)", (now, profil, tur, mh, kim, not_))

    def kaydet(self, profil, model_hash, artefakt, now, rol="aday"):
        if rol not in ("aday", "sampiyon"): raise ValueError(rol)
        if rol == "sampiyon" and self.sampiyon(profil): raise ValueError("şampiyon yalnız terfi ile değişir")
        self.db.execute("INSERT INTO v8_model VALUES(?,?,?,?,?)", (model_hash, profil, rol, json.dumps(artefakt, sort_keys=True), now))
        self._olay(now, profil, "kayit_" + rol, model_hash); self.db.commit()

    def sampiyon(self, profil):
        r = self.db.execute("SELECT model_hash FROM v8_model WHERE profil=? AND rol='sampiyon'", (profil,)).fetchone()
        return r[0] if r else None

    def tahmin(self, profil, model_hash, z, p):
        """z: zaman.NedenselZaman. Aynı (model, karar anı) ikinci kez yazılamaz."""
        z.dogrula()
        self.db.execute("INSERT INTO v8_tahmin(model_hash, profil, karar_at, etiket_at, p) VALUES(?,?,?,?,?)",
                        (model_hash, profil, z.decision_at, z.label_available_at, float(p)))

    def etiket(self, profil, karar_at, y, now):
        """Olgun etiket: now ≥ etiket_at. Erken etiket ValueError (sızıntı yok). Dönüş: güncellenen satır."""
        erken = self.db.execute("SELECT COUNT(*) FROM v8_tahmin WHERE profil=? AND karar_at=? AND etiket_at>?", (profil, karar_at, now)).fetchone()[0]
        if erken: raise ValueError("etiket henüz olgun değil (label_available_at gelmedi)")
        return self.db.execute("UPDATE v8_tahmin SET y=? WHERE profil=? AND karar_at=? AND y IS NULL", (int(y), profil, karar_at)).rowcount

    def _eslesme(self, profil, a, b):
        q = """SELECT x.karar_at t, x.p pa, y.p pb, x.y y FROM v8_tahmin x JOIN v8_tahmin y ON x.profil=y.profil AND x.karar_at=y.karar_at
               WHERE x.profil=? AND x.model_hash=? AND y.model_hash=? AND x.y IS NOT NULL ORDER BY x.karar_at"""
        return self.db.execute(q, (profil, a, b)).fetchall()

    @staticmethod
    def psi(ref, yeni, kutu=10):
        if not ref or not yeni: return None
        def dag(v):
            c = [0] * kutu
            for x in v: c[min(kutu - 1, max(0, int(x * kutu)))] += 1
            return [(k + 0.5) / (len(v) + 0.5 * kutu) for k in c]
        a, b = dag(ref), dag(yeni)
        return sum((y - x) * math.log(y / x) for x, y in zip(a, b))

    def karsilastir(self, profil, aday):
        s = self.sampiyon(profil)
        if s is None: return dict(gecti=False, neden="şampiyon yok")
        rows = self._eslesme(profil, s, aday)
        if len(rows) < EN_AZ_ESLESME: return dict(gecti=False, neden=f"olgun eşleşme yetersiz ({len(rows)}/{EN_AZ_ESLESME})", n=len(rows))
        ll = lambda p, y: -(y * math.log(max(1e-12, p)) + (1 - y) * math.log(max(1e-12, 1 - p)))
        fark = [ll(r["pa"], r["y"]) - ll(r["pb"], r["y"]) for r in rows]          # > 0: aday daha iyi
        ci = IST.blok_ci(fark, B=1000); ok, neden = IST.kabul(ci, en_az_etkin=min(IST.EN_AZ_ETKIN, EN_AZ_ESLESME))
        yarim = len(rows) // 2
        psi = self.psi([r["pb"] for r in rows[:yarim]], [r["pb"] for r in rows[yarim:]])   # adayın kendi dağılımı: ilk ↔ son yarı
        if ok and psi is not None and psi >= PSI_ESIK: ok, neden = False, f"tahmin dağılımı sürüklendi (PSI {psi:.3f})"
        return dict(gecti=ok, neden=neden, n=len(rows), ci=ci, psi=psi)

    def onayla(self, profil, model_hash, kim, now):
        if not kim: raise ValueError("onaylayan kişi gerekli")
        self.db.execute("INSERT OR REPLACE INTO v8_onay VALUES(?,?,?,?)", (profil, model_hash, kim, now))
        self._olay(now, profil, "manuel_onay", model_hash, kim); self.db.commit()

    def terfi(self, profil, aday, now):
        k = self.karsilastir(profil, aday)
        if not k["gecti"]: return False, k["neden"]
        o = self.db.execute("SELECT kim FROM v8_onay WHERE profil=? AND model_hash=?", (profil, aday)).fetchone()
        if not o: return False, "manuel onay yok"
        eski = self.sampiyon(profil)
        self.db.execute("UPDATE v8_model SET rol='emekli' WHERE profil=? AND rol='onceki'", (profil,))
        self.db.execute("UPDATE v8_model SET rol='onceki' WHERE model_hash=?", (eski,))
        self.db.execute("UPDATE v8_model SET rol='sampiyon' WHERE model_hash=?", (aday,))
        self._olay(now, profil, "terfi", aday, o[0], f"önceki {eski}"); self.db.commit()
        return True, None

    def geri_al(self, profil, kim, now):
        o = self.db.execute("SELECT model_hash FROM v8_model WHERE profil=? AND rol='onceki'", (profil,)).fetchone()
        if not o: return False, "geri alınacak önceki şampiyon yok"
        s = self.sampiyon(profil)
        self.db.execute("UPDATE v8_model SET rol='geri_alindi' WHERE model_hash=?", (s,))
        self.db.execute("UPDATE v8_model SET rol='sampiyon' WHERE model_hash=?", (o[0],))
        self._olay(now, profil, "geri_al", o[0], kim, f"geri alınan {s}"); self.db.commit()
        return True, None
