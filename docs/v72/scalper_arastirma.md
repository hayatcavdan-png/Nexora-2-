# Hyperliquid scalper araştırması ve gölge havuzu (04.12.2026)

Sahip isteği: "Scalpingi en üst düzeyde geliştirmeye çalış. Veri toplama yapmanı istiyorum. Başarılı scalping yapanları iyi araştır.
Gölge havuzlar oluşturabilirsin veya güvenli cüzdanlar bulabilirsin."

Bu belge yalnızca **gerçek, herkese açık Hyperliquid verisiyle** yapılan ölçümleri içerir. Hiçbir işlem gönderilmedi, anahtar kullanılmadı.
Sonuçlar bir yatırım önerisi değildir; seçilen cüzdanlar ancak gölgede (sanal kopyada) kanıt biriktirirse anlamlı olur.

## 1. Veri

| Adım | Ne yapıldı | Sayı |
|---|---|---|
| Liderlik tablosu | `stats-data.hyperliquid.xyz/Mainnet/leaderboard` (39 MB, satır satır okundu) | 47.355 hesap |
| Ön süzgeç | hesap ≥ 10 bin $, ay + hafta + tüm zaman kârlı, aylık getiri ≥ %3, aylık hacim / hesap ≥ 30 | 827 hesap |
| İnceleme | aylık getiri ve aylık kâr sıralamalarından 211 aday; her birinin son 2000 dolumu (`userFills`, zamana göre birleştirilmiş) | 211 cüzdan, 305.284 dolum |
| Likidasyon düzeltmesi | likidasyon alanı olan 144 cüzdanın dolumları `liquidatedUser` ile yeniden çekildi (bkz. §3) | 144 cüzdan |

Her cüzdan için dolumlardan **pozisyon turları** (sıfırdan sıfıra) yeniden kuruldu ve "Scalper DNA" çıkarıldı: tutma süresi, günlük tur,
taker payı, ücret sonrası K/Z, kazanma oranı, kâr faktörü (PF), en büyük düşüş, kendi likidasyonu, HIP-3 (hisse/emtia) payı ve
**bizim kopya maliyetimiz düşüldüğünde tur başına beklenti** ("biz" ölçüleri; maliyet tur başı 13 bps = 2 × (%0,045 taker + %0,02 kayma)).
Kâr ölçüleri yalnızca kopyalayabildiğimiz turlardan (ana perp coin'leri) hesaplandı; HIP-3 turları gölgede kopyalanmadığı için dışarıda.

## 2. Bulgular

**Gerçek scalper neredeyse yok.** 211 sık işlem yapan kârlı hesaptan yalnızca 2'si "scalper" (medyan tutma ≤ 15 dk ve günde ≥ 8 tur).
Tam verisi olan 166 hesabın medyan tutma çeyrekleri: 40 dk · 2,4 saat · 8,2 saat. Liderlik tablosundaki "yüksek hacim" çoğunlukla
saniyelik al-sat değil, büyük pozisyonların gün içinde döndürülmesi.

| Tip (tam veri) | Sayı |
|---|---|
| kısa vade (medyan tutma ≤ 2 saat) | 66 |
| gün içi | 65 |
| piyasa yapıcı (taker payı < %35) | 20 |
| swing | 13 |
| scalper | 2 |
| az veri (kopyalanabilir tur < 5) | 45 |

**Saniyelik scalper'lar kopyalanamaz.** En kârlı görünen "scalper" (0x0526…, kazanma %74, turların %100'ü 1 dakikadan kısa) canlı
denemede ZEN'de kaynak +50 bps kazanırken bizim kopyamız 328 ms gecikmeyle **−13 bps** kaydetti: kaynak biz girdiğimizde zaten çıkmıştı.
Bu yüzden turlarının %40'tan fazlası 1 dakikadan kısa olanlar artık "çok hızlı" gerekçesiyle elenir (3 cüzdan).

**Piyasa yapıcıların kârı kopyalanamaz.** 20 hesap (taker payı < %35) kârını makas ve ücret iadesinden elde ediyor; biz taker olarak
girdiğimiz için bu kâr bize geçmez. Tüm adaylarda taker payı medyanı %79,5.

