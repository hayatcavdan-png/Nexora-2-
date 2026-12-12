"""G12 bağlantı katmanı (Scalping fiyat akışı) — yalnızca standart kütüphane; GERÇEK EMİR YOK, anahtar yok.

Hyperliquid herkese açık WebSocket'i için dayanıklı tek / çift bağlantı yöneticisi. Tasarım kuralları:
  * Bağlantı NESLİ: her bağlantı denemesi benzersiz kimlik alır (ör. "A-7"). Okuyucu thread çıktıyı ortak kuyruğa nesil etiketiyle
    koyar; tüketici yalnız GÜNCEL neslin mesajını işler (eski okuyucu yeni nesle mesaj yazamaz).
  * Ping okuyucudan ve tüketiciden BAĞIMSIZ thread'de gönderilir ({"method":"ping"} → {"channel":"pong"}); yanıt gelmezse bağlantı
    sağlıksızdır. RFC ping'e pong ws_scalp_safe'te verilir; soket yazımları orada kilitlidir (paylaşılan ws_client'a dokunulmaz).
  * Süreler MONOTONİK saatle ölçülür (sessizlik, pong, abonelik onayı, geri çekilme, kararlılık): duvar saati sıçraması bağlantıyı
    düşürmez. Duvar saati yalnız kayıt zaman damgası ve kuyruk gecikmesi içindir.
  * Giden mesajlar jeton kovası ile sınırlıdır (HL: tüm bağlantılarda dakikada 2000; Scalping payı GIDEN_DK). Abonelik jeton
    bekler (en çok ABONE_BEKLE_SN); jeton yoksa bağlantı HIZ_SINIRI ile açılmaz. Ping jeton yoksa atlanır (sayılır).
  * Kuyruk: üretim sürümündeki gibi put(timeout=KUYRUK_BEKLE_SN); süre dolarsa taşma → bağlantı kapanır, kesinti kaydı.
  * Her abonelik için subscriptionResponse beklenir; ONAY_SN içinde gelmeyen abonelik bağlantıyı sağlıksız yapar.
  * Kuyruk sınırlıdır ve okuyucu BLOKLANMAZ: dolarsa taşma sayılır ve bağlantı kapatılır (sessiz kayıp yok → kesinti kaydedilir).
  * Kuyruk gecikmesi (alınma → işlenme) ölçülür; BAYAT_SN'den eski mesaj `bayat=True` işaretlenir (fiyat olarak kullanılmaz).
  * Geri çekilme: tam jitter'lı üstel; YALNIZ kararlı (KARARLI_SN boyunca veri alan) bağlantıdan sonra sıfırlanır; pencere başına
    bağlantı sayısı sınırlı (yeniden bağlantı fırtınası yok; HL: IP başına dakikada 30 yeni bağlantı, IP paylaşılıyor).
  * Çift akış AYNI sağlayıcıya bağlıdır: bağımsız fiyat doğrulaması DEĞİLDİR. Coin için en az bir bağlantı (abonelik onaylı + taze
    BBO) yoksa kapsama YOK → kesinti; hiçbir bağlantı sağlıklı değilse karar WAIT (fail closed). İkinci bağlantı kaynak
    (RAM / bağlantı bütçesi) yetmezse açılmaz ve engel nedeni raporlanır.
  * Birleştirme: BBO olay zamanına (data.time) göre — yalnız daha yeni olay kabul; eşit zaman = tekrar, eski = sıra dışı.
    Trade tekilleştirmesi `tid` ile; kimlik yoksa fiyat eşitliği tekrar kanıtı SAYILMAZ: kimliksiz trade yalnız birincil
    bağlantıdan alınır (iki akıştan çifte sayım olmaz).
"""
from concurrent.futures import ThreadPoolExecutor
import itertools, json, queue, re, random, socket, ssl, threading, time
from collections import deque

