"""Token sembolleri (5.26.1): uygulama 'FLOAT' gibi okunur adlar göstersin diye. Jupiter'den toplu alınır ve
sembol_onbellek.json'da kalıcı tutulur (sembol değişmez). Bulunamayanlar 1 saatte bir yeniden denenir."""
from .dosya import json_oku, metin_oku, bayt_oku
import json, os, threading, time

DOSYA = "sembol_onbellek.json"
_KILIT = threading.Lock()
_BELLEK = None
_DENENDI = {}


def _yukle():
    global _BELLEK
    if _BELLEK is None:
        try: _BELLEK = json_oku(DOSYA)
        except (OSError, ValueError): _BELLEK = {}
    return _BELLEK


_ARKA = {"is": None}


def _getir(eksik, toplu, now):
    try: gelen = toplu(eksik) or {}
    except Exception: gelen = {}
    with _KILIT:
        b = _yukle()
        for m in eksik:
            _DENENDI[m] = now
            s = ((gelen.get(m) or {}).get("symbol") or "").strip()
            if s: b[m] = s[:12]
        try:
            with open(DOSYA + ".tmp", "w") as f: json.dump(b, f)
            os.replace(DOSYA + ".tmp", DOSYA)
        except OSError:
            pass


def bul(mints, toplu=None, now=None, arkaplan=False):
    """{mint: sembol}. toplu(mints) -> {mint: ham bilgi} (token_bilgi.toplu). Hata olursa eldekini döner.
    arkaplan=True (sunucu istekleri, 5.37.3): eksikler ağdan AYRI iş parçacığında sorulur, yanıt beklemeden önbellekteki
    döner. Önceden her /portfoy, /islemler ve /komuta isteği yeni token'lar için Jupiter'i bekliyordu; ağ yavaşken telefonun
    zaman aşımı doluyor ve uygulama 'sunucuya bağlanılamadı' diyordu."""
    now = now or time.time()
    with _KILIT:
        b = _yukle()
        eksik = [m for m in dict.fromkeys(mints) if m and m not in b and now - _DENENDI.get(m, float("-inf")) > 3600][:100]
        if eksik and arkaplan:
            for m in eksik: _DENENDI[m] = now                  # aynı token için art arda iş başlatılmasın
            if _ARKA["is"] is None or not _ARKA["is"].is_alive():
                _ARKA["is"] = threading.Thread(target=_getir, args=(eksik, toplu, now), daemon=True, name="sembol")
                if toplu is not None: _ARKA["is"].start()
            else:
                for m in eksik: _DENENDI.pop(m, None)        # bir iş zaten çalışıyor: sonraki istekte yeniden denenir
            sonuc = {m: b[m] for m in mints if m in b}
            return sonuc
    if eksik and toplu is not None:
        _getir(eksik, toplu, now)
    with _KILIT:
        b = _yukle()
        return {m: b[m] for m in mints if m in b}


def ekle(satirlar, toplu=None, arkaplan=False):
    """Her satıra (token alanı olan) 'sembol' ekler."""
    s = bul([r.get("token") for r in satirlar], toplu, arkaplan=arkaplan)
    for r in satirlar: r["sembol"] = s.get(r.get("token"), "")
    return satirlar
