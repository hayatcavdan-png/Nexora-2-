# 8.0 İndikatör Havuzu: değişiklik listesi

Dal: `gosterge-havuzu` (taban: `main` f502bde) · Uygulama: 8.0.0 (versionCode 96) · Scalping, BTC, Hyperliquid · PAPER (gerçek emir, borsa anahtarı ve gerçek para yok).

**Durum:** denetim bekliyor. `main` dalına birleştirilmedi, üretim sunucusuna dağıtılmadı. Solana, üyelik ve güvenlik kodlarına dokunulmadı. BTC ve Hyperliquid motorlarının kararları ve veritabanları değişmedi. Veritabanı sıfırlanmadı, işlem geçmişi silinmedi.

Laboratuvar sonuçları: `havuz_raporu.md` (bütün hücreler, kümeler, ağırlıklar, elenen göstergeler).

## Sahibin isteği ve kısa cevap

> "Kendimiz indikatör sistemini kurup tüm indikatörleri bu sisteme dahil etsek … her işlem için en az on indikatörün verisini kullanıp sinyal alındığında işleme otomatik girsek … Hyperliquid, BTC ve scalpinglerle kullansak olur mu?"

- **Kuruldu:** 47 gösterge tek havuzda. Her kararda en az 10 göstergenin verisi okunur; ortalamada 43–44 gösterge okunuyor, en az 38. 10'dan azsa karar verilmez.
- **Otomatik işleme giriş, kanıtlanmadan açılmadı.** 365 günlük sınamada 6 hücrenin hiçbiri onay almadı:
  - Scalping 3 dk yalnızca gölgede ölçülüyor.
  - Diğer 5 hücre maliyetten ya da başa baştan sonra eksi çıktığı için elendi.
- Onaylı hücre ve canlı teyit olmadan aktif PAPER işlem de açılmaz.
- BTC ve Hyperliquid'de havuz plana göre yalnızca gölgede ölçülür.

## 1. Havuzun işleyişi

1. **Gösterge kartları** (`nexora/gosterge_havuzu.py`):
   - 7.3'ün 30 göstergesi ve Kripton'un 17 göstergesi.
   - Her kartta aile, gereken veri, rol, oy kuralı, kaynak ve yeniden çizim durumu bulunur.
   - Roller:
     - Yön oyu: 44 gösterge.
     - Kalite: ADX ve ATR (yön vermez).
     - Yalnız canlı: emir defteri dengesizliği.
   - Bütün değerler yalnızca **kapanmış** mumla, artımlı hesaplanır. Geleceği görmeme, önek değişmezliği testiyle denetlenir.
2. **Eleme** (yalnız eğitim verisi): tek başına yönü %50'den anlamlı biçimde farklı tutturamayan gösterge elenir (iki yönlü binom, p ≥ 0,01).
3. **Kümeler** (yalnız eğitim verisi):
   - Oyları birbiriyle güçlü ilişkili (korelasyon ≥ 0,6) göstergeler aynı kümeye girer.
   - Küme **tek oy** kullanır (üyelerin ortalaması). Böylece aynı fiyat bilgisinden türeyen 20 gösterge 20 bağımsız teyit gibi sayılmaz.
4. **Ağırlık ve eşik** (yalnız eğitim verisi): küme oylarıyla L2 düzenlemeli lojistik regresyon, ardından olasılık eşiği. **Eksi ağırlık = ters yön.** Örneğin kısa vadede trend göstergeleri yukarı derken havuz aşağı bekler. Bu ters kullanım da aynı ölçütlerle örneklem dışında sınanır.
5. **Doğrulama:**
   - Tek yönlü test, bütün hücreler üzerinden Holm düzeltmesi.
   - Scalping'de doğrulamada "olumlu" sayılmak için başa baş üstü (> %54,05) gerekir.
   - BTC ve Hyperliquid'de maliyet sonrası dönem getirisi artı olmalıdır.
6. **Test** (dokunulmamış dönem):
   - Scalping: Wilson %95 alt sınırı > %54,05.
   - BTC ve Hyperliquid: havuz kararı pozisyon olarak tutulur (uzun / kısa / nakit). Maliyet yalnız pozisyon değişince kesilir (BTC %0,20, Hyperliquid %0,13 gidiş-dönüş). Dönem başı net getirinin %95 alt sınırı > 0 olmalıdır.
   - En az 200 işlem ve test aylarının en az %60'ı olumlu.
