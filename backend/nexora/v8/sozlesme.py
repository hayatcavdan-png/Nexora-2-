"""P0-2: ürün / fiyat / karar / giriş-çıkış / vade / erişilebilirlik / maliyet sözleşmesi (LAB, SHADOW, PAPER için aynı).

Bir sonucun başka bir sonucun kanıtı sayılabilmesi için SÖZLEŞME HASH'leri aynı olmalıdır. Farklı ürünler birbirinin yerine
kullanılmaz: Binance BTCUSDT spot ≠ cbBTC/Jupiter ≠ fiat BTC/USD ≠ Hyperliquid BTC perp ≠ UBTC/USDC köprülü spot. HL bağımsız
pozisyon ≠ cüzdan kopyası. Scalping OHLC açılış/kapanış ≠ BBO orta fiyat ≠ sabit ödemeli ürün (ödeme / iade / void kuralı).
Doğrulanmamış ürün ya da veri: DATA_BLOCKED. Geçmiş replay canlı gölge sayılmaz (kaynak alanı "replay" / "canli").
"""
import hashlib, json
from dataclasses import asdict, dataclass, field, replace

SOZLESME_SURUM = "v8-sozlesme-1"
LAB, SHADOW, PAPER = "LAB", "SHADOW", "PAPER"


@dataclass(frozen=True)
class Sozlesme:
    kod: str
    grup: str                    # scalping / hl / btc
    asama: str                   # LAB / SHADOW / PAPER
    venue: str                   # binance_um / binance_spot / hyperliquid / jupiter / fiat_tbd
    urun: str                    # perp / spot / spot_wrapped / spot_bridged / fixed_expiry_binary / wallet_copy
    sembol: str
    fiyat: str                   # ohlc_open_close / bbo_mid / book_vwap / next_bar_open_close / quote_out_amount
    karar: str                   # karar anı kuralı
    giris: str
    cikis: str
    vade: str                    # vade ya da tutma kuralı
    odeme: str = ""              # sabit ödeme / iade / void (yalnız ikili ürün)
    maliyet: tuple = ()          # (("taker_pct", 0.045), ...) — doğrulanmadıysa varsayım
    maliyet_dogrulandi: bool = False
    urun_dogrulandi: bool = False
    veri_dogrulandi: bool = False
    kaynak: str = "canli"        # canli / replay / lab
    not_: str = ""
    ek: tuple = field(default=())

    def hash(self):
        d = {k: v for k, v in asdict(self).items() if k != "not_"}
        return hashlib.sha256(json.dumps(d, sort_keys=True, ensure_ascii=False, default=list).encode()).hexdigest()[:16]

    def durum(self):
        """Bu sözleşmeyle üretilen sonuç ekonomik kanıt sayılabilir mi?"""
        eksik = [a for a, ok in (("ürün", self.urun_dogrulandi), ("veri", self.veri_dogrulandi),
                                 ("maliyet", self.maliyet_dogrulandi)) if not ok]
        return ("DATA_BLOCKED", "doğrulanmadı: " + ", ".join(eksik)) if eksik else ("OK", None)

    def sozluk(self):
        d = asdict(self); d["hash"] = self.hash(); d["durum"], d["durum_neden"] = self.durum(); d["arsiv"] = self.kod in ARSIV; return d


_ALANLAR = ("venue", "urun", "sembol", "fiyat", "karar", "giris", "cikis", "vade", "odeme", "maliyet", "kaynak")


def farklar(a, b):
    """Kanıt aktarımını bozan alan farkları (aşama adı farkı sayılmaz)."""
    return [k for k in _ALANLAR if getattr(a, k) != getattr(b, k)]


def kanit_aktarilir_mi(kaynak, hedef):
    """kaynak sonucunun hedef için kanıt sayılması: aynı alanlar + hedef doğrulanmış."""
    f = farklar(kaynak, hedef)
    if f: return False, "sözleşme farklı: " + ", ".join(f)
    d, n = hedef.durum()
    if d != "OK": return False, n
    return True, None


