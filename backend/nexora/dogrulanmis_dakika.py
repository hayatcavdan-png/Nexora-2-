"""V27 E2: kapalı UTC dakika toplama adaptörü (ResearchFeed girişi) + UTC gece yarısı sürekliliği.

KAPSAM: SYNTHETIC_REPLAY_ONLY. Canlı, doğrulanmış toplayıcı bu depoda yok; bu modül üretime BAĞLANMADI.
coverage_ok / taker_complete yalnız KANITLA true olur:
  - tek akış + tek nesil, abonelik onaylı (trades + bbo) ve [t, t+60s+2s] penceresini KESİNTİSİZ kapsayan kapsama kaydı
  - pencere içinde kopma/yeniden bağlanma yok, aynı akışın başka nesli yok
  - saat güvenilir (kayıt pencereyi kapsar, |sapma| <= 500 ms), olay alımdan ileri değil
  - geç olay yok (alım - olay <= 2 s ve alım <= t+62 s), en az bir taker trade, t..t+2 s içinde bir BBO
  - dakika kapalı (now >= t+62 s) ve son tarihten önce (now < t+120 s); kapanmış dakikaya geç olay → sonraki dakika reddedilir
Hiçbir koşulda paper/emir/finansal onay yok. Model, PIN, eşikler ve 27 profil bu modülde kullanılmaz/değişmez.
"""
import math
from collections import Counter

from nexora.indicator_bbo import ASSETS, ResearchFeed

DAKIKA_MS = 60_000
GUN_MS = 86_400_000
TOLERANS_MS = 2_000          # ResearchFeed sözleşmesiyle aynı: quote penceresi ve kapanış t+62 s
SON_TARIH_MS = 120_000       # ResearchFeed: now < t+120 s
SAAT_SAPMA_MS = 500
MAX_TRADE = 20_000
MAX_ACIK_DAKIKA = 8          # açık kova sınırı (çöp/gelecek zamanlı olaylar bellek büyütemez)
KANALLAR = frozenset({"trades", "bbo"})
KAPSAM = "SYNTHETIC_REPLAY_ONLY"


def _tam(*v):
    return all(type(x) is int for x in v)


def _pozitif(x):
    x = float(x)
    if not math.isfinite(x) or x <= 0:
        raise ValueError("pozitif sonlu sayı gerekli")
    return x


def _bos_kova():
    return dict(trades={}, quote=None, akislar=set(), gec=False, sapma=False, celiski=False)


