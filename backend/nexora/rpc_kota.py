"""Merkezi Helius RPC kota yöneticisi (CONNECTION 05).

Sorun (04 raporu): 22 saatte 110 HTTP 429. Her HeliusClient kendi başına yeniden deniyordu; aynı anahtarı
kullanan iş parçacıkları (WebSocket sinyali, yoklama, kesinlik, token güvenliği) ve ayrı süreçler (tarama
betikleri, sunucu) birbirinden habersizdi. Bir 429'dan sonra diğerleri istek göndermeye devam ediyordu.

Bu modül:
- Jeton kovası (saniyede `rps`, kapasite `kapasite`). İstekler kovadan jeton alır.
- Öncelik sınıfları: canli > normal > arka > tarama. Her sınıf kovada kendine ayrılmış payın altına inemez;
  jeton azsa sınıfın bekleme üst sınırı kadar hızını ayarlar (yoklama 146 cüzdanı ~rps hızında tarar),
  sınırı aşacaksa `KotaBekliyor` alır (kuyruk birikmez).
- 429 sonrası ORTAK soğuma: Retry-After (varsa) ya da üstel geri çekilme + jitter. Soğuma bitene kadar
  hiçbir öncelik istek göndermez (canlı da dahil: sağlayıcı zaten reddeder).
- İsteğe bağlı paylaşımlı durum dosyası (fcntl kilidi): aynı makinedeki süreçler aynı kotayı paylaşır.
Ağ isteği yapmaz; yalnızca izin verir/bekletir. Zaman kaynağı ve uyku enjekte edilebilir (testler için).
"""
import json, os, random, threading, time

ONCELIKLER = ("canli", "normal", "arka", "tarama")
# Kovada her sınıfın dokunamayacağı pay (kapasite oranı): düşük öncelik bu payın altına inemez.
REZERV = {"canli": 0.0, "normal": 0.1, "arka": 0.3, "tarama": 0.5}
BEKLE_SN = {"canli": 3.0, "normal": 2.0, "arka": 2.0, "tarama": 5.0}   # jeton beklemesi üst sınırı
SOGUMA_TABAN_SN = 2.0
SOGUMA_UST_SN = 60.0
_ALANLAR = ("jeton", "son", "soguma_bitis", "ardisik_429")


class KotaBekliyor(RuntimeError):
    """Kota/soğuma nedeniyle istek gönderilmedi (ağ hatası değil, cüzdan hatası sayılmaz)."""
    rpc_code = None
    kota = True

    def __init__(self, mesaj, bekle_sn=0.0):
        super().__init__(mesaj)
        self.bekle_sn = bekle_sn