from nexora.ws_scalp_safe import WSClient, WSClosed, WSEOF, WSKapanis

# Resmi belge (doğrulama 2026-12-08): IP başına 10 WS bağlantısı, dakikada 30 yeni bağlantı, 1000 abonelik, tüm bağlantılarda
# dakikada 2000 giden mesaj; sunucu 60 sn mesaj göndermediği bağlantıyı kapatır (ping ile canlı tutulur).
HL_LIMIT = dict(baglanti=10, yeni_baglanti_dk=30, abonelik=1000, giden_mesaj_dk=2000, bosta_kapanis_sn=60, dogrulama="2026-12-08",
                kaynak="https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/rate-limits-and-user-limits")
PING_SN, PONG_SN, SESSIZ_SN, ONAY_SN, BAYAT_SN = 20.0, 45.0, 60.0, 10.0, 2.0
BBO_TAZE_SN = 15.0
KUYRUK = 20000
TEKIL_PENCERE = 50000
GIDEN_DK = 600                   # Scalping giden mesaj payı / dk (HL toplamı 2000; diğer servislere pay bırakılır)
ABONE_BEKLE_SN = 5.0
KUYRUK_BEKLE_SN = 2.0            # üretim scalp_takip._okuyucu ile aynı
PAYLASIMLI_BAGLANTI = 3          # aynı IP'deki diğer servisler (nexora-hl, scalphavuz, ws_listener) için ayrılan bağlantı payı


class KuyrukTasmasi(WSClosed): pass
class SessizAkis(WSClosed): pass
class PongYok(WSClosed): pass
class AbonelikOnaysiz(WSClosed): pass
class HizSiniri(WSClosed): pass


class JetonKovasi:
    """Dakikada en çok `dk` mesaj; thread güvenli; monotonik saat."""

    def __init__(self, dk=GIDEN_DK, mono=time.monotonic):
        self.kapasite = float(dk); self.hiz = dk / 60.0; self.jeton = float(dk); self.mono = mono
        self.son = mono(); self.kilit = threading.Lock(); self.reddedilen = 0

    def al(self, n=1):
        with self.kilit:
            t = self.mono(); self.jeton = min(self.kapasite, self.jeton + (t - self.son) * self.hiz); self.son = t
            if self.jeton >= n: self.jeton -= n; return True
            self.reddedilen += 1; return False

    def bekle_al(self, azami_sn, uyku=time.sleep):
        bitis = self.mono() + azami_sn
        while not self.al():
            if self.mono() >= bitis: return False
            uyku(min(0.05, max(0.0, bitis - self.mono())))
        return True


def hata_sinifi(e):
    """Makine okunur sınıf. Sıra önemli: alt sınıflar önce (SSLCertVerificationError ⊂ SSLError ⊂ OSError)."""
    if isinstance(e, KuyrukTasmasi): return "KUYRUK_TASMASI"
    if isinstance(e, SessizAkis): return "SESSIZ_AKIS"
    if isinstance(e, PongYok): return "PONG_YOK"
    if isinstance(e, AbonelikOnaysiz): return "ABONELIK_ONAYSIZ"
    if isinstance(e, HizSiniri): return "HIZ_SINIRI"
    if isinstance(e, WSKapanis): return f"KAPANIS_{e.kod}" if e.kod is not None else "KAPANIS_KODSUZ"
    if isinstance(e, WSEOF): return "EOF"
    if isinstance(e, WSClosed):
        m = str(e)
        if "HTTP" in m:
            kod = re.search(r"HTTP(?:/[\d.]+)?\s+(\d{3})", m)
            return "HTTP_" + (kod.group(1) if kod else "?")
        return "WS_KAPANDI"
    if isinstance(e, socket.gaierror): return "DNS"
    if isinstance(e, ssl.SSLCertVerificationError): return "TLS_SERTIFIKA"
    if isinstance(e, ssl.SSLError): return "TLS"
    if isinstance(e, ConnectionRefusedError): return "REDDEDILDI"
    if isinstance(e, ConnectionResetError): return "SIFIRLANDI"
    if isinstance(e, (socket.timeout, TimeoutError)): return "ZAMAN_ASIMI"
    if isinstance(e, ValueError): return "BOZUK_MESAJ"
    if isinstance(e, OSError): return "AG"
    return "DIGER"