class KapaliDakikaAdaptoru:
    """Tek varlık için olay + kanıt kayıtlarından kapalı dakika satırı üretir. kapat() → (satır | None, nedenler)."""

    def __init__(self, asset):
        if asset not in ASSETS:
            raise ValueError("ASSET_UNSUPPORTED")
        self.asset = asset
        self.kapsamalar, self.saatler, self.kopmalar = [], [], []
        self.dakikalar = {}
        self.son_kapanan = None
        self.iptaller = []
        self.sayac = Counter()
        self._nesil_no = {}
        self._onceki_iptal = False
        self._tasma = False

    # ---- kanıt kayıtları
    def kapsama(self, bas, son, *, akis, nesil, kanallar):
        if not _tam(bas, son) or son < bas:
            raise ValueError("kapsama aralığı")
        self.kapsamalar.append((bas, son, akis, nesil, frozenset(kanallar)))

    def saat(self, bas, son, *, ok, sapma_ms):
        if not _tam(bas, son, sapma_ms) or son < bas:
            raise ValueError("saat aralığı")
        self.saatler.append((bas, son, ok is True, sapma_ms))

    def kopma(self, ms, *, akis):
        if not _tam(ms):
            raise ValueError("kopma zamanı")
        self.kopmalar.append((ms, akis))

    # ---- olaylar
    def _kova(self, olay, alim, akis, nesil):
        if not _tam(olay, alim):
            raise ValueError("zaman tamsayı ms olmalı")
        t = olay // DAKIKA_MS * DAKIKA_MS
        if self.son_kapanan is not None and t <= self.son_kapanan:
            kayit = dict(minute_start_utc_ms=t, reason="LATE_AFTER_CLOSE")
            if kayit not in self.iptaller:
                self.iptaller.append(kayit)
            self._onceki_iptal = True
            self.sayac["LATE_AFTER_CLOSE"] += 1
            return None
        if t not in self.dakikalar and len(self.dakikalar) >= MAX_ACIK_DAKIKA:
            self._tasma = True
            self.sayac["BUCKET_OVERFLOW"] += 1
            return None
        k = self.dakikalar.setdefault(t, _bos_kova())
        k["akislar"].add((akis, nesil))
        if alim < olay:
            k["sapma"] = True
        elif alim - olay > TOLERANS_MS or alim > t + DAKIKA_MS + TOLERANS_MS:
            k["gec"] = True
        return k

    def trade(self, olay_ms, alim_ms, *, tid, side, px, sz, akis, nesil):
        if type(tid) is not int or tid < 0 or side not in ("A", "B"):
            raise ValueError("geçersiz trade")
        _pozitif(px)
        sz = _pozitif(sz)
        k = self._kova(olay_ms, alim_ms, akis, nesil)
        if k is None:
            return
        if tid in k["trades"]:
            self.sayac["DUPLICATE_TRADE"] += 1
            if k["trades"][tid] != (side, sz):
                k["celiski"] = True                                    # aynı kimlik, farklı içerik → kanıtsız
            return
        if len(k["trades"]) >= MAX_TRADE:
            k["gec"] = True
            self.sayac["TRADE_LIMIT"] += 1
            return
        k["trades"][tid] = (side, sz)

    def quote(self, olay_ms, alim_ms, bid, ask, bid_sz, ask_sz, *, akis, nesil):
        bid, ask, bid_sz, ask_sz = _pozitif(bid), _pozitif(ask), _pozitif(bid_sz), _pozitif(ask_sz)
        if bid > ask:
            raise ValueError("çapraz kitap")
        k = self._kova(olay_ms, alim_ms, akis, nesil)
        if k is None or olay_ms % DAKIKA_MS > TOLERANS_MS:
            return
        q = (olay_ms, alim_ms, bid, ask, bid_sz, ask_sz)
        if k["quote"] is None or q[:2] < k["quote"][:2]:
            k["quote"] = q

    # ---- kanıt denetimi
    def _kanit_nedenleri(self, t, kaynak):
        bas, son = t, t + DAKIKA_MS + TOLERANS_MS
        neden = []
        if kaynak is None or not any(b <= bas and s >= son and (a, n) == kaynak and KANALLAR <= kn
                                     for b, s, a, n, kn in self.kapsamalar):
            neden.append("COVERAGE_GAP")
        if kaynak is not None:
            akis = kaynak[0]
            baska_nesil = any(a == akis and n != kaynak[1] and b <= son and s >= bas for b, s, a, n, _ in self.kapsamalar)
            if baska_nesil or any(a == akis and bas <= ms <= son for ms, a in self.kopmalar):
                neden.append("RECONNECT")
        ortusen = [x for x in self.saatler if x[0] <= son and x[1] >= bas]
        kapsayan = any(b <= bas and s >= son and ok and abs(sp) <= SAAT_SAPMA_MS for b, s, ok, sp in ortusen)
        if not kapsayan or any(not ok or abs(sp) > SAAT_SAPMA_MS for _, _, ok, sp in ortusen):
            neden.append("CLOCK_UNTRUSTED")
        return neden

    def _kova_nedenleri(self, k):
        neden = []
        if len(k["akislar"]) > 1:
            neden.append("DUAL_STREAM")
        if k["gec"]:
            neden.append("LATE_EVENT")
        if k["sapma"]:
            neden.append("CLOCK_SKEW")
        if k["celiski"]:
            neden.append("CONFLICTING_TRADE")
        if not k["trades"]:
            neden.append("TAKER_MISSING")
        if k["quote"] is None:
            neden.append("QUOTE_MISSING")
        return neden

    def kapat(self, t, *, now_ms):
        if not _tam(t, now_ms) or t % DAKIKA_MS:
            raise ValueError("dakika başlangıcı tamsayı ms ve dakika sınırında olmalı")
        if self.son_kapanan is not None and t <= self.son_kapanan:
            return None, ["NON_MONOTONIC"]
        if now_ms < t + DAKIKA_MS + TOLERANS_MS:
            return None, ["OPEN_CANDLE"]                               # dakika tüketilmez; daha sonra kapatılabilir
        k = self.dakikalar.pop(t, None) or _bos_kova()
        for eski in [x for x in self.dakikalar if x < t]:
            del self.dakikalar[eski]                                     # kapatılmadan geçilen dakikalar atılır
        self.son_kapanan = t
        neden = []
        if now_ms >= t + SON_TARIH_MS:
            neden.append("FINALIZATION_DEADLINE")
        if self._onceki_iptal:
            neden.append("PREVIOUS_MINUTE_INVALIDATED")
            self._onceki_iptal = False
        if self._tasma:
            neden.append("BUCKET_OVERFLOW")
            self._tasma = False
        kaynak = next(iter(k["akislar"])) if len(k["akislar"]) == 1 else None
        neden += self._kova_nedenleri(k) + self._kanit_nedenleri(t, kaynak)
        if neden:
            self.sayac.update(neden)
            return None, neden
        return self._satir(t, now_ms, k, kaynak), []

    def _satir(self, t, now_ms, k, kaynak):
        g = self._nesil_no.setdefault(kaynak, len(self._nesil_no) + 1)
        qe, qr, bid, ask, bs, as_ = k["quote"]
        alis = math.fsum(sz for s, sz in k["trades"].values() if s == "B")
        satis = math.fsum(sz for s, sz in k["trades"].values() if s == "A")
        self.sayac["EMITTED"] += 1
        return dict(asset=self.asset, minute_start_utc_ms=t, quote_event_ms=qe, quote_receive_ms=qr,
                    finalized_receive_ms=now_ms, generation=g, coverage_ok=True, taker_complete=True,
                    venue="hyperliquid", product="native_perpetual", best_bid=bid, best_ask=ask, top_bid_qty=bs,
                    top_ask_qty=as_, taker_buy_qty=alis, taker_sell_qty=satis, taker_count=float(len(k["trades"])),
                    paper_enabled=False, orders_enabled=False, financial_approval=False, decision="WAIT",
                    evidence=dict(kapsam=KAPSAM, live_validated=False, akis=kaynak[0], nesil=kaynak[1],
                                  pencere_ms=[t, t + DAKIKA_MS + TOLERANS_MS]))


