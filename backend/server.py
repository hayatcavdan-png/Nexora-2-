"""Bağımlılıksız NEXORA sunucusu (yalnızca Python stdlib).
Çalıştır: NEXORA_API_KEY=gizli123 python server.py"""
from nexora.dosya import json_oku, metin_oku, bayt_oku
import hmac, os, json, sqlite3, time
from urllib.parse import urlsplit, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from nexora.core import Paper, CFG
from nexora.live_tracker import latency_from_db
from nexora.rapor import build_report
from nexora import model_kapisi, panel
from nexora import gizle as _gizle
_gizle.kur()
import glob, yedek, threading, time as _time
from nexora import kesif_api
from nexora.uyelik import Uyelik, UyelikHatasi
from nexora.hesap import HesapHatasi

_servis = {}
_servis_kilit = threading.Lock()

def _toplu_bilgi(mints):
    from nexora.token_bilgi import toplu
    return toplu(servis("bilgi"), mints)


def _sembollu_portfoy():
    from nexora import sembol
    p = paper.portfolio(); sembol.ekle(p["positions"], _toplu_bilgi, arkaplan=True); return p


def _sembollu_islemler():                                   # 5.26.1: son 50 kayıt + son 100 kopya; token sembolleriyle
    from nexora import sembol
    return sembol.ekle(paper.trades(50, kopya=100), _toplu_bilgi, arkaplan=True)


def servis(ad):
    """Ağa çıkan bileşenler yalnızca ilk kullanımda kurulur (anahtar yoksa ilgili uç nokta hata döner, sunucu çalışır)."""
    with _servis_kilit:
        if ad in _servis: return _servis[ad]
        from nexora.market import JupiterQuoter
        if "quoter" not in _servis: _servis["quoter"] = JupiterQuoter()
        if ad == "bilgi":
            from nexora.token_bilgi import TokenBilgi
            _servis[ad] = TokenBilgi(throttle=_servis["quoter"]._throttle)
        elif ad in ("helius", "decider", "dna"):
            from nexora.helius_client import HeliusClient
            if "helius" not in _servis: _servis["helius"] = HeliusClient(max_retries=2)
            if ad == "decider":
                from nexora.token_safety import TokenSafety
                from nexora.decision import Decider
                _servis[ad] = Decider(paper, _servis["quoter"], TokenSafety(_servis["helius"]))
            elif ad == "dna":
                import cuzdan_analiz
                from nexora.wallet_analysis import analyze, verdict
                fiyat = {"ts": 0, "v": None}
                def analiz_et(adres):
                    if fiyat["v"] is None or _time.time() - fiyat["ts"] > 600:
                        fiyat.update(v=cuzdan_analiz.sol_price(_servis["quoter"]), ts=_time.time())
                    m = analyze(cuzdan_analiz.fetch(_servis["helius"], adres), adres, fiyat["v"])
                    karar, why = verdict(m)
                    return m, karar, "; ".join(why)
                _servis[ad] = kesif_api.DnaServisi(os.getenv("DNA_DB", "nexora_dna.db"), analiz_et)
        return _servis[ad]

paper = Paper(os.getenv("NEXORA_DB", "nexora_paper.db"))
uyelik = Uyelik(os.getenv("UYELIK_DB", "nexora_uyelik.db"))
KAYIT_ONAY = os.getenv("NEXORA_KAYIT_ONAY", "0") == "1"      # varsayılan kapalı: kurulu uygulama eski kayıt akışını kullanır
_kasa = []
def kasa():
    """Borsa anahtarları için şifreleme kasası (ilk kullanımda yüklenir; anahtar dosyası KASA_ANAHTAR)."""
    if not _kasa:
        from nexora.kasa import Kasa
        _kasa.append(Kasa())
    return _kasa[0]
KOMISYON_PCT = float(os.getenv("KOMISYON_PCT", "20"))      # uygulama kâr payı (sanal gösterim)
KEY = os.getenv("NEXORA_API_KEY", "").strip()
# Telefonda yalnızca bu cihazdan erişilir. Sunucuda (N13) özel ağ adresi verilir: NEXORA_HOST=100.x.y.z
# 22.11: yenileme yavaşlığı. Tüm işlem geçmişini okuyan raporlar (her redle büyüyen tablo) her çekişte baştan hesaplanıyordu.
# Bunlar kısa süre önbellekte tutulur; portföy, işlemler, durum ve bildirimler önbelleksizdir (anlık).
ONBELLEK_SN = {"/rapor": 60, "/cuzdanlar": 60, "/kanit": 60, "/hazirlik": 60, "/defter": 30, "/tutarlilik": 60,
               "/sistem": 15, "/hl": 30, "/strateji": 30, "/yonlendirici": 30, "/ekosistemler": 60, "/gecmis": 30, "/asamalar": 60,
               "/komuta": 10}
_ONB = {}
_ONB_KILIT = {yol: threading.Lock() for yol in ONBELLEK_SN}
HOST = os.getenv("NEXORA_HOST", "127.0.0.1")
PORT = int(os.getenv("NEXORA_PORT", "8000"))   # baştaki/sondaki boşluk anahtarı bozmasın

