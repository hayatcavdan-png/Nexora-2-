# 7.4 Kripton Indicator Intelligence — araştırma raporu

Tek YouTube kaynağı: `@kriptongezegeni`. Yalnızca Scalping grubu, yalnızca PAPER (1 / 3 / 5 dk sabit vade). Kâr garantisi yoktur; aşağıdaki her sayı karne dosyasından (`backend/nexora/veri/scalp_karne.json`) ya da katalog dosyasından (`backend/nexora/veri/kripton_katalog.json`) gelir. Tablolar: `kripton_raporu.md`.

## Kısa sonuç

- Kanalın videolarından çıkarılan **24 stratejinin hiçbiri** 1, 3 veya 5 dk sabit vadede başa başı (%54,05, ödeme %85) geçemedi: 72 hücrenin 72'si onaysız. En iyiler ortalamaya dönüş kurallarıdır (RSI 30/70, RSI + Stokastik RSI, Bollinger + RSI + Stokastik RSI, WaveTrend) ve testte yaklaşık %52'de kalır.
- Kanalın trend dönüşü sinyalleri kısa vadede **%50'nin altında** çalışıyor (fiyat 1–5 dk içinde geri dönme eğiliminde). Robot bu yüzden elenen olayların **tersini** de sınadı. Kombinasyon finalistlerinin 30'unun 30'u ters olaydır.
- Robotun geliştirdiği 30 kombinasyon finalistinden **onaylı 0**, canlıda gölgede ölçülen 28, elenen 2. Bazı finalistler testte başa başın üstünde görünse de (ör. 5 dk "Ters Supertrend + Squeeze + HalfTrend" testte %62,04, Wilson alt sınırı %58,70, 835 işlem) doğrulama döneminde başa başı geçemedikleri için onay almadı. Kural önceden yazıldı ve sonuca göre değiştirilmedi.
- Kanalın başarı iddiaları (%83, %90, %95, %99, %100, "6 yılda tek hatalı") 19 coin × 365 günlük bağımsız veride **doğrulanamadı**.
- Bu yüzden aktif PAPER hesap işlem açmıyor. Kripton stratejileri ve kombinasyonlar gölgede ölçülüyor; bir hücre karnede onay ve canlı gölgede ≥ 100 işlemlik teyit alırsa fırsat motoru onu kendiliğinden sıralamaya katar.

## Talimat maddeleri

