"""V27 E3: Hyperliquid funding olaylarını pozisyonla eşleştirme + net PnL (Decimal, saf fonksiyonlar, IO yok).

Kurallar (asla sıfır varsayılmaz):
  - Funding saatliktir; pozisyonun ödeme yaptığı saatler: saat başı h, giris_ms <= h < cikis_ms.
  - Kaynak kanıtı yoksa (None / tür EXCHANGE_FUNDING_HISTORY değil) veya olay listesi None → FUNDING_UNKNOWN.
  - Beklenen her saat için tam bir olay gerekir; eksik saat → FUNDING_UNKNOWN (boş liste 0 SAYILMAZ).
  - Aynı (varlık, saat) için birebir aynı olay tekrar ise bir kez sayılır; farklı oran/fiyat → FUNDING_UNKNOWN.
  - Olay alanları: asset, time_ms (int, saat başı), oracle_px (>0), rate (str/Decimal; float reddedilir);
    isteğe bağlı szi (imzalı pozisyon büyüklüğü, ±miktar ile birebir) ve usdc (borsanın ödediği tutar, 1e-6 tolerans).
  - İşaret: nakit = Σ -yön·miktar·oracle·rate (muhasebe.funding_nakit) → pozitif oranda LONG öder, SHORT alır.
GERCEK_KAYNAK_BAGLI = False: depoda gerçek funding geçmişi kaynağı yoktur; net PnL "doğrulanmış" sayılmaz.
Eski muhasebe verisi ve muhasebe.py değiştirilmez.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable, Optional

from .muhasebe import MuhasebeHatasi, _yon, dec, funding_nakit, hl_pnl, pozitif

SAAT_MS = 3_600_000
TUTAR_TOLERANS = Decimal("0.000001")
KAYNAK_TURU = "EXCHANGE_FUNDING_HISTORY"
GERCEK_KAYNAK_BAGLI = False


@dataclass(frozen=True)
class FundingSonuc:
    durum: str                       # FUNDING_MATCHED | FUNDING_UNKNOWN
    neden: Optional[str]
    nakit: Optional[Decimal]
    yon: str
    miktar: Decimal
    beklenen: tuple
    eksik: tuple = ()
    tekrar: int = 0
    yok_sayilan: int = 0
    kaynak_dogrulanmis: bool = False


@dataclass(frozen=True)
class NetPnl:
    durum: str                       # NET_KNOWN | FUNDING_UNKNOWN
    brut: Decimal
    ucret_giris: Decimal
    ucret_cikis: Decimal
    ucret: Decimal
    funding: Optional[Decimal]
    net: Optional[Decimal]
    proxy_funding_haric: Decimal
    net_dogrulandi: bool


def _beklenen_saatler(giris_ms: int, cikis_ms: int) -> tuple:
    ilk = -(-giris_ms // SAAT_MS) * SAAT_MS
    return tuple(range(ilk, cikis_ms, SAAT_MS))


def _olay_coz(o) -> tuple:
    """(asset, time_ms, oracle, rate, szi|None, usdc|None) ya da ValueError/MuhasebeHatasi."""
    a, t = o["asset"], o["time_ms"]
    if not isinstance(a, str) or type(t) is not int or t % SAAT_MS:
        raise ValueError("olay varlığı/zamanı")
    szi = dec(o["szi"]) if o.get("szi") is not None else None
    usdc = dec(o["usdc"]) if o.get("usdc") is not None else None
    return a, t, pozitif(o["oracle_px"], "oracle"), dec(o["rate"]), szi, usdc


def _bilinmiyor(neden, yon, q, beklenen, **ek) -> FundingSonuc:
    return FundingSonuc("FUNDING_UNKNOWN", neden, None, yon, q, beklenen, **ek)


def _olaylari_topla(asset, beklenen, olaylar):
    """Saat → olay; (neden|None, secilen, tekrar, yok_sayilan)."""
    pencere, secilen, tekrar, yok = set(beklenen), {}, 0, 0
    for o in olaylar:
        try:
            a, t, oracle, rate, szi, usdc = _olay_coz(o)
        except (KeyError, TypeError, ValueError, MuhasebeHatasi):
            return "INVALID_EVENT", None, tekrar, yok
        if a != asset or t not in pencere:
            yok += 1
            continue
        anahtar = (oracle, rate, szi, usdc)
        if t in secilen:
            if secilen[t] != anahtar:
                return "CONFLICTING_EVENT", None, tekrar, yok
            tekrar += 1
            continue
        secilen[t] = anahtar
    return None, secilen, tekrar, yok


def funding_eslestir(*, asset: str, yon: str, miktar, giris_ms: int, cikis_ms: int,
                     olaylar: Optional[Iterable], kaynak_kaniti: Optional[dict]) -> FundingSonuc:
    d = _yon(yon)
    q = pozitif(miktar, "miktar")
    if type(giris_ms) is not int or type(cikis_ms) is not int or cikis_ms < giris_ms:
        raise MuhasebeHatasi("giriş/çıkış zamanı tamsayı ms ve giriş <= çıkış olmalı")
    beklenen = _beklenen_saatler(giris_ms, cikis_ms)
    if olaylar is None or not isinstance(kaynak_kaniti, dict) or kaynak_kaniti.get("tur") != KAYNAK_TURU:
        return _bilinmiyor("NO_FUNDING_SOURCE", yon, q, beklenen)
    # Çağıranın beyanı tek başına yetmez: gerçek kaynak bağlı değilken hiçbir sonuç doğrulanmış sayılmaz.
    dogrulanmis = GERCEK_KAYNAK_BAGLI is True and kaynak_kaniti.get("sentetik") is False
    neden, secilen, tekrar, yok = _olaylari_topla(asset, beklenen, olaylar)
    ek = dict(tekrar=tekrar, yok_sayilan=yok, kaynak_dogrulanmis=dogrulanmis)
    if neden:
        return _bilinmiyor(neden, yon, q, beklenen, **ek)
    eksik = tuple(h for h in beklenen if h not in secilen)
    if eksik:
        return _bilinmiyor("MISSING_EVENT", yon, q, beklenen, eksik=eksik, **ek)
    for oracle, rate, szi, usdc in secilen.values():
        if szi is not None and szi != d * q:
            return _bilinmiyor("POSITION_MISMATCH", yon, q, beklenen, **ek)
        if usdc is not None and abs(usdc - funding_nakit(yon, q, [(oracle, rate)])) > TUTAR_TOLERANS:
            return _bilinmiyor("AMOUNT_MISMATCH", yon, q, beklenen, **ek)
    nakit = funding_nakit(yon, q, [(o, r) for o, r, _, _ in (secilen[h] for h in beklenen)])
    return FundingSonuc("FUNDING_MATCHED", None, nakit, yon, q, beklenen, **ek)


def net_pnl(yon: str, nominal, giris_fiyat, cikis_fiyat, ucret_bps_giris, ucret_bps_cikis,
            funding: FundingSonuc) -> NetPnl:
    """Brüt, giriş/çıkış ücreti AYRI, funding. Funding bilinmiyorsa net=None (proxy ayrı alan)."""
    r = hl_pnl(yon, nominal, giris_fiyat, cikis_fiyat, ucret_bps_giris, ucret_bps_cikis, None)
    if funding.yon != yon or funding.miktar != r.miktar:
        raise MuhasebeHatasi("funding eşleşmesi bu pozisyona ait değil (yön/miktar)")
    ucret_giris = dec(nominal) * dec(ucret_bps_giris) / 10000
    ucret_cikis = r.miktar * r.cikis * dec(ucret_bps_cikis) / 10000
    if ucret_giris + ucret_cikis != r.ucret:
        raise MuhasebeHatasi("ücret ayrıştırması toplamla uyuşmuyor")
    if funding.durum != "FUNDING_MATCHED":
        return NetPnl("FUNDING_UNKNOWN", r.brut, ucret_giris, ucret_cikis, r.ucret, None, None,
                      r.proxy_funding_haric, False)
    return NetPnl("NET_KNOWN", r.brut, ucret_giris, ucret_cikis, r.ucret, funding.nakit,
                  r.proxy_funding_haric + funding.nakit, r.proxy_funding_haric, funding.kaynak_dogrulanmis)
