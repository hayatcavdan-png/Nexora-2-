# Aşama 01: Mevcut indikatör havuzunun analizi

Tarih: 05.12.2026 · Kaynak: `nexora/veri/havuz_karne.json` (8.0.1) ve laboratuvarın gerçek oy dizileri (20 coin × 365 gün, yalnız eğitim dönemi).

## 1. Havuzun yapısı

- **Kart:** 124. Bunların 121'i yön oyu adayı, 2'si kalite ölçüsü (ADX, ATR), 1'i yalnız canlı (emir defteri dengesizliği).
- **Kaynak:**
  - 30'u 7.3 standart göstergeleri.
  - 17'si Kripton Gezegeni.
  - 77'si 8.0.1'de eklenen, yayımlanmış formüllü standart göstergeler.
- **Aile:** trend 41, momentum 39, hacim 12, volatilite 10, değer bölgesi 7, fiyat hareketi 7, trend gücü 6, emir akışı 2.
- **Havuz:** eğitim verisiyle seçilen 100 gösterge.
- **Parametreler sabit:** her göstergenin tek bir parametre seti var (ör. RSI 14). Vadeye, coine ya da rejime göre ayar yok.
- **Girdi:** hepsi yalnız mum verisi (OHLCV ve alıcı hacmi) kullanıyor. Funding, Open Interest, long/short oranı, emir defteri ve likidasyon havuzda yok.

## 2. Ana bulgu: 100 gösterge ≈ 5–6 bağımsız sinyal

Ölçüm yalnız eğitim verisinden yapıldı:
- Havuzdaki 100 göstergenin oyları arasındaki korelasyon matrisi hesaplandı.
- Özdeğerlerden "etkin bağımsız sinyal sayısı" (katılım oranı) bulundu.

| Hücre | Satır | Etkin bağımsız sinyal | Varyansın %90'ı için bileşen | \|kor\| ≥ 0,6 çift | Ort. \|kor\| |
|---|---|---|---|---|---|
| Scalping 1 dk | 863.829 | **5,5** | 42 | 798 | 0,35 |
| Scalping 5 dk | 172.766 | **5,3** | 41 | 825 | 0,36 |
| Hyperliquid 15 dk | 14.398 | **5,2** | 41 | 834 | 0,37 |

Bu ne demek:
- 100 göstergenin oyları büyük ölçüde aynı fiyat hareketini tekrarlıyor.
- 47'den 100'e çıkmak testte tutarlı bir iyileşme getirmedi (8.0.1 raporu). Yukarıdaki ölçüm bunun nedenini açıklıyor.
- Direktifin "indikatör sayısı başarı ölçütü değildir" ilkesini veriler doğruluyor. Sayıyı 200'e çıkarmak, yalnız fiyat türevi göstergeler eklenirse bilgiyi artırmaz.

## 3. Hücrelerde ne kaldı, ağırlık nereye gitti

Ağırlık payı: her kümenin mutlak ağırlığı üyelerine bölündü ve aileye göre toplandı.

| Hücre | Durum | Elemeden sonra kalan | Ağırlık payı (ilk 3 aile) |
|---|---|---|---|
| Scalping 1 dk | gölge | 99 | trend %28, momentum %22, hacim %20 |
| Scalping 3 dk | gölge | 99 | momentum %30, trend %21, hacim %18 |
| Scalping 5 dk | gölge | 100 | momentum %32, trend %19, volatilite %17 |
| Hyperliquid 15 dk | elendi | 98 | momentum %32, trend %24, volatilite %18 |
| BTC 4 saat | elendi | 35 | momentum %58, fiyat hareketi %26, değer %10 |
| BTC günlük | gölge | 11 | fiyat hareketi %53, trend %23, momentum %23 |

- Kısa vadede neredeyse bütün göstergeler "bilgi taşıyor" diye kalıyor. Bunun nedeni çok büyük örneklem: 1 dk'da 863 bin satırda küçük etkiler bile anlamlı çıkıyor. Ama etkilerin çoğu aynı bilgi.
- BTC'de örneklem küçük olduğu için eleme sert: günlük vadede 100 göstergenin yalnız 11'i kaldı.
- Ağırlıkların büyük kısmı eksi yönde: kısa vadede ortalamaya dönüş. Ayrıntı 8.0.1 laboratuvar raporunda.

## 4. Doğruluk ve kaynak durumu

- **Formül doğrulaması:**
  - 77 standart göstergenin 33'ü bağımsız referans hesapla birebir sınanıyor (`tests/test_havuz_ek.py`).
  - Kripton göstergeleri 7.4'te Pine kaynaklarıyla karşılaştırıldı.
  - Hepsi önek değişmezliği testinden geçiyor (geleceği görmüyor).
- **Lisans:** kartlarda lisans alanı **yok**.
  - Standart göstergeler yayımlanmış formüllerin bağımsız uygulamasıdır; kod NEXORA'nındır.
  - Kripton göstergeleri TradingView'daki açık kaynak Pine betiklerinden yeniden yazıldı. Her betiğin lisansı tek tek kayda geçmedi.
  - Aşama 06'da her karta `lisans` alanı eklenecek. Doğrulanamayan "doğrulanmadı" olarak işaretlenecek.
- **Hesaplama maliyeti:** 124 kartın tamamı mum başına ≈ 0,19 ms. Gösterge başına ayrı ölçüm yok; Aşama 06'da eklenecek.

## 5. Sonraki aşamalara etkisi

1. **Yeni bilgi farklı veriden gelmeli.** Aşama 06'da havuza fiyat dışı veri aileleri eklenecek:
   - funding ve funding değişimi;
   - Open Interest değişimi;
   - büyük trader long/short oranı;
   - alıcı/satıcı hacim oranı;
   - Kümülatif Hacim Deltası sapması;
   - emir defteri derinlik dengesizliği;
   - oynaklık rejimi ve gün içi saat.

   Bunlar yalnız ücretsiz ve geçmişi indirilebilir kaynaklardan alınacak (Aşama 00, bölüm 4).
2. **Parametre çeşitliliği kart çoğaltarak değil, motor profiliyle sağlanacak.** "RSI 7, RSI 9, RSI 14…" diye 10 ayrı kart açmak yerine her motorun kendi parametre profili olacak. Profili Optuna yalnız eğitim katlarında arar (Aşama 07).
3. **Karantina:** 27 motorun hiçbirinde elemeyi geçemeyen gösterge silinmez; "karantina" durumuna alınır ve canlı hesaptan çıkarılabilir. Geri dönüşü her yeniden eğitimde mümkündür.
4. **Ölçüt:** havuza katkı, etkin bağımsız sinyal sayısına ve doğrulama dönemindeki log-loss iyileşmesine göre ölçülecek. Ham gösterge sayısı ölçüt olmayacak.
