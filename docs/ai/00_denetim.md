# Aşama 00: Güncel NEXORA denetimi

Tarih: 05.12.2026 · Dal: `nexora-ai-merkezi` (taban `main` 318164c, 8.0.1) · Kapsam: Hyperliquid, BTC, Scalping, ortak indikatör havuzu.

Bu rapor yalnızca denetlenen gerçek durumu yazar. Ölçülemeyen bir şey "bilinmiyor" diye geçer.

## 1. Özet

- **Sağlam taban:** üç grubun motorları PAPER / gölge olarak çalışıyor. Gerçek emir yolu kapalı. Laboratuvar yöntemi kurulu: yalnız eğitimle seçim, Holm düzeltmesi, dokunulmamış test, aylık kararlılık. 950 test geçiyor.
- **Asıl boşluk vade kapsamı.** Direktifin istediği 27 motordan (3 grup × 9 vade) bugün yalnız 3'ü gölgede ölçülüyor: Scalping 1, 3 ve 5 dk. Laboratuvarda sınanmış 2 hücre daha var (Hyperliquid 15 dk, BTC 240 dk), ikisi de elendi. Kalan 22 motor için ne laboratuvar ne canlı kod var.
- **Gruplar arası portföy riski denetlenmiyor.** Her grubun kendi sanal hesabı ve kuralları var. Aynı varlıkta aynı yönlü riskin gruplar arasında birikmesini izleyen bir katman yok.
- **Bir hata bulundu ve bu dalda düzeltildi** (bölüm 6, B1): havuz gölge ölçümünün sayacı.
- **Ölçülemeyen:** üretim sunucusunun gerçek kapasitesi (CPU, RAM, disk). Bu oturum sunucuya bağlanamıyor.

## 2. Mevcut motorlar ve servisler

`deploy/` altında 20 systemd birimi var: 9'u sürekli servis, 11'i zamanlayıcıyla çalışan iş.

| Grup | Motor / servis | Ne yapar | Vade | Durum |
|---|---|---|---|---|
| Hyperliquid | `nexora-hl` (`hl_takip.py`) | Cüzdan keşfi, Trader DNA, kadro, gölge kopya, PAPER kopya hesabı (100 $, kaldıraç 3, en çok 5 pozisyon) | trader'ın işlemine bağlı | PAPER |
| Hyperliquid | `nexora-scalphavuz` | Scalper gölge havuzu (7.2) | trader'a bağlı | gölge |
| Hyperliquid | `nexora-havuz` (HL kısmı) | Kopya sinyallerinde havuz süzgeci ölçümü | 15 dk mum → kopya sonucu | gölge (8.0.1) |
| BTC | `nexora-btc` (`btc_ongoru`) | Saatlik Gemini yön tahmini; YZ alım yapmaz, yalnız ölçülür | 60 dk | gölge |
| BTC | `nexora-btc-trend` | Günlük SMA100 trend kuralı | 1 gün | PAPER |
| BTC | `nexora-btc-v2` + sınama | Günlük rejim motoru v2 | 1 gün | PAPER |
| BTC | `nexora-havuz` (BTC kısmı) | Havuz kararı | 240 dk, 1 gün | gölge |
| Scalping | `nexora-scalp` (`scalp_takip.py`) | Master Robot: 10 uzman, Kripton, havuz stratejileri; aktif ve gölge hesap; sabit vade, ödeme 0,85 | 1, 3, 5 dk | gölge (aktif hesap onaysız işlem açmaz) |
| Scalping | Pocket Robot ölçümü (`scalp_robot.py`) | ×2,3 katlama (martingale) kuralının ölçümü | 5 sn, 1 dk | **arşivde** (7.3): yeni oturum açmaz |
| Ortak | İndikatör Havuzu | 124 kart, 121 yön adayı; eğitimle seçilen 100'ü havuzda | — | laboratuvar + gölge |

Kapsam dışı (dokunulmaz): Solana kopya motoru (`tracker.py`, `nexora-takip`), EVM (`nexora-bnb`, `nexora-base`), üyelik, güvenlik, yönlendirici, bildirim.

## 3. 27 motor hedefine göre vade kapsamı

İşaretler:
- **G** = canlı gölge
- **L** = yalnız laboratuvarda sınandı
- **—** = yok

