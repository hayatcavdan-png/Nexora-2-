"""Canlı cüzdan takibi (polling, salt okunur).
- Her cüzdan bağımsız işlenir; bir cüzdanın hatası diğerlerini durdurmaz.
- Üst üste hata veren cüzdan karantinaya alınır.
- Son görülen imza SQLite'ta tutulur (yeniden başlatmada güvenli devam).
- İlk çalıştırmada geçmiş taranmaz: yalnızca bundan sonraki işlemler izlenir.
- Aynı imza iki kez işlenmez (paper motoru event_id ile de korur).
Token güvenliği, fiyat ve likidite henüz bilinmediği için sinyaller paper motorunda
REDDEDİLİR (BİLİNMİYOR = ENGELLE). Bu aşama yalnızca algılamayı ve gecikmeyi ölçer."""
import sqlite3, threading, time
from contextlib import nullcontext
from nexora.gizle import gizle
from collections import defaultdict, deque
from nexora.swap_decoder import decode_swap

QUARANTINE_AFTER = 5
RATE_WINDOW_S = 600       # 10 dakika
RATE_MAX = 30             # 10 dakikada bundan fazla işlem: yüksek frekans (bot) -> takip durur, API harcanmaz
QUARANTINE_ERRORS, QUARANTINE_BOT = 1, 2
# CONNECTION 05 (kök neden raporu): kilit/kota/yoklama dayanıklılığı
POLL_TX_BUTCE = 8         # bir cüzdan bir turda en çok bu kadar getTransaction yapar; kalan sonraki tura (diğerlerini geciktirmez)
BAYAT_SN = 300            # blockTime bundan eskiyse işlem RPC ile çekilmez, sinyal üretilmez (bayat: tracker_bayat'a yazılır)
SAYFA = 25                # getSignaturesForAddress limit
SAYFA_UST = 4             # 25'ten fazla birikmişse geriye (before) en çok bu kadar ek sayfa: işaretle arasında boşluk kalmasın
BUSY_MS = 10000           # SQLite busy_timeout
BASLANGIC_DENEME = 6      # başlangıç şema/cüzdan yazımı kilitliyse deneme sayısı (artan bekleme, en çok ~1 dk + busy)
YENIDEN_UST = 2           # başarısız RPC imzası en çok bu kadar yeniden değerlendirilir (yalnız taze olanlar)
DB_DENEME = 4             # 'database is locked' için en çok deneme (kilit DIŞINDA artan bekleme)
BEKLEYEN_YAS_SN = 60      # 05.1: çalışırken bu kadar eski 'bekleyen' kayıt yarıda kalmış sayılır (işlem en çok ~retries*delay+karar sürer)
TX_VERSION = 1      # Solana transaction v1 (Eylül 2026). 0 verilirse v1 işlemlerde RPC -32015 döner.
SCHEMA = """
CREATE TABLE IF NOT EXISTS tracker_wallets(wallet TEXT PRIMARY KEY, last_sig TEXT,
  errors INTEGER DEFAULT 0, quarantined INTEGER DEFAULT 0, last_error TEXT, updated REAL);
CREATE TABLE IF NOT EXISTS tracker_seen(sig TEXT, wallet TEXT, PRIMARY KEY(sig, wallet));
CREATE TABLE IF NOT EXISTS tracker_failed(sig TEXT, wallet TEXT, error TEXT, ts REAL, PRIMARY KEY(sig, wallet));
CREATE TABLE IF NOT EXISTS tracker_bayat(sig TEXT, wallet TEXT, block_time INTEGER, ts REAL, yas_s REAL,
  PRIMARY KEY(sig, wallet));
CREATE TABLE IF NOT EXISTS tracker_bekleyen(sig TEXT, wallet TEXT, ts REAL, PRIMARY KEY(sig, wallet));
CREATE TABLE IF NOT EXISTS tracker_signals(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL,
  wallet TEXT, sig TEXT, side TEXT, token TEXT, token_delta TEXT, quote TEXT,
  block_time INTEGER, latency_s REAL, decision TEXT, reason TEXT);
"""