class GeriCekilme:
    """Tam jitter'lı üstel geri çekilme + yeniden bağlantı fırtınası sınırı. Rastgelelik enjekte edilebilir (test)."""

    def __init__(self, taban=1.0, tavan=300.0, kararli_sn=120.0, pencere_sn=60.0, pencere_maks=6, rng=None):
        self.taban, self.tavan, self.kararli_sn = taban, tavan, kararli_sn
        self.pencere_sn, self.pencere_maks = pencere_sn, pencere_maks
        self.rng = rng or random.Random(); self.n = 0; self.denemeler = deque()

    def _temizle(self, now):
        while self.denemeler and now - self.denemeler[0] >= self.pencere_sn: self.denemeler.popleft()

    def deneme(self, now):
        self._temizle(now); self.denemeler.append(now)

    def sonraki(self, now):
        """Bir sonraki denemeye kadar beklenecek süre (sn)."""
        ust = min(self.tavan, self.taban * (2 ** self.n)); self.n = min(self.n + 1, 30)
        bekle = self.rng.uniform(self.taban, ust)
        self._temizle(now)
        if len(self.denemeler) >= self.pencere_maks:          # pencere dolu: en eski deneme pencereden çıkana kadar bekle
            bekle = max(bekle, self.denemeler[0] + self.pencere_sn - now)
        return bekle

    def kapandi(self, acik_kalma_sn, veri_aldi):
        """Bağlantı bitti. Geri çekilme yalnız kararlı (yeterince uzun ve veri alan) bağlantıdan sonra sıfırlanır."""
        if veri_aldi and acik_kalma_sn >= self.kararli_sn: self.n = 0