def gozlem_reddi(row):
    """V28: gözlem / geçici örnek (NEXORA_OBSERVATION biçimi) mum DEĞİLDİR. provisional=true, canonical_ohlcv=false ya da
    girişte true onay/paper/emir bayrağı taşıyan satır reddedilir (ResearchFeed bu alanlara bakmaz). Alanı olmayan V27 adaptör
    satırı etkilenmez. Dönüş: None (engel yok) ya da neden kodu."""
    if not isinstance(row, dict):
        return None
    if row.get("provisional") is True or row.get("canonical_ohlcv") is False:
        return "OBSERVATION_NOT_CANDLE"
    if any(row.get(k) is True for k in ("financial_approval", "paper_enabled", "orders_enabled")):
        return "OBSERVATION_NOT_CANDLE"
    return None


class GeceYarisiSurekliFeed(ResearchFeed):
    """ResearchFeed'in süreklilik anahtarı (t-60000, gün, nesil) UTC 00:00'da tamponu sıfırlar (BULGU-V26-BBO).
    Burada YALNIZ aynı nesilde bir önceki dakikadan gelen, gece yarısını geçen satır için gün alanı taşınır:
    doğrulanmış ardışık mumlar korunur; boşluk, nesil değişimi veya sözleşme ihlali yine ısınmaya döndürür.
    indicator_bbo ve model değiştirilmez."""

    def push(self, row, *, now_ms):
        neden = gozlem_reddi(row)
        if neden is not None:                       # V28: gözlem örneği tamponu sıfırlar; mum/onay sayılmaz
            a = row.get("asset")
            if a in self.buffers: self.buffers[a].clear()
            return dict(decision="WAIT", paper_enabled=False, orders_enabled=False, financial_approval=False,
                        features=None, profiles={}, reason=neden)
        if isinstance(row, dict):
            a, t, gen = row.get("asset"), row.get("minute_start_utc_ms"), row.get("generation")
            eski = self.last.get(a)
            if eski is not None and _tam(t, gen) and eski[0] == t - DAKIKA_MS and eski[2] == gen and eski[1] != t // GUN_MS:
                self.last[a] = (eski[0], t // GUN_MS, gen)
        return super().push(row, now_ms=now_ms)