| Vade | Hyperliquid | BTC | Scalping |
|---|---|---|---|
| 1 dk | — | — | G (havuz, 10 uzman) |
| 3 dk | — | — | G |
| 5 dk | — | — | G |
| 15 dk | L (havuz 15 dk → 1 saat, elendi) | — | — |
| 30 dk | — | — | — |
| 60 dk | — | G (Gemini, yalnız ölçüm) | — |
| 120 dk | — | — | — |
| 180 dk | — | — | — |
| 240 dk | — | L + G (havuz, elendi; yalnız ölçüm) | — |

- BTC'nin kanıtlanmış motorları günlük vadede çalışıyor. Günlük vade 9 vadenin dışında; korunacak.
- Hyperliquid'in kopya motoru vadeye bağlı değil; trader'ın işlemini izliyor.

## 4. Veri

### Bu ortamda hazır olan veri

- **Binance USDT-M 1 dk mum:** 20 coin × 365 gün (2025-12-01 → 2026-11-30). Alıcı hacmi (`vb`) var; Kümülatif Hacim Deltası buradan hesaplanabilir.
- **BTCUSDT spot 4 saat ve günlük:** 2017-08 → 2026-11.

### Ücretsiz ve erişilebilir kaynaklar (bu oturumda yoklandı)

| Kaynak | İçerik | Durum |
|---|---|---|
| `data.binance.vision` futures `metrics` | 5 dk Open Interest, büyük trader long/short oranı, alıcı/satıcı hacim oranı | erişilebilir |
| `data.binance.vision` `fundingRate` | 8 saatlik funding | erişilebilir |
| `data.binance.vision` `bookDepth` | Emir defteri derinlik anlık görüntüsü (yüzde bantları) | erişilebilir; BTC için ≈ 0,5 MB / gün |
| `data.binance.vision` `aggTrades` | İşlem akışı | erişilebilir ama ağır (BTC ≈ 26 MB / gün) |
| `data.binance.vision` spot `klines` | BTC 2017'den bu yana 15 dk ve üstü | erişilebilir |
| `api.hyperliquid.xyz` | Mum, funding geçmişi, anlık Open Interest | erişilebilir |
| `data.binance.vision` `liquidationSnapshot` | Likidasyon | **yok** (404); ücretsiz geçmiş likidasyon verisi bulunamadı |
| `api.binance.com`, `fapi.binance.com` | Canlı API | bu ortamda kapalı; üretim sunucusunda açık (BTC motoru kullanıyor) |

### Hyperliquid kısıtı

- Hyperliquid API bir istekte en çok 5000 mum verir. 1 dk vadede bu yalnız ≈ 3,5 gün eder.
- Bu yüzden Hyperliquid motorlarının fiyat geçmişi Binance vekil verisiyle eğitilir. Funding Hyperliquid'in kendi geçmişinden alınır.
- Laboratuvar ile canlı arasındaki fiyat kaynağı farkı her raporda sınır olarak yazılır.

## 5. Kaynaklar

| Ortam | CPU | RAM | Disk | Not |
|---|---|---|---|---|
| Bu laboratuvar ortamı | 4 | 16 GB | ≈ 44 GB boş | Ağır eğitim burada |
| Üretim sunucusu (`nexora-2`) | bilinmiyor | bilinmiyor | bilinmiyor | `TASIMA.md` en az 1 CPU / 1 GB diyor. Gerçek değer için sahibin `nproc; free -h; df -h /; uptime` çıktısı gerekir |

Sonuç: üretimde yalnız hafif çıkarım (karar) çalışır. Eğitim ve optimizasyon laboratuvarda yapılır. 27 motor tek bir hafif servis içinde, ortak mum ve gösterge hesabıyla çalışır.

## 6. Bulgular