def _m(**k):
    return tuple(sorted(k.items()))


# ------------------------------------------------------------------------------------------------ bilinen sözleşmeler
SC_LAB_BINANCE = Sozlesme(
    "SC_LAB_BINANCE_UM_OHLC", "scalping", LAB, "binance_um", "perp", "20 coin USDT-M", "ohlc_open_close",
    "1/3/5 dk mum kapanışı", "karar anında başlayan 1 dk mumun AÇILIŞI", "vadenin son 1 dk mumunun KAPANIŞI", "60/180/300 sn",
    "sabit ödeme 0,85 varsayımı; iade = açılış = kapanış", _m(odeme=0.85), False, False, True, "lab",
    "Binance arşivi; Pocket Option benzeri ürünün gerçek fiyat/ödeme kuralı değildir")
SC_SHADOW_HL_BBO = Sozlesme(
    "SC_SHADOW_HL_BBO_MID", "scalping", SHADOW, "hyperliquid", "perp", "HL perp (likit coinler)", "bbo_mid",
    "1/3/5 dk mum kapanışı (HL işlem akışı)", "karar sonrası ilk BBO orta fiyatı (≤ 10 sn, aksi void/iade)",
    "vadede geçerli son BBO orta fiyatı (≤ 30 sn bayat, kesinti → void)", "giriş + 60/180/300 sn",
    "ödeme SCALP_ODEME (vars. 0,85); eşit fiyat iade; doğrulanamayan vade iade", _m(odeme="SCALP_ODEME"), False, False, False,
    "canli", "BBO ölçümü; sabit ödemeli ürünün gerçek kotası değildir")
HL_LAB_BAGIMSIZ = Sozlesme(
    "HL_LAB_BINANCE_UM_15M_1H", "hl", LAB, "binance_um", "perp", "20 coin USDT-M", "next_bar_open_close",
    "saat başı (15 dk mum kapanışı)", "sonraki 1 dk açılış", "1 saat sonra kapanış", "1 saat pozisyon (uzun/kısa/nakit)", "",
    _m(gidis_donus_pct=0.13), False, False, True, "lab", "Binance; Hyperliquid değil; funding yok")
HL_SHADOW_KOPYA = Sozlesme(
    "HL_SHADOW_WALLET_COPY_FILTER", "hl", SHADOW, "hyperliquid", "wallet_copy", "kaynak cüzdan fill'leri", "bbo_mid",
    "kaynak cüzdan sıfırdan pozisyon açtığında (düzensiz)", "gördüğümüz andaki allMids + 100 $ defter VWAP",
    "kaynak kapattığında allMids / defter", "düzensiz (≤ 7 gün)", "", _m(ucret_taraf_pct=0.065, taker_pct=0.045, fonlama="saatlik"),
    False, True, False, "canli", "kopya süzgeci sorusu; bağımsız pozisyon sonucu DEĞİLDİR")
HL_PAPER_KOPYA = Sozlesme(
    "HL_PAPER_WALLET_COPY", "hl", PAPER, "hyperliquid", "wallet_copy", "kadro 'kopya' cüzdanları", "book_vwap",
    "sinyal işlendiğinde", "defter VWAP (boyut ≤ kotalanan) yoksa orta + %0,02", "defter / orta + kayma; tasfiye eşiği",
    "kaynak kapatana dek", "", _m(taker_pct=0.045, kayma_pct=0.02, fonlama="saatlik (yoksa bilinmiyor)"), False, True, False,
    "canli", "teminat %5 × 3x; kaldıraç kopyalanmaz")
BTC_LAB_BINANCE = Sozlesme(
    "BTC_LAB_BINANCE_SPOT_BTCUSDT", "btc", LAB, "binance_spot", "spot", "BTCUSDT", "next_bar_open_close",
    "4 saat / gün mum kapanışı", "sonraki mumun açılışı", "sonraki mumun kapanışı", "1 mum", "", _m(gidis_donus_pct=0.20),
    False, False, True, "lab", "iki yön (kısa dahil) — spot ürününde açık kısa yok; PAPER ile eşdeğer değil")
