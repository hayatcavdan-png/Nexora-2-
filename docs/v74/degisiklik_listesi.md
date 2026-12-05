# 7.4 Kripton İndikatör Zekâsı: değişiklik listesi

Dal: `scalp-kripton` (taban: `scalp-master`, PR #51) · Uygulama: 7.4.0 (versionCode 95) · Yalnızca Scalping grubu · PAPER (gerçek emir, borsa anahtarı ve gerçek para yok).

**Durum:** 05.12.2026'da sahibin onayıyla `main` dalına birleştirildi (#52). Üretim sunucusuna dağıtılmadı. Solana, BTC, Hyperliquid kopya/DNA, üyelik ve güvenlik kodlarına dokunulmadı; veritabanı sıfırlanmadı, işlem geçmişi silinmedi.

Araştırma ayrıntısı: `arastirma_raporu.md` · laboratuvar sonuçları: `kripton_raporu.md` · bütün hücreler: `strateji_karneleri.md`.

## 1. Sunucu (`backend/`)

| Dosya | Ne değişti |
|---|---|
| `nexora/scalp_kripton.py` (yeni) | Kanalın videolarında geçen 17 gösterge (Heikin Ashi, WaveTrend, Squeeze Momentum, QQE, QQE MOD, Sine-Weighted MA ATR, SSL Channel, SSL Hybrid, Range Filter, Twin Range Filter, Trend Strength Index, Chandelier Exit, HalfTrend, Zero Lag MACD, Connors RSI, EMA 100, RSI 7). Hepsi yalnızca **kapanmış** mumla, artımlı hesaplanır. **Gösterge atomları:** 24 olay (`o:` al/sat anı), 28 yön süzgeci (`d:`), 3 kalite süzgeci (`k:`) ve olayın tersi (`t:`). Kombinasyon kuralı: olay ±1 verir; her yön süzgeci aynı yönü göstermeli, her kalite süzgeci doğru olmalı. Videolardan önceden kayda alınmış 24 strateji (`KRIPTON_STRATEJILER`, kaynak video kimlikleriyle) |
| `nexora/scalp_gosterge.py` | Kütüphane 30 → 47 gösterge. İşlem kaydına yazılan gösterge değerlerine Kripton değerleri ve EMA 100 eklendi |
| `nexora/scalp_strateji.py` | 24 Kripton stratejisi 7.3 uzmanlarıyla aynı arayüzle oy verir (`Kripton · …`). Laboratuvarda seçilen kombinasyonlar (`kk:…`) aynı atom kuralıyla canlıda hesaplanır. AI Master'ın özellik vektörü yalnızca 7.3 uzmanlarına bağlı kaldı (model değişmedi) |
| `nexora/scalp_motor.py` | `CoinMotor(kombolar=…)`: karnedeki gölge kombinasyonları her vadede değerlendirilir; karar kaydına atomlar eklendi |
| `nexora/scalp_master.py` | `karne_kombolari`: karnede `golge` olan kombinasyonlar canlıda gölgede ölçülür, elenenler hiç hesaplanmaz. `onayli_hucreler` kombinasyon hücrelerini de okur. Karantina / izleme değerlendirmesi bütün stratejilere (temel + Kripton + kombinasyon) uygulanır. Risk Koruyucu, kesin vade ve aktif izin kuralları **değişmedi** |
| `scalp_lab_uret.py` | Karar dizisine gösterge atomları kaydedilir (kombinasyon testi için) |
| `scalp_lab_kripton.py` (yeni) | Kripton laboratuvarı: tek gösterge eleme, ışın aramasıyla kombinasyon geliştirme, Holm'lu doğrulama, dokunulmamış test, aylık kararlılık, kanal iddiası sınaması (kâr al / zarar kes ızgarası, "ters sinyale kadar tut" biçimi, komisyonlu), repaint / geleceği görme denetimi. Çıktısı karnenin `kripton` bölümü ve `docs/v74/kripton_raporu.md` |
| `nexora/scalp_ekran.py` | Uygulama yanıtına `kripton` bölümü (kanal, katalog özeti, gösterge kaynakları, strateji karneleri, tek göstergeler, kombinasyonlar, iddia sınaması, repaint). İşlem satırlarında kullanılan göstergelerin **ayarlı adları** (`kullanilan_ad`). Strateji listesine kaynak (`temel` / `kripton` / `kombinasyon`). Sürüm 7.4 |
| `nexora/veri/scalp_karne.json` | Yeniden üretildi (102 hücre, 1.937 coin hücresi, `kripton` bölümü). Onaylı hücre 0 |
| `nexora/veri/kripton_katalog.json` (yeni) | Kanal kataloğunun depoya giren özeti: video kimliği, başlık, tarih, izlenme, geçen gösterge adları, zaman dilimi, kısa iddia ifadeleri. **Tam açıklama metni, bağlantılar ve ortaklık/reklam metni alınmadı** |

### Başarısız göstergeyi eleme, başarılı kombinasyonu geliştirme

1. **Tek gösterge:** eğitim döneminde %50'yi geçemeyen olay elenir. Kısa vadede trend dönüşü sinyallerinin çoğu %50'nin altında kaldığı için elenen olayın **tersi** ayrı aday olarak sınanır (aynı ölçütlerle).
2. **Kombinasyon arama (yalnızca eğitim verisi):** hayatta kalan olaylar ve ters olaylar × yön/kalite süzgeçleri → ikililer → en iyi 40 ikili üçlüye genişletilir. Aynı göstergenin iki parçası birleşmez. Vade başına en iyi 10 finalist (olay başına en çok 3).
3. **Doğrulama:** binom testi, bütün vade × finalistler üzerinden Holm düzeltmesi. **Test:** dokunulmamış dönemde Wilson %95 alt sınırı > başa baş (%54,05), en az 200 işlem. **Aylık kararlılık:** örneklem dışı ayların çoğunda başa baş üstü.
4. **Canlı:** doğrulamada %50'nin altına düşen finalist elenir ve canlıda hesaplanmaz. Diğerleri gölgede ölçülür. Aktif işlem için karnede onay **ve** canlı gölgede ≥ 100 işlemlik teyit gerekir. Onaylı hücre canlıda bozulursa karantinaya alınır (7.3 kuralı, artık kombinasyonlara da uygulanır).
5. Yeni kombinasyon üretimi laboratuvarda yapılır (`python3 scalp_lab_kripton.py …`, numpy ve 1 dk mum arşivi gerekir; sunucuda çalışmaz). Canlı servis kendi kendine yeni kural üretmez; yalnızca karnedeki kuralları ölçer ve bozulanı durdurur.

## 2. Fırsat sıralama ve PAPER işlem

- Her kapanan 1 / 3 / 5 dk mumda bütün coinlerde temel uzmanlar, 24 Kripton stratejisi ve gölge kombinasyonları değerlendirilir.
- **Gölge hesap:** her sinyal birim tutarla, kesin vadeyle ölçülür.
- **Aktif hesap:** yalnızca karnede onaylı ve canlı gölgede teyitli hücreler; aralarından **en yüksek beklenen değerli** (Wilson alt sınırıyla hesaplanan EV > 0) fırsat Risk Koruyucu'dan geçerse açılır.
- Bu karnede onaylı hücre **0** olduğundan aktif hesap işlem açmaz. Bu bir hata değil, kanıt kuralıdır.
- Gölge hacmi: Kripton stratejileriyle günde yaklaşık 70 bin satır (7.3'te ~30 bin). Saklama süresi 14 gün olarak kaldı; ek silme yapılmadı.

## 3. Uygulama (Android 7.4.0)

| Ekran | Değişiklik |
|---|---|
| Scalping › **Kripton İndikatörleri** (yeni sekme) | Kanal kataloğu özeti, videolardaki göstergeler (eklendi / mevcut / eklenmedi / elendi / erişilmedi ve nedeni, TradingView açık kaynak sayfası), video stratejilerinin 1/3/5 dk karnesi ve "ters sinyale kadar tut" sonucu (komisyonsuz ve %0,1 komisyonlu), tek göstergeler (aday / tersi aday / elendi), robotun kombinasyonları (eğitim, doğrulama, Holm p, test, Wilson alt sınırı, test EV, örneklem dışı aylar, canlı gölge), iddia sınaması, repaint denetimi |
| Stratejiler | Kaynak süzgeci: Tümü / NEXORA / Kripton / Kombinasyon. Kartlarda "Kripton videosu" ve "robotun kombinasyonu · gölge" etiketi |
| İşlem geçmişi / açık işlemler | Her işlemde kullanılan göstergeler ayarlarıyla birlikte (ör. "Range Filter (100, 3)", "RSI (14)") |
| Yönlendirme | `V7Aurora.kt`: `kripton` sekmesi Master sekmelerine bağlandı |

Sunucu 7.4'e güncellenmeden uygulama Kripton sekmesinde "Sunucu 7.4'e güncellenmedi" uyarısı gösterir; örnek veri gösterilmez.

## 4. Testler

- `tests/test_scalp_kripton.py` (yeni, 14 test): gösterge formülleri (Heikin Ashi, WMA/HMA/doğrusal regresyon/sinüs ağırlık, WaveTrend, SSL, TSI, EMA 100, Squeeze, Chandelier), önek değişmezliği (sonradan gelen mum geçmiş değeri değiştirmez, yani geleceği görmez), Heikin Ashi fiyatının işlem fiyatı olarak kullanılmaması, canlı motor ile laboratuvar paritesi, atom ve kombinasyon kuralı, ters olay, canlı kombinasyonun laboratuvar kuralıyla aynı sonucu vermesi, strateji kayıtları.
- `tests/test_scalp_master.py`: strateji satırları (temel + ters + gölge kombinasyonları), Kripton bölümü.
- Bütün paket: `python -m pytest -q` (sonuç PR açıklamasında).

## 5. Yapılmayanlar (bilerek)

- Ücretli üyelik, VIP / Premium sistem, kapalı kaynak gösterge: kullanılmadı, erişim kısıtı aşılmadı.
- Pine kaynak kodu: TradingView'ın kod servisi oturum açmamış kullanıcıya kaynak vermiyor; bu kısıt aşılmadı. HalfTrend, Chandelier Exit ve Connors RSI yazarın herkese açık GitHub deposundan, Sine-Weighted MA ATR sayfadaki Pine örneğinden doğrulandı; diğerleri yayımlanmış tanımlardan yazıldı.
- YouTube altyazıları ve oynatıcı verisi oturum açmayı gerektiriyor; oturum açma kontrolü aşılmadı. Video içeriği başlık, açıklama ve bölüm başlıklarından çıkarıldı.
- Gerçek emir, borsa anahtarı, gerçek para: yok.