**Kârlı hesapların %38'i kendisi likide olmuş.** 211 adaydan 80'i son 2000 dolumunda en az bir kez likide olmuş (medyan 5 likidasyon
dolumu, en çok 109). Bunların aylık getirisi daha yüksek (medyan %178, diğerlerinde %153): yüksek getiri çoğunlukla yüksek kaldıraç
riskiyle geliyor. "Güvenli cüzdan" aramasında bu en önemli eleme.

**Kopya maliyetine dayananlar az ama net.** Uygun çıkan 5 cüzdanın tur başı beklentisi maliyet sonrası +24 ile +66 bps arasında; maliyet
varsayımı 5 bps'ten 30 bps'e değiştirilse de uygun sayısı 5–7 arasında kalıyor (sonuç maliyet varsayımına duyarlı değil). Ortak özellik:
10–75 dakikalık tutma, düşük kazanma oranı (%21–54) ama büyük kazançlar (trend takibi tarzı).

### Elenme nedenleri (211 aday)

| Neden | Sayı |
|---|---|
| az veri (kopyalanabilir tur < 20; çoğu pozisyonu sıfırlamadan büyütüp küçültüyor ya da HIP-3 ağırlıklı) | 80 |
| kendisi likide olmuş | 59 |
| uzun tutma (medyan > 120 dk) | 28 |
| piyasa yapıcı | 13 |
| seyrek (günde < 2 tur) | 11 |
| maliyet sonrası zayıf | 10 |
| çok hızlı (turların > %40'ı 1 dk'dan kısa) | 3 |
| düşük taker payı | 2 |