def _read_list(path):
    if not os.path.exists(path): return []
    return [l.strip() for l in open(path) if l.strip() and not l.lstrip().startswith("#")]

def takip_ozeti(limit=50):
    """Takip veritabanını SALT OKUNUR açar: cüzdan durumu, son sinyaller, gecikme."""
    path = os.getenv("TRACKER_DB", "nexora_tracker.db")
    if not os.path.exists(path): return dict(hazir=False, cuzdanlar=[], sinyaller=[], gecikme={})
    active = set(_read_list("wallets.txt")) - set(_read_list("kara_liste.txt"))
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    c.row_factory = sqlite3.Row
    try:
        cuz = [dict(r) for r in c.execute("SELECT wallet, errors, quarantined, last_error FROM tracker_wallets")
               if not active or r["wallet"] in active]
        sig = [dict(r) for r in c.execute("SELECT * FROM tracker_signals ORDER BY id DESC LIMIT ?", (limit,))]
        for r in sig:
            r.pop("token_delta", None); r.pop("quote", None)
            r.setdefault("source", "poll")
        return dict(hazir=True, cuzdanlar=cuz, sinyaller=sig, gecikme=latency_from_db(c))
    finally:
        c.close()

def _btc_halka():
    """Ana ekranın BTC halkası: sınamayı geçtiyse rejim v2, geçmediyse SMA100 trend motoru (ikisi de PAPER)."""
    from nexora import btc_v2, btc_trend_motor
    v2 = btc_v2.ozet()
    if v2["ana_motor"] == "v2":
        return dict(ana=v2["ana_motor"], maruziyet=v2.get("maruziyet"), kz_pct=v2.get("kz_pct"), tut_pct=v2.get("btc_tut_pct"),
                    oy=v2.get("oy"), oy_sayisi=btc_v2.OY_SAYISI, varlik=v2.get("varlik"), veri_ts=v2.get("ts"), etkin=v2.get("acik"),
                    acik=None if v2.get("maruziyet") is None else int(v2["maruziyet"] > 0), kapasite=1,
                    sonraki_karar_ts=sonraki_karar(v2.get("gun")))
    yol = os.getenv("BTC_TREND_DB", "nexora_btc_trend.db")
    t = btc_trend_motor.dosya_ozeti(yol)
    if t is None: return dict(ana="sma100", etkin=btc_trend_motor.acik())
    return dict(ana="sma100", maruziyet=float(t["piyasada"]), kz_pct=t["kz_pct"], tut_pct=t["btc_tut_pct"], varlik=t["toplam"],
                acik=t["acik_poz"], kapasite=1, veri_ts=t["son"]["ts"], etkin=t["acik"],
                sonraki_karar_ts=sonraki_karar(t["son"]["gun"], dakika=13) if t["acik"] else None)


def sonraki_karar(son_gun, now=None, dakika=19):
    """BTC motorunun UTC zamanlayıcısındaki bir sonraki karar denemesi."""
    import datetime as _dt
    now = now or time.time()
    su = _dt.datetime.fromtimestamp(now, _dt.timezone.utc)
    dun = (su - _dt.timedelta(days=1)).strftime("%Y-%m-%d")
    gun0 = su.replace(hour=0, minute=dakika, second=0, microsecond=0)
    if son_gun == dun:
        return (gun0 + _dt.timedelta(days=1)).timestamp()
    for saat in (0, 6, 12, 18, 24):
        aday = gun0 + _dt.timedelta(hours=saat)
        if aday.timestamp() > now: return aday.timestamp()
    return (gun0 + _dt.timedelta(days=1)).timestamp()


def _komuta(uye_id=None):
    from nexora import komuta, sembol, piyasa_canli
    bul = lambda ms: sembol.bul(ms, _toplu_bilgi, arkaplan=True)
    if uye_id is None:
        try:
            btc = _btc_halka()
        except (OSError, sqlite3.Error, ValueError) as e:
            print(f"[BTC okuma hatası] {type(e).__name__}", flush=True)
            btc = dict(durum="okunamadı")
        k = komuta.ozet(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("HL_DB", "nexora_hl.db"),
                        os.getenv("BTC_V2_DB", "nexora_btc_v2.db"), btc=btc, sembol_bul=bul,
                        trend_yol=os.getenv("BTC_TREND_DB", "nexora_btc_trend.db"),
                        gunluk_limit=paper.limit("daily_loss_pct"), maks_poz=paper.limit("max_positions"))
    else:
        from nexora import hesap as _hs
        hesap_durum = _hs.durum(uye_id)
        if not hesap_durum["var"]: k = komuta.ozet(None, uye=True)
        else:
            p = _hs._hesap(uye_id)
            k = komuta.ozet(p.path, uye=True, uye_bot=hesap_durum["bot"], sembol_bul=bul,
                            gunluk_limit=p.limit("daily_loss_pct"), maks_poz=p.limit("max_positions"))
    k["piyasa"] = piyasa_canli.oku()                         # 5.38: canlı fiyat şeridi (arka planda yenilenir, istek beklemez)
    return k