def latency_from_db(db):
    """Kaynak (ws/poll) başına P50/P95/P99 algılama gecikmesi."""
    out = {}
    for src in ("ws", "poll"):
        lat = sorted(r[0] for r in db.execute(
            "SELECT latency_s FROM tracker_signals WHERE source=? AND latency_s < 1e8", (src,)))
        if lat:
            q = lambda p: lat[min(len(lat) - 1, int(p * len(lat)))]
            out[src] = dict(n=len(lat), p50=q(.5), p95=q(.95), p99=q(.99))
    return out

class DBMesgul(sqlite3.OperationalError):
    """Veritabanı yazma kilidi denemelere rağmen alınamadı (servis çökmez; çağıran bu turu atlar)."""


def db_mesgul_mu(e):
    return isinstance(e, sqlite3.OperationalError) and ("locked" in str(e) or "busy" in str(e))


def kota_hatasi_mi(e):
    return getattr(e, "kota", False) is True


def _oncelik(client, ad):
    f = getattr(client, "oncelik", None)
    return f(ad) if callable(f) else nullcontext()


class LiveTracker:
    def __init__(self, client, paper, db_path, wallets, clock=time.time, sleep=time.sleep, decider=None, etiketci=None, borsa=None):
        self.client, self.paper, self.clock, self.sleep = client, paper, clock, sleep
        self.decider = decider
        self.borsa = borsa                # Platform 2: borsada listeli token sinyalleri (ayrı paper portföy)
        self.etiketci = etiketci          # N16: her sinyal için ölçüm (isteğe bağlı, işlem yapmaz)
        self.lock = threading.RLock()
        self.wallets = {w.strip() for w in wallets}
        self.recent = defaultdict(deque)
        self.flagged = []
        self.db = sqlite3.connect(db_path, check_same_thread=False, timeout=10)
        # 05: tracker veritabanı DELETE günlük kipindeydi; sunucu/rapor okuyucularının SHARED kilidi commit'i 10 sn
        # bekletip 'database is locked' yükseltiyordu. WAL: okuyucu yazıcıyı bloke etmez (paper/etiket DB'leri zaten WAL).
        self.db.execute(f"PRAGMA busy_timeout={BUSY_MS}")
        self.gunluk_kipi = self._wal_ac()
        self._isleniyor = set()                           # aynı imza WS ve yoklamada eşzamanlı çekilmesin
        self._son_yoklama, self._tur = {}, 0
        self.sayac = dict(db_mesgul=0, db_tekrar=0, kota=0, bayat_atlandi=0, sayfa_tasma=0, butce_erteleme=0,
                          ucus_tekrar=0, aralik_atlandi=0)
        self._baslangic_yaz(wallets)
        if self.gunluk_kipi != "wal": self.gunluk_kipi = self._wal_ac()   # ilk deneme kilide denk geldiyse
        self.kurtarma = self._bekleyen_kurtar()                            # 05: işleme ortasında kesilen imzalar

    def _baslangic_yaz(self, wallets):
        """05: şema + cüzdan kaydı. Başka süreç (DELETE kipinde okuyucu) kilit tutarsa başlangıç çökmesin: geri al, bekle, yeniden dene."""
        for i in range(BASLANGIC_DENEME):
            try:
                self._sema_ve_cuzdanlar(wallets); return
            except sqlite3.OperationalError as e:
                try: self.db.rollback()
                except sqlite3.Error: pass
                if not db_mesgul_mu(e) or i + 1 == BASLANGIC_DENEME: raise
                self.sayac["db_tekrar"] += 1
                self.sleep(min(30.0, 0.5 * (2 ** i)))

    def _sema_ve_cuzdanlar(self, wallets):
        self.db.executescript(SCHEMA)
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(tracker_signals)")}
        if "source" not in cols:                       # eski şemadan güvenli geçiş
            self.db.execute("ALTER TABLE tracker_signals ADD COLUMN source TEXT DEFAULT 'poll'")
        if "kesinlik" not in cols:
            self.db.execute("ALTER TABLE tracker_signals ADD COLUMN kesinlik TEXT")
            self.db.execute("ALTER TABLE tracker_signals ADD COLUMN kesinlik_ts REAL")
        if "ekosistem" not in {r[1] for r in self.db.execute("PRAGMA table_info(tracker_signals)")}:   # N23
            self.db.execute("ALTER TABLE tracker_signals ADD COLUMN ekosistem TEXT DEFAULT 'solana'")
        for w in wallets:
            self.db.execute("INSERT OR IGNORE INTO tracker_wallets(wallet) VALUES(?)", (w.strip(),))
        self.db.commit()

    def _wal_ac(self):
        """WAL'a geçiş başka bir bağlantı kilit tutarken başarısız olabilir: servis çökmez, mevcut kiple sürer
        (yazmalar _yaz ile korunur), bir sonraki açılışta yeniden denenir."""
        try:
            return self.db.execute("PRAGMA journal_mode=WAL").fetchone()[0]
        except sqlite3.OperationalError:
            try:
                return self.db.execute("PRAGMA journal_mode").fetchone()[0]
            except sqlite3.OperationalError:
                return "bilinmiyor"

    def _yaz(self, fn):
        """Yazma işlemi + commit. Kilitliyse geri alır, kilidi BIRAKIP artan sürede yeniden dener; olmazsa DBMesgul."""
        for i in range(DB_DENEME):
            try:
                with self.lock:
                    try:
                        sonuc = fn()
                        self.db.commit()
                        return sonuc
                    except sqlite3.OperationalError:
                        try: self.db.rollback()
                        except sqlite3.Error: pass
                        raise
            except sqlite3.OperationalError as e:
                if not db_mesgul_mu(e): raise
                self.sayac["db_tekrar"] += 1
                if i + 1 < DB_DENEME: self.sleep(0.25 * (2 ** i))
        self.sayac["db_mesgul"] += 1
        raise DBMesgul("database is locked (yeniden denemeler tükendi)")

    def _signatures(self, wallet, until=None, before=None):
        opts = {"limit": SAYFA, "commitment": "confirmed"}
        if until: opts["until"] = until
        if before: opts["before"] = before
        res = self.client.call("getSignaturesForAddress", [wallet, opts])
        if not isinstance(res, list): raise ValueError("imza listesi geçersiz")
        return [r for r in res if isinstance(r, dict) and isinstance(r.get("signature"), str)]

    def poll_wallet(self, wallet):
        """Ağ istekleri kilit dışında yapılır; WebSocket sinyalleri yoklama yüzünden beklemez.
        05: bayat imzalar (blockTime > BAYAT_SN) RPC ile çekilmez; tur başına getTransaction bütçesi var,
        kalan imzalar sonraki tura kalır (işaret yalnızca işlenen son imzaya ilerler)."""
        with self.lock:
            row = self.db.execute("SELECT last_sig FROM tracker_wallets WHERE wallet=?", (wallet,)).fetchone()
        last = row[0] if row else None
        with _oncelik(self.client, "arka"):
            sigs = self._signatures(wallet, until=last)
            if last is not None and len(sigs) >= SAYFA:       # birikim: işarete kadar geriye sayfala (sınırlı)
                gor = {s["signature"] for s in sigs}
                for _ in range(SAYFA_UST):
                    devam = self._signatures(wallet, until=last, before=sigs[-1]["signature"])
                    yeni = [s for s in devam if s["signature"] not in gor]
                    sigs += yeni; gor.update(s["signature"] for s in yeni)
                    if len(devam) < SAYFA or not yeni: break
        if not sigs: return []
        isaret, out = sigs[0]["signature"], []
        if last is not None:              # ilk çalıştırmada geçmiş işlenmez, yalnızca işaret konur
            if len(sigs) >= SAYFA * (1 + SAYFA_UST): self.sayac["sayfa_tasma"] += 1   # sınır doldu: olası boşluk
            isaret, cekilen = None, 0
            for item in reversed(sigs):   # eskiden yeniye
                sig = item["signature"]
                if item.get("err") is not None:
                    isaret = sig; continue
                bt = item.get("blockTime")
                if isinstance(bt, (int, float)) and not isinstance(bt, bool) and bt > 0 and self.clock() - bt > BAYAT_SN:
                    self._bayat(wallet, sig, bt); isaret = sig; continue
                if cekilen >= POLL_TX_BUTCE:
                    self.sayac["butce_erteleme"] += 1; break
                cekilen += 1
                with _oncelik(self.client, "normal"):
                    r = self.handle_signature(wallet, sig, source="poll", retries=2)
                if r: out.append(r)
                isaret = sig
        if isaret is not None:
            self._yaz(lambda: self.db.execute(
                "UPDATE tracker_wallets SET last_sig=?, errors=0, last_error=NULL, updated=? WHERE wallet=?",
                (isaret, self.clock(), wallet)))
        return out

    def _bayat(self, wallet, sig, bt):
        """Eski işlem: sinyal üretilmez, RPC harcanmaz; ölçüm için kaydedilir (güncel sinyal sanılmasın)."""
        self.sayac["bayat_atlandi"] += 1
        now = self.clock()
        self._yaz(lambda: (self.db.execute("INSERT OR IGNORE INTO tracker_bayat VALUES(?,?,?,?,?)",
                                           (sig, wallet, int(bt), now, now - bt)),
                           self.db.execute("INSERT OR IGNORE INTO tracker_seen VALUES(?,?)", (sig, wallet))))

    def _rate_ok(self, wallet):
        """Cüzdan başına kaynak limiti. Aşılırsa cüzdan 'bot' olarak durdurulur (kilit içinde çağrılır)."""
        row = self.db.execute("SELECT quarantined FROM tracker_wallets WHERE wallet=?", (wallet,)).fetchone()
        if row and row[0]: return False
        now, q = self.clock(), self.recent[wallet]
        while q and now - q[0] > RATE_WINDOW_S: q.popleft()
        if len(q) >= RATE_MAX:
            self.db.execute("UPDATE tracker_wallets SET quarantined=?, last_error=?, updated=? WHERE wallet=?",
                (QUARANTINE_BOT, f"yüksek frekans: {RATE_WINDOW_S // 60} dk içinde {RATE_MAX}+ işlem (bot olabilir)", now, wallet))
            self.db.commit(); q.clear()
            self.flagged.append(wallet)
            return False
        q.append(now)
        return True

    flagged = None

    def _seen(self, wallet, sig):
        return self.db.execute("SELECT 1 FROM tracker_seen WHERE sig=? AND wallet=?", (sig, wallet)).fetchone()

    def handle_signature(self, wallet, sig, source="ws", retries=4, delay=0.5):
        """Tek imzayı işler. WebSocket ve yoklama aynı yolu kullanır; aynı imza bir kez işlenir.
        İşlem henüz okunamazsa 'görüldü' işaretlenmez, yoklama sonra tamamlar.
        05: aynı imza başka iş parçacığında işleniyorsa ikinci kez RPC çekilmez."""
        anahtar = (wallet, sig)
        with self.lock:
            if self._seen(wallet, sig): return None
            if anahtar in self._isleniyor:
                self.sayac["ucus_tekrar"] += 1; return None
            if not self._rate_ok(wallet): return None
            self._isleniyor.add(anahtar)
        try:
            return self._isle(wallet, sig, source, retries, delay)
        finally:
            with self.lock:
                self._isleniyor.discard(anahtar)

    def _isle(self, wallet, sig, source, retries, delay):
        tx = None
        for i in range(retries):
            try:
                tx = self._get_tx(sig)
            except Exception as e:
                if getattr(e, "rpc_code", None) is None:
                    raise                               # bağlantı/HTTP: geçici, cüzdan düzeyinde sayılır
                kod, ts = e.rpc_code, self.clock()      # sunucu bu işlemi reddetti: kaydet, cüzdanı durdurma
                self._yaz(lambda: (self.db.execute("INSERT OR IGNORE INTO tracker_seen VALUES(?,?)", (sig, wallet)),
                                   self.db.execute("INSERT OR REPLACE INTO tracker_failed VALUES(?,?,?,?)",
                                                   (sig, wallet, f"RPC {kod}", ts))))
                return None
            if isinstance(tx, dict): break
            if i + 1 < retries: self.sleep(delay)
        if not isinstance(tx, dict): return None
        def gorduldu():
            if self._seen(wallet, sig): return False
            self.db.execute("INSERT OR IGNORE INTO tracker_seen VALUES(?,?)", (sig, wallet))
            # 05: 'bekleyen' izi aynı işlemde: karar+sinyal yazılmadan süreç ölürse açılışta kurtarılır (kayıp sinyal yok)
            self.db.execute("INSERT OR IGNORE INTO tracker_bekleyen VALUES(?,?,?)", (sig, wallet, self.clock()))
            return True
        if not self._yaz(gorduldu): return None
        rec = decode_swap(tx, wallet)
        if rec.get("event_type") not in ("BUY", "SELL"):
            self._yaz(lambda: self.db.execute("DELETE FROM tracker_bekleyen WHERE sig=? AND wallet=?", (sig, wallet)))
            return None
        bt = tx.get("blockTime") or 0
        age = max(0.0, self.clock() - bt) if bt else 1e9      # algılama gecikmesi (karar öncesi)
        event_id, side = f"{wallet}:{sig}", rec["event_type"].lower()
        if self.decider:                                       # gerçek teklifle paper karar (ağ: kilit dışında)
            oran = None
            if side == "sell":
                from nexora.decision import satis_orani
                oran = satis_orani(tx, wallet, rec["token_mint"])
            r = self.decider.decide(event_id, wallet, rec["token_mint"], side, age, kaynak_oran=oran)
        else:                                                  # fiyat/likidite bilinmiyor -> engellenir
            r = self.paper.handle_signal(event_id, wallet, rec["token_mint"], side, 1.0, 0.0, age)
        if self.borsa is not None:
            try:
                self.borsa.sinyal(event_id, wallet, rec["token_mint"], side, age)
            except Exception:
                pass
        if self.etiketci is not None:
            try:
                self.etiketci.sinyal(event_id, wallet, rec["token_mint"], side, sig, bt, age, r["decision"], r["reason"])
            except Exception:
                pass
        satir = (self.clock(), wallet, sig, rec["event_type"], rec["token_mint"], str(rec["token_delta_raw"]),
                 rec.get("quote_mint") or "SOL", bt, age, r["decision"], r["reason"], source)
        self._yaz(lambda: (self.db.execute("""INSERT INTO tracker_signals(ts,wallet,sig,side,token,token_delta,quote,
                block_time,latency_s,decision,reason,source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""", satir),
                self.db.execute("DELETE FROM tracker_bekleyen WHERE sig=? AND wallet=?", (sig, wallet))))
        return dict(wallet=wallet, sig=sig, side=rec["event_type"], token=rec["token_mint"],
                    latency_s=age, decision=r["decision"], reason=r["reason"], source=source)

    # --- N2: erken sinyal (confirmed) ile kesinleşmiş işlemi ayırma -----------------------------------
    # Sinyaller hız için 'confirmed' seviyesinde işlenir. Burada her sinyalin işlemi sonradan zincirde
    # yeniden sorulur: 'kesin' (finalized), 'hatali' (zincire girdi ama başarısız), 'dusuruldu' (DUSURME_SN
    # sonra hâlâ bulunamadı: çatallanmada düşmüş say). Paper defterini değiştirmez; yalnızca ölçer ve uyarır.
    KESINLIK_BEKLE_SN = 30
    DUSURME_SN = 150

    def verify_finality(self, now=None, limit=100):
        now = now if now is not None else self.clock()
        with self.lock:
            rows = self.db.execute("""SELECT id, sig, ts, wallet, token, side, decision FROM tracker_signals
                WHERE kesinlik IS NULL AND ts <= ? ORDER BY id LIMIT ?""", (now - self.KESINLIK_BEKLE_SN, limit)).fetchall()
        if not rows: return dict(kesin=0, hatali=0, dusuruldu=0, bekliyor=0, uyarilar=[])
        sigs = list(dict.fromkeys(r[1] for r in rows))
        res = self.client.call("getSignatureStatuses", [sigs, {"searchTransactionHistory": True}])
        vals = res.get("value") if isinstance(res, dict) else None
        if not isinstance(vals, list) or len(vals) != len(sigs): raise ValueError("imza durumu yanıtı geçersiz")
        durum = dict(zip(sigs, vals))
        say = dict(kesin=0, hatali=0, dusuruldu=0, bekliyor=0); uyarilar = []
        with self.lock:
            for rid, sig, ts, wallet, token, side, decision in rows:
                st = durum.get(sig)
                if isinstance(st, dict) and st.get("err") is not None: k = "hatali"
                elif isinstance(st, dict) and st.get("confirmationStatus") == "finalized": k = "kesin"
                elif st is None and now - ts >= self.DUSURME_SN: k = "dusuruldu"
                else: say["bekliyor"] += 1; continue
                say[k] += 1
                self.db.execute("UPDATE tracker_signals SET kesinlik=?, kesinlik_ts=? WHERE id=?", (k, now, rid))
                if k != "kesin" and decision == "KOPYALANDI":
                    uyarilar.append(dict(sig=sig, wallet=wallet, token=token, side=side, kesinlik=k))
            self.db.commit()
        say["uyarilar"] = uyarilar
        return say

    def kesinlik_ozeti(self):
        return kesinlik_from_db(self.db)

    def _get_tx(self, sig):
        return self.client.call("getTransaction", [sig, {"encoding": "jsonParsed",
                    "commitment": "confirmed", "maxSupportedTransactionVersion": TX_VERSION}])

    def poll_all(self, min_aralik=0):
        """Tüm aktif cüzdanları yoklar. 05: hiçbir veritabanı/kota hatası dışarı taşmaz (servis çökmesi yok).
        - 'database is locked' cüzdan hatası sayılmaz (cüzdanın suçu değil, karantinaya götürmez).
        - Kota/429: tur kesilir, kalan cüzdanlar 'ertelendi' (soğuma bitmeden boşuna istek yok); sıradaki tur
          kaldığı yerden başlar (aynı cüzdanlar hep sona kalmaz).
        - min_aralik: WebSocket sağlıklıyken bir cüzdan bu kadar saniyede bir yoklanır (RPC tasarrufu)."""
        report = {}
        self.last_poll_rows = []
        try:
            aktif = self.active_wallets()
        except sqlite3.OperationalError:
            self.sayac["db_mesgul"] += 1
            return {"*": "db_mesgul"}
        if aktif:
            k = self._tur % len(aktif); aktif = aktif[k:] + aktif[:k]
        for i, w in enumerate(aktif):
            if min_aralik and self.clock() - self._son_yoklama.get(w, -1e18) < min_aralik:
                self.sayac["aralik_atlandi"] += 1; continue
            try:
                rows = self.poll_wallet(w)
                self._son_yoklama[w] = self.clock()
                self.last_poll_rows.extend(rows)
                report[w] = len(rows)
            except Exception as e:                      # hata izolasyonu: diğer cüzdanlar etkilenmez
                if kota_hatasi_mi(e):
                    self.sayac["kota"] += 1
                    report[w] = "kota"
                    for kalan in aktif[i + 1:]: report.setdefault(kalan, "ertelendi")
                    self._tur += i                      # sonraki tur bu cüzdandan başlar
                    return report
                if db_mesgul_mu(e):
                    report[w] = "db_mesgul"; continue
                hata = gizle(type(e).__name__ + ": " + str(e))[:140]
                try:
                    self._yaz(lambda: self.db.execute("""UPDATE tracker_wallets SET errors=errors+1, last_error=?,
                        quarantined=CASE WHEN errors+1>=? THEN 1 ELSE 0 END, updated=? WHERE wallet=?""",
                        (hata, QUARANTINE_AFTER, self.clock(), w)))
                except sqlite3.OperationalError:        # hata kaydı da yazılamadı: servis yine de sürer
                    pass
                report[w] = "hata"
        self._tur += 1
        return report

    def _bekleyen_kurtar(self, en_az_yas=None):
        """05: önceki süreç 'görüldü' ile sinyal kaydı arasında öldüyse (çökme/SIGKILL/kilit):
        - karar_izi'nde kararı varsa: karar yinelenmez (çift işlem yok), sinyal satırı karardan 'kurtarma' kaynağıyla yazılır;
        - kararı yoksa: 'görüldü' geri alınır ve imza tracker_failed'e 'yarida_kesildi' olarak düşer -> yeniden_degerlendir().
        05.1: en_az_yas verilirse ÇALIŞIRKEN de kullanılır (sinyal yazımı DBMesgul/istisna ile kaldıysa yeniden başlatmayı
        beklemez). İşlemi süren imza (_isleniyor) ve bu arada tamamlanmış kayıt aynı kilit altında yeniden denetlenir:
        çift sinyal yazılmaz. Hiçbir hata başlangıcı/turu düşürmez."""
        out = dict(karardan=0, yeniden=0)
        try:
            with self.lock:
                if en_az_yas is None:
                    rows = self.db.execute("SELECT sig, wallet, ts FROM tracker_bekleyen").fetchall()
                else:
                    rows = self.db.execute("SELECT sig, wallet, ts FROM tracker_bekleyen WHERE ts <= ?",
                                           (self.clock() - en_az_yas,)).fetchall()
        except sqlite3.Error:
            return out
        for sig, wallet, ts in rows:
            if (wallet, sig) in self._isleniyor: continue
            try:
                k = self.paper.karar_izi(f"{wallet}:{sig}") if hasattr(self.paper, "karar_izi") else None
            except Exception:
                k = None

            def kurtar():
                if (wallet, sig) in self._isleniyor or not self.db.execute(
                        "SELECT 1 FROM tracker_bekleyen WHERE sig=? AND wallet=?", (sig, wallet)).fetchone():
                    return None                                  # bu arada tamamlandı ya da hâlâ işleniyor
                if k:
                    self.db.execute("""INSERT INTO tracker_signals(ts,wallet,sig,side,token,latency_s,
                            decision,reason,source) VALUES(?,?,?,?,?,?,?,?,?)""", (self.clock(), wallet, sig, str(k.get("side") or "").upper(),
                            k.get("token"), k.get("yas_sn"), k.get("karar"), k.get("gerekce"), "kurtarma"))
                else:
                    self.db.execute("DELETE FROM tracker_seen WHERE sig=? AND wallet=?", (sig, wallet))
                    self.db.execute("INSERT OR REPLACE INTO tracker_failed VALUES(?,?,?,?)", (sig, wallet, "yarida_kesildi", ts))
                self.db.execute("DELETE FROM tracker_bekleyen WHERE sig=? AND wallet=?", (sig, wallet))
                return "karardan" if k else "yeniden"
            try:
                sonuc = self._yaz(kurtar)
            except sqlite3.Error:
                continue
            if sonuc: out[sonuc] += 1
        return out

    def bekleyen_tara(self, en_az_yas=BEKLEYEN_YAS_SN):
        """05.1: çalışırken yarıda kalmış imzaları (en az en_az_yas sn önce 'görüldü') kurtarır; sayaçlara ekler."""
        out = self._bekleyen_kurtar(en_az_yas=en_az_yas)
        for k, v in out.items(): self.sayac["bekleyen_" + k] = self.sayac.get("bekleyen_" + k, 0) + v
        return out

    def yeniden_degerlendir(self, en_cok=5):
        """05: başarısız/yarıda kalmış imzaları GÜVENLE yeniden dener: yalnız taze olanlar (kayıt yaşı <= BAYAT_SN),
        imza başına en çok YENIDEN_UST deneme; karar zaten verilmişse (paper.seen) karar yinelenmez (decide idempotent).
        Kota/bağlantı hatasında durur (kontrolsüz tekrar yok)."""
        now, sonuc = self.clock(), dict(denendi=0, basarili=0, vazgecildi=0)
        with self.lock:
            rows = self.db.execute("SELECT sig, wallet, error, ts FROM tracker_failed ORDER BY ts DESC LIMIT ?", (en_cok * 4,)).fetchall()
        for sig, wallet, err, ts in rows:
            if sonuc["denendi"] >= en_cok: break
            err = err or ""
            n = int(err.rsplit("#", 1)[1]) if "#" in err and err.rsplit("#", 1)[1].isdigit() else 0
            if wallet not in self.wallets or n >= YENIDEN_UST or (ts and now - ts > BAYAT_SN):
                continue
            sonuc["denendi"] += 1
            temel = err.split(" #")[0]
            self._yaz(lambda: (self.db.execute("DELETE FROM tracker_seen WHERE sig=? AND wallet=?", (sig, wallet)),
                               self.db.execute("DELETE FROM tracker_failed WHERE sig=? AND wallet=?", (sig, wallet))))
            hata = None
            try:
                with _oncelik(self.client, "arka"):
                    self.handle_signature(wallet, sig, source="yeniden", retries=1)
            except Exception as e:
                hata = e
            with self.lock:
                tekrar = self.db.execute("SELECT error FROM tracker_failed WHERE sig=? AND wallet=?", (sig, wallet)).fetchone()
                goruldu = self._seen(wallet, sig) is not None
            if hata is None and tekrar is None and goruldu:      # işlendi (sinyal ya da swap değil): bitti
                sonuc["basarili"] += 1
                continue
            neden = (tekrar[0] if tekrar else temel) or temel    # yeniden reddedildi / okunamadı / ağ-kota hatası
            self._yaz(lambda: (self.db.execute("INSERT OR IGNORE INTO tracker_seen VALUES(?,?)", (sig, wallet)),
                               self.db.execute("INSERT OR REPLACE INTO tracker_failed VALUES(?,?,?,?)",
                                               (sig, wallet, f"{neden.split(' #')[0]} #{n + 1}", ts))))
            if n + 1 >= YENIDEN_UST: sonuc["vazgecildi"] += 1
            if hata is not None and kota_hatasi_mi(hata): break
        return sonuc

    def ozet_05(self):
        with self.lock:
            try: bek = self.db.execute("SELECT COUNT(*) FROM tracker_bekleyen").fetchone()[0]
            except sqlite3.Error: bek = None
        return dict(self.sayac, isleniyor=len(self._isleniyor), bekleyen=bek, kurtarma=getattr(self, "kurtarma", None))

    def status(self):
      with self.lock:
        return [dict(zip(("wallet", "errors", "quarantined", "last_error"), r)) for r in
                self.db.execute("SELECT wallet, errors, quarantined, last_error FROM tracker_wallets")
                if r[0] in self.wallets]

    def bot_wallets(self):
        with self.lock:
            return [r[0] for r in self.db.execute("SELECT wallet FROM tracker_wallets WHERE quarantined=?",
                                                    (QUARANTINE_BOT,)) if r[0] in self.wallets]

    def clear_bot_flag(self, wallet):
        with self.lock:
            self.db.execute("UPDATE tracker_wallets SET quarantined=0, errors=0, last_error=NULL WHERE wallet=?", (wallet,))
            self.db.commit()

    def signals(self, limit=50):
      with self.lock:
        cols = ("ts", "wallet", "sig", "side", "token", "latency_s", "decision", "reason")
        return [dict(zip(cols, r)) for r in self.db.execute(
            "SELECT ts,wallet,sig,side,token,latency_s,decision,reason FROM tracker_signals ORDER BY id DESC LIMIT ?", (limit,))]

    def active_wallets(self):
        with self.lock:
            return [r[0] for r in self.db.execute("SELECT wallet FROM tracker_wallets WHERE quarantined=0")
                    if r[0] in self.wallets]          # wallets.txt'ten çıkarılan cüzdan izlenmez

    def latency_stats(self):
        with self.lock:
            return latency_from_db(self.db)

    def reset_quarantine(self):
        """Yeniden başlatmada karantinadaki cüzdanlara yeni şans verir; sayısını döndürür."""
        with self.lock:
            n = self.db.execute("UPDATE tracker_wallets SET quarantined=0, errors=0 WHERE quarantined=?",
                                (QUARANTINE_ERRORS,)).rowcount        # bot işaretlileri (2) kalıcıdır
            self.db.commit()
            return n

    def failed_count(self):
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM tracker_failed").fetchone()[0]


def kesinlik_from_db(db):
    """Sinyallerin zincir kesinliği dağılımı (eski veritabanında sütun yoksa boş)."""
    try:
        rows = db.execute("SELECT COALESCE(kesinlik,'bekliyor'), decision, COUNT(*) FROM tracker_signals GROUP BY 1, 2").fetchall()
    except sqlite3.OperationalError:
        return {}
    out = dict(kesin=0, hatali=0, dusuruldu=0, bekliyor=0, kopyalanan_sorunlu=0)
    for k, d, n in rows:
        out[k] = out.get(k, 0) + n
        if k in ("hatali", "dusuruldu") and d == "KOPYALANDI": out["kopyalanan_sorunlu"] += n
    return out