(Sıralı eleme: bir cüzdan ilk takıldığı kuralla sayılır. Likide olan 80 cüzdanın 21'i önce başka bir kurala takıldı.)

### Uygun çıkan cüzdanlar (gölgeye alınacak adaylar)

| Cüzdan | Puan | Kopyalanabilir tur | Gün | Medyan tutma | Kazanma | Maliyet sonrası tur başı | PF (maliyet sonrası) | En büyük düşüş | HIP-3 payı | Coin'ler |
|---|---|---|---|---|---|---|---|---|---|---|
| `0xc3d101ae37bba62baf199c6d5e5d8f0eecfd200e` | 85 | 63 | 13,6 | 10 dk | %54 | +66 bps | 3,01 | −%8,0 | %7 | HYPE, ZEC, NEAR, kPEPE |
| `0xd9012a0c82242b04ee09e45e98b24903f982d975` | 77 | 98 | 35,1 | 47 dk | %39 | +66 bps | 1,79 | −%2,0 | %29 | ZEC, HYPE, ETH, BTC |
| `0x6802190b213325612bc709b4972f7e6f408456a9` | 66 | 49 | 16,4 | 30 dk | %39 | +42 bps | 1,88 | −%7,2 | %35 | BTC, ZEC, HYPE, ETH |
| `0xdd0c5de50d72e5eaa96816e920e41ce89c4b8888` | 58 | 29 | 10,2 | 73 dk | %38 | +28 bps | 1,67 | −%2,5 | %44 | BTC, ZEC, ETH, XMR |
| `0x16c08fa5f066be951ad1aa2727ef4eee1ccd927a` | 43 | 209 | 94,7 | 40 dk | %21 | +24 bps | 1,30 | −%18,5 | %21 | ZEC, PONS, BTC, HYPE |

Hiçbiri kendisi likide olmamış. Örneklemler küçük (29–209 tur); bu tablo bir **aday listesidir**, kanıt değildir. Kanıt, gölgede en az
30 sanal kopya işleminden sonra "kopya verimi" (bizim tur başı getirimiz ÷ kaynağın aynı turdaki getirisi) ile gelecek.

## 3. Ölçüm sırasında bulunan iki tuzak

1. **Likidasyon alanı karşı tarafa da yazılıyor.** Hyperliquid dolum kaydındaki `liquidation` alanı, likide olan pozisyonu karşılayan
   tarafın dolumunda da bulunuyor (`liquidatedUser` başka bir cüzdan). İlk analizde 89 aday bu yüzden yanlışlıkla "likide olmuş" görünüyordu.
   Düzeltme: yalnızca `liquidatedUser` cüzdanın kendisiyse sayılır (`scalp_havuz.kendi_likidasyonu`).
2. **WebSocket `allMids` fiyatı yaklaşık 10 saniyede bir yenileniyor.** Ölçüm: 40 saniyede `allMids` 4 kez, aynı sürede BTC `bbo`
   (en iyi alış/satış) 423 kez geldi. Kısa işlemlerde 10 saniyelik bayat fiyat sonucu bozar. Düzeltme: gölge kopya her açılış ve kapanışta
   emir defterini REST ile okur (ağırlık 2; ölçülen süre 160–200 ms) ve alışta en iyi satıştan, satışta en iyi alıştan dolar. Defter
   okunamazsa orta fiyat ± kayma yedek olarak kullanılır. Ölçülen makas: BTC 0,2 bps, ZEN 8,6 bps.

## 4. Kurulan sistem: Scalper gölge havuzu (7.2)

- `backend/nexora/scalp_havuz.py`: liderlik tablosu akış çözücüsü (bellek 12 MB; tek seferde okuma 345 MB isterdi), ön süzgeç,
  pozisyon turları, Scalper DNA, karar ve puan, gölge kopya motoru, özet.
- `backend/scalp_havuz_takip.py` ve `deploy/nexora-scalphavuz.service`: günde bir keşif (300 aday × 25 sn ≈ 2 saat, arka planda;
  hız sınırının ~%25'i), tek WebSocket bağlantısıyla en çok 10 cüzdanın dolumları (HL sınırı: IP başına 10 kullanıcı), 30 sn'de bir ping,
  kopan bağlantıda geri çekilerek yeniden bağlanma, yeniden bağlanınca kaçan kapanışların telafisi (yeni pozisyon açılmaz).
- Kopya kuralı: kaynak pozisyonu sıfırdan açınca 100 $ açılır, sıfıra dönünce kapanır, yön değiştirirse kapat + ters aç; kısmi büyütme
  kopyalanmaz; 30 sn'den geç görülen açılış kopyalanmaz; 24 saatten uzun açık kalan kopya kapatılır. Her işlemde kaynak fiyatı, bizim
  fiyatımız ve gecikme kaydedilir.
- Uygulama: Scalping › **Havuz** sekmesi (yalnızca kurucu): havuz değeri, kopya verimi, gecikme, son keşif ve elenme nedenleri, gölgedeki
  her trader'ın DNA'sı ve gölge sonucu. Veri yoksa "—" gösterilir.
- Mevcut HL kadro/DNA kuralları, Scalping stratejileri ve Pocket Robot ölçümü **değiştirilmedi**; havuz ayrı veritabanında
  (`nexora_scalp_havuz.db`) ve ayrı serviste çalışır.

Canlı deneme (geliştirme ortamı, gerçek HL WebSocket'i, 10 cüzdan, 4 + 5 dk): abonelikler, anlık görüntü telafisi, ping/pong ve nabız
çalıştı; bir gerçek dolum kopyalandı (gecikme 328 ms). Uçtan uca defter fiyatıyla kopya: giriş en iyi satıştan, çıkış en iyi alıştan,
gecikme 252 ms.

## 5. Sınırlar

- Son 2000 dolum, çok işlem yapan hesaplarda yalnızca birkaç günü kapsar (bu araştırmada medyan 61 gün; en kısa birkaç saat, uygun 5 cüzdanda 10–95 gün).
- Fonlama ödemeleri DNA'ya dahil değil (kısa tutmalarda etkisi küçük).
- Kaldıraç kopyalanmaz; gölge 100 $ kaldıraçsız ölçer. Kaynağın kaldıraçlı düşüşü bizim için daha küçüktür ama yön aynıdır.
- Liderlik tablosu getirisi (roi) yatırma/çekmelerle bozulabiliyor; bu yüzden karar dolumlardan yeniden kurulan turlara dayanır.
- Bu belge ve uygulamadaki Havuz sekmesi gerçek para önerisi değildir. Gerçek işlem modu açılmadı ve bu çalışmayla açılmayacak.