def _yz_ozet():
    """Uygulamadaki Yapay Zekâ Çekirdeği kartı için: etiketlenen sinyal sayısı ve hedef."""
    try:
        from nexora.etiket import ozet
        o = ozet(os.getenv("ETIKET_DB", "nexora_etiket.db"))
        return None if o is None else {k: o[k] for k in ("etiketli", "hedef", "ilerleme_pct", "izleniyor")}
    except Exception:
        return None


YAVAS_SN = 3.0
_YAVAS = __import__("collections").deque(maxlen=30)      # son yavaş istekler (sistem ekranı ve günlük)


class H(BaseHTTPRequestHandler):
    # 5.37.3: HTTP/1.1 ile telefon bağlantıyı yeniden kullanır (Tailscale üzerinden her istekte yeni bağlantı kurmak mobil
    # ağda kopmalara yol açıyordu). Boşta kalan bağlantı 60 sn sonra kapanır.
    protocol_version = "HTTP/1.1"
    timeout = 60

    def _sure_kaydet(self, code):
        t0 = getattr(self, "_t0", None)
        if t0 is None: return
        sn = time.time() - t0; self._t0 = None
        if sn >= YAVAS_SN:
            yol = urlsplit(self.path).path
            _YAVAS.append(dict(ts=round(time.time()), yol=yol, sn=round(sn, 2), kod=code))
            print(f"[yavaş istek] {self.command} {yol} {sn:.1f} sn ({code})", flush=True)

    def _send(self, code, obj):
        self._sure_kaydet(code)
        b = json.dumps(obj).encode()
        k = getattr(self, "_onb", None)
        if k is not None and code == 200:
            _ONB[k] = (time.monotonic(), b)
        self._json_yaz(code, b)

    def _json_yaz(self, code, b):
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        if self.close_connection: self.send_header("Connection", "close")
        try:
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError):
            pass    # telefon yanıtı beklemeden ayrıldı (ekran değişti / ağ koptu): sunucu hatası değil, kayda yazılmaz
    def _yedek_gonder(self):
        dosyalar = sorted(glob.glob(os.path.join("yedekler", "nexora_*.tar.gz")))
        if not dosyalar: self._send(404, {"hata": "yedek yok"}); return
        yol = dosyalar[-1]
        b = bayt_oku(yol)
        self.send_response(200); self.send_header("Content-Type", "application/gzip")
        self.send_header("X-Yedek-Ad", os.path.basename(yol)); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def _dna(self, adres, yenile):
        try:
            self._send(200, servis("dna").getir(adres, yenile))
        except ValueError as e: self._send(400, {"hata": str(e)})
        except PermissionError as e: self._send(429, {"hata": str(e)})
        except Exception as e: self._send(502, {"hata": f"analiz yapılamadı: {type(e).__name__}"})

    # ---- Rol ayrımı. kurucu: API anahtarı ya da rolü 'kurucu' olan üye oturumu. uye: herhangi bir geçerli üye oturumu.
    # Üye yalnızca UYE_GET listesindeki okumaları ve kendi /uye/* işlemlerini yapabilir; geri kalan her şey kurucuya aittir.
    # Yetki SUNUCUDA denetlenir: uygulama kurcalansa bile üye kurucu işlemi yapamaz.
    UYE_GET = {"/durum", "/portfoy", "/islemler", "/gecmis", "/radar", "/uye/ben", "/uye/borsa", "/uye/bakiye", "/uye/bot",
               "/kopya-ozet", "/asistan", "/uye/risk", "/komuta"}   # 5.26.0: yeni üye ekranları · N30 kişisel risk · 5.37 komuta
    ACIK_POST = {"/uye/kayit", "/uye/giris", "/uye/sifre-unut", "/uye/sifre-sifirla", "/uye/cikis"}

    def _yetki(self):
        # API_ANAHTARI_KAPALI=1: kurucu yalnızca e-posta + parola + iki adımlı kodla girer (anahtar yolu kapanır)
        self._oturum_uye = u = uyelik.uye((self.headers.get("X-Oturum") or "").strip())
        if KEY and os.getenv("API_ANAHTARI_KAPALI") != "1":
            verilen = (self.headers.get("X-API-Key") or "").strip().encode()
            if hmac.compare_digest(verilen, KEY.encode()): return "kurucu"
        if not u: return None
        return "kurucu" if u.get("rol") == "kurucu" else "uye"

    def _izin(self, yol, post):
        """Bu isteğe izin var mı? Yoksa yanıtı gönderir ve (False, None) döner."""
        if post and yol in self.ACIK_POST: return True, self._yetki()
        y = self._yetki()
        if y is None: self._send(401, {"hata": "yetkisiz"}); return False, None
        if y == "kurucu" or (post and yol.startswith("/uye/")) or (not post and yol in self.UYE_GET): return True, y
        self._send(403, {"hata": "bu işlem yalnızca kurucu içindir"}); return False, y

    @staticmethod
    def _cuzdansiz(o):
        """Üyeye giden veride kaynak cüzdan adresleri gizlenir (takip listesi kurucunundur)."""
        if isinstance(o, list): return [H._cuzdansiz(x) for x in o]
        if isinstance(o, dict): return {k: ("gizli" if k == "wallet" and v else H._cuzdansiz(v)) for k, v in o.items()}
        return o

    def _uye(self):
        u = self._oturum_uye
        if not u: self._send(401, {"hata": "oturum yok veya süresi doldu"})
        return u

    def _uye_islem(self, yol, raw):
        try: d = json.loads(raw or b"{}")
        except ValueError: d = {}
        try:
            if yol == "/uye/kayit":
                if KAYIT_ONAY:                       # e-posta onaylı kayıt (yeni uygulama sürümü bu adımı gösterir)
                    if d.get("kod"):
                        self._send(200, {"oturum": uyelik.kayit_onayla(d.get("eposta"), d.get("kod"))}); return
                    from nexora import eposta as _ep
                    def _kayit_kodu_yolla(alici, kod):
                        _ep.gonder(alici, "NEXORA e-posta onay kodu",
                                   f"NEXORA hesabınızı onaylamak için kodunuz: {kod}\n\n30 dakika geçerlidir. Siz istemediyseniz bu e-postayı yok sayın.")
                    try:
                        self._send(200, uyelik.kayit_iste(d.get("eposta"), d.get("parola"), d.get("davet"), gonder=_kayit_kodu_yolla)); return
                    except _ep.EpostaHatasi:
                        self._send(503, {"hata": "onay kodu şu an gönderilemedi, biraz sonra tekrar deneyin"}); return
                self._send(200, {"oturum": uyelik.kayit(d.get("eposta"), d.get("parola"), d.get("davet"))}); return
            if yol == "/uye/giris": self._send(200, {"oturum": uyelik.giris(d.get("eposta"), d.get("parola"), kod=d.get("kod"))}); return
            if yol == "/uye/sifre-unut":                    # şifre sıfırlama kodu e-postayla gider; hesap var/yok aynı yanıt
                from nexora import eposta as _ep
                def _kod_yolla(alici, kod):
                    try:
                        _ep.gonder(alici, "NEXORA şifre sıfırlama kodu",
                                   f"Şifre sıfırlama kodunuz: {kod}\n\n30 dakika geçerlidir. Bu isteği siz yapmadıysanız bu e-postayı yok sayın.")
                    except (_ep.EpostaHatasi, OSError, RuntimeError) as e:
                        print(f"[nexora] sıfırlama e-postası gönderilemedi: {type(e).__name__}", flush=True)   # kod ve adres loglanmaz
                uyelik.sifre_sifirla_iste(d.get("eposta"), _kod_yolla)
                self._send(200, {"ok": True}); return
            if yol == "/uye/sifre-sifirla":
                self._send(200, {"oturum": uyelik.sifre_sifirla(d.get("eposta"), d.get("kod"), d.get("yeni"))}); return
            if yol == "/uye/cikis": uyelik.cikis((self.headers.get("X-Oturum") or "").strip()); self._send(200, {"ok": True}); return
            u = self._uye()
            if not u: return
            if yol == "/uye/parola":                         # N35: parola değiştir; tüm oturumlar kapanır, bu cihaza yeni oturum verilir
                tok = uyelik.parola_degistir(u["id"], d.get("eski"), d.get("yeni"))
                self._send(200, {"oturum": tok}); return
            if yol == "/uye/2fa/kur": self._send(200, uyelik.iki_adim_kur(u["id"])); return          # N35 iki adımlı doğrulama
            if yol == "/uye/2fa/onayla": uyelik.iki_adim_onayla(u["id"], d.get("kod")); self._send(200, {"ok": True}); return
            if yol == "/uye/2fa/kapat": uyelik.iki_adim_kapat(u["id"], d.get("parola"), d.get("kod")); self._send(200, {"ok": True}); return
            if yol == "/uye/oturumlari-kapat":               # N35: tüm oturumları kapat (kayıp cihaz için)
                uyelik.tum_oturumlari_kapat(u["id"]); self._send(200, {"ok": True}); return
            if yol == "/uye/bot":                            # 5.27: botu başlat/kapat; kapatma onay ister
                from nexora import hesap as _hs
                if d.get("ac") is True:
                    self._send(200, _hs.bot_ac(u["id"], d.get("baslangic"), oncelik=(u.get("rol") == "kurucu"))); return
                r_ = _hs.bot_kapat(u["id"], onay=d.get("onay"))
                self._send(200, r_); return
            if yol == "/uye/risk":                           # N30: kişisel risk ayarı; yalnızca sistemden sıkı ya da eşit
                from nexora import hesap as _hs
                self._send(200, _hs.risk_degistir(u["id"], d)); return
            if yol == "/uye/portfoy":                        # eski yol: kullanılmıyor (bakiye artık kendi hesabında)
                self._send(410, {"hata": "bu uç kaldırıldı; /uye/bot kullanın"}); return
            if yol == "/uye/borsa":                          # N29: borsa API anahtarı bağla/kaldır (yalnızca okuma)
                if d.get("sil"): self._send(200, dict(borsalar=uyelik.borsa_sil(u["id"], d.get("borsa")))); return
                from nexora import borsa_hesap
                self._send(200, dict(borsalar=uyelik.borsa_bagla(u["id"], d.get("borsa"), d.get("api_key"), d.get("api_secret"),
                                                                 d.get("passphrase"), kasa(), borsa_hesap.Istemci))); return
            if yol == "/uye/baglanti":
                if d.get("sil"): uyelik.baglanti_sil(u["id"], d.get("tur"))
                else: uyelik.baglanti_kaydet(u["id"], d.get("tur"), d.get("adres"))
                self._send(200, uyelik.profil(u)); return
            self._send(404, {"hata": "yok"})
        except UyelikHatasi as e: self._send(400, {"hata": str(e)})
        except HesapHatasi as e: self._send(400, {"hata": str(e)})         # 5.27: bot/hesap hatası
        except PermissionError as e: self._send(429, {"hata": str(e)})
        except ValueError: self._send(500, {"hata": "sunucu kasası okunamadı"})        # ayrıntı (anahtar vb.) yanıta yazılmaz

    def do_GET(self):
        self._t0 = time.time()
        self._onb = None
        parts = urlsplit(self.path)
        izin, yetki = self._izin(parts.path, False)
        if not izin: return
        sure = ONBELLEK_SN.get(parts.path)
        kilit = _ONB_KILIT[parts.path] if sure and yetki == "kurucu" and not parts.query else None
        if kilit is not None and not kilit.acquire(timeout=2):
            self._send(503, {"hata": "ölçüm hazırlanıyor; bir sonraki yenilemede tekrar deneyin"})
            return
        try:
            if kilit is not None:
                v = _ONB.get(parts.path)
                if v and time.monotonic() - v[0] < sure:
                    self._sure_kaydet(200)
                    self._json_yaz(200, v[1])
                    return
                self._onb = parts.path
            self._get(parts, yetki)
        except (OSError, sqlite3.Error, ValueError) as e:
            print(f"[okuma hatası] {parts.path} {type(e).__name__}", flush=True)
            self._send(503, {"hata": "kaynak veri şu anda okunamadı"})
        finally:
            self._onb = None
            if kilit is not None: kilit.release()

    def _get(self, parts, yetki):
        if yetki == "uye":                                  # üye: sınırlı ve cüzdansız görünüm
            if parts.path == "/durum":
                self._send(200, dict(mod="PAPER", gercek_islem="KAPALI", acil_durdurma=paper.killed(), takip_nabiz=paper.son_nabiz(),
                                     rol="uye")); return
            # 5.27: üye ekranları yalnızca kendi ayrı paper hesabını görür; ortak motor verisi üyeye gösterilmez
            from nexora import hesap as _hs
            u_ = self._oturum_uye
            if parts.path == "/portfoy": self._send(200, self._cuzdansiz(_hs.portfoy(u_["id"]))); return
            if parts.path == "/islemler": self._send(200, self._cuzdansiz(_hs.islemler(u_["id"]))); return
            if parts.path == "/uye/bot": self._send(200, _hs.durum(u_["id"])); return
            if parts.path == "/gecmis": self._send(200, []); return      # 5.27: ortak motor geçmişi üyeye gösterilmez; hesap sıfırdan başlar
            if parts.path == "/komuta": self._send(200, _komuta(u_["id"])); return   # 5.37: yalnızca kendi Solana hesabı
            if parts.path == "/uye/bakiye":
                self._send(200, _hs.bakiye(u_["id"], KOMISYON_PCT)); return
            if parts.path == "/asistan":
                d_ = _hs.portfoy(u_["id"])
                from nexora import asistan
                if d_["var"]:
                    v = asistan.veri(_hs._hesap(u_["id"]))
                    self._send(200, dict(metin=asistan.kural_ozet(v), kaynak="kural", ts=time.time(), veri=v, kisisel=True))
                else:
                    self._send(200, dict(metin="Paper hesabınız açıldığında sonuçlarınızı burada özetleyeceğim.", kaynak="kural", kisisel=True))
                return
        if parts.path == "/yedek/son": self._yedek_gonder(); return
        if parts.path == "/komuta": self._send(200, _komuta()); return       # 5.37: ana ekran Canlı Komuta + Haftanın nabzı
        if parts.path == "/borsa":                          # Platform 2 (borsa) paper portföyü
            from nexora import borsa_liste
            yol = os.getenv("BORSA_DB", "nexora_borsa.db")
            if not os.path.exists(yol):
                self._send(200, dict(acik=False, liste=len(borsa_liste.yukle()), mesaj="borsa platformu henüz işlem yapmadı")); return
            bp = Paper(yol); p = bp.portfolio()
            self._send(200, dict(acik=True, liste=len(borsa_liste.yukle()), nakit=p["cash"], toplam=p["equity"], kz=p["pnl"],
                                 pozisyonlar=p["positions"], islemler=bp.trades(30))); return
        if parts.path == "/ekosistemler":                  # N23: ekosistem başına özet
            from nexora import ekosistem, piyasa
            dbs = [os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("BORSA_DB", "nexora_borsa.db")] + \
                  [f"nexora_strateji_{st.ad}.db" for st in piyasa.STRATEJILER] + ["nexora_bnb.db", "nexora_base.db"]
            self._send(200, dict(ekosistemler=[e for e in ekosistem.ozet(dbs) if e["aktif"]])); return   # TON rafta
        if parts.path == "/strateji":                       # Platform 2 · piyasa stratejileri karnesi
            from nexora import piyasa
            out = []
            for st in piyasa.STRATEJILER:
                yol = f"nexora_strateji_{st.ad}.db"
                if os.path.exists(yol): out.append(piyasa.ozet(Paper(yol), st))
                else: out.append(dict(ad=st.ad, aciklama=st.aciklama, bos=True))
            try: durum = json_oku("piyasa_durum.json")
            except (OSError, ValueError): durum = None
            self._send(200, dict(stratejiler=out, durum=durum)); return
        if parts.path == "/btc":                           # BTC öngörü (PAPER): YZ tahmini, isabet karnesi, cbBTC sanal portföy
            from nexora import btc_ongoru, btc_trend_motor, btc_v2
            yol, tyol = os.getenv("BTC_DB", "nexora_btc.db"), os.getenv("BTC_TREND_DB", "nexora_btc_trend.db")
            trend = btc_trend_motor.dosya_ozeti(tyol)
            v2 = btc_v2.ozet()                              # 5.37: rejim motoru v2 (ana motor: sınama kabulüne göre v2 ya da SMA100)
            if not os.path.exists(yol):
                self._send(200, dict(acik=btc_ongoru.acik(), bos=True, mod="PAPER", trend=trend, v2=v2, ana_motor=v2["ana_motor"],
                                     mesaj="BTC öngörü henüz çalışmadı" + ("" if btc_ongoru.acik() else " (BTC_ONGORU=1 değil)"))); return
            self._send(200, dict(btc_ongoru.ozet(Paper(yol, ekosistem="btc", dagit=False)), trend=trend, v2=v2,
                                 ana_motor=v2["ana_motor"])); return
        if parts.path == "/bildirim":                      # N32: borsada listesiz token sinyalleri (yalnızca bildirim)
            from nexora.bildirim import Bildirim
            self._send(200, dict(son=Bildirim(os.getenv("BILDIRIM_DB", "nexora_bildirim.db")).son(20))); return
        if parts.path == "/kanit":                         # kanıt karnesi: hangi kaynak gerçekten kazandırıyor
            from nexora.kanit import karne as _kanit
            self._send(200, _kanit(yon_db=os.getenv("YONLENDIRICI_DB", "nexora_yonlendirici.db"))); return
        if parts.path == "/yonlendirici":                  # N28: kaynak ağırlıklı yönlendirici (paper)
            from nexora.yonlendirici import Yonlendirici, kaynaklar
            self._send(200, Yonlendirici(os.getenv("YONLENDIRICI_DB", "nexora_yonlendirici.db")).durum(kaynaklar())); return
        if parts.path == "/hazirlik":
            from nexora import hazirlik as _hz
            from nexora.etiket import ozet as _et
            self._send(200, _hz.hazirlik(os.getenv("NEXORA_DB", "nexora_paper.db"), _et(os.getenv("ETIKET_DB", "nexora_etiket.db")))); return
        if parts.path == "/uye/ben":
            u = self._uye()
            if u: self._send(200, uyelik.profil(u))
            return
        if parts.path == "/uye/borsa":                      # N30: bağlı borsalar; ?bakiye=1 ile gerçek bakiye (yalnızca okuma)
            u = self._uye()
            if not u: return
            if parse_qs(parts.query).get("bakiye") == ["1"]:
                from nexora import borsa_hesap, piyasa
                import requests as _rq
                s_ = _rq.Session()
                self._send(200, uyelik.borsa_bakiye(u["id"], kasa(), borsa_hesap.Istemci,
                                                    lambda b: {**(piyasa.borsa_fiyatlari(s_, borsa_hesap.BORSALAR[b]["ad"]) or {}),
                                                               **borsa_hesap.fiat_kurlari(s_, b)}))
            else:
                self._send(200, dict(borsalar=uyelik.borsalar(u["id"])))
            return
        if parts.path == "/uye/bakiye":
            u = self._uye()
            if u:
                from nexora import hesap as _hs
                self._send(200, _hs.bakiye(u["id"], KOMISYON_PCT))
            return
        if parts.path == "/uye/risk":                       # N30: kişisel risk ayarları (kendi hesabı; sistemden gevşek olamaz)
            from nexora import hesap as _hs
            u = self._uye()
            if u: self._send(200, _hs.risk(u["id"]))
            return
        if parts.path == "/uye/bot":                        # 5.27.3: kurucu ve üye hesabının kendi bot durumu
            from nexora import hesap as _hs
            u = self._uye()
            if u: self._send(200, _hs.durum(u["id"]))
            return
        if parts.path == "/radar":
            self._send(200, kesif_api.radar(os.getenv("TRACKER_DB", "nexora_tracker.db"), _toplu_bilgi, arkaplan=True))
            return
        if parts.path == "/cuzdan-dna":
            adres = (parse_qs(parts.query).get("adres") or [""])[0]
            self._dna(adres, False); return
        if parts.path == "/karar-izi":
            ev = (parse_qs(parts.query).get("olay") or [""])[0]
            d = paper.karar_izi(ev) if ev else None
            self._send(200 if d else 404, d or {"hata": "kayıt yok"}); return
        if parts.path == "/teshis":                         # strateji teşhisi (yalnızca kurucu; UYE_GET'te yok)
            from nexora import teshis
            try: gun = min(14.0, max(1.0, float(parse_qs(parts.query).get("gun", ["3"])[0])))
            except ValueError: gun = 3.0
            self._send(200, dict(metin=teshis.rapor(GUN=gun), gun=gun, ozet=teshis.gunluk_ozet(gun=1.0))); return
        if parts.path == "/sistem":                         # 5.22.0: servisler, sürüm, zamanlar, paper durumu (yalnızca kurucu)
            from nexora import saglik
            self._send(200, dict(saglik.durum(paper), panel=panel.saglik(os.getenv("NEXORA_DB", "nexora_paper.db"),
                                                                        os.getenv("TRACKER_DB", "nexora_tracker.db")), uyeler=uyelik.uye_sayilari(),
                                 yavas_istekler=list(_YAVAS)[-10:])); return
        if parts.path == "/tutarlilik":                     # 5.22.0: canlı defter vs deney masası (yalnızca kurucu)
            from nexora import saglik
            self._send(200, saglik.tutarlilik()); return
        if parts.path == "/hl-cuzdan":                      # trader detayı (yalnızca kurucu)
            from nexora import hl
            self._send(200, hl.cuzdan_detay(os.getenv("HL_DB", "nexora_hl.db"), (parse_qs(parts.query).get("w") or [""])[0])); return
        if parts.path == "/hl-paper":                       # 5.35.0: ana sayfa Hyperliquid paper kartı (yalnızca kurucu, hafif)
            from nexora import hl_paper
            self._send(200, hl_paper.ozet(os.getenv("HL_DB", "nexora_hl.db")) or {"bos": True}); return
        if parts.path == "/hl":                             # N39: Hyperliquid gölge ölçümü (yalnızca kurucu)
            from nexora import hl
            self._send(200, hl.ekran(os.getenv("HL_DB", "nexora_hl.db"))); return
        if parts.path == "/kopya-ozet":                     # 5.26.0: kopyalanan cüzdanlar, takma adla (üye de görür)
            from nexora import uye_ekran
            self._send(200, uye_ekran.kopya_ozet(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("TRACKER_DB", "nexora_tracker.db"))); return
        if parts.path == "/asistan":                        # 5.26.0: NEXO günün özeti (üye de görür; salt okunur)
            from nexora import asistan
            self._send(200, asistan.ozet(paper)); return
        if parts.path == "/yz-analiz":                      # yapay zekâ yorumu (yalnızca kurucu; salt okunur)
            from nexora import yz_yorum, hl
            q = parse_qs(parts.query); konu = (q.get("konu") or ["hl"])[0]; yenile = (q.get("yenile") or ["0"])[0] == "1"
            if konu == "hl":
                r = hl.rapor(os.getenv("HL_DB", "nexora_hl.db")); metin = "\n".join(hl.satirlar(r)); kural = yz_yorum.kural_yorumu_hl(r)
            elif konu == "teshis":
                from nexora import teshis
                metin = teshis.rapor(GUN=14.0); kural = "Kural tabanlı yorum yok; raporun kendisine bakın."
            else:
                self._send(400, {"hata": "konu: hl ya da teshis"}); return
            self._send(200, yz_yorum.analiz(konu, metin, kural, yenile)); return
        if parts.path == "/olaylar":
            try: son = float(parse_qs(parts.query).get("son", ["0"])[0])
            except ValueError: son = 0.0
            self._send(200, panel.olaylar(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("TRACKER_DB", "nexora_tracker.db"), son,
                                          kesif_path="kesif_son.json", ozet=True))
            return
        if self.path == "/durum":
            self._send(200, dict(mod="PAPER", gercek_islem="KAPALI", rol="kurucu", acil_durdurma=paper.killed(), ayarlar=paper.ayarlar()["gecerli"],
                                 takip_nabiz=paper.son_nabiz(), model_filtre=model_kapisi.ModelKapisi().durum(), yz=_yz_ozet()))
        elif self.path == "/portfoy": self._send(200, _sembollu_portfoy())
        elif self.path == "/islemler": self._send(200, _sembollu_islemler())
        elif self.path == "/takip": self._send(200, takip_ozeti())
        elif self.path == "/gecmis": self._send(200, panel.gecmis(os.getenv("NEXORA_DB", "nexora_paper.db")))
        elif self.path == "/cuzdanlar":
            self._send(200, panel.cuzdanlar(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("TRACKER_DB", "nexora_tracker.db")))
        elif self.path == "/asamalar": self._send(200, panel.asamalar())
        elif self.path == "/defter":
            import portfoy_denetim
            d = portfoy_denetim.denetle(os.getenv("NEXORA_DB", "nexora_paper.db"))
            self._send(200, {k: d.get(k) for k in ("hazir", "nakit", "nakit_beklenen", "nakit_farki", "pozisyon_degeri", "toplam",
                                                   "toplam_farki", "gerceklesen", "alim_ucreti", "gerceklesmemis", "en_buyuk",
                                                   "supheli", "supheli_kz")})
        elif self.path == "/saglik":
            self._send(200, panel.saglik(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("TRACKER_DB", "nexora_tracker.db")))
        elif self.path == "/ayarlar": self._send(200, paper.ayarlar())
        elif self.path == "/model-filtre":
            self._send(200, dict(model_kapisi.ModelKapisi().durum(),
                                 golge=model_kapisi.golge_rapor(os.getenv("ETIKET_DB", "nexora_etiket.db"))))
        elif self.path == "/rapor":
            self._send(200, build_report(os.getenv("NEXORA_DB", "nexora_paper.db"), os.getenv("TRACKER_DB", "nexora_tracker.db")))
        else: self._send(404, {"hata": "yok"})
    def do_POST(self):
        self._t0 = time.time()
        self._onb = None
        # Yetkisiz POST gövdesi okunmaz; sonraki istekle karışmaması için bağlantıyı kapat.
        self.close_connection = True
        izin, yetki = self._izin(urlsplit(self.path).path, True)
        if not izin: return
        try: n = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError: n = -1
        if n < 0:
            self._send(400, {"hata": "geçersiz istek boyutu"}); return
        if n > 1024 * 1024:
            self._send(413, {"hata": "istek çok büyük"}); return
        raw = self.rfile.read(n) if n else b"{}"
        if self.path == "/uye/asistan":                      # 5.26.0: NEXO Asistan'a soru (kurucu anahtarla da sorabilir)
            from nexora import asistan
            try: d = json.loads(raw or b"{}")
            except ValueError: d = {}
            u = self._oturum_uye
            hedef = paper
            if yetki == "uye":
                from nexora import hesap
                if not hesap.durum(u["id"])["var"]:
                    self._send(200, dict(metin="Paper hesabınız açıldığında işlemlerinizi yorumlayabilirim.", kaynak="kural")); return
                hedef = hesap._hesap(u["id"])
            try: self._send(200, asistan.sor(hedef, u["id"] if u else "kurucu", d.get("soru")))
            except ValueError as e: self._send(400, {"hata": str(e)})
            return
        if self.path.startswith("/uye/"): self._uye_islem(self.path, raw); return
        if self.path == "/acil-durdur": paper.set_kill(True); self._send(200, {"acil_durdurma": True})
        elif self.path == "/devam": paper.set_kill(False); self._send(200, {"acil_durdurma": False})
        elif self.path == "/cuzdan-dna":
            try: d = json.loads(raw or b"{}")
            except ValueError: d = {}
            self._dna(d.get("adres", ""), bool(d.get("yenile")))
        elif self.path == "/manuel":
            try:
                d = json.loads(raw or b"{}")
                self._send(200, kesif_api.manuel_islem(servis("decider"), d.get("token", ""), d.get("yon", ""), d.get("usd")))
            except ValueError as e: self._send(400, {"hata": str(e)})
            except Exception as e: self._send(502, {"hata": f"işlem yapılamadı: {type(e).__name__}"})
        elif self.path == "/yedek":
            try:
                y = yedek.yedekle()
                self._send(200, {"ad": os.path.basename(y), "boyut": os.path.getsize(y)})
            except OSError as e:
                self._send(500, {"hata": f"yedek alınamadı: {e}"})
        elif self.path == "/ayarlar":
            try:
                self._send(200, paper.ayar_degistir(json.loads(raw or b"{}")))
            except ValueError as e:
                self._send(400, {"hata": str(e)})
        elif self.path == "/model-filtre":                 # N20: uygulamadan YALNIZCA kapatılabilir (tek dokunuş geri alma)
            try: d = json.loads(raw or b"{}")
            except ValueError: d = {}
            if d.get("acik") is False:
                model_kapisi.filtre_kapat(kaynak="uygulama"); self._send(200, model_kapisi.ModelKapisi().durum())
            else:
                self._send(403, {"hata": "model filtresi yalnızca sunucuda açılır (yz_filtre.py ac)"})
        elif self.path == "/sinyal":
            try:
                s = json.loads(raw)
                r = paper.handle_signal(s["event_id"], s["wallet"], s["token"], s["side"],
                                        float(s["price"]), float(s["liquidity_usd"]), float(s.get("signal_age_s", 0)))
                self._send(200, r)
            except (KeyError, ValueError, TypeError) as e: self._send(400, {"hata": f"geçersiz: {e}"})
        else: self._send(404, {"hata": "yok"})
    def log_message(self, *a): pass

class Sunucu(ThreadingHTTPServer):
    """Bekleme kuyruğu 5 → 64: telefon aynı anda birkaç istek açınca bağlantılar reddedilmesin."""
    request_queue_size = 64
    daemon_threads = True


if __name__ == "__main__":
    if not KEY: raise SystemExit("NEXORA_API_KEY ayarlanmadı")
    if HOST not in ("127.0.0.1", "localhost") and len(KEY) < 16:
        raise SystemExit("Dışarıya açık adreste en az 16 karakterlik NEXORA_API_KEY gerekir.")
    from nexora import piyasa_canli
    piyasa_canli.baslat()                                    # 5.38: canlı fiyat şeridi arka planda (Hyperliquid, 30 sn)
    try:
        srv = Sunucu((HOST, PORT), H)
    except OSError:
        raise SystemExit(f"{PORT} portu kullanımda: sunucu zaten başka bir oturumda çalışıyor olabilir.")
    print(f"NEXORA çalışıyor: http://{HOST}:{PORT}  (PAPER modu)")
    srv.serve_forever()
