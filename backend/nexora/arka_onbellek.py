"""TURBO V6: bounded stale-while-revalidate cache. API-compatible with 7.x.
One daemon worker and at most four queued refreshes; no cross-key data reuse.
Invalidation discards in-flight results, and a failed refresh keeps the last good value.
"""
import queue
import threading
import time
from collections import OrderedDict

_KAYIT = OrderedDict()
_KILIT = threading.Lock()
_KUYRUK = queue.Queue(maxsize=4)
_MAX_KEYS = 48
_ISCI = None


def _dongu():
    while True:
        anahtar, k, fn, olay = _KUYRUK.get()
        try:
            with _KILIT:
                gecerli = _KAYIT.get(anahtar) is k
            if not gecerli:
                continue
            try:
                v = fn()
                with _KILIT:
                    if _KAYIT.get(anahtar) is k:
                        k.update(deger=v, ts=time.time(), hata=None, calisiyor=False)
            except Exception as e:
                with _KILIT:
                    if _KAYIT.get(anahtar) is k:
                        k.update(hata=f"{type(e).__name__}: {e}"[:200], calisiyor=False)
        finally:
            olay.set()
            _KUYRUK.task_done()


def al(anahtar, sure, fn, bekle=8.0, now=None):
    global _ISCI
    now = time.time() if now is None else now
    with _KILIT:
        k = _KAYIT.get(anahtar)
        if k is None:
            if len(_KAYIT) >= _MAX_KEYS:
                eski = next((x for x, r in _KAYIT.items() if not r['calisiyor']), None)
                if eski is None:
                    return None, None, 'onbellek kapasitesi dolu'
                del _KAYIT[eski]
            k = dict(deger=None, ts=None, hata=None, calisiyor=False, olay=None)
            _KAYIT[anahtar] = k
        _KAYIT.move_to_end(anahtar)
        taze = k['ts'] is not None and now - k['ts'] < sure
        if not taze and not k['calisiyor']:
            olay = threading.Event()
            try:
                _KUYRUK.put_nowait((anahtar, k, fn, olay))
            except queue.Full:
                pass
            else:
                k.update(calisiyor=True, olay=olay)
                if _ISCI is None or not _ISCI.is_alive():
                    _ISCI = threading.Thread(target=_dongu, daemon=True, name='nexora-onbellek-v6')
                    _ISCI.start()
        ilk = k['deger'] is None
        olay = k['olay'] if k['calisiyor'] else None
    # A refresh can request another cache entry; the single worker cannot wait for itself.
    if ilk and olay is not None and threading.current_thread() is not _ISCI:
        olay.wait(bekle)
    with _KILIT:
        if _KAYIT.get(anahtar) is not k:
            return None, None, None
        return k['deger'], k['ts'], k['hata']


def isit(anahtar, fn):
    al(anahtar, 0, fn, bekle=0)


def temizle():
    with _KILIT:
        _KAYIT.clear()


def sil(kosul):
    with _KILIT:
        for k in [k for k in _KAYIT if kosul(k)]:
            del _KAYIT[k]
