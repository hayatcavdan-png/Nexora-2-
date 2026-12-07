# 8.0 / 8.0.1 İndikatör Havuzu: değişiklik listesi

Dal: `gosterge-havuzu` (taban: `main` f502bde) · PR #53 · Uygulama: 8.0.1 (versionCode 97) · Scalping, BTC, Hyperliquid · PAPER (gerçek emir, borsa anahtarı ve gerçek para yok).

**Durum:** denetim bekliyor. `main` dalına birleştirilmedi, üretim sunucusuna dağıtılmadı. Solana, üyelik ve güvenlik kodlarına dokunulmadı. BTC ve Hyperliquid motorlarının kararları ve veritabanları değişmedi. Veritabanı sıfırlanmadı, işlem geçmişi silinmedi.

Laboratuvar sonuçları: `havuz_raporu.md` (121 adayın eğitim sıralaması, bütün hücreler, kümeler, ağırlıklar, elenen göstergeler).

## Sahibin istekleri ve kısa cevap

> 8.0: "Kendimiz indikatör sistemini kurup tüm indikatörleri bu sisteme dahil etsek … her işlem için en az on indikatörün verisini kullanıp sinyal alındığında işleme otomatik girsek … Hyperliquid, BTC ve scalpinglerle kullansak olur mu?"
>
> 8.0.1: "Havuzda en iyi 100 indikatör olsun"

- **Havuzda 100 gösterge var.** Mevcut 47'ye yayımlanmış formüllü 77 standart gösterge eklendi; 121 yön oyu adayı oldu. Laboratuvar bunları **yalnız eğitim verisiyle** sıraladı ve en iyi 100'ü havuza aldı. Doğrulama ve test dönemleri seçime girmedi; seçimden sonra sınandı.
- **Aynı oyu veren iki gösterge, iki ayrı gösterge sayılmaz.** Eğitimde dört kopya çift bulundu; sırası düşük olanlar havuza alınmadı:
  - ROC = CMO (%100 aynı oy)
  - Bollinger ortası = SMA 20 (%99,86)
  - Keltner ortası = EMA 20 (%99,82)
  - Vortex = RWI (%99,81)
- **Her kararda havuzdaki göstergelerden en az 10'u okunur.** Gerçekte ortalama 99,5 okunuyor, en az 91.
- **Otomatik işleme giriş kanıtlanmadığı için açılmadı.** 6 hücrenin hiçbiri onay almadı:
  - Scalping 1 dk doğrulamada güçlü çıktı (%56,19, Holm p 6·10⁻⁸). Ama dokunulmamış testte %52,31'e düştü, başa başın altına. Doğrulamadaki başarı kalıcı olmadı.
  - Scalping 1, 3, 5 dk ve BTC 1 gün gölgede ölçülür.
  - Hyperliquid ve BTC 4 saat elendi.
- Onaylı hücre ve canlı teyit olmadan aktif PAPER işlem de açılmaz. BTC ve Hyperliquid'de havuz plana göre yalnızca gölgede ölçülür.

## 1. Havuzun işleyişi

1. **Adaylar ve kartlar** (`nexora/gosterge_havuzu.py`, `nexora/havuz_ek.py`):
   - 7.3'ün 30 göstergesi, Kripton'un 17 göstergesi ve 8.0.1'in 77 standart göstergesi: toplam 124 kart.
   - Her kartta aile, gereken veri, rol, oy kuralı, kaynak (yazar / yayımlayan), yeniden çizim durumu, havuzda olup olmadığı ve eğitim sırası bulunur.
   - Roller:
     - Yön oyu: 121 aday.
     - Kalite: ADX ve ATR (yön vermez).
     - Yalnız canlı: emir defteri dengesizliği.
   - Bütün değerler yalnızca **kapanmış** mumla, artımlı hesaplanır. Geleceği görmeme, önek değişmezliği testiyle denetlenir (1 dk, 5 dk, 4 saat).