| # | Madde | Ne yapıldı | Kanıt |
|---|---|---|---|
| 1 | Kanalın erişilebilir bütün videolarını katalogla | Kanal 1.079 video gösteriyor. Herkese açık yüklenenler, shorts, oynatma listeleri, RSS ve kanal içi arama sayfalarından **774 video** kataloglandı (geri kalanı herkese açık sayfalarda listelenmiyor; YouTube Data API anahtarı kullanılmadı). | `kripton_katalog.json` → `ozet` |
| 2 | Scalping / TradingView / al-sat / indikatör / otomatik işlem içeriklerini incele | Başlıktan **628 video** ilgili olarak etiketlendi (strateji 400, indikatör 357, sinyal 233, TradingView 109, scalping 55, bot 38; bir video birden çok etiket alabilir). 628'inin de açıklaması ve bölüm başlıkları okundu. **Altyazı alınamadı:** YouTube altyazı ve oynatıcı verisi oturum açmayı gerektiriyor; oturum açma kontrolü aşılmadı. Videoların sözlü ayrıntıları bu yüzden eksik. | 191 açıklamada gösterge adı, 76'sında "İndikatör İsmi" satırı |
| 3 | Göstergelerin adı, parametresi, kaynak kodu erişimi, giriş/çıkış koşulu | **70 gösterge adı** sınıflandırıldı: 17 eklendi, 15 zaten vardı, 8 eşdeğer, 24 eklenmedi (nedeniyle), 4 elendi (yeniden çizer / geleceği görür), 1 kanalın ücretli sistemi (erişilmedi), 1 grup herkese açık aramada bulunamadı. Her biri için TradingView herkese açık sayfasındaki erişim türü (açık kaynak / korumalı / davetle), yazar ve tarih kaydedildi. Bulunan bütün sayfalar **açık kaynak**. TradingView'ın kod servisi oturum açmamış kullanıcıya kaynak vermiyor; bu kısıt aşılmadı. HalfTrend, Chandelier Exit ve Connors RSI yazarın herkese açık GitHub deposundaki Pine koduyla, Sine-Weighted MA ATR sayfadaki Pine örneğiyle satır satır doğrulandı (fark yok). Diğer formüller yayımlanmış tanımlardan yazıldı. Parametreler açıklamada varsa onlar, yoksa göstergenin varsayılanları kullanıldı. Giriş/çıkış koşulları 24 stratejide atom olarak yazıldı. | Uygulama › Kripton İndikatörleri › Videolardaki göstergeler; `kripton_raporu.md` |
| 4 | Ücretsiz ve yasal erişilebilir olanları kütüphaneye ekle | 17 gösterge `nexora/scalp_kripton.py` içine eklendi. Kütüphane 30'dan 47'ye çıktı. Hepsi kapanmış mumla, artımlı hesaplanır. Testli: sonradan gelen mum geçmiş değeri değiştirmez. | `tests/test_scalp_kripton.py` |
| 5 | Tek başına ve kombinasyonla test | 24 olay × 3 vade tek başına. Kombinasyon: olay (ya da tersi) + 1–2 süzgeç, ışın aramasıyla vade başına 717 ikili ve 1.026–1.083 üçlü (yalnızca eğitim verisiyle). Vade başına en iyi 10 finalist. | `kripton_raporu.md` |
| 6 | 1, 3, 5 dk sabit vade | Bütün strateji ve kombinasyonlar üç vadede. Giriş: sinyal mumunun kapanışından sonraki ilk fiyat. Sonuç: vadedeki yön. Ayrıca videolardaki "ters sinyale kadar tut" biçimi (1 / 3 / 5 dk ve 1 saat; komisyonsuz ve %0,1 komisyonlu) ölçüldü. | Strateji kartları |
| 7 | Repaint, geleceği görme, sahte sinyal | Ölçüldü (aşağıda). NEXORA yalnızca kapanmış mum kullanır, üst zaman dilimi verisi kullanmaz. Heikin Ashi yalnızca sinyaldir, işlem fiyatı gerçek fiyattır. | Repaint denetimi kartı |
| 8 | Başarı iddialarını bağımsız veriyle doğrula | 19 coin, Binance USDT-M 1 dk, 2025-12-01 → 2026-11-30. Sonuçlar aşağıda. | `kripton_raporu.md` |
| 9 | Başarılı stratejileri fırsat sıralama motoruna dahil et | 24 Kripton stratejisi ve gölge kombinasyonları her kapanan mumda bütün coinlerde değerlendirilir. Aktif hesap onaylı + teyitli hücreler arasından **en yüksek beklenen değerli** fırsatı seçer. Şu an onaylı hücre 0 olduğu için sıralamaya giren aktif aday yok. | `scalp_master.py` `karar()` |
| 10 | Bütün çiftleri karşılaştır, en güçlü pozitif beklentili fırsatta otomatik PAPER işlem | Aynı motor: 19 coin, EV > 0 ve Risk Koruyucu (işlem başı %0,5, en çok 3 açık, coin başına 1, %3 günlük zarar, korelasyon, kayıp serisi beklemesi). Pozitif beklentisi kanıtlanmış hücre olmadığı için aktif işlem açılmıyor. Gölge hesap her sinyali ölçüyor. | Fırsat Radarı |
| 11 | Her işlemde göstergeleri ve ayarlarını göster | İşlem kartlarında göstergeler ayarlarıyla (ör. "Range Filter (100, 3)", "Stochastic (14, 3, 3)"). | `8_islemde_kullanilan_gostergeler.jpg` |
| 12 | Başarısız göstergeyi ele, başarılı kombinasyonu geliştir | Eğitimde %50'nin altında kalan olay elenir (tersi ayrı aday). Doğrulamada %50'nin altına düşen kombinasyon canlıda hiç hesaplanmaz. Canlıda bozulan hücre karantinaya alınır. Yeni kombinasyon üretimi laboratuvarda yapılır, canlı servis kural üretmez. | `degisiklik_listesi.md` |
| 13 | Ücretli üyelik / indikatör satın alma yok, kapalı kodu aşma yok | Hiçbir şey satın alınmadı. Kanalın VIP / Premium sistemleri kullanılmadı. Korumalı / davetli kod yok. | Gösterge listesi "erişilmedi" |
| 14 | Yalnızca Scalping | Değişiklikler yalnızca Scalping modüllerinde ve Scalping ekranlarında. | `git diff --stat` |
| 15 | Gerçek para yok, yalnızca 1/3/5 dk PAPER | Gerçek emir, borsa anahtarı ve gerçek para kullanılmadı. | — |

## İddia doğrulaması