7. **Durum:**
   - **Onay:** 5 ve 6 geçti.
   - **Gölge:** doğrulamada artı, ama onay yok.
   - **Elendi:** doğrulamada artı değil.

### Bu turda düzeltilen yöntem hatası

İlk eğitimde Scalping hücreleri doğrulamada "%50'nin üstü" olunca gölgeye alınıyordu. Oysa 0,85 ödemede başa baş %54,05'tir. Bu yüzden 1 dk (%52,97) ve 5 dk (%53,35) hücreleri, örneklem dışında zarar ettikleri hâlde "gölgede" görünüyordu.

Ölçüt başa başa (beklenen değer > 0) bağlandı ve eğitim yeniden çalıştırıldı: bu iki hücre artık **elendi**. Testi `test_ikili_olumlu_basa_bas_ustu_demek`.

## 2. Laboratuvar sonucu (`havuz_lab.py`, 05.12.2026)

Veri:
- Binance USDT-M 1 dk mum arşivi: 20 coin × 365 gün.
- BTCUSDT spot 4 saat ve günlük: 2017-08 → 2026-11.

| Grup · hücre | Durum | Doğrulama | Test | Test alt sınır | Not |
|---|---|---|---|---|---|
| Scalping 1 dk → 1 dk | elendi | %52,97 (n 239.476) | %51,41 (n 383.957) | %51,25 | başa baş %54,05 altında |
| Scalping 3 dk → 3 dk | **gölge** | %54,93 (n 6.230) · Holm p 0,511 | %54,51 (n 8.127) | %53,43 | anlamlı değil; 3 test ayının 2'si olumlu |
| Scalping 5 dk → 5 dk | elendi | %53,35 (n 75.917) | %53,47 (n 115.169) | %53,19 | başa baş altında |
| Hyperliquid 15 dk → 1 saat | elendi | −%0,0043 / dönem | −%0,0050 / dönem | −%0,0068 | maliyet sonrası eksi |
| BTC 4 saat → 4 saat | elendi | −%0,0148 / dönem | −%0,0243 / dönem (isabet %55,3) | −%0,0350 | isabet %50'nin üstünde ama maliyet sonrası eksi |
| BTC 1 gün → 1 gün | elendi | −%0,0170 / dönem | −%0,0300 / dönem | −%0,1235 | 44 göstergeden yalnız 2'si bilgi taşıdı |

Gözlemler:
- **Bilgi taşıyan göstergeler çoğunlukla ters yönde.** Kısa vadede trend ve momentum göstergelerinin büyük kümesi (RSI, Bollinger, Keltner, QQE MOD, SSL…) eksi ağırlık aldı; yani ortalamaya dönüş eğilimi var. BTC'de en güçlü iki küme Connors RSI ve Stochastic (yine ters yönde).
- **Kümeler büyük:** 3 ve 5 dk'da 24–25 gösterge tek kümede toplandı. "Ne kadar çok gösterge aynı yönü gösteriyor" sayısı bağımsız teyit değildir; havuz bu yüzden küme oyu kullanır.
- **Kümülatif Hacim Deltası** Scalping ve Hyperliquid'de kullanılmadı: canlı Hyperliquid mumlarında alıcı/satıcı hacmi yok. Laboratuvar da canlıda olmayan veriyi kullanmaz.

## 3. Sunucu (`backend/`)

