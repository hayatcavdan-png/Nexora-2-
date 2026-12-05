# NEXORA 2.0

Solana akıllı cüzdan kopyalama araştırması. **Yalnızca paper (sanal) işlem; gerçek işlem kodu yok.**

## Telefonda (Termux) çalıştırma

```
cd ~/nexora_build/nexora_2
./nexora kur       # bir kez: Helius, sunucu ve (isteğe bağlı) Jupiter anahtarları
./nexora baslat    # sunucu + canlı takip arka planda; çökerse kendiliğinden yeniden başlar
./nexora durum     # çalışıyor mu, son günlük satırları
./nexora log takip # canlı günlük (çıkmak: CTRL+C); 'sunucu' da olur
./nexora durdur
```

Anahtarlar `~/.nexora_env` dosyasında, yalnızca sizin okuyabileceğiniz izinle durur; depoya girmez.

## Araçlar (backend klasöründe)

| Komut | Ne yapar |
|---|---|
| `python cuzdan_tarama.py` | Cüzdanları etkinliğe göre ayırır (pasif, bot, aday) |
| `python cuzdan_analiz.py` | Adayların gerçekleşmiş kârlılığı; `wallets_onerilen.txt` |
| `python takip_kaybi.py` | Kopyaladığımız işlemlerde kaynağa göre giriş/çıkış kaybı |
| `python gunluk_rapor.py` | Günlük paper raporu |
| `python golge_rapor.py` | Reddedilen alımlara girseydik ne olurdu |
| `python zarar_kesme.py` | Kopyalanan pozisyonlarda %10/20/30/50 zararda satsaydık ne olurdu |
| `python token_filtre.py` | Token yaşı, likidite, organik skor ve sahip payına göre sonuçlar |
| `python cuzdan_kesif.py` | Kaynakların aldığı token'ları onlardan önce alan yeni aday cüzdanlar (~100 Helius kredisi) |
| `python yz_veri.py` | N17: etiketli veri kalitesi, temel çizgiler, CSV |
| `python yz_model.py` | N18: seçim modeli (≥500 etiket); avantaj yoksa bunu söyler |
| `python yz_model.py onem` | N17: özellik önemlerinin haftalık izlemesi (gece sınamasının kayıtlarından; kayma uyarısı) |
| `python hl_takip.py kesif` | Hyperliquid: aday havuzu → Trader DNA → kadro → takip listesi (`dna W`, `kadro`, `sosyal` ayrıntı) |
| `python scalp_takip.py rapor` | Scalping AI Master Robot (PAPER, 7.3): backtest karnesi (onaylı hücre / toplam, simüle işlem sayısı) ve aktif / gölge hesapların strateji × vade sayaçları (kazanma, berabere, geçersiz, K/Z). 7.1 motoru ve Pocket Robot arşivde, yeni işlem açmaz. Ayrıntı: `docs/v73/`. 7.4: Kripton Gezegeni göstergeleri ve kombinasyonları (`python3 scalp_lab_kripton.py …` laboratuvarı yeniden üretir; numpy ve 1 dk mum arşivi gerekir), ayrıntı `docs/v74/` |
| `python scalp_havuz_takip.py rapor` | Scalper gölge havuzu (PAPER, 7.2): son keşifte incelenen/uygun/elenen trader'lar ve elenme nedenleri; gölgedeki cüzdanların DNA'sı ve sanal kopya sonucu (bizim getiri, kaynağın getirisi, kopya verimi, gecikme). `kesif` keşfi hemen çalıştırır (≈ 2 saat) |
| `python havuz_takip.py rapor` | İndikatör Havuzu (PAPER, 8.0.1: en iyi 100 gösterge): BTC 4 saat / günlük havuz kararlarının gölge sonucu ve Hyperliquid kopya süzgeci ölçümü (havuzla aynı / ters yöndeki kopyaların sonucu). Servis: `nexora-havuz` (`HAVUZ=0` kapatır). Laboratuvar: `python3 havuz_lab.py uret|btc|egit …` (numpy ve mum arşivi gerekir; sunucuda çalışmaz). Ayrıntı: `docs/v80/` |
| `python -m nexora.btc_v2 sina` | BTC rejim v2'nin örneklem dışı sınaması (SMA100 ve BTC'yi tutmakla kıyas) |
| `./nexora yedek` | Veritabanı ve cüzdan listelerinin yedeği (geri yükleme: `python yedek.py --geri DOSYA`) |

## Uygulama

GitHub Actions her gönderimde APK derler (Actions → en üstteki derleme → Artifacts → nexora-apk).

## Sunucuya taşıma (N13)
Telefon kapalıyken de çalışması için: [deploy/TASIMA.md](deploy/TASIMA.md)

## Yapay zekâ seçim hattı (N16–N21)
Ana yol haritasından bağımsız: [docs/YZ_yol_haritasi.md](docs/YZ_yol_haritasi.md)

## Yazı tipi
Logo yazısı: Orbitron (Matt McInerney), SIL Open Font License 1.1. Derleme sırasında Google Fonts deposundan indirilir.