class KotaYoneticisi:
    def __init__(self, rps=8.0, kapasite=None, durum_dosyasi=None, saat=time.time, uyu=time.sleep,
                 canli_bekle_sn=3.0, rastgele=random.random, bekle_sn=None):
        if rps <= 0: raise ValueError("rps pozitif olmalı")
        self.rps = float(rps)
        self.kapasite = float(kapasite if kapasite is not None else max(1.0, rps))
        self.dosya, self.saat, self.uyu = durum_dosyasi, saat, uyu
        self.rastgele = rastgele
        self.bekle_sn = dict(BEKLE_SN, **(bekle_sn or {}))
        self.bekle_sn["canli"] = canli_bekle_sn
        self._kilit = threading.Lock()
        self._durum = self._yeni()
        self.sayac = {k: 0 for k in ("izin", "red_kota", "red_soguma", "bekleme", "http_429")}
        self.sinif_sayac = {o: 0 for o in ONCELIKLER}

    def _yeni(self):
        return dict(jeton=self.kapasite, son=self.saat(), soguma_bitis=0.0, ardisik_429=0)

    # --- durum (süreç içi ya da dosyada paylaşımlı) ---------------------------------------------
    def _islem(self, fn):
        with self._kilit:
            if not self.dosya:
                return fn(self._durum)
            import fcntl
            # 05.2: kilit ayrı dosyada; durum geçici dosya + fsync + os.replace ile ATOMİK yazılır (yazım ortasında
            # çökme/elektrik kesintisi yarım JSON bırakmaz, 429 soğuması kaybolmaz)
            kfd = os.open(self.dosya + ".kilit", os.O_RDWR | os.O_CREAT, 0o600)
            try:
                fcntl.flock(kfd, fcntl.LOCK_EX)
                try:
                    with open(self.dosya, "rb") as f: ham = f.read(4096)
                except FileNotFoundError:
                    ham = b""
                try:
                    d = json.loads(ham.decode()) if ham else self._yeni()
                    if not isinstance(d, dict) or not all(k in d for k in _ALANLAR): raise ValueError
                except ValueError:
                    d = self._yeni()                          # bozuk durum: güvenli varsayılan (tam kova değil, soğuma yok)
                sonuc = fn(d)
                gecici = f"{self.dosya}.{os.getpid()}.tmp"
                fd = os.open(gecici, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                try:
                    os.write(fd, json.dumps(d).encode()); os.fsync(fd)
                finally:
                    os.close(fd)
                os.replace(gecici, self.dosya)
                return sonuc
            finally:
                os.close(kfd)                                 # flock dosya kapanınca bırakılır

    def _doldur(self, d, simdi):
        if simdi < float(d["son"]):                           # saat geri gitti (ör. yeniden başlatma/NTP): jeton üretme,
            d["son"] = simdi                                  # referansı düzelt (gelecekteki 'son' dolumu saatlerce kilitlemesin)
        gecen = simdi - float(d["son"])
        d["jeton"] = min(self.kapasite, max(0.0, float(d["jeton"])) + gecen * self.rps)
        d["son"] = simdi
        if float(d["soguma_bitis"]) > simdi + SOGUMA_UST_SN:  # bozuk/ileri saatli kayıt: soğuma en çok üst sınır kadar sürer
            d["soguma_bitis"] = simdi + SOGUMA_UST_SN

    # --- dış arayüz ------------------------------------------------------------------------------
    def al(self, oncelik="normal"):
        """İzin verir ya da KotaBekliyor yükseltir. Jeton beklemesi sınıfın üst sınırına kadar; 429 soğumasını
        yalnızca canlı öncelik (kısa süre) bekler, diğerleri hemen vazgeçer (soğumada istek yığılmaz)."""
        if oncelik not in ONCELIKLER: oncelik = "normal"
        bitis = self.saat() + self.bekle_sn[oncelik]
        while True:
            simdi = self.saat()

            def dene(d):
                self._doldur(d, simdi)
                if simdi < float(d["soguma_bitis"]):
                    return ("soguma", float(d["soguma_bitis"]) - simdi)
                taban = REZERV[oncelik] * self.kapasite
                if d["jeton"] - 1.0 >= taban - 1e-9:
                    d["jeton"] -= 1.0
                    return ("izin", 0.0)
                return ("kota", (taban + 1.0 - d["jeton"]) / self.rps)

            durum, bekle = self._islem(dene)
            if durum == "izin":
                self.sayac["izin"] += 1; self.sinif_sayac[oncelik] += 1
                return True
            if simdi + bekle > bitis or (durum == "soguma" and oncelik != "canli"):
                self.sayac["red_" + durum] += 1
                raise KotaBekliyor(f"RPC kota beklemesi ({durum}, {oncelik})", bekle)
            self.sayac["bekleme"] += 1
            self.uyu(bekle + 0.001)

    def basarili(self):
        def f(d): d["ardisik_429"] = 0
        self._islem(f)

    def hiz_siniri(self, retry_after=None):
        """429 alındı: herkes için ortak soğuma. Soğuma süresini (sn) döndürür."""
        self.sayac["http_429"] += 1
        simdi = self.saat()

        def f(d):
            d["ardisik_429"] = int(d["ardisik_429"]) + 1
            ust = min(SOGUMA_UST_SN, SOGUMA_TABAN_SN * (2 ** (d["ardisik_429"] - 1)))
            sure = ust * (0.5 + 0.5 * self.rastgele())          # jitter: süreçler aynı anda yeniden denemez
            ra = _retry_after_sn(retry_after, simdi)
            if ra is not None: sure = max(sure, min(ra, SOGUMA_UST_SN))
            d["soguma_bitis"] = max(float(d["soguma_bitis"]), simdi + sure)
            d["jeton"] = 0.0                                      # soğuma sonrası yavaş başlangıç
            return sure
        return self._islem(f)

    def ozet(self):
        d = self._islem(lambda d: dict(d))
        return dict(rps=self.rps, kapasite=self.kapasite,
                    soguma_kalan_sn=round(max(0.0, float(d["soguma_bitis"]) - self.saat()), 3),
                    ardisik_429=int(d["ardisik_429"]), sayac=dict(self.sayac), sinif=dict(self.sinif_sayac))


def _retry_after_sn(deger, simdi):
    if deger is None: return None
    try:
        v = float(deger)
    except (TypeError, ValueError):
        try:                                                  # HTTP-date biçimi
            from email.utils import parsedate_to_datetime
            v = parsedate_to_datetime(str(deger)).timestamp() - simdi
        except (TypeError, ValueError, IndexError):
            return None
    return max(0.0, v)


def ortamdan(varsayilan_dosya=None):
    """RPC_KOTA_RPS (varsayılan 8; sağlayıcı planı doğrulanmadı, ayarlanabilir) ve RPC_KOTA_DOSYA (süreçler arası ve
    yeniden başlatmalar arası paylaşım). RPC_KOTA_DOSYA tanımsızsa varsayilan_dosya; boş dize: yalnız bellekte."""
    v = os.getenv("RPC_KOTA_DOSYA")
    dosya = varsayilan_dosya if v is None else (v or None)
    return KotaYoneticisi(rps=float(os.getenv("RPC_KOTA_RPS", "8")), durum_dosyasi=dosya)