| No | Bulgu | Önem | Durum |
|---|---|---|---|
| B1 | Havuz gölge kaydı (`havuz_golge.karar_kaydi`) okunan gösterge sayısını havuzdaki 100 yerine 121 adayın hepsinden sayıyordu. Sunucuda `okunan: 120` görüldü. Karar zaten havuz üzerinden veriliyordu; yön ve olasılık etkilenmedi | orta (yanlış gösterim) | **Düzeltildi.** Kayıt artık yalnız havuzu sayar. Rapor eski kayıtları da havuza göre sayar; veritabanı değişmez. Test eklendi |
| B2 | Sunucudaki ilk raporda Hyperliquid kopya süzgecinde `sinyal 0`, `geriye_donuk 0` görüldü. 45 günlük geriye dönük işaretleme ya çalışmadı ya da bu aralıkta kopya sinyali yok | bilinmiyor | Açık: `journalctl -u nexora-havuz` çıktısı gerekiyor |
| B3 | Gruplar arası portföy riski yok: Hyperliquid PAPER, Scalping ve BTC hesapları ayrı. Aynı varlıkta aynı yönlü birikim denetlenmiyor | yüksek (yeni motorlar eklenince) | Aşama 16: Global Risk Guardian |
| B4 | Martingale (×2,3 katlama) yalnız arşivdeki Pocket Robot ölçümünde var; 7.3'ten beri yeni oturum açmıyor | bilgi | Korunur. Yeni motorlarda martingale ve kayıptan sonra tutar artırma kod düzeyinde yasaklanacak |
| B5 | `btc_ongoru` harici Gemini'ye bağlı | bilgi | Anahtar yoksa kapalı kalıyor; harici YZ çalışmadan da sistem sürüyor. Yeni motorlar harici YZ'ye bağlanmayacak |
| B6 | Scalping'de 15–240 dk için sabit vadeli ürünün ödeme oranı doğrulanmadı | yüksek (yanlış varsayım riski) | Bu vadeler ödeme oranı varsayılmadan, maliyetli yönlü PAPER strateji olarak ayrı muhasebeleştirilecek |
| B7 | Önceki "NEXORA 8.0 Autonomous Indicator Intelligence Master Directive" belgesi bu oturuma ulaşmadı; teslim listesi bilinmiyor | orta | Bu dalda yeni direktifin 9 dosyası ve aşama raporları üretilecek. Önceki listenin sahipten istenmesi gerekiyor |
| B8 | Dot, ChatGPT ve Codex'e programatik erişim yok | bilgi | Aşama 19'da görevler JSON / Markdown dosyalarıyla aktarılacak |
| B9 | Ücretsiz geçmiş likidasyon verisi yok | orta | Likidasyon özelliği yalnız canlıda (Hyperliquid) toplanacak; laboratuvarda kullanılamaz |
| B10 | Makine öğrenmesi paketleri kurulu değil (scikit-learn, LightGBM, Optuna, SciPy yok; numpy 2.5.3 ve pandas 3.0.5 var) | bilgi | Aşama 02'de değerlendirilecek. Yalnız laboratuvara, sürüm sabitlenerek kurulacak; üretim sunucusuna eklenmeyecek |

## 7. Korunanlar

- Hyperliquid kopya, DNA ve gölge sistemleri.
- BTC trend, rejim v2 ve öngörü motorları.
- Scalping Master Robot.
- İndikatör Havuzu 8.0.1.

Yeni motorlar bunların **yerine geçmez**. Paralel ve ayrı veritabanlı gölge sistemler olarak eklenir.

Bütün yeni motorlar PAPER veya gölge modunda çalışır. Gerçek emir yolu açılmaz.

## 8. Testler

`python -m pytest -q` (backend, 05.12.2026): **951 geçti** (950 + B1 testi), başarısız yok.

## 9. Sonraki aşamalar için kararlar

- **Kavramlar ayrı:** grafik vadesi, tahmin ufku ve işlem vadesi ayrı alanlar. Örneğin Hyperliquid 15 dk grafikle 60 dk ufuk sınanabilir.
- **Ortak gösterge hesabı:** gösterge hesabı coin × vade başına bir kez yapılır; 27 motor aynı önbelleği okur.
- **Yöntem:** laboratuvarda yürüyen pencere (walk-forward), ambargolu çapraz doğrulama, Holm düzeltmesi, blok bootstrap güven aralığı, kalibrasyon ve champion–challenger.
- **Ölçüt:** başarı oranı tek başına ölçüt değildir. Net getiri, beklenen değer, en büyük düşüş ve aylık kararlılık birlikte raporlanır.
- **Hedef sayılar:** 1.000.000 parametre denemesi ve 10.000.000 işlem simülasyonu uzun vadeli araştırma hedefidir. Raporlarda yalnız gerçekten yapılan sayılar yazılır.