2. **Havuz seçimi: en iyi 100** (yalnız eğitim verisi):
   - Her hücrenin eğitim döneminde her aday tek başına sınanır (iki yönlü binom |z|; ters yönde bilgi de bilgidir).
   - Hücre içinde yüzdelik sıra verilir. Canlı veride bulunmayan gösterge o grupta 0 alır (Kümülatif Hacim Deltası, Scalping ve Hyperliquid'de).
   - Puan, Scalping, Hyperliquid ve BTC grup ortalamalarının ortalamasıdır. En yüksek puanlı 100 aday havuza girer.
   - **Kopya kuralı:** en az biri yön verdiğinde oyları bütün hücrelerde ≥ %99,5 aynı olan iki adaydan yalnız sırası yüksek olan alınır. Yerine sıradaki aday girer.
   - Seçim yalnız sıralamadır. Havuzdaki bir gösterge her hücrede modele girmez; hücre içi eleme ayrıca yapılır.
3. **Eleme** (yalnız eğitim verisi): tek başına yönü %50'den anlamlı biçimde farklı tutturamayan gösterge o hücrede elenir (iki yönlü binom, p ≥ 0,01).
4. **Kümeler** (yalnız eğitim verisi):
   - Oyları birbiriyle güçlü ilişkili (korelasyon ≥ 0,6) göstergeler aynı kümeye girer.
   - Küme **tek oy** kullanır (üyelerin ortalaması). Böylece aynı fiyat bilgisinden türeyen 30 gösterge 30 bağımsız teyit gibi sayılmaz.
5. **Ağırlık ve eşik** (yalnız eğitim verisi): küme oylarıyla L2 düzenlemeli lojistik regresyon, ardından olasılık eşiği. **Eksi ağırlık = ters yön.**
6. **Doğrulama:**
   - Tek yönlü test, bütün hücreler üzerinden Holm düzeltmesi.
   - Scalping'de doğrulamada "olumlu" sayılmak için başa baş üstü (> %54,05) gerekir.
   - BTC ve Hyperliquid'de maliyet sonrası dönem getirisi artı olmalıdır.
7. **Test** (dokunulmamış dönem):
   - Scalping: Wilson %95 alt sınırı > %54,05.
   - BTC ve Hyperliquid: havuz kararı pozisyon olarak tutulur (uzun / kısa / nakit). Maliyet yalnız pozisyon değişince kesilir (BTC %0,20, Hyperliquid %0,13 gidiş-dönüş). Dönem başı net getirinin %95 alt sınırı > 0 olmalıdır.
   - En az 200 işlem ve test aylarının en az %60'ı olumlu.
8. **Durum:**
   - **Onay:** 6 ve 7 geçti.
   - **Gölge:** doğrulamada artı, ama onay yok.
   - **Elendi:** doğrulamada artı değil.

### 8.0.1'de eklenen 77 gösterge

Hepsi yayımlanmış ve açık formüllüdür, yalnız OHLCV kullanır (Hyperliquid mumunda da vardır). Yeniden çizen göstergeler (ör. ZigZag) alınmadı. Fraktal ve piyasa yapısı 2 mum sonra teyit edilir; teyit anında bilinir, geriye yazılmaz.

Gün ve hafta başına bağlı göstergeler (günlük / haftalık açılış, haftalık VWAP, önceki gün pivotu) o dönemin başını görmeden değer vermez. Böylece hafta ortasında yeniden başlayan canlı servis yanlış açılış fiyatı kullanmaz.

**Trend (25):** SMA 20 / 50 / 100 / 200, EMA 20, WMA 20, DEMA 20, TEMA 20 (Patrick Mulloy), KAMA (Perry Kaufman), ALMA (Legoux, Kouzis-Loukas), T3 (Tim Tillson), ZLEMA (Ehlers, Way), VWMA 20, McGinley Dinamik, LSMA 25, SMA 20/50, SMA 50/200, EMA 50/200, Guppy GMMA (Daryl Guppy), Alligator (Bill Williams), Elder Impulse (Alexander Elder), Coral Trend (LazyBear, açık kaynak), Ichimoku Tenkan/Kijun (Goichi Hosoda), Ehlers Süper Yumuşatıcı, Ehlers Anlık Trend Çizgisi.

**Trend gücü (3):** Aroon (Tushar Chande), Vortex (Botes, Siepman), Random Walk Index (Michael Poulos).

**Momentum (25):** regresyon eğimi, TRIX (Jack Hutson), KST (Martin Pring), Schaff Trend Cycle, PPO / MACD çizgisi (Gerald Appel), DPO, Coppock, RSI (2) (Larry Connors), hızlı Stokastik (George Lane), Ultimate Oscillator (Larry Williams), Awesome ve Accelerator (Bill Williams), CMO (Chande), Relative Vigor Index, Fisher Transform, Center of Gravity, Laguerre RSI (John Ehlers), SMI, TSI (William Blau), Balance of Power, RMI (Roger Altman), Psikolojik Çizgi, Qstick, Elder Ray, Göreli Oynaklık Endeksi (Donald Dorsey).

**Volatilite (4):** Bollinger bant dışı kapanış, Donchian 55 (Turtle) ve 10 kırılımı, Volatilite Durağı.

**Hacim (8):** A/D çizgisi ve Chaikin Osilatörü (Marc Chaikin), Klinger, Elder Kuvvet Endeksi, Ease of Movement (Richard Arms), PVT, Negatif / Pozitif Hacim Endeksi (Dysart, Fosback).

**Değer bölgesi (5):** haftalık VWAP, klasik pivot (önceki UTC günü), önceki gün tepe / dip, günlük açılış, haftalık açılış.

**Fiyat hareketi (7, yeni aile):** son mum yönü, kapanış konumu (CLV), 3 ardışık kapanış, yutan mum, çekiç / kayan yıldız, Williams fraktal kırılımı, piyasa yapısı.

**Formül denetimi:** `tests/test_havuz_ek.py`, 33 göstergeyi testte ayrıca yazılmış bağımsız referans hesapla karşılaştırır. Her biri en az 300 mumda birebir tutar. Örnekler: SMA, EMA, WMA, DEMA, TEMA, ALMA, KAMA, LSMA, Aroon, Vortex, CMO, UO, AO, AC, BOP, Qstick, PSY, Donchian, fraktal, yutan mum, A/D, PVT, gün / hafta açılışı, haftalık VWAP, pivot.

**Canlı yük:** mum başına 0,19 ms (ek göstergeler 0,10 ms ekler).

## 2. Laboratuvar sonucu (`havuz_lab.py`, 05.12.2026)

Veri:
- Binance USDT-M 1 dk mum arşivi: 20 coin × 365 gün.
- BTCUSDT spot 4 saat ve günlük: 2017-08 → 2026-11.
- Bölme:
  - Scalping / Hyperliquid: eğitim 2025-12-03 → 2026-06-30, doğrulama Temmuz–Ağustos, test Eylül–Kasım 2026 (1 saat ambargo).
  - BTC: eğitim 2017–2022, doğrulama 2023-01 → 2024-06, test 2024-07 → 2026-11.

### Havuz seçimi

- **100 göstergenin kaynağı:**
  - 60'ı 8.0.1'de eklenen standart göstergeler.
  - 25'i 7.3 göstergeleri.
  - 15'i Kripton göstergeleri.
- **Ailelere dağılım:** trend 35, momentum 33, hacim 10, volatilite 9, değer bölgesi 5, trend gücü 4, fiyat hareketi 4.
- **İlk 10:** KAMA, RSI (7), WMA 20, Elder Impulse, Heikin Ashi, VWMA 20, Elder Kuvvet Endeksi, QQE MOD, T3, Keltner.
- **Dışarıda kalan 21 aday:**
  - 4'ü kopya: EMA 20, SMA 20, CMO, RWI.
  - 17'si sıralamada 100'ün altında kaldı: BOP, haftalık VWAP, haftalık açılış, Psikolojik Çizgi, Range Filter, RVGI, KST, CMF, çekiç, yutan mum, EMA 50/200, Zero Lag MACD, SMA 50/200, SMA 20/50, piyasa yapısı, NVI, CVD.
- Havuzdaki son gösterge 104. sıradaki Supertrend'dir (4 kopya atlandığı için).

### Hücreler (100 gösterge) ve 8.0 (47 gösterge) ile karşılaştırma

| Grup · hücre | Durum | Doğrulama | Test | Test alt sınır | Olumlu test ayı | 8.0 (47) test |
|---|---|---|---|---|---|---|
| Scalping 1 dk → 1 dk | gölge | **%56,19** (n 17.068) · Holm p 6·10⁻⁸ | %52,31 (n 24.031) | %51,68 | 0 / 3 | %51,41 · elendi |
| Scalping 3 dk → 3 dk | gölge | %54,48 (n 15.711) · Holm p 0,566 | %53,96 (n 22.381) | %53,30 | 2 / 3 | %54,51 · gölge |
| Scalping 5 dk → 5 dk | gölge | %54,99 (n 9.476) · Holm p 0,171 | %54,28 (n 14.525) | %53,47 | 1 / 3 | %53,47 · elendi |
| Hyperliquid 15 dk → 1 saat | elendi | −%0,0117 / dönem | −%0,0079 / dönem | −%0,0106 | 0 / 3 | −%0,0050 · elendi |
| BTC 4 saat → 4 saat | elendi | −%0,0121 / dönem | −%0,0205 / dönem (isabet %56,4) | −%0,0321 | 5 / 29 | −%0,0243 · elendi |
| BTC 1 gün → 1 gün | gölge | +%0,0280 / dönem · Holm p 0,909 | −%0,0564 / dönem | −%0,1416 | 14 / 29 | −%0,0300 · elendi |

Başa baş %54,05 (ödeme 0,85). Okunan gösterge ortalaması: Scalping ve Hyperliquid'de 99,5 (en az 91), BTC'de 99,0–99,8.

Gözlemler:
- **100 gösterge, 47'ye göre kanıtlanmış bir üstünlük getirmedi.**
  - Scalping 5 dk testi %53,47'den %54,28'e çıktı, 3 dk ise %54,51'den %53,96'ya indi.
  - Hiçbir hücrede test alt sınırı başa başı geçmedi.
  - Gösterge sayısını artırmak, aynı fiyat bilgisini daha çok kez okumak demektir. Kümeler büyüdü: en büyük küme 1 dk'da 33, Hyperliquid'de 44 gösterge.
  - BTC'de havuzdaki göstergelerin çoğu hücre içi elemede düştü (4 saatte 65, günlükte 89).
- **Scalping 1 dk dersi:** doğrulamada çok anlamlıydı (Holm p 6·10⁻⁸). Ama test döneminin 3 ayında da başa başın altında kaldı. Onay kuralı doğrulamaya ek olarak dokunulmamış test ve aylık kararlılık istediği için bu hücreyi aktif işleme almadı.
- **Bilgi taşıyan kümeler çoğunlukla ters yönde.**
  - Scalping ve Hyperliquid'de en büyük ağırlıklar Elder Impulse kümesinde, Bollinger bant dışı kapanışta ve QQE MOD kümesinde; hepsi eksi. Yani kısa vadede ortalamaya dönüş eğilimi var.
  - BTC'nin iki hücresinde de en güçlü küme Kapanış konumu (CLV), yine eksi.
- **Kümülatif Hacim Deltası** Scalping ve Hyperliquid'de kullanılmadı, çünkü canlı Hyperliquid mumlarında alıcı / satıcı hacmi yok. Sıralamada sonuncu oldu ve havuza girmedi.

## 3. Sunucu (`backend/`)

| Dosya | Ne değişti |
|---|---|
| `nexora/havuz_ek.py` (yeni, 8.0.1) | 77 standart gösterge (`EkGostergeler`, artımlı; değerler `x_` önekiyle). Kaynak / yazar ve oy kuralı tablosu |
| `nexora/scalp_gosterge.py` | `Gostergeler` ek göstergeleri de hesaplar (aynı kapanmış mum). 7.3 / 7.4 değerleri değişmez (testle denetlenir) |
| `nexora/gosterge_havuzu.py` (yeni) | 124 aday kartı ve oy kuralı; `ADAYLAR`, `HAVUZ_BOYU = 100`.<br>`secim()` ve kartlarda havuzda / sıra / puan / kopya bilgisi.<br>`HavuzModeli`: küme oyu, ağırlık, eşik. `karar()` en az 10 okumayı **havuzdaki göstergeler** üzerinden sayar; azsa `None` döner.<br>Karne okuma: `modeller` yalnız gölge / onay hücreleri, `onayli` yalnız onay |
| `havuz_lab.py` (yeni, çevrimdışı) | `uret`: 20 coin, 1/3/5/15 dk oy dizileri; eksik oy ayrı kodla.<br>`btc`: 4 saat / günlük.<br>`egit`: ilk 100 seçimi (yalnız eğitim, kopya kuralı), eleme, kümeler, ağırlık, Holm, test, aylık kararlılık; karne ve rapor.<br>numpy ve mum arşivi gerekir; sunucuda çalışmaz |
| `nexora/veri/havuz_karne.json` | Laboratuvar karnesi (140 KB): seçim (121 adayın sırası, kopyalar), 6 hücre, kümeler, ağırlıklar, her göstergenin hücre sonucu |
| `nexora/scalp_strateji.py` | Strateji `havuz` ("İndikatör Havuzu"): havuz kararı diğer stratejilerle aynı arayüzle oy verir |
| `nexora/scalp_motor.py`, `nexora/scalp_master.py`, `scalp_takip.py` | Master havuz karnesini okur; yalnız gölge / onay hücresi olan vadede havuz hesaplanır (şimdi 1, 3, 5 dk).<br>**Aktif izin kuralı değişmedi:** onay + canlı gölgede ≥ 100 işlem teyidi. Şu an her vadede "backtest karnesinde onay yok" |
| `nexora/havuz_golge.py` (yeni) | BTC ve Hyperliquid gölge ölçümü (ayrıntı aşağıda); ayrı veritabanı `nexora_havuz.db`. Ekran okuması salt okunur. Hyperliquid ısınması 1000 mum (NVI / PVI ve haftalık göstergeler için) |
| `havuz_takip.py` (yeni) | `nexora-havuz` servisi: 5 dakikada bir BTC ve Hyperliquid turu; `rapor` özeti. `HAVUZ=0` kapatır |
| `nexora/havuz_ekran.py` (yeni) | `/havuz` yanıtı: havuz boyu, aday ve seçilen sayısı, kartlar (havuzda, sıra, puan, kopya) ve her göstergenin laboratuvar satırları, grup hücreleri, canlı gölge, kurallar. Karne veya ölçüm yoksa alan boş döner; örnek veri yoktur |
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
  - Gölge sonucu havuzu kendiliğinden aktif kullanıma alamaz. Bunun için sahibin ayrıca onayı gerekir.

## 4. Uygulama (`android/`, 8.0.1)

| Dosya | Ne değişti |
|---|---|
| `V80Havuz.kt` (yeni) | **İndikatör Havuzu** ekranı:<br>• Özet: havuzdaki ve aday gösterge sayısı, en az 10 kuralı, onay / gölge / elenen hücre.<br>• Grup hücreleri: eğitim / doğrulama / test, test alt sınırı, Holm p, olumlu ay, okunan gösterge ort / en az, eşik, kümeler ve ağırlıklar, dönemler.<br>• Canlı gölge ölçümü.<br>• Kurallar.<br>• 124 gösterge kartı, eğitim sırasına göre. Süzgeçler: Hepsi / Havuzda / Havuz dışı ve aile ("Fiyat hareketi" ailesi yeni).<br>• Kart etiketi: "Havuzda · #sıra", "Havuz dışı · #sıra" ya da "Kopya · #sıra". Kopyada gerekçe yazar, ör. "eğitimde Keltner ile oyu %99,8 aynı".<br>Grup sekmesinde yalnız o grubun hücreleri ve ölçümü gösterilir. Operasyon merkezinden geçiş kartı vardır. |
| `MainActivity.kt` | Yönetim altında `ihavuz` ekranı (yalnız kurucu). `/havuz` yalnız bu ekranda ya da grup sekmesi açıkken 60 sn'de bir çekilir. Alt başlık: "8.0.1 · en iyi 100 gösterge" |
| `V7Aurora.kt`, `V73Master.kt` | Scalping, BTC ve Hyperliquid grup detayına **İndikatör Havuzu** sekmesi (kurucu). 7.2'nin sekmesinin adı "Scalper Havuzu" oldu (iki "havuz" karışmasın) |
| `V6Yonetici.kt` | Operasyon merkezine İndikatör Havuzu kartı |
| `build.gradle.kts` | 8.0.1, versionCode 97 |

Ekran görüntüleri (Compose Desktop düzeneği). `/havuz` yanıtı depodaki **gerçek karneden** üretildi; canlı ölçüm dağıtım öncesi durumu gösterir.

- `1_havuz_ozeti.jpg`: özet (100 havuzda / 121 aday) ve Scalping 1 dk hücresi
- `2_scalping_hucreleri.jpg`
- `3_btc_hucresi.jpg`
- `4_canli_golge_ve_kurallar.jpg`
- `5_gosterge_kartlari.jpg`: eğitim sırası #1 KAMA, #2 RSI (7)
- `6_scalping_sekmesi.jpg`
- `7_yonetim_kisayolu.jpg`
- `8_havuz_disi_ve_kopyalar.jpg`: "Havuz dışı" süzgeci; EMA 20 ve SMA 20 kopya gerekçesiyle

8.0'daki `2_scalping_3dk_golgede.jpg` kaldırıldı; yerine `2_scalping_hucreleri.jpg` geldi.

Görüntülerin üstündeki "ÖRNEK VERİ · düzen önizlemesi" bandı düzeneğin sabit etiketidir. Uygulamada bulunmaz.

## 5. Testler

Tam paket: `python -m pytest -q` (backend, 05.12.2026): **950 geçti** (8 alt test), başarısız yok.

`tests/test_gosterge_havuzu.py` (22 test):
- **Kurallar:** her adayın oy kuralı ve kartı; ısınmadan önce karar yok; geleceği görmeme (önek değişmezliği); 10'dan az okumada karar yok; küme tek oy ve eksi ağırlık.
- **Laboratuvar ve karne:** laboratuvar ile canlı aynı kararı verir (numpy varsa); elenen hücre modeli yüklenmez; laboratuvarda ikili "olumlu" = başa baş üstü.
- **Scalping:** havuz yalnızca gölgede ölçülür; onaylı hücre de canlı teyit olmadan aktif değildir.
- **BTC ve Hyperliquid:** BTC yalnızca kapanmış mum kullanır; Hyperliquid girişten sonraki mumu kullanmaz ve HL veritabanı değişmez.
- **Ekran:** örnek veri göstermez; seçim yoksa sıra uydurmaz; hücre sayacı doğrudur; ekran okuması gölge veritabanına yazmaz.
- **Gerçek karne:** durumlar kurala uygun, her hücrede en az 10 gösterge okunur, yalnız geçen hücreler canlı model olur.
- **Sunucu:** `/havuz` yalnızca kurucuya açık.

`tests/test_havuz_ek.py` (17 test, 8.0.1):
- **Referans formüller:** 33 gösterge bağımsız hesapla birebir (hareketli ortalamalar, ALMA / KAMA / LSMA, Aroon / Vortex / CMO / UO, AO / AC / BOP / Qstick / PSY, kanal ve formasyon durumları, hacim çizgileri).
- **Gün ve hafta başı kuralı:** gün / hafta ortasından başlayan seride, başı görülmeyen dönemde değer yok; sonrası referansla aynı.
- **Önek değişmezliği:** 5 dk ve 4 saatlik seride 77 göstergenin hepsi geleceği görmez.
- **Uyumluluk:** ek göstergeler 7.3 / 7.4 değerlerini değiştirmez; değerler yalnız −1 / 0 / +1 / yok.
- **Havuz sayımı ve kartlar:** "en az 10" havuz üzerinden sayılır (9 okunursa karar yok); kartta havuzda / sıra / kopya bilgisi karneden gelir.
- **Seçim:** ilk 100 yalnız sıra ile; canlı verisi olmayan gösterge o grupta 0; işaret önemsiz; kopya iki kez sayılmaz ve yerine sıradaki aday girer; kopya ölçümü yalnız yön verilen satırlarda.
- **Sızıntı yok:** doğrulama ve test dönemindeki oylar ve sonuçlar tamamen değişse de seçim aynı kalır. Laboratuvar yüklemesi eksik oyu havuz üzerinden sayar.

## 6. Bilinen sınırlar

- **Kâr kanıtlanmadı.** Onaylı hücre yok. 100 gösterge, 47'ye göre test döneminde tutarlı bir iyileşme getirmedi. Scalping 1 dk'nın doğrulamadaki güçlü sonucu testte tutmadı.
- **Gösterge sayısı bağımsız kanıt sayısı değildir.** 100 göstergenin büyük kısmı aynı fiyat geçmişinden türer. Havuz bu yüzden küme oyu kullanır, ama bu bilgi miktarını artırmaz.
- **Havuz bilgiye göre sıralanır, kâra göre değil.** "En iyi 100", eğitimde tek başına yönle en güçlü ilişkiyi (iki yönde de) gösteren 100 göstergedir.
- **Fiyat kaynağı farkı:** laboratuvar Binance fiyatıyla, canlı Scalping Hyperliquid mumlarıyla çalışır. Kısa vadede sonuçlar fiyat kaynağına göre biraz değişebilir.
- **Coinler birlikte hareket eder:** 20 coinin işlemleri tam bağımsız değildir. Bu yüzden aylık kararlılık ayrıca aranır.
- **Yeniden başlatma:** canlı servis yeniden başlayınca haftalık göstergeler ilk Pazartesi 00:00 UTC'ye kadar değer vermez (yanlış açılış fiyatı kullanmamak için). Bu, okunan gösterge sayısını birkaç azaltır; 10 sınırını etkilemez.
- **Canlı gölge verisi dağıtımdan sonra birikir.** Bu ortamda `api.binance.com` engelli olduğu için BTC turu yerel olarak çalıştırılamadı. Üretimdeki BTC motoru aynı uç noktayı zaten kullanıyor.
- **Model üretimi laboratuvarda yapılır.** Canlı servis kendi kendine model üretmez; yalnızca karnedeki modeli ölçer.

## NEXORA 8 Scalping perp PAPER geçişi

Sabit ödemeli Scalping modeli arşive alındı; yeni motor Hyperliquid BTC/ETH/SOL perp PAPER (LONG/SHORT, maliyetli K/Z). Ayrıntı ve kalan engeller: [kapanis_matrisi.md](kapanis_matrisi.md).
- 27 AI motoru gerçek durum tablosu: [motor27_durum.md](motor27_durum.md)
