"""Ağır yanıtlar için 'bayatken arka planda tazele' önbelleği (6.0 · 02.12.2026).

Sorun: /kopya-ozet ve /cuzdanlar her istekte tam raporu yeniden hesaplıyordu; büyük defterde bu, telefonun 25 sn'lik
zaman aşımını aşıyor ve cüzdan ekranı "0 cüzdan / zaman aşımı" gösteriyordu.
Çözüm: değer bir kez hesaplanır; süresi dolunca istek ESKİ değeri hemen alır, yenisi ayrı iş parçacığında hesaplanır.
İlk hesap 'bekle' saniyeden uzun sürerse istek None alır (uygulama "hazırlanıyor" der ve sonra yeniden sorar);
hesap arka planda sürer. Hata olursa son iyi değer korunur ve hata metni saklanır."""
import threading, time

_KAYIT, _KILIT = {}, threading.Lock()


def _hesapla(anahtar, fn):
    try:
        v = fn()
        with _KILIT:
            _KAYIT[anahtar].update(deger=v, ts=time.time(), hata=None, calisiyor=False)
    except Exception as e:                      # son iyi değer korunur
        with _KILIT:
            _KAYIT[anahtar].update(hata=f"{type(e).__name__}: {e}"[:200], calisiyor=False)


def al(anahtar, sure, fn, bekle=8.0, now=None):
    """Dönüş: (değer ya da None, ts ya da None, hata ya da None). now yalnızca test içindir."""
    now = now or time.time()
    with _KILIT:
        k = _KAYIT.setdefault(anahtar, dict(deger=None, ts=None, hata=None, calisiyor=False, olay=None))
        taze = k["ts"] is not None and now - k["ts"] < sure
        if not taze and not k["calisiyor"]:
            k["calisiyor"] = True
            olay = threading.Event(); k["olay"] = olay
            def is_():
                try: _hesapla(anahtar, fn)
                finally: olay.set()
            threading.Thread(target=is_, daemon=True, name=f"onbellek-{anahtar}").start()
        ilk = k["deger"] is None
        olay = k["olay"]
    if ilk and olay is not None:
        olay.wait(bekle)
    with _KILIT:
        k = _KAYIT[anahtar]
        return k["deger"], k["ts"], k["hata"]


def isit(anahtar, fn):
    """Sunucu açılışında arka planda ilk hesabı başlatır (ilk istek beklemesin)."""
    al(anahtar, 0, fn, bekle=0)


def temizle():
    with _KILIT: _KAYIT.clear()


def sil(kosul):
    """kosul(anahtar) doğru olan kayıtları siler (kontrol komutundan sonra bayat değer gösterilmesin)."""
    with _KILIT:
        for k in [k for k in _KAYIT if kosul(k) and not _KAYIT[k]["calisiyor"]]: del _KAYIT[k]