| Video | Kanalın iddiası | Bağımsız ölçüm |
|---|---|---|
| b4p2xeZ93ZI · EMA 50 + Stokastik RSI + ATR | 100 işlemde 83 başarılı / 17 başarısız (kâr al / zarar kes) | BTC 1 dk, 365 gün, 15.069 sinyal. İsabet kâr hedefine bağlı: K/Z 0,5'te %61,7–64,8 (başa baş %66,7, beklenti negatif), K/Z 1'de ~%50, K/Z 2'de ~%34. 83/100'e ulaşan 100 işlemlik pencere oranı en çok %0,08. Sabit vadede 1 / 3 / 5 dk: %48,92 / %50,21 / %46,68. |
| lJcrS1wDGT8 · Twin Range Filter + Supertrend | 6 yılda tek bir hatalı sinyal | Ters sinyale kadar tut: isabet %37–40. Sabit vade %45,6–48,5. |
| -qHyNBv07sM · Range Filter + WaveTrend | %90 başarı oranı | Ters sinyale kadar tut: isabet %34,7–39,4. Sabit vade %46,1–48,9. |
| hif-t128QV4 · SSL Hybrid + QQE MOD | 1 yıldır hatasız | Ters sinyale kadar tut: isabet ~%36–37. Sabit vade %47,6–49,8. |
| VOYUZy1CEZI · Zero Lag MACD + Williams %R | %99 al sinyali | Sabit vade %47,6–49,3. |
| u3Oyf5dI4VI · Supertrend + Heikin Ashi | %99 | Sabit vade %45,9–49,6. |
| Y0AGpBbDmwc · Ichimoku | %99 | Sabit vade %47,8–49,8. |
| DfYbHi85yIM · Heikin Ashi renk değişimi | %95 başarı | Sabit vade %48,9–50,7. HA fiyatıyla ölçülürse %78,6 görünür, gerçek fiyatla %49,5 (aşağıda). |
| Dc3pc0xDM_0 · Çift RSI | %100 al-sat sinyali | Sabit vade %48,7–50,2. |

Komisyon (%0,1 gidiş-dönüş) eklenince "ters sinyale kadar tut" sonuçlarının neredeyse tamamı negatif. Küçük pozitif istisnalar yalnızca 1 saatte: Sine-Weighted MA ATR + Stokastik RSI + MACD (+%106 toplam yüzde getiri, 335 işlem), Heikin Ashi (+%79), RSI 30/70 (+%67), MACD + EMA 200 (+%3). Bunlar Scalping vadesi değildir ve tek dönemlik ölçümdür.

## Yeniden çizim ve geleceği görme (19 coin, 5 dk, 365 gün)

| Denetim | Grafikte görünen | Canlıda gerçekleşen |
|---|---|---|
| Dip-tepe (pivot 5/5): sinyal pivot mumuna çizilir, ama pivot 5 mum sonra belli olur | %81,6 | %49,5 (207.033 sinyal) |
| Heikin Ashi grafiğinde HA fiyatıyla dolum | %78,6 | %49,5 gerçek fiyatla (474.770 sinyal) |
| Mum kapanmadan görünüp kaybolan sinyal: Heikin Ashi renk dönüşü | — | %23,5 kayboldu (141.326 / 602.412) |
| SMA(yüksek, 10) kesişimi (SSL yön koşulu) | — | %39,1 kayboldu (83.458 / 213.645) |
| EMA 50 kesişimi | — | %36,3 kayboldu (42.321 / 116.587) |

Ayrıca:

- **Düzeltme (Sine-Weighted MA ATR):** ilk sürümde "örnek kod SWMA'yı kapanışa eşitliyor, sinyal üretmez" yazmıştım. Bu yanlıştı: sayfanın biçimlendirilmiş metninde `[i]` italik etiketi sayılıp silindiği için kod `close` gibi görünüyordu; ham kaynakta `close[i]` var. NEXORA'nın formülü yazarın örneğiyle aynı. Yazarın ATR türü seçeneği (normal / sinüs ağırlıklı) ve varsayılan periyotları sayfada yok; NEXORA normal ATR 14 ve SWMA 20 kullanır.
- **Open Close Cross R5**: yazarı herkese açık sayfasında ayrı bir "NoRepaint" sürümü yayımlamış ve geriye dönük sonucun o kadar iyi olmayacağını yazmış. Kullanılmadı.
- `request.security` ile üst zaman dilimi okuyan göstergeler (CM_Ultimate MTF vb.) canlıda yeniden çizer. Eklenmedi.

## Çıkar çatışması

Video açıklamalarında aracı kurum ve borsa ortaklık bağlantıları ile ücretli üyelik / indirim duyuruları var. Kataloğa bu metinler, bağlantılar ve tam açıklama alınmadı; yalnızca başlık, tarih, izlenme, gösterge adları, zaman dilimi ve kısa iddia ifadeleri (en çok 90 karakter) saklandı.

## Sınırlar

- Altyazı ve sözlü anlatım okunamadı. Video içindeki "özel ayar" gibi bilgiler açıklamada yoksa varsayılan ayar kullanıldı. Bu, kanalın stratejisinin tam kopyası olmayabilir.
- 305 video herkese açık sayfalarda listelenmedi.
- 17 göstergenin 4'ü kaynak kodla doğrulandı. Diğerlerinin kodu yazarın herkese açık bir deposunda bulunamadı; formüller yayımlanmış tanımlardan yazıldı, küçük formül farkı olasılığı var.
- Fiyat kaynağı Binance USDT-M. Canlı servis Hyperliquid fiyatıyla ölçer. 1 dk'da sonuçların %5–15'i kaynağa göre değişebilir.
- Canlı gölge verisi yalnızca sunucuya dağıtımdan sonra birikir. 7.4 dağıtılmadı.
