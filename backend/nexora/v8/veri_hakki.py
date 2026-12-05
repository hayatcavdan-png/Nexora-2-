"""27 AI motoru — eğitim verisi KULLANIM HAKKI kapısı.

Kural: kullanım hakkı doğrulanmamış veri eğitimde KULLANILMAZ (dosya erişilebilir olsa bile). Doğrulama kanıtı veri klasörünün
manifestinde (V8_MANIFEST.json) `kullanim_hakki` alanıdır:

    "kullanim_hakki": {"kaynak": "<KAYNAKLAR anahtarı>", "belge": "<klasör içi dosya: lisans/koşul metni>",
                       "belge_sha256": "<sha256>", "onaylayan": "<kişi>", "tarih": "YYYY-MM-DD", "amac": "egitim"}

Belge dosyası klasörde olmalı ve hash'i tutmalı; kaynak kayıtlı olmalı ve kaynağın ürünü profil grubunun ürünüyle AYNI olmalı
(alternatif piyasa aynı ürün gibi gösterilmez: ör. Binance BTCUSDT spot ≠ BTC/USD). Aksi hâlde → DATA_BLOCKED.
"""
import os

from nexora.v8 import manifest as MAN

HAK_SURUM = "v8-veri-hakki-1"
KONTROL_TARIHI = "2026-12-05"

# Bu oturumda yapılan GERÇEK erişim denemeleri (2026-12-05): api.hyperliquid.xyz, data.binance.vision, api.exchange.coinbase.com
# → çıkış vekili HTTP 403 (connect_rejected); hyperliquid.xyz ve hyperliquid.gitbook.io → DNS çözülmedi. Google Drive'da yalnız
# şifreli (.age) NEXORA yedekleri var; Dot ham arşivi (1.576.425 mum / 26.280 fonlama) repoda ve bağlı Drive'da bulunamadı.
KAYNAKLAR = {
    "dot_hl_arsiv": dict(ad="Dot HL 1 dk arşivi (BTC 525.492 / ETH 525.488 / SOL 525.445 mum; 26.280 fonlama)",
                         venue="hyperliquid", urun="perp", gruplar=("hl", "scalping"), dosya_erisimi=False, hak_dogrulandi=False,
                         neden="ham arşiv dosyaları repoda ve bağlı Google Drive'da yok; kullanım hakkı belgesi yok"),
    "hl_info_api": dict(ad="Hyperliquid info API (candleSnapshot, fundingHistory, l2Book)", venue="hyperliquid", urun="perp",
                        gruplar=("hl", "scalping"), dosya_erisimi=False, hak_dogrulandi=False,
                        neden="kullanım koşulları okunamadı (hyperliquid.xyz DNS/vekil engeli); api.hyperliquid.xyz vekil 403"),
    "binance_vision_btcusdt": dict(ad="Binance Vision BTCUSDT spot 1 dk", venue="binance", urun="spot BTCUSDT",
                                   gruplar=(), dosya_erisimi=False, hak_dogrulandi=False, ayni_urun_degil="btc",
                                   neden="BTC grubu ürünü BTC/USD; BTCUSDT spot aynı ürün DEĞİL (yalnız ayrı etiketli araştırma)"),
    "coinbase_btc_usd": dict(ad="Coinbase Exchange BTC-USD spot 1 dk", venue="coinbase", urun="spot BTC-USD", gruplar=("btc",),
                             dosya_erisimi=False, hak_dogrulandi=False,
                             neden="api.exchange.coinbase.com vekil 403; kullanım koşulları doğrulanmadı"),
}


def kaynak_ozeti():
    return dict(surum=HAK_SURUM, kontrol_tarihi=KONTROL_TARIHI,
                kaynaklar={k: dict(v, gruplar=list(v["gruplar"]), egitim_izni=bool(v["hak_dogrulandi"])) for k, v in KAYNAKLAR.items()})


def manifest_hakki(klasor, grup):
    """Veri klasörünün eğitim izni. Dönüş: (izin: bool, neden: str)."""
    m = MAN.oku(klasor)
    if m is None: return False, "manifest yok"
    h = m.get("kullanim_hakki")
    if not isinstance(h, dict): return False, "manifestte kullanim_hakki yok: kullanım hakkı doğrulanmadı (veri kullanılmaz)"
    k = KAYNAKLAR.get(h.get("kaynak"))
    if k is None: return False, f"kayıtsız veri kaynağı: {h.get('kaynak')!r}"
    if grup not in k["gruplar"]:
        return False, f"{h['kaynak']}: ürün ({k['urun']}) {grup} grubunun ürünü değil (alternatif piyasa aynı ürün sayılmaz)"
    for alan in ("belge", "belge_sha256", "onaylayan", "tarih"):
        if not h.get(alan): return False, f"kullanim_hakki.{alan} eksik"
    if h.get("amac") != "egitim": return False, "kullanim_hakki.amac 'egitim' değil"
    yol = os.path.join(klasor, os.path.basename(h["belge"]))
    if not os.path.exists(yol): return False, f"hak belgesi yok: {h['belge']}"
    if MAN.sha256_dosya(yol) != h["belge_sha256"]: return False, "hak belgesi SHA256 tutmuyor"
    return True, f"{h['kaynak']}: belge {h['belge_sha256'][:12]} · {h['onaylayan']} · {h['tarih']}"


def grup_engeli(grup):
    """Repo/oturum durumunda bu grup için gerçek veri engeli (tablo için)."""
    ilgili = [f"{k}: {v['neden']}" for k, v in KAYNAKLAR.items() if grup in v["gruplar"] or v.get("ayni_urun_degil") == grup]
    return "; ".join(ilgili) or "kayıtlı kaynak yok"