class Baglanti:
    """Tek bağlantı nesli. ac() → okuyucu + ping thread'leri; kapat() → ikisi de durur ve beklenir."""
    _sayac = itertools.count(1)

    def __init__(self, ad, url, coinler, cikis, baglan=WSClient.connect, saat=time.time, kanallar=("trades", "bbo"),
                 ping_sn=PING_SN, pong_sn=PONG_SN, sessiz_sn=SESSIZ_SN, onay_sn=ONAY_SN, zaman_asimi=60, mono=None,
                 kova=None, kuyruk_bekle_sn=KUYRUK_BEKLE_SN):
        self.ad, self.url, self.coinler, self.cikis = ad, url, list(coinler), cikis
        self.baglan, self.saat, self.kanallar = baglan, saat, kanallar
        # monotonik saat: verilmezse gerçek monotonik; saat enjekte edilmişse (test) aynı sahte saat
        self.mono = mono or (time.monotonic if saat is time.time else saat)
        self.kova = kova or JetonKovasi(mono=self.mono); self.kuyruk_bekle_sn = kuyruk_bekle_sn
        self.ping_sn, self.pong_sn, self.sessiz_sn, self.onay_sn, self.zaman_asimi = ping_sn, pong_sn, sessiz_sn, onay_sn, zaman_asimi
        self.nesil = f"{ad}-{next(Baglanti._sayac)}"
        self.ws = None; self.dur = threading.Event(); self.okuyucu = self.pinger = None
        self.acilis = self.son_mesaj = self.son_ping = self.son_pong = self.bekleyen_ping = None
        self.abonelik = {}; self.coin_son = {}; self.hata = None
        self.say = dict(alinan=0, tasma=0, bozuk=0, giden=0, sunucu_hata=0, ping_atlandi=0)

    # -- yaşam döngüsü
    def ac(self):
        self.ws = self.baglan(self.url, timeout=self.zaman_asimi)
        self.acilis = self.son_mesaj = self.mono()
        for c in self.coinler:
            for k in self.kanallar: self.abonelik[(k, c)] = None
        self.okuyucu = threading.Thread(target=self._oku, name=f"oku-{self.nesil}", daemon=True); self.okuyucu.start()
        for c in self.coinler:
            for k in self.kanallar:
                if not self.kova.bekle_al(ABONE_BEKLE_SN): raise HizSiniri("giden mesaj bütçesi doldu (abonelik)")
                self._gonder({"method": "subscribe", "subscription": {"type": k, "coin": c}})
        self.pinger = threading.Thread(target=self._ping, name=f"ping-{self.nesil}", daemon=True); self.pinger.start()
        return self

    def kapat(self, bekle_sn=3.0):
        self.dur.set()
        if self.ws is not None: self.ws.close()
        for t in (self.okuyucu, self.pinger):
            if t is not None and t is not threading.current_thread(): t.join(bekle_sn)
        return self.threadler_kapandi()

    def threadler_kapandi(self):
        return all(t is None or not t.is_alive() for t in (self.okuyucu, self.pinger))

    # -- thread'ler
    def _gonder(self, d):
        self.ws.send_text(json.dumps(d, separators=(",", ":"))); self.say["giden"] += 1

    def _ping(self):
        while not self.dur.wait(self.ping_sn):
            try:
                if not self.kova.al(): self.say["ping_atlandi"] += 1; continue
                self.son_ping = self.mono()
                if self.bekleyen_ping is None: self.bekleyen_ping = self.son_ping   # yanıtsız İLK ping (her ping'de sıfırlanmaz)
                self._gonder({"method": "ping"})
            except Exception as e:                     # yazma hatası: bağlantı bitti
                if self.hata is None: self.hata = e
                self.dur.set(); return

    def _oku(self):
        try:
            while not self.dur.is_set():
                raw = self.ws.recv(); t = self.saat(); tm = self.mono(); self.son_mesaj = tm
                try: m = json.loads(raw)
                except ValueError: self.say["bozuk"] += 1; continue
                ch = m.get("channel") if isinstance(m, dict) else None
                if ch == "pong": self.son_pong = tm; self.bekleyen_ping = None; continue
                if ch == "subscriptionResponse":
                    s = ((m.get("data") or {}).get("subscription") or {})
                    k = (s.get("type"), s.get("coin"))
                    if k in self.abonelik: self.abonelik[k] = tm
                    continue
                if ch == "error": self.say["sunucu_hata"] += 1; continue
                self._tazelik(ch, m.get("data"), tm)
                try: self.cikis.put((self.nesil, self.ad, m, t), timeout=self.kuyruk_bekle_sn)
                except queue.Full:
                    self.say["tasma"] += 1; raise KuyrukTasmasi("kuyruk dolu: tüketici yavaş")
                self.say["alinan"] += 1
        except Exception as e:
            if self.hata is None and (not self.dur.is_set() or isinstance(e, KuyrukTasmasi)): self.hata = e
        finally:
            self.dur.set()

    def _tazelik(self, ch, d, t):
        if ch == "bbo" and isinstance(d, dict) and d.get("coin"): self.coin_son.setdefault(d["coin"], {})["bbo"] = t
        elif ch == "trades" and isinstance(d, list):
            for x in d:
                if isinstance(x, dict) and x.get("coin"): self.coin_son.setdefault(x["coin"], {})["trades"] = t

    # -- sağlık
    def saglik(self, now=None):
        """(ok, neden). now: MONOTONİK zaman (verilmezse self.mono()). Neden makine okunur kısa koddur."""
        if now is None: now = self.mono()
        if self.ws is None: return False, "ACILMADI"
        if self.hata is not None: return False, hata_sinifi(self.hata)
        if self.dur.is_set(): return False, "KAPANDI"
        if now - self.son_mesaj > self.sessiz_sn: return False, "SESSIZ_AKIS"
        if self.bekleyen_ping is not None and now - self.bekleyen_ping > self.pong_sn: return False, "PONG_YOK"
        if now - self.acilis > self.onay_sn and any(v is None for v in self.abonelik.values()): return False, "ABONELIK_ONAYSIZ"
        return True, None

    def kapsar(self, coin, now=None, bbo_taze_sn=BBO_TAZE_SN):
        if now is None: now = self.mono()
        ok, neden = self.saglik(now)
        if not ok: return False, neden
        if ("bbo", coin) in self.abonelik and self.abonelik[("bbo", coin)] is None: return False, "BBO_ONAYSIZ"
        b = self.coin_son.get(coin, {}).get("bbo")
        if b is None or now - b > bbo_taze_sn: return False, "BBO_BAYAT"
        return True, None

    def ozet(self, now=None):
        if now is None: now = self.mono()
        ok, neden = self.saglik(now)
        return dict(nesil=self.nesil, ok=ok, neden=neden, acik_sn=round(now - self.acilis, 1) if self.acilis else None,
                    onayli=sum(v is not None for v in self.abonelik.values()), abonelik=len(self.abonelik), **self.say)


