# 7.3 Scalping AI Master Robot: araştırma raporu

Tarih: 04.12.2026 · Kapsam: yalnızca Scalping grubu (PAPER) · Sonuç özeti: **onaylı strateji yok, aktif işlem açılmıyor**.

Bu rapor bir kârlılık iddiası değildir. Buradaki bütün oranlar geçmiş veriden ölçülmüştür. Kısa vadeli sabit vadeli işlemde geçmiş sonuç geleceği garanti etmez.

## 1. Başlangıç kaynağı: Trader's Landing

Sahibin verdiği başlangıç videosu: <https://www.youtube.com/watch?v=1oFl9a_TNGc>. Kanalın test tablosu: <https://traderslanding.net/results/>.

Bu sunucunun ağ kuralı youtube.com ve traderslanding.net adreslerine doğrudan erişime izin vermedi. Videonun dökümü ve tablonun kendisi okunamadı. Aşağıdaki bilgiler web aramasında listelenen sayfa özetlerinden alındı:

- [Test Results](https://traderslanding.net/results/)
- [Great Win Rate + High Profit Crypto Scalping (RSI + VWAP + EMA)](https://traderslanding.net/videos/great-win-rate-high-profit-crypto-scalping-rsi-vwap-ema)
- [SUPER SCALPING (Rumble yansısı)](https://rumble.com/vqu3b2-super-scalping-5-minute-ema-stochastic-scalping-strategy-high-winrate-strat.html)

Bu yüzden kanalın sayıları doğrulanmamış iddia olarak ele alındı.

| Kanalın sistemi | Kural (özet) | Kanalın bildirdiği | 100 işlemde %95 güven aralığı (bizim hesap) |
|---|---|---|---|
| "Scalp the Hidden V" | RSI + VWAP + EMA, gizli uyumsuzluk; BTC/ETH 5 dk; risk/ödül 1:1 (dinamik) | 100 işlem, kazanma %73 | %63,6 – %80,7 |
| "Do the Needful" (SUPER SCALPING) | EMA 150 / 50 dizilişi + Stokastik 20/80'den dönüş; NIFTY 50 5 dk; risk/ödül 1:2 | 100 işlem, kazanma %43, PF 1,51 | %33,7 – %52,8 |

Bu sayılar neden doğrudan kullanılamaz:

1. **Ölçüm birimi farklı.** Kanalın testleri zarar durdur / kâr al hedefli işlemlerdir; işlem hedefe ya da zarar durdura değince kapanır. Sabit vadeli işlemde ise sonuç, tam vade anındaki fiyatın giriş fiyatına göre yönüdür. Hedef yoktur. Bir sistemin 1:2 risk/ödülle %43 kazanması, aynı girişin 1–5 dk sonra doğru yönde olma oranı hakkında bilgi vermez.
2. **Örneklem küçük ve tek kişi tarafından seçilmiş.** 100 işlemin güven aralığı ±8–9 puan genişliktedir. İşlem kaydı yayımlanmamış ve bağımsız tekrar yok. Kanal her ay birçok sistem test ediyor; en iyi görünenin seçilmesi çoklu test yanlılığı yaratır.
3. **Piyasa ve vade farklı.** Kanalın sistemlerinin biri hisse endeksinde (NIFTY 50), diğeri 5 dk mumda tanımlıdır. Biz 1/3/5 dk sabit vadede, 20 kripto vadeli sözleşmede ölçtük.

Uyarlama şu şekilde yapıldı. Her kural, mum kapanışında yön kararı veren bir "uzman" hâline getirildi. Hedef ve zarar durdur yoktur. Karar, kapanmış mumdan sonraki ilk fiyatla girer ve tam vadede puanlanır.

- **Trend Master:** EMA 50/200 trendinde Stokastik 20/80 dönüşü (Do the Needful'dan), EMA 5/8/13 şeridinin yeniden dizilmesi, Supertrend ve ADX ≥ 20 teyidi.
- **VWAP Sniper** ve **Divergence Hunter:** RSI + VWAP + EMA ile gizli ve klasik uyumsuzluk (Hidden V'den).

Diğer uzmanlar araştırmadaki genel kısa vade bulgularından kuruldu:

- Momentum Hunter
- Reversal Master
- Breakout Hunter
- Volume Intelligence
- Order Flow Sniper
- Squeeze Detector
- Adaptive AI Master

Her uzman 1, 3 ve 5 dk vadede ayrı ayrı test edildi.

## 2. Veri

| Kaynak | Ne için | Ayrıntı |
|---|---|---|
| Binance USDT-M vadeli 1 dk mum arşivi ([data.binance.vision](https://data.binance.vision)) | Backtest | 365 gün (01.12.2025 → 30.11.2026); açılış, yüksek, düşük, kapanış, hacim, taker alış hacmi |
| Hyperliquid WebSocket (trades, bbo) ve REST candleSnapshot | Canlı ölçüm (işlem akışından 1 dk mum, en iyi alış/satıştan orta fiyat) ve açılışta mum tohumlama | Sunucudaki nexora-scalp servisi |
| Hyperliquid metaAndAssetCtxs (saatte bir) | Likidite süzgeci | 24 saat hacim ≥ 5 milyon $; listeden çıkan coin elenir |

Coinler: BTC, ETH, SOL, BNB, XRP, DOGE, ADA, AVAX, LINK, SUI, TRX, DOT, LTC, BCH, APT, NEAR, ARB, OP, INJ ve TON. **TON Hyperliquid'de listeden çıkarıldığı için elendi**; backtestte 19 coin kaldı. Canlı radar aynı listeyi kullanır ve likidite süzgecinden geçmeyen coini (örneğin 24 saat hacmi 5 milyon $'ın altındaki INJ) karara almaz. Bu yüzden canlıda izlenen coin sayısı 20'nin altında kalabilir; süzgeç gevşetilmedi.

Gösterge verisi: emir defteri dengesizliği (OBI) geçmişte kaydedilmediği için backtestte yoktur. Bu yüzden canlıda yalnızca izlenir ve işlem kararına girmez. CVD, Binance arşivindeki gerçek taker alış hacminden hesaplanır.

## 3. Taban oranlar: sinyalsiz piyasa nasıl davranıyor?

Strateji eklemeden önce aynı arşivde ham yön istatistiği ölçüldü. Ölçüm 19 coin + TON üzerinde, 365 gün boyunca, birbirine değmeyen mumlarla yapıldı.

| Ölçü | 1 dk | 3 dk | 5 dk |
|---|---|---|---|
| Fiyat değişmeden kapanan mum (berabere) | BTC %2,4 · ETH %1,4 · DOT %23,5 · ADA %22,7 | BTC %0,5 · DOT %15,3 | BTC %0,3 · DOT %12,3 |
| Bir önceki mumla aynı yönde kapanma | %48,4 – %49,8 (TRX %51,9) | %48,4 – %49,7 | %48,1 – %49,4 |
| Büyük hareketten (|z| > 2,5) sonra ters yönde kapanma | %52,2 – %54,7 | %52,0 – %55,4 | %51,0 – %56,2 |

Bu tablodan çıkan sonuçlar:

- Kısa vadede fiyat, bir önceki mumu **izlemekten çok hafifçe tersine döner**. Bu yüzden trend ve momentum takibi taban olarak %50'nin altında başlar.
- En güçlü basit etki, büyük hareket sonrası dönüştür. Ortalama %53–55 civarındadır, yani %85 ödemede başa baş olan **%54,05'e ancak dayanır**.
- Fiyat adımı kaba olan coinlerde (DOT, ADA, NEAR, OP) berabere oranı çok yüksektir. Berabere iade sayılır ve kazanma oranına girmez, ama işlem sayısını azaltır. TON'da beraberlik %45'tir.

## 4. Fiyat kaynağı uyumu: Binance ≠ Hyperliquid ≠ Pocket Option

Backtest Binance fiyatıyla, canlı ölçüm Hyperliquid fiyatıyla yapılır. İkisinin aynı dakikada aynı yönü verme oranı ölçüldü. Dönem 01–03.12.2026; değişmeyen mumlar hariç tutuldu.

| Coin | 1 dk | 3 dk | 5 dk |
|---|---|---|---|
| BTC | %95,3 (n=3.839) | %98,1 | %96,5 |
| ETH | %94,8 | %96,9 | %97,5 |
| SOL | %93,5 | %96,6 | %97,4 |
| XRP | %89,8 | %93,4 | %97,2 |
| DOGE | %84,6 | %91,9 | %93,9 |

1 dk vadede sonuçların %5–15'i kaynağa göre değişebilir. Başa baş çizgisine 1–2 puan yakın bir kenar bu farkla kolayca kaybolur. Pocket Option kendi fiyat beslemesini kullanır ve bu fiyat dışarıdan alınamaz. Bu yüzden uygulamadaki her sonuç "Hyperliquid fiyatıyla sanal ölçüm" olarak etiketlenir.

## 5. Backtest bulguları (ayrıntı: [strateji_karneleri.md](strateji_karneleri.md))

Yöntem:

- **Dönemler zaman sırasıyla bölündü:** eğitim 03.12.2025 → 30.06.2026, doğrulama 01.07 → 31.08.2026, dokunulmamış test 01.09 → 30.11.2026. Sınırlarda 1 saat ambargo uygulandı.
- **Doğrulama:** tek yönlü kesin binom testi ve Holm düzeltmesi.
- **Test:** Wilson %95 alt sınırı başa başın üstünde olmalı ve n ≥ 200.
- **Walk-forward:** önceki 3 ayda seçim yapılıp sonraki ay ölçüldü.
- **Monte Carlo:** 5.000 tekrar, gün blokları.

Toplam simüle edilen sinyal işlemi: **9.282.556**.

| Sonuç | Değer |
|---|---|
| Onaylı strateji × vade | **0 / 30** |
| Onaylı strateji × vade × coin | **0 / 570** (doğrulamayı geçen 2; testte düştüler) |
| Başa başa en yakın | Adaptive AI Master 5 dk: test %54,94 (GA %53,49–%56,38; Holm p = 0,062). Reversal Master 5 dk: test %54,39 (GA %53,18–%55,59) |
| Momentum takibi (Trend, Momentum, Breakout, Volume, Order Flow) | testte %46–%50; taban orana uygun |
| Sinyal skoru kalibrasyonu | **Ters yönde**: 1 dk'da skor 0–40 → %51,1, skor 70–100 → %48,2. Skor olasılık olarak kullanılamaz |
| Ters yön hipotezi (Breakout Hunter ters, 5 dk) | doğrulama %55,43, test %55,43 (GA %54,72–%56,15). Ancak test verisi görüldükten sonra tanımlandı; bu yüzden **yalnızca canlı gölgede** ölçülür, aktif işlem açmaz |
| Onaysız örnek portföy (doğrulamada en iyi 5 hücre, Risk Koruyucu ile) | test döneminde **−%59,1**; en büyük düşüş %62,1; Monte Carlo zarar olasılığı %99,3 |

## 6. Kararlar

1. **Aktif hesap işlem açmaz.** Bir hücre ancak şu koşulların hepsini sağlarsa aktife geçer:
   - karnede onaylı olmak,
   - karantinada olmamak,
   - canlı gölgede en az 100 işlemle başa başın üstünde olmak.
   Bugün bu koşulu sağlayan hücre yok. Robot bütün sinyalleri sermayesiz gölgede ölçer.
2. **Sinyal skoru ile olasılık ayrıldı.** Uygulama skoru olasılık diye göstermez. Kalibre olasılık (testin Wilson alt sınırı) yalnızca onaylı hücrede gösterilir.
3. **Risk sınırları araştırma sonucuyla yükseltilmedi.** Ayrıntı [risk_raporu.md](risk_raporu.md) dosyasında. %85 ödemede p ≤ %54,05 iken Kelly payı sıfırdır.
4. **Öğrenme gölgede.** AI Master'ın gölge ağırlıkları her sonuçla güncellenir. Aktife geçmesi için 2.000 gözlemde log-kaybı en az %0,5 iyileşmeli ve sinyal kazanma oranının Wilson alt sınırı başa başın üstünde olmalı. Saatlik değerlendirme, son 7 günde güven aralığının üstü bile başa başın altında kalan stratejiyi karantinaya alır.
5. **Canlıda kanıt birikince ne olur:** Onay yalnızca yeni bir 365 günlük backtest karnesi ve canlı gölge teyidiyle gelir. Eşikler elle gevşetilmez.

## 7. Bilinen sınırlar

- Canlı gölge verisi sunucuda henüz birikmedi; sunucu güncellemesi sahibin onayını bekliyor. Buradaki canlı benzeri ekran görüntüleri, gerçek Binance verisinin (01–03.12.2026, 8 coin) sunucu kod yoluyla yeniden oynatılmasından üretildi. Sunucunun canlı sonucu değildir.
- Order Flow göstergeleri (CVD) Binance'in taker hacmine dayanır; Hyperliquid'de bu değer canlı işlem akışından hesaplanır. İki kaynak birebir aynı değildir.
- Backtestte işlem maliyeti yoktur (sabit vadede ödeme oranı maliyeti içerir). Backtestte giriş, karar anından sonraki ilk 1 dk mumun açılışı; vade fiyatı vadenin bittiği dakikanın kapanışıdır. Canlıda giriş, karardan sonraki ilk orta fiyattır (10 sn içinde gelmezse işlem geçersiz sayılır). Akış gecikmesi ölçülür ve Genel sekmesinde gösterilir.
