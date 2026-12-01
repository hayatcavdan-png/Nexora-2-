"""Üye bazlı ayrı paper hesapları (5.27).

- Her üyenin kendi paper defteri vardır (ayrı SQLite dosyası); ana/ortak motorun
  bakiyesi, pozisyonu ve işlemleri üyeye gösterilmez.
- Üye kendi başlangıç değerini seçer (10–10000 USDC), bu değer yalnızca hesap ilk
  açılırken belirlenir.
- Bot yalnızca üye "başlat" dediğinde o üye için sinyal işler.
- Bot kapatılınca açık pozisyonlar son fiyattan kapatılır (onay zorunlu).
- N30 kişisel risk ayarı: üye kendi hesabının risk sınırlarını (işlem başına pay, en fazla pozisyon, günlük zarar)
  YALNIZCA SIKILAŞTIRABİLİR. Üst sınır, ana (ortak) motorun o anki geçerli değeridir; kurucu sistemi sıkılaştırırsa
  üye hesapları da kendiliğinden sıkılaşır, hiçbir üye hesabı sistemden gevşek çalışmaz. Ayar yalnızca o üyenin
  defterine (ayrı SQLite dosyası) yazılır ve değişiklik geçmişi orada tutulur; başka üyeyi etkilemez.
"""
import os, sqlite3, threading, time
from nexora.core import Paper, AYARLANABILIR, TOPLAM_RISK, kayitli_sinirlar

BASLANGIC_MIN = 10.0
BASLANGIC_MAX = 10000.0
DIZIN = os.getenv("NEXORA_HESAP_DIR", "nexora_hesap")

_kilit = threading.Lock()
_acik = {}          # uye_id -> Paper

# N30: üyenin değiştirebildiği risk ayarları (hepsinde küçük değer = daha sıkı). Sinyal yaşı gibi motor ayarları
# bilerek dışarıda: gecikmeli üyelerde sinyal yaşı GECIKME_SN kadar büyüktür, sıkılaştırmak tüm alımları durdurabilirdi.
UYE_AYARLARI = ("max_pos_pct", "max_positions", "daily_loss_pct")
ETIKET = dict(max_pos_pct="İşlem başına bakiye payı", max_positions="En fazla açık pozisyon", daily_loss_pct="Günlük zarar sınırı")
SISTEM_ONBELLEK_SN = 30.0
_sistem = {"ts": 0.0, "yol": None, "d": None}
_sistem_kilit = threading.Lock()


def sistem_sinirlari(now=None):
    """Ana (ortak) motorun o anki geçerli sınırları; kısa süre önbellekte. Veritabanı okunamazsa son bilinen değer,
    o da yoksa varsayılanlar (varsayılanlar zaten izinli üst sınırların içindedir)."""
    yol = os.getenv("NEXORA_DB", "nexora_paper.db")
    now = time.time() if now is None else now
    with _sistem_kilit:
        if _sistem["d"] is not None and _sistem["yol"] == yol and now - _sistem["ts"] < SISTEM_ONBELLEK_SN:
            return dict(_sistem["d"])
        try:
            d = kayitli_sinirlar(yol)
        except (OSError, sqlite3.Error):
            if _sistem["d"] is not None and _sistem["yol"] == yol: return dict(_sistem["d"])
            d = kayitli_sinirlar(None)
        _sistem.update(ts=now, yol=yol, d=d)
        return dict(d)


def _ust_sinir(k):
    """Üye defterinin limit() çağrısı için: yalnızca üye risk ayarlarında ana motorun değeri üst sınırdır."""
    return sistem_sinirlari()[k] if k in UYE_AYARLARI else None


def _bicim(k, v):
    return str(int(v)) if AYARLANABILIR[k][2] is int else f"%{100 * v:g}"


class HesapHatasi(ValueError):
    pass