BTC_SHADOW_BINANCE = Sozlesme(
    "BTC_SHADOW_BINANCE_SPOT_BTCUSDT", "btc", SHADOW, "binance_spot", "spot", "BTCUSDT", "next_bar_open_close",
    "mum kapanışı (yalnız karar anında kaydedilen; geriye dönük kayıt gölge sayılmaz)", "sonraki mumun açılışı",
    "sonraki mumun kapanışı", "1 mum", "", _m(gidis_donus_pct=0.20), False, False, False, "canli")
BTC_PAPER_CBBTC = Sozlesme(
    "BTC_PAPER_CBBTC_JUPITER", "btc", PAPER, "jupiter", "spot_wrapped", "cbBTC/USDC (Solana)", "quote_out_amount",
    "BTC trend / öngörü motoru kararı", "Jupiter kotası", "Jupiter kotası", "motor kuralı (uzun / nakit)", "",
    _m(ag_ucreti_usd="CFG.net_fee_usd"), False, True, False, "canli", "yalnız uzun/nakit; kısa yok")
BTC_HEDEF_FIAT = Sozlesme(
    "BTC_TARGET_FIAT_BTCUSD", "btc", LAB, "fiat_tbd", "spot", "BTC/USD", "tbd", "tbd", "tbd", "tbd", "tbd", "", (),
    False, False, False, "lab", "yetkili ücretsiz kaynak yok → DATA_BLOCKED; UBTC/USDC yerine kullanılmaz")
HL_ARASTIRMA_PERP = Sozlesme(
    "HL_RESEARCH_NATIVE_PERP_DOT_V06", "hl", LAB, "hyperliquid", "perp", "ETH/SOL/BTC perp", "ohlc_open_close",
    "takvim UTC bar kapanışı", "h bar sonrası referans", "h bar kapanışı", "tahmin ufku (vade değil)", "", (), False, True, False,
    "lab", "Dot V06 araştırması; ham arşiv bu repoda yok")

HEPSI = {s.kod: s for s in (SC_LAB_BINANCE, SC_SHADOW_HL_BBO, HL_LAB_BAGIMSIZ, HL_SHADOW_KOPYA, HL_PAPER_KOPYA, BTC_LAB_BINANCE,
                            BTC_SHADOW_BINANCE, BTC_PAPER_CBBTC, BTC_HEDEF_FIAT, HL_ARASTIRMA_PERP)}
LAB_SOZLESMESI = dict(scalping=SC_LAB_BINANCE, hl=HL_LAB_BAGIMSIZ, btc=BTC_LAB_BINANCE)
GOLGE_SOZLESMESI = dict(scalping=SC_SHADOW_HL_BBO, hl=HL_SHADOW_KOPYA, btc=BTC_SHADOW_BINANCE)


# Scalping sabit ödemeli ürün (Pocket Option benzeri) kullanıcı onayıyla ARŞİVDE: yeni v8 Scalping motoru HL perp PAPER sözleşmesini
# (nexora.v8.scalp_urun: SC_LAB_HL_PERP / SC_SHADOW_HL_PERP / SC_PAPER_HL_PERP) kullanır. Arşiv sözleşmeleri silinmez (geçmiş kanıt kimliği).
ARSIV = frozenset((SC_LAB_BINANCE.kod, SC_SHADOW_HL_BBO.kod))


def kaydet(*sozlesmeler):
    """Başka modülde tanımlanan sözleşmeyi ortak listeye ekler (ekranda görünür)."""
    for s in sozlesmeler: HEPSI[s.kod] = s


def sc_golge(odeme):
    """Scalping gölge sözleşmesi, gerçek ödeme oranıyla (ödeme değişirse hash ve kanıt sayacı değişir)."""
    return replace(SC_SHADOW_HL_BBO, maliyet=_m(odeme=round(float(odeme), 6)))


def ozet():
    return [s.sozluk() for s in HEPSI.values()]