| Dosya | Ne değişti |
|---|---|
| `nexora/gosterge_havuzu.py` (yeni) | 47 göstergenin kartı ve oy kuralı (her gösterge kodu kapsanır; testle denetlenir), `HavuzModeli` (küme oyu, ağırlık, eşik), `karar()` (10'dan az okumada `None`), karne okuma (`modeller` yalnız gölge/onay hücreleri, `onayli` yalnız onay) |
| `havuz_lab.py` (yeni, çevrimdışı) | `uret` (20 coin, 1/3/5/15 dk oy dizileri), `btc` (4 saat / günlük), `egit` (eleme, kümeler, ağırlık, Holm, test, aylık kararlılık; karne + rapor). numpy ve mum arşivi gerekir; sunucuda çalışmaz |
| `nexora/veri/havuz_karne.json` (yeni) | Laboratuvar karnesi (61 KB): 6 hücre, kümeler, ağırlıklar, her göstergenin hücre sonucu |
| `nexora/scalp_strateji.py` | Yeni strateji `havuz` ("İndikatör Havuzu"): havuz kararı diğer stratejilerle aynı arayüzle oy verir; nedeninde okunan gösterge sayısı ve en etkili kümeler yazar |
| `nexora/scalp_motor.py`, `nexora/scalp_master.py`, `scalp_takip.py` | Master havuz karnesini okur; yalnız gölge/onay hücresi olan vadede havuz hesaplanır (şu an yalnız 3 dk). **Aktif izin kuralı değişmedi:** onay + canlı gölgede ≥ 100 işlem teyidi. Risk Koruyucu ve kesin vade aynı |
| `nexora/havuz_golge.py` (yeni) | BTC ve Hyperliquid gölge ölçümü (ayrıntı aşağıda); ayrı veritabanı `nexora_havuz.db`. Ekran okuması salt okunur |
| `havuz_takip.py` (yeni) | `nexora-havuz` servisi: 5 dakikada bir BTC ve Hyperliquid turu; `rapor` özeti. `HAVUZ=0` kapatır |
| `nexora/havuz_ekran.py` (yeni) | `/havuz` yanıtı: kartlar ve her göstergenin laboratuvar satırları, grup hücreleri, canlı gölge, kurallar. Karne veya ölçüm yoksa alan boş döner; örnek veri yoktur |
| `server.py` | `GET /havuz` (yalnız kurucu; üye oturumu 403, kimliksiz 401), 60 sn önbellek |
| `deploy/nexora-havuz.service` (yeni), `deploy/guncelle.sh` | Yeni servis birimi; güncelleme betiği onu etkinleştirir ve yeniden başlatır |
| `asamalar.json`, `README.md` | N42 aşaması; `havuz_takip.py rapor` komutu |

### BTC ve Hyperliquid gölge katmanı: neden kararları değiştirmez?

- **Ayrı servis, ayrı veritabanı.** BTC motoru (`nexora-btc*`) ve Hyperliquid kopya motoru (`nexora-hl`) kod düzeyinde değişmedi; havuz onların tablolarına yazmaz.
- **Hyperliquid veritabanı salt okunur açılır** (`file:…?mode=ro`). Test, tur öncesi ve sonrası dosya özetinin aynı kaldığını denetler.
- **BTC:** son kapanmış 4 saat ve günlük mumla havuz kararı kaydedilir. Bir sonraki mum kapanınca sonuç (pozisyon tabanlı, maliyetli) yazılır.
- **Hyperliquid kopya süzgeci:**
  - Her kopya işleminin girişinde, **girişten önce kapanmış** 15 dk mumlarla havuz kararı hesaplanır. Sonra kopyanın sonucu "havuzla aynı yön / ters yön / nötr" diye ayrılır.
  - Hüküm için aynı yönde ≥ 100 ve ters yönde ≥ 30 kapanmış sinyal gerekir (Welch testi).
  - Servis ilk açıldığında son 45 günün kopya işlemleri aynı kuralla geriye dönük işaretlenir (`geriye`).
  - Laboratuvarda sınanamaz, çünkü kopya geçmişi sunucudadır.
- **Laboratuvarda elenen hücreler de ölçülür:**
  - Bu katman karar vermez, yalnızca ölçer; ekranda "laboratuvarda elendi · yalnız ölçüm" yazar.
  - Gölge sonucunun havuzu aktif kullanıma alması mümkün değildir. Bunun için sahibin ayrıca onayı gerekir.

## 4. Uygulama (`android/`, 8.0.0)

| Dosya | Ne değişti |
|---|---|
| `V80Havuz.kt` (yeni) | **İndikatör Havuzu** ekranı. Bölümler: özet (gösterge sayısı, en az 10 kuralı, onay / gölge / elenen hücre), grup hücreleri (eğitim / doğrulama / test, test alt sınırı, Holm p, olumlu ay, okunan gösterge ort / en az, eşik, kümeler ve ağırlıklar, dönemler), canlı gölge ölçümü (Scalping havuz stratejisi, BTC son karar ve oy dağılımı, Hyperliquid süzgeç dilimleri ve hüküm, servis nabzı, son hata), kurallar, 47 gösterge kartı (aile süzgeci; her hücrede isabet, küme, ağırlık, "ters", hücre durumu). Grup sekmesinde yalnız o grubun hücreleri ve ölçümü gösterilir. Operasyon merkezine geçiş kartı |
| `MainActivity.kt` | Yönetim altında `ihavuz` ekranı (yalnız kurucu); `/havuz` yalnız bu ekranda ya da grup sekmesi açıkken 60 sn'de bir çekilir |
| `V7Aurora.kt`, `V73Master.kt` | Scalping, BTC ve Hyperliquid grup detayına **İndikatör Havuzu** sekmesi (kurucu). 7.2'nin sekmesinin adı "Scalper Havuzu" oldu (iki "havuz" karışmasın) |
| `V6Yonetici.kt` | Operasyon merkezine İndikatör Havuzu kartı |
| `build.gradle.kts` | 8.0.0, versionCode 96 |

Ekran görüntüleri (Compose Desktop düzeneği, `/havuz` yanıtı depodaki **gerçek karneden** üretildi; canlı ölçüm, dağıtım öncesi durumu gösterir):

- `1_havuz_ozeti.jpg`
- `2_scalping_3dk_golgede.jpg`
- `3_btc_hucresi.jpg`
- `4_canli_golge_ve_kurallar.jpg`
- `5_gosterge_kartlari.jpg`
- `6_scalping_sekmesi.jpg`
- `7_yonetim_kisayolu.jpg`

Görüntülerin üstündeki "ÖRNEK VERİ · düzen önizlemesi" bandı düzeneğin sabit etiketidir. Uygulamada bulunmaz.

## 5. Testler

`python -m pytest -q` (backend, 05.12.2026, commit öncesi): **933 geçti** (8 alt test), başarısız yok.

`tests/test_gosterge_havuzu.py` 22 test içerir:
- **Kurallar:** her göstergenin oy kuralı ve kartı; ısınmadan önce karar yok; geleceği görmeme (önek değişmezliği); 10'dan az okumada karar yok; küme tek oy ve eksi ağırlık.
- **Laboratuvar ve karne:** laboratuvar ile canlı aynı kararı verir (numpy varsa); elenen hücre modeli yüklenmez; laboratuvarda ikili "olumlu" = başa baş üstü.
- **Scalping:** havuz yalnızca gölgede ölçülür; onaylı hücre de canlı teyit olmadan aktif değildir.
- **BTC ve Hyperliquid:** BTC yalnızca kapanmış mum kullanır; Hyperliquid girişten sonraki mumu kullanmaz ve HL veritabanı değişmez.
- **Ekran:** örnek veri göstermez; hücre sayacı doğrudur; ekran okuması gölge veritabanına yazmaz.
- **Gerçek karne:** durumlar kurala uygun, her hücrede en az 10 gösterge okunur, yalnız geçen hücreler canlı model olur.
- **Sunucu:** `/havuz` yalnızca kurucuya açık.

## 6. Bilinen sınırlar

- **Kâr kanıtlanmadı.** Onaylı hücre yok. Scalping 3 dk'daki %54,5'lik test oranı başa başın hemen üstünde, ama alt sınırı altında ve doğrulamada anlamlı değil. Büyük olasılıkla gürültü; canlı gölge ölçümü bunu sınar.
- Laboratuvar Binance fiyatıyla, canlı Scalping Hyperliquid mumlarıyla çalışır. Kısa vadede sonuçlar fiyat kaynağına göre biraz değişebilir.
- 20 coin birlikte hareket eder, işlemler tam bağımsız değildir. Bu yüzden aylık kararlılık ayrıca aranır.
- Canlı gölge verisi sunucuya dağıtımdan sonra birikir. Bu ortamda `api.binance.com` engelli olduğu için BTC turu yerel olarak çalıştırılamadı. Üretimdeki BTC motoru aynı uç noktayı zaten kullanıyor.
- Yeni model üretimi laboratuvarda yapılır. Canlı servis kendi kendine model üretmez; yalnızca karnedeki modeli ölçer.