def _kayit_db():
    os.makedirs(DIZIN, exist_ok=True)
    db = sqlite3.connect(os.path.join(DIZIN, "hesaplar.db"), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS hesap(uye INTEGER PRIMARY KEY, baslangic REAL NOT NULL,
        bot INTEGER NOT NULL DEFAULT 0, acilis REAL, guncelleme REAL, oncelik INTEGER NOT NULL DEFAULT 0)""")
    cols = [r[1] for r in db.execute("PRAGMA table_info(hesap)")]
    if "oncelik" not in cols:           # 5.27.4: eski veritabanı için ekleme
        db.execute("ALTER TABLE hesap ADD COLUMN oncelik INTEGER NOT NULL DEFAULT 0")
    db.commit()
    return db


def _kayit(uye):
    db = _kayit_db()
    try:
        r = db.execute("SELECT * FROM hesap WHERE uye=?", (uye,)).fetchone()
        return dict(r) if r else None
    finally:
        db.close()


def _hesap(uye):
    """Üyenin paper defteri (önbellekli). Kayıt yoksa HesapHatasi."""
    with _kilit:
        if uye in _acik:
            return _acik[uye]
        k = _kayit(uye)
        if not k:
            raise HesapHatasi("hesap yok")
        p = Paper(os.path.join(DIZIN, f"uye_{int(uye)}.db"), start_cash=k["baslangic"], dagit=False, ust_sinir=_ust_sinir)
        _acik[uye] = p
        return p


def durum(uye):
    k = _kayit(uye)
    if not k:
        return {"var": False, "bot": False}
    return {"var": True, "bot": bool(k["bot"]), "baslangic": k["baslangic"], "acilis": k["acilis"]}


def bot_ac(uye, baslangic=None, now=None, oncelik=0):
    """Botu başlatır. Yeni hesapta başlangıç değeri zorunlu; mevcut hesapta değer değişmez.
    oncelik=1: yönetici hesabı; sinyalleri diğer üyelerden önce işler."""
    now = now or time.time()
    with _kilit:
        db = _kayit_db()
        try:
            r = db.execute("SELECT * FROM hesap WHERE uye=?", (uye,)).fetchone()
            if r is None:
                try:
                    b = float(baslangic)
                except (TypeError, ValueError):
                    raise HesapHatasi("başlangıç değeri gerekli")
                if not (BASLANGIC_MIN <= b <= BASLANGIC_MAX):
                    raise HesapHatasi(f"başlangıç {BASLANGIC_MIN:g}–{BASLANGIC_MAX:g} USDC arasında olmalı")
                db.execute("INSERT INTO hesap(uye, baslangic, bot, acilis, guncelleme, oncelik) VALUES(?,?,1,?,?,?)",
                           (uye, b, now, now, 1 if oncelik else 0))
            else:
                db.execute("UPDATE hesap SET bot=1, guncelleme=?, oncelik=? WHERE uye=?", (now, 1 if oncelik else 0, uye))
            db.commit()
        finally:
            db.close()
    return durum(uye)


def bot_kapat(uye, onay, fiyat=None, now=None):
    """Botu kapatır ve açık pozisyonları kapatır. `onay` True değilse hiçbir şey yapmaz.
    fiyat(token) -> USD/token veya None; None ise pozisyonun son fiyatı, o da yoksa maliyet kullanılır."""
    if onay is not True:
        raise HesapHatasi("kapatma onayı gerekli")
    now = now or time.time()
    k = _kayit(uye)
    if not k:
        raise HesapHatasi("hesap yok")
    kapatilan = 0
    if k["bot"]:
        p = _hesap(uye)
        for pos in [dict(r) for r in p.db.execute("SELECT * FROM positions")]:
            token = pos["token"]
            px = (fiyat(token) if fiyat else None) or canli_fiyat(token)
            if not px:
                px = pos["last_price"] or (pos["cost"] / pos["qty"] if pos["qty"] else 0.0)
            p.record_sell(f"kapat:{uye}:{token}:{int(now * 1000)}", "bot-kapat", token,
                          pos["qty"] * px, note="bot kapatıldı")
            kapatilan += 1
    with _kilit:
        db = _kayit_db()
        try:
            db.execute("UPDATE hesap SET bot=0, guncelleme=? WHERE uye=?", (now, uye))
            db.commit()
        finally:
            db.close()
    return {"kapatilan": kapatilan, "durum": durum(uye)}


GECIKME_SN = float(os.getenv("NEXORA_UYE_GECIKME_SN", "5"))   # 5.27.4: yönetici dışındaki üyeler bu kadar sonra işler


def _zamanla(sn, fn, *args):
    """Verilen saniye sonra fn(*args) çalıştırır (ayrı iş parçacığında)."""
    t = threading.Timer(sn, fn, args=args)
    t.daemon = True
    t.start()


def canli_fiyat(token):
    """Token'ın o anki USD fiyatı (1 token -> USDC, Jupiter). Alınamazsa None: eski fiyat kullanılmaz."""
    try:
        from nexora.token_bilgi import TokenBilgi
        from nexora.market import JupiterQuoter
        from nexora.constants import USDC_MINT
        d = int(TokenBilgi().ham(token).get("decimals"))
        q = JupiterQuoter().quote(token, USDC_MINT, 10 ** d)
        return q["out_amount"] / 10 ** 6
    except Exception:
        return None


def _gecikmeli(uyeler, event_id, wallet, token, side, liquidity_usd, signal_age_s, sinyal_ts):
    """Gecikmeli üyeler: sinyalden GECIKME_SN sonra, o andaki piyasa fiyatıyla. Fiyat sinyal başına
    tek sefer alınır (hız sınırı için), tüm üyeler aynı fiyatı görür."""
    fiyat = canli_fiyat(token)
    if fiyat is None or fiyat <= 0:
        print(f"[nexora] {len(uyeler)} üye için fiyat alınamadı, işlem atlandı ({token[:6]})", flush=True)
        return
    for uye in uyeler:
        try:
            _hesap(uye).handle_signal(f"{event_id}|u{uye}", wallet, token, side, fiyat, liquidity_usd,
                                      signal_age_s + (time.time() - sinyal_ts))
        except Exception as e:
            print(f"[nexora] hesap {uye} gecikmeli sinyal hata: {type(e).__name__}", flush=True)


def dagit(event_id, wallet, token, side, price, liquidity_usd, signal_age_s):
    """Ortak motora gelen her sinyali botu açık üyelere iletir.
    Yönetici (oncelik=1) sinyali hemen, sinyal fiyatıyla işler. Diğer üyeler GECIKME_SN sonra,
    o andaki piyasa fiyatıyla işler."""
    db = _kayit_db()
    try:
        uyeler = [(r["uye"], r["oncelik"]) for r in db.execute("SELECT uye, oncelik FROM hesap WHERE bot=1 ORDER BY oncelik DESC, uye ASC")]
    finally:
        db.close()
    sinyal_ts = time.time()
    gecikmeliler = []
    for uye, oncelik in uyeler:
        try:
            if oncelik:
                _hesap(uye).handle_signal(f"{event_id}|u{uye}", wallet, token, side, price, liquidity_usd, signal_age_s)
            else:
                gecikmeliler.append(uye)
        except Exception as e:      # bir üyenin hatası diğerlerini durdurmaz
            print(f"[nexora] hesap {uye} sinyal hata: {type(e).__name__}", flush=True)
    if gecikmeliler:
        _zamanla(GECIKME_SN, _gecikmeli, gecikmeliler, event_id, wallet, token, side, liquidity_usd, signal_age_s, sinyal_ts)


def fiyat_isle(token, price):
    """Piyasa fiyatı geldiğinde üyelerin o tokendaki açık pozisyonlarını değerler (açık hesaplar için)."""
    db = _kayit_db()
    try:
        uyeler = [r["uye"] for r in db.execute("SELECT uye FROM hesap")]
    finally:
        db.close()
    for uye in uyeler:
        try:
            p = _hesap(uye)
            if p.db.execute("SELECT 1 FROM positions WHERE token=?", (token,)).fetchone():
                p.mark_price(token, price)
        except Exception as e:
            print(f"[nexora] hesap {uye} değerleme hata: {type(e).__name__}", flush=True)


def portfoy(uye):
    """Üyenin kendi paper özeti (cüzdan adresi içermez). Hesap yoksa var=False döner."""
    if not durum(uye)["var"]:
        return {"var": False, "bot": False, "cash": 0.0, "equity": 0.0, "pnl": 0.0, "positions": [], "baslangic": None}
    p = _hesap(uye)
    d = p.portfolio()
    d["baslangic"] = p.start_cash
    d["bot"] = durum(uye)["bot"]
    d["var"] = True
    return d


def risk(uye):
    """N30: üyenin kişisel risk ayarları. Her ayar için geçerli değer (kendi ayarı ile sistemin küçüğü), kendi kaydı,
    sistemin değeri ve seçilebilecek aralık (üst sınır = sistemin değeri). Hesap yoksa var=False."""
    sistem = sistem_sinirlari()
    if not durum(uye)["var"]:
        return {"var": False, "ayarlar": [], "toplam_risk_pct": round(100 * TOPLAM_RISK, 2), "gecmis": []}
    p = _hesap(uye)
    ayarlar = []
    for k in UYE_AYARLARI:
        lo, hi, typ = AYARLANABILIR[k]
        ayarlar.append(dict(ad=k, etiket=ETIKET[k], tur="adet" if typ is int else "oran", gecerli=p.limit(k),
                            kendi=p.kendi_ayar(k), sistem=sistem[k], en_dusuk=lo, en_yuksek=min(hi, sistem[k])))
    with p.lock:
        gecmis = [dict(r) for r in p.db.execute("SELECT ts, ayar, eski, yeni, kaynak FROM ayar_gecmis ORDER BY id DESC LIMIT 10")]
    return {"var": True, "ayarlar": ayarlar, "toplam_risk_pct": round(100 * TOPLAM_RISK, 2), "gecmis": gecmis}


def risk_degistir(uye, degisiklik):
    """N30: üyenin risk ayarını değiştirir. Ya hepsi ya hiçbiri. Değer sistemin o anki değerinden büyük (gevşek) olamaz;
    {"sifirla": true} kendi kayıtlarını siler (hesap yine sistemden gevşek olamaz)."""
    if not durum(uye)["var"]:
        raise HesapHatasi("önce botu başlatın: risk ayarı kendi hesabınıza yazılır")
    if not isinstance(degisiklik, dict) or not degisiklik:
        raise HesapHatasi("değişiklik yok")
    p = _hesap(uye)
    if "sifirla" in degisiklik:
        if degisiklik != {"sifirla": True}:
            raise HesapHatasi("sıfırlama tek başına gönderilir")
        p.ayar_sifirla(UYE_AYARLARI, kaynak="uye")
        return risk(uye)
    sistem = sistem_sinirlari()
    for k, v in degisiklik.items():
        if k not in UYE_AYARLARI:
            raise HesapHatasi(f"{k} kişisel hesapta değiştirilemez")
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise HesapHatasi(f"{ETIKET[k]}: sayı olmalı")
        if v > sistem[k] + 1e-12:
            raise HesapHatasi(f"{ETIKET[k]} sistemden gevşek olamaz: en fazla {_bicim(k, sistem[k])}")
    try:
        p.ayar_degistir(degisiklik, kaynak="uye")
    except ValueError as e:
        m = str(e)
        for k in UYE_AYARLARI: m = m.replace(k, ETIKET[k])
        raise HesapHatasi(m) from None
    return risk(uye)


def islemler(uye, limit=50):
    if not durum(uye)["var"]:
        return []
    return [{k: v for k, v in t.items() if k != "wallet"} for t in _hesap(uye).trades(limit)]


def bakiye(uye, pct):
    """Üyenin kendi hesabına göre bakiye ve kâr payı (ortak motordan bağımsız)."""
    from nexora.uyelik import komisyon_hesapla
    d = portfoy(uye)
    brut = d["pnl"] if d["var"] else 0.0
    return {"var": d["var"], "bot": d["bot"], "baslangic": d["baslangic"], "equity": d["equity"],
            "pnl": round(brut, 4), "komisyon": komisyon_hesapla(d["baslangic"] or 0.0, brut, pct) if d["var"] else None}