class AkisBirlestirici:
    """Çoklu bağlantı mesajlarını tekilleştirir. kabul(ad, m) → işlenecek mesaj (gerekirse süzülmüş) ya da None.
    (nexora.scalp_mum.Birlestirici mum birleştiricidir; bu sınıf akış tekilleştiricidir.)"""

    def __init__(self, birincil="A", pencere=TEKIL_PENCERE):
        self.birincil = birincil; self.bbo_t = {}; self.tid = set(); self.sira = deque(); self.pencere = pencere
        self.say = dict(bbo_tekrar=0, bbo_sira_disi=0, bbo_zamansiz=0, trade_tekrar=0, kimliksiz_ikincil=0)

    def _tid_ekle(self, k):
        self.tid.add(k); self.sira.append(k)
        if len(self.sira) > self.pencere: self.tid.discard(self.sira.popleft())

    def kabul(self, ad, m):
        ch = m.get("channel"); d = m.get("data")
        if ch == "bbo" and isinstance(d, dict):
            c, t = d.get("coin"), d.get("time")
            if c is None or not isinstance(t, (int, float)): self.say["bbo_zamansiz"] += 1; return None
            son = self.bbo_t.get(c)
            if son is not None and t == son: self.say["bbo_tekrar"] += 1; return None
            if son is not None and t < son: self.say["bbo_sira_disi"] += 1; return None
            self.bbo_t[c] = t; return m
        if ch == "trades" and isinstance(d, list):
            out = []
            for x in d:
                k = x.get("tid") if isinstance(x, dict) else None
                if k is None:
                    if ad != self.birincil: self.say["kimliksiz_ikincil"] += 1; continue
                    out.append(x); continue
                k = (x.get("coin"), k)
                if k in self.tid: self.say["trade_tekrar"] += 1; continue
                self._tid_ekle(k); out.append(x)
            return dict(m, data=out) if out else None
        return m


def bos_ram_mb():
    """/proc/meminfo MemAvailable (MB); okunamazsa None."""
    try:
        with open("/proc/meminfo") as f:
            for satir in f:
                if satir.startswith("MemAvailable:"): return int(satir.split()[1]) // 1024
    except OSError:
        return None
    return None


def kaynak_kontrol(min_bos_mb=150, mevcut_baglanti=0, ram=bos_ram_mb):
    """İkinci bağlantı için (ok, neden). 952 MiB'lık sunucuda boş RAM eşiği ve IP bağlantı bütçesi (diğer servisler dahil)."""
    r = ram()
    if r is None: return False, "RAM_OLCULEMEDI"
    if r < min_bos_mb: return False, f"BOS_RAM_YETERSIZ({r}MB<{min_bos_mb}MB)"
    if mevcut_baglanti + 1 + PAYLASIMLI_BAGLANTI > HL_LIMIT["baglanti"]: return False, "IP_BAGLANTI_BUTCESI"
    return True, None


class AkisYoneticisi:
    """Tek ya da çift bağlantı. Tüketici: al() → [(ad, mesaj, alinma_ts, bayat)]; adim(now) → olaylar (kesinti / kapsama)."""

    def __init__(self, url, coinler, cift=False, baglan=WSClient.connect, saat=time.time, kaynak=kaynak_kontrol,
                 kuyruk=KUYRUK, bayat_sn=BAYAT_SN, geri=None, baglanti_ayar=None, bbo_taze_sn=BBO_TAZE_SN, mono=None,
                 giden_dk=GIDEN_DK, arka_baglanti=False):
        self.url, self.coinler, self.baglan, self.saat, self.bayat_sn = url, list(coinler), baglan, saat, bayat_sn
        self.mono = mono or (time.monotonic if saat is time.time else saat)
        self.kova = JetonKovasi(giden_dk, mono=self.mono)          # tüm bağlantılarda ORTAK giden bütçe
        self.bbo_taze_sn = bbo_taze_sn
        self.q = queue.Queue(maxsize=kuyruk); self.ayar = baglanti_ayar or {}
        self.adlar = ["A"]; self.cift_engel = None
        if cift:
            ok, neden = kaynak(mevcut_baglanti=1)
            if ok: self.adlar.append("B")
            else: self.cift_engel = neden
        self.b = {}; self.geri = {ad: (geri() if geri else GeriCekilme()) for ad in self.adlar}
        self.sonraki = {ad: 0.0 for ad in self.adlar}; self.birlestir = AkisBirlestirici("A")
        self.kapsama = {c: False for c in self.coinler}; self.kesintiler = deque(maxlen=500)
        self.say = dict(eski_nesil=0, bayat=0, baglanti_denemesi=0, kapsama_kaybi=0, threadler_acik_kaldi=0)
        self.gecikme = deque(maxlen=2000)
        self.acilan={}
        self.havuz=ThreadPoolExecutor(max_workers=2,thread_name_prefix="ws-ac") if arka_baglanti else None

    # -- bağlantı bakımı
    def _ac(self, ad, now):
        g = self.geri[ad]; g.deneme(now); self.say["baglanti_denemesi"] += 1
        b = Baglanti(ad, self.url, self.coinler, self.q, baglan=self.baglan, saat=self.saat, mono=self.mono, kova=self.kova,
                     **self.ayar)
        if self.havuz is not None:
            self.acilan[ad]=(b,self.havuz.submit(b.ac))
        else:
            try:
                self.b[ad]=b.ac()
            except Exception as e:
                self._acma_hatasi(ad,b,e,now)

    def _acma_hatasi(self,ad,b,e,now):
        b.hata=e
        b.kapat(0.5)
        self.kesintiler.append(dict(ts=self.saat(),ad=ad,nesil=b.nesil,sinif=hata_sinifi(e)))
        self.sonraki[ad]=now+self.geri[ad].sonraki(now)

    def adim(self, now=None):
        """Ölü bağlantıyı kapatır, geri çekilmeyle yeniden açar; coin kapsamasını günceller. Dönüş: olay listesi.
        now: MONOTONİK zaman (verilmezse self.mono()); kesinti kayıtlarının ts alanı duvar saatidir."""
        if now is None: now = self.mono()
        olay = []
        for ad,(pending,future) in list(self.acilan.items()):
            if not future.done():continue
            del self.acilan[ad]
            try:
                self.b[ad]=future.result()
                olay.append(("baglanti_acildi",ad,pending.nesil))
            except Exception as e:
                self._acma_hatasi(ad,pending,e,now)
        for ad in self.adlar:
            b = self.b.get(ad)
            if b is not None:
                ok, neden = b.saglik(now)
                if not ok:
                    kapandi = b.kapat(1.0)
                    if not kapandi: self.say["threadler_acik_kaldi"] += 1
                    self.kesintiler.append(dict(ts=self.saat(), ad=ad, nesil=b.nesil, sinif=neden, threadler_kapandi=kapandi))
                    olay.append(("baglanti_kapandi", ad, neden))
                    g = self.geri[ad]; g.kapandi(now - b.acilis, b.say["alinan"] > 0)
                    self.b.pop(ad); self.sonraki[ad] = now + g.sonraki(now)
            if ad not in self.b and ad not in self.acilan and now >= self.sonraki[ad]:
                self._ac(ad, now)
                if ad in self.b: olay.append(("baglanti_acildi", ad, self.b[ad].nesil))
        for c in self.coinler:
            k = any(b.kapsar(c, now, self.bbo_taze_sn)[0] for b in self.b.values())
            if self.kapsama[c] and not k: self.say["kapsama_kaybi"] += 1; olay.append(("kesinti", c, self.coin_neden(c, now)))
            elif not self.kapsama[c] and k: olay.append(("kapsama", c, None))
            self.kapsama[c] = k
        return olay

    def coin_neden(self, c, now=None):
        if now is None: now = self.mono()
        n = [b.kapsar(c, now, self.bbo_taze_sn)[1] for b in self.b.values()]
        return "BAGLANTI_YOK" if not n else ",".join(sorted(set(x for x in n if x)))

    def karar(self, coin):
        """Fail closed: kapsama yoksa yeni karar WAIT."""
        return "OK" if self.kapsama.get(coin) else "WAIT"

    # -- tüketim
    def al(self, timeout=0.5, en_cok=500):
        out = []
        try:
            item = self.q.get(timeout=timeout)
        except queue.Empty:
            return out
        for index in range(en_cok):
            nesil, ad, m, t = item
            b = self.b.get(ad)
            if b is None or b.nesil != nesil: self.say["eski_nesil"] += 1
            else:
                g = self.saat() - t; self.gecikme.append(g); bayat = g > self.bayat_sn
                if bayat: self.say["bayat"] += 1
                # A stale BBO cannot reserve the event timestamp ahead of a fresh A/B copy.
                m2 = m if bayat and m.get("channel")=="bbo" else self.birlestir.kabul(ad, m)
                if m2 is not None: out.append((ad, m2, t, bayat))
            if index+1 >= en_cok: break
            try: item = self.q.get_nowait()
            except queue.Empty: break
        return out

    def kapat(self):
        if self.havuz is not None:
            for b,future in self.acilan.values():
                future.add_done_callback(lambda _future,link=b: link.kapat())
            self.havuz.shutdown(wait=False,cancel_futures=True)
            self.acilan.clear()
        return {ad: b.kapat() for ad, b in list(self.b.items())}

    def ozet(self, now=None):
        if now is None: now = self.mono()
        g = sorted(self.gecikme)
        p = (lambda q: round(1000 * g[min(len(g) - 1, int(q * len(g)))], 1)) if g else (lambda q: None)
        return dict(mod="cift" if len(self.adlar) == 2 else "tek", cift_engel=self.cift_engel,
                    baglantilar={ad: b.ozet(now) for ad, b in self.b.items()}, kapsama=dict(self.kapsama),
                    kuyruk=self.q.qsize(), kuyruk_gecikme_ms=dict(p50=p(0.5), p95=p(0.95), p99=p(0.99)),
                    birlestirme=dict(self.birlestir.say), son_kesintiler=list(self.kesintiler)[-20:], **self.say,
                    giden_reddedilen=self.kova.reddedilen, saat="monotonik" if self.mono is time.monotonic else "enjekte",
                    hl_limit=HL_LIMIT)
