# 7.4 Kripton Gezegeni İndikatör Zekâsı — laboratuvar raporu

Kaynak: yalnızca herkese açık YouTube kanal/video sayfaları (@kriptongezegeni) ve TradingView'ın herkese açık gösterge sayfaları. Altyazılar oturum gerektirdiği için okunamadı; ücretli/VIP içerik ve kapalı kod kullanılmadı. Veri: Binance USDT-M 1 dk mumları, 19 coin, 2025-12-01 → 2026-11-30. Eğitim / doğrulama / dokunulmamış test ayrımı ve ödeme (%85, başa baş %54,05) ana karneyle aynıdır. Kâr garantisi yoktur.

## Katalog

Kanalda 1079 video; herkese açık sayfalardan 774 video kataloglandı, 628 video strateji/indikatör/sinyal içerikli olarak etiketlendi, 628 videonun açıklaması okundu. 191 açıklamada gösterge adı, 76 açıklamada "İndikatör İsmi" satırı, 137 açıklamada başarı iddiası var. 37 video 24 sınanabilir stratejiye dönüştürüldü. Video açıklamalarında aracı kurum ve borsa ortaklık bağlantıları bulunuyor (çıkar çatışması).

## Videolardaki göstergeler · kaynak erişimi ve karar

| Gösterge | Karar | Kaynak (TradingView herkese açık sayfa) | Neden |
|---|---|---|---|
| Heikin Ashi | eklendi | — | Standart formül. Yalnızca sinyal olarak; işlem fiyatı gerçek fiyattır. |
| WaveTrend [LazyBear] (WT_LB, WT_CROSS_LB) | eklendi | — | Yayımlanmış formül (10, 21; ±53). Orijinal sayfa aramada çıkmadı; türevleri açık kaynak. |
| Squeeze Momentum [LazyBear] | eklendi | OPEN-SOURCE · s0ar · 2018-04-04 | Yayımlanmış formül; türevleri açık kaynak. |
| QQE | eklendi | — | Standart formül (RSI 14, 5, 4,238). |
| QQE MOD [Mihkel00] | eklendi | OPEN-SOURCE · kestutisdigital · 2026-10-09 | Varsayılan ayarlar; orijinal sayfa aramada çıkmadı, türevleri açık kaynak. |
| Sine-Weighted MA ATR [InvestorUnknown] | eklendi | OPEN-SOURCE · InvestorUnknown · 2024-10-13 | Açık kaynak. Formül yazarın sayfadaki Pine örneğiyle doğrulandı: ağırlık sin(π(i+1)/n) × kapanış[i]. ATR türü (normal / sinüs ağırlıklı) ve varsayılan periyotlar sayfada yok; normal ATR 14, SWMA 20 kullanıldı. |
| SSL Channel [ErwinBeckers] | eklendi | — | Yayımlanmış formül (10). |
| SSL Hybrid [Mihkel00] | eklendi | OPEN-SOURCE · Mihkel00 · 2019-12-19 | Açık kaynak; SSL1 (HMA 60) temel çizgisi kullanıldı. |
| Range Filter Buy and Sell 5min [guikroth] | eklendi | OPEN-SOURCE · PHVNTOM_TRADER · 2022-12-21 | Açık kaynak (asıl yazar kaldırdı, aynı kodla yeniden yayımlandı). (100, 3) |
| Twin Range Filter [colinmck] | eklendi | OPEN-SOURCE · Mr-MT369 · 2025-07-28 | Yayımlanmış formül (27 × 1,6 · 55 × 2); türevleri açık kaynak. |
| Trend Strength Index | eklendi | — | Kapanış ile zaman korelasyonu (14). Videodaki sürüm belirsiz; birden çok açık kaynak sürümü var. |
| Chandelier Exit [everget] | eklendi | OPEN-SOURCE · everget · 2019-03-06 | Açık kaynak (22, 3, kapanışla). Yazarın GitHub deposundaki Pine koduyla satır satır doğrulandı. |
| HalfTrend [everget] | eklendi | OPEN-SOURCE · everget · 2021-01-24 | Açık kaynak (2, 2). Yazarın GitHub deposundaki Pine koduyla satır satır doğrulandı. |
| Zero Lag MACD Enhanced [albert.callisto] | eklendi | OPEN-SOURCE · albert.callisto · 2016-11-20 | Açık kaynak (12, 26, 9). |
| Connors RSI | eklendi | — | Standart formül (3, 2, 100). everget'in GitHub deposundaki Pine koduyla (Stochastic Connors RSI içindeki CRSI) doğrulandı. |
| EMA 100 | eklendi | — | Standart. |
| RSI 7 (çift RSI) | eklendi | — | Standart; ikinci RSI 14 ile kesişim. |
| EMA 50 / EMA 200 | mevcut | — | 7.3 kütüphanesinde vardı. |
| Stokastik RSI | mevcut | — | 7.3 kütüphanesinde vardı (14, 14, 3, 3). |
| MACD | mevcut | — | 7.3 kütüphanesinde vardı. |
| Supertrend | mevcut | — | 7.3 kütüphanesinde vardı (10, 3). Videodaki 'özel ayar' açıklamada yok. |
| Bollinger | mevcut | — | 7.3 kütüphanesinde vardı. |
| Ichimoku | mevcut | — | 7.3 kütüphanesinde vardı. |
| CCI | mevcut | — | 7.3 kütüphanesinde vardı. |
| Williams %R | mevcut | — | 7.3 kütüphanesinde vardı. |
| Hull MA | mevcut | — | 7.3 kütüphanesinde vardı. |
| ATR / ADX | mevcut | — | 7.3 kütüphanesinde vardı; kalite süzgeci olarak kullanılır. |
| RSI uyumsuzluğu | mevcut | — | 7.3 'uyumsuzluk' uzmanı teyitli (geç) pivotla çalışır; grafikteki pivot çizimi geleceği görür (repaint denetimi). |
| Machine Learning: Lorentzian Classification [jdehorty] | eklenmedi | OPEN-SOURCE · jdehorty · 2023-01-23 | Açık kaynak; fakat her mumda 2000 mumluk komşu araması 19 coin × 3 vadede canlı servis için ağır. Sıradaki aday. |
| QQE WR [racer8] | eklenmedi | OPEN-SOURCE · racer8 · 2020-03-31 | Açık kaynak; sayfa açıklamasında ayarlar yok, kod okunmadı. Standart QQE kullanıldı. |
| Normalized MACD [glaz] | eklenmedi | OPEN-SOURCE · glaz · 2015-02-21 | Açık kaynak; formül açıklamada yok. Standart MACD kullanıldı. |
| MA Emperor [EmperorBTC] | eklenmedi | OPEN-SOURCE · shawnteoh · 2021-04-28 | EMA kesişimi + Heikin Ashi teyidi; periyotlar açıklamada yok. |
| Open Close Cross Strategy R5 [JustUncleL] | elendi | OPEN-SOURCE · JustUncleL · 2019-10-02 | YENİDEN ÇİZER: yazarı herkese açık sayfasında 'NoRepaint' sürümü yayımlayıp geriye dönük sonucun o kadar iyi olmayacağını belirtiyor. |
| McDonald's Pattern [TORYS] | eklenmedi | — | Herkese açık aramada bulunamadı. |
| RSI Bands [LazyBear] | eşdeğer | — | RSI'nın 30/70 seviyelerine fiyat karşılığı; RSI seviye kesişimiyle aynı sinyal. |
| Envelope | eklenmedi | — | Yüzde ayarı açıklamada yok. |
| Otomatik trend çizgisi / destek-direnç / Fibonacci / formasyon / piyasa yapısı | elendi | — | Pivot tabanlı, sonradan çizilir (geleceği görür) ve öznel. Repaint denetiminde ölçüldü. |
| Kanalın VIP / Premium / Ultra sistemleri ve robotu | erişilmedi | — | Ücretli/kapalı. Satın alınmadı, erişim kısıtı aşılmadı. |
| Parabolic SAR | mevcut | — | 7.3 kütüphanesinde vardı (0,02 / 0,2). |
| Donchian Kanalı (DC) | mevcut | — | 7.3 kütüphanesinde vardı (20). |
| Keltner Kanalı | mevcut | — | 7.3 kütüphanesinde vardı (20, 1,5 ATR). |
| MFI | mevcut | — | 7.3 kütüphanesinde vardı (14). |
| ADX and DI [Money Miner] | eşdeğer | OPEN-SOURCE · FrancoTrading · 2016-05-13 | ADX / +DI / −DI 7.3 kütüphanesinde var; videodaki sürümün sayfası bulunamadı. |
| Hull Suite | eşdeğer | OPEN-SOURCE · mrsekhar · 2025-01-06 | Hull MA 7.3 kütüphanesinde var. Orijinal sayfa aramada çıkmadı; türevleri açık kaynak. |
| QQE Signals [colinmck] | eşdeğer | OPEN-SOURCE · colinmck · 2020-02-08 | Açık kaynak; QQE kesişim sinyali, kütüphanedeki QQE ile aynı. |
| MACD Custom Indicator MTF [ChrisMoody] | eşdeğer | OPEN-SOURCE · ChrisMoody · 2014-04-16 | Açık kaynak; MACD aynı. Üst zaman dilimi seçeneği yeniden çizer, kullanılmadı. |
| Stochastic Slow / Slow RSI | eşdeğer | — | Stokastik ve RSI kütüphanede var. |
| VuManChu Cipher B | eşdeğer | OPEN-SOURCE · vumanchu · 2019-11-11 | Açık kaynak; çekirdeği WaveTrend (eklendi). Para akışı ve uyumsuzluk katmanları eklenmedi. |
| Divergence for Many Indicators v4 [LonesomeTheBlue] | eşdeğer | OPEN-SOURCE · LonesomeTheBlue · 2020-12-25 | Açık kaynak; pivot tabanlı uyumsuzluk. 7.3 uyumsuzluk uzmanı teyitli pivotla aynı işi yapar. |
| Absolute Strength Histogram (ASH) | eklenmedi | OPEN-SOURCE · jiehonglim · 2019-08-18 | Açık kaynak; videodaki ayarlar açıklamada yok. Sıradaki aday. |
| Follow Line Indicator [Dreadblitz] (Angel Attack) | eklenmedi | OPEN-SOURCE · Dreadblitz · 2020-04-08 | Açık kaynak; ayarlar açıklamada yok. |
| Coral Trend [LazyBear] | eklenmedi | OPEN-SOURCE · LazyBear · 2015-01-14 | Açık kaynak; ayarlar açıklamada yok. |
| CM_Ultimate_MA_MTF [ChrisMoody] | eklenmedi | OPEN-SOURCE · ChrisMoody · 2014-07-28 | Açık kaynak; üst zaman dilimi (request.security) kullanır, canlıda yeniden çizer. |
| CM_Ultimate RSI MTF [ChrisMoody] (M_ULT_MTF) | eklenmedi | OPEN-SOURCE · ChrisMoody · 2014-08-25 | Açık kaynak; üst zaman dilimi kullanır, canlıda yeniden çizer. Tek zaman diliminde RSI ile aynı. |
| Magical Momentum Indicator | eklenmedi | OPEN-SOURCE · coingrabber · 2019-12-18 | Açık kaynak; formül açıklamada yok. |
| Pivot Point Supertrend [LonesomeTheBlue] | eklenmedi | OPEN-SOURCE · LonesomeTheBlue · 2020-04-15 | Açık kaynak; pivot tabanlı (pivot ancak N mum sonra teyit edilir). Supertrend kütüphanede var. |
| RSI HistoAlert Strategy [HPotter] | eklenmedi | OPEN-SOURCE · HPotter · 2014-08-07 | Açık kaynak; RSI histogram eşiği. Ayarlar açıklamada yok. |
| Traders Dynamic Index (TDI / TDIGM) | eklenmedi | OPEN-SOURCE · JustUncleL · 2016-08-23 | Açık kaynak; RSI + Bollinger türevi. Sıradaki aday. |
| HARSI (Heikin Ashi RSI) | eklenmedi | OPEN-SOURCE · javabgar · 2021-05-23 | Açık kaynak türevleri var; asıl sürüm belirsiz. |
| Madrid Moving Average Ribbon | eklenmedi | OPEN-SOURCE · Madrid · 2015-03-04 | Açık kaynak; EMA şeridi (EMA kesişimleri kütüphanede). |
| Guppy Multiple Moving Average (GMMA / EMA Guppy) | eklenmedi | OPEN-SOURCE · optictropic · 2018-03-03 | Açık kaynak; EMA şeridi. |
| Smoothed Heiken Ashi Candles | eklenmedi | OPEN-SOURCE · jackvmk · 2016-02-18 | Açık kaynak; Heikin Ashi ile aynı dolum sorunu (HA fiyatı gerçek fiyat değildir). |
| Fibonacci Bollinger Bands | eklenmedi | OPEN-SOURCE · Rashad · 2016-06-27 | Açık kaynak; Bollinger türevi. |
| Bjorgum SuperScript | eklenmedi | OPEN-SOURCE · Bjorgum · 2021-05-06 | Açık kaynak; birden çok göstergeyi birleştirir, ayarlar açıklamada yok. |
| Kaufman Adaptive Moving Average | eklenmedi | OPEN-SOURCE · everget · 2018-09-30 | Açık kaynak; ayarlar açıklamada yok. |
| IDEAL BB with MA | eklenmedi | OPEN-SOURCE · rautadarsh123 · 2021-11-16 | Açık kaynak; Bollinger + hareketli ortalama türevi. |
| Vortex Indicator | eklenmedi | — | TradingView yerleşik göstergesi; standart formül. Sıradaki aday. |
| Williams Fractals | elendi | — | Fraktal 2 mum sonra teyit edilir ama grafikte fraktal mumuna çizilir (pivot gibi geleceği görür). |
| Johnny's Trend Lines / Auto Trendline | elendi | OPEN-SOURCE · JonathanLeyva · 2024-05-15 | Pivot tabanlı trend çizgisi; sonradan çizilir. |
| RSI Boom Hunter Pro, TraderXO MACD, Psignal, AAFLI, BUYSELL, Makemoney, bt x | bulunamadı | — | Herkese açık TradingView aramasında bu adlarla gösterge bulunamadı (kapalı, kaldırılmış ya da adı farklı olabilir). |

OPEN-SOURCE: kod herkese açık. TradingView kod servisi oturum açmamış kullanıcıya kaynak vermediği için kod oradan okunmadı (aşılmadı); HalfTrend, Chandelier Exit ve Connors RSI yazarın herkese açık GitHub deposundaki Pine koduyla, Sine-Weighted MA ATR sayfadaki Pine örneğiyle doğrulandı. Diğerleri yayımlanmış tanımlardan yazıldı. Kapalı/ücretli kod kullanılmadı.

## Videolardaki stratejiler · sabit vade (dokunulmamış test, 01.09–30.11.2026)

| Strateji | Video | Kanalın iddiası | 1 dk | 3 dk | 5 dk | Onay |
|---|---|---|---|---|---|---|
| EMA 50 + Stokastik RSI + ATR | b4p2xeZ93ZI | 100 işlemde 83 başarılı / 17 başarısız (kâr al / zarar kes ile) | %48,92 (65067) | %50,21 (24074) | %46,68 (14395) | 0/3 |
| EMA + Squeeze Momentum + MACD | 6Ub7cwciXDM | — | %49,63 (53947) | %48,62 (18385) | %48,01 (11175) | 0/3 |
| Sine-Weighted MA ATR + Stokastik RSI + MACD | OQ2aAQSdl0Q | — | %47,91 (8846) | %49,83 (3189) | %45,58 (1336) | 0/3 |
| SSL Channel + EMA 100 + Trend Strength Index + MACD | Oj5BG9CyM_s, 0yrgTErDV8I | geçmiş sinyalleri sonradan silmiyor (yeniden çizmiyor) | %49,25 (22488) | %48,87 (7710) | %46,84 (4690) | 0/3 |
| Twin Range Filter + Supertrend | lJcrS1wDGT8 | 6 yılda tek bir hatalı sinyal | %48,51 (56839) | %46,55 (18521) | %45,64 (11225) | 0/3 |
| Range Filter + WaveTrend (WT_LB) | -qHyNBv07sM | %90 başarı oranı | %48,86 (68854) | %47,20 (23065) | %46,06 (13682) | 0/3 |
| SSL Hybrid + QQE MOD | hif-t128QV4 | 1 yıldır hatasız al-sat sinyali | %49,77 (168616) | %48,58 (58453) | %47,58 (35453) | 0/3 |
| Chandelier Exit + MACD + RSI | JMErXAfadHg | — | %49,49 (79448) | %47,93 (25089) | %45,76 (14801) | 0/3 |
| HalfTrend + Heikin Ashi | D0qbAmsuNhc | — | %50,25 (130557) | %48,31 (42459) | %47,93 (25182) | 0/3 |
| Zero Lag MACD + Williams %R | VOYUZy1CEZI | %99 al sinyali | %49,30 (152365) | %48,31 (54592) | %47,60 (33000) | 0/3 |
| Stokastik RSI + CCI | 8COAXtO6ENQ | — | %48,90 (50931) | %49,82 (13008) | %47,02 (10877) | 0/3 |
| Hull MA + CCI | 6rR8o1iWqvk | — | %49,44 (137040) | %48,47 (48916) | %47,38 (29319) | 0/3 |
| RSI + Stokastik RSI (dipte al) | j7UJD8NL400 | — | %52,03 (84076) | %52,07 (27904) | %51,87 (16566) | 0/3 |
| Bollinger + RSI + Stokastik RSI | K9L8lCLJdns, iuV9FGaQTEY | — | %51,98 (71281) | %52,26 (23901) | %51,97 (14280) | 0/3 |
| MACD + EMA 200 | AZPBNhDNdy4 | — | %50,31 (36828) | %49,08 (13086) | %47,53 (7863) | 0/3 |
| QQE + Supertrend + Connors RSI | wBQypOucmPQ | — | %48,90 (46418) | %46,68 (15189) | %45,86 (8991) | 0/3 |
| Supertrend + Heikin Ashi | u3Oyf5dI4VI | %99 | %49,55 (76166) | %47,25 (22618) | %45,86 (12979) | 0/3 |
| WaveTrend kesişimi | -kdgFP11SC0, VYdRmioCAV0 | — | %52,14 (50171) | %50,65 (17273) | %52,11 (10411) | 0/3 |
| Heikin Ashi renk değişimi (güçlü mum) | ijJ5nGhEvqk, SqTgCKr2Sv0 | %95 başarı (DfYbHi85yIM) | %49,96 (137740) | %48,89 (42357) | %50,72 (24454) | 0/3 |
| Ichimoku Tenkan/Kijun + bulut | lYc6Y4Yyh3w, Y0AGpBbDmwc | %99 (Y0AGpBbDmwc) | %49,78 (47971) | %48,09 (16419) | %47,82 (10312) | 0/3 |
| Stokastik RSI kesişimi | 1k-OHkdYcsc, bN98OQPiSO0 | — | %50,39 (277122) | %50,87 (95212) | %49,61 (57847) | 0/3 |
| Supertrend yön değişimi | zISd7QbujxM, 5JzLr877vjQ | — | %49,55 (76262) | %47,27 (22644) | %45,87 (12988) | 0/3 |
| RSI 30 / 70 | Z8JvvWidJBo, spo7y8YdEUk | — | %52,56 (60434) | %51,42 (20175) | %50,92 (12102) | 0/3 |
| Çift RSI kesişimi | Dc3pc0xDM_0 | %100 al-sat sinyali | %50,16 (470192) | %49,12 (167324) | %48,70 (102889) | 0/3 |

Hücre: test kazanma oranı (işlem sayısı). Başa baş %54,05.

## Videolardaki biçim · ters sinyale kadar tut (19 coin, 365 gün, kaldıraçsız)

| Strateji | 1 dk isabet · net | 5 dk isabet · net | 1 saat isabet · net | 1 saat %0,1 komisyonla |
|---|---|---|---|---|
| EMA 50 + Stokastik RSI + ATR | %34,5 · %-2244 (80460) | %34,8 · %457 (15927) | %31,1 · %-374 (1371) | %-511 |
| EMA + Squeeze Momentum + MACD | %24,6 · %-1518 (78559) | %25,3 · %-33 (15016) | %23,6 · %-637 (1156) | %-753 |
| Sine-Weighted MA ATR + Stokastik RSI + MACD | %44,6 · %-489 (19243) | %44,0 · %-317 (3954) | %47,2 · %139 (335) | %106 |
| SSL Channel + EMA 100 + Trend Strength Index + MACD | %34,5 · %-359 (46298) | %34,1 · %91 (9038) | %34,5 · %-149 (615) | %-210 |
| Twin Range Filter + Supertrend | %37,3 · %-1404 (107684) | %37,4 · %-246 (17832) | %39,5 · %-106 (1339) | %-240 |
| Range Filter + WaveTrend (WT_LB) | %35,6 · %-2947 (269074) | %34,7 · %-2248 (54083) | %39,4 · %201 (4251) | %-226 |
| SSL Hybrid + QQE MOD | %36,8 · %-1867 (422728) | %36,4 · %-841 (84289) | %36,5 · %-921 (6872) | %-1609 |
| Chandelier Exit + MACD + RSI | %36,2 · %-2481 (258032) | %34,8 · %-1317 (50731) | %37,1 · %224 (3807) | %-158 |
| HalfTrend + Heikin Ashi | %35,8 · %-1789 (513660) | %34,9 · %-1911 (99045) | %34,9 · %-488 (7480) | %-1238 |
| Zero Lag MACD + Williams %R | %31,5 · %-2372 (360681) | %31,8 · %-1008 (72479) | %33,7 · %-94 (5762) | %-671 |
| Stokastik RSI + CCI | %36,4 · %-2036 (83502) | %36,8 · %-291 (16576) | %33,9 · %-183 (1471) | %-330 |
| Hull MA + CCI | %29,2 · %-1731 (355242) | %28,9 · %-664 (72029) | %30,7 · %193 (5930) | %-401 |
| RSI + Stokastik RSI (dipte al) | %65,9 · %2100 (116053) | %66,0 · %1111 (23576) | %66,9 · %-110 (2008) | %-311 |
| Bollinger + RSI + Stokastik RSI | %65,7 · %2060 (110354) | %65,8 · %1179 (22672) | %66,8 · %-148 (1936) | %-341 |
| MACD + EMA 200 | %30,7 · %-106 (38183) | %30,6 · %-98 (7661) | %30,0 · %62 (583) | %3 |
| QQE + Supertrend + Connors RSI | %36,4 · %-1636 (90472) | %38,2 · %513 (15603) | %34,5 · %-933 (1302) | %-1063 |
| Supertrend + Heikin Ashi | %34,5 · %-3478 (306835) | %33,6 · %-1469 (51766) | %36,6 · %-120 (3914) | %-512 |
| WaveTrend kesişimi | %64,3 · %791 (65073) | %63,6 · %-315 (12575) | %62,8 · %-382 (1028) | %-485 |
| Heikin Ashi renk değişimi (güçlü mum) | %43,6 · %-1341 (322979) | %44,2 · %-698 (52283) | %45,8 · %435 (3554) | %79 |
| Ichimoku Tenkan/Kijun + bulut | %32,9 · %-985 (90030) | %33,0 · %-311 (18360) | %31,7 · %-480 (1496) | %-629 |
| Stokastik RSI kesişimi | %57,4 · %-811 (547149) | %57,4 · %-351 (112427) | %57,2 · %-468 (9380) | %-1410 |
| Supertrend yön değişimi | %34,5 · %-3420 (307552) | %33,6 · %-1445 (51852) | %36,6 · %-139 (3932) | %-533 |
| RSI 30 / 70 | %65,9 · %1606 (71600) | %64,0 · %-586 (13630) | %67,2 · %190 (1233) | %67 |
| Çift RSI kesişimi | %29,5 · %-4183 (1943533) | %28,8 · %-1802 (406326) | %28,6 · %283 (33627) | %-3100 |

Net: işlem başı yüzde getirilerin toplamı (komisyonsuz, kayma yok). Trend izleyen kurallarda isabetin %30–40 olması tek başına kötü değildir; belirleyici olan nettir.

## İddia sınaması · b4p2xeZ93ZI (BTC 1 dk, 15069 sinyal)

Videoda: "100 işlemde 83 başarılı / 17 başarısız" (kâr al / zarar kes ile). Burada aynı kural 365 günün bütün sinyallerine uygulandı; aynı dakikada ikisi de değerse kayıp sayıldı; komisyon yok.

| Zarar kes | Kâr/zarar oranı | İşlem | İsabet | Başa baş | Beklenti (R) | En iyi 100'lük pencere | ≥ 83/100 pencere |
|---|---|---|---|---|---|---|---|
| 1.0 ATR | 0.5 | 14613 | %61,66 | %66,67 | -0.0750 | 81/100 | %0,00 |
| 1.0 ATR | 1.0 | 14122 | %49,46 | %50,00 | -0.0108 | 68/100 | %0,00 |
| 1.0 ATR | 1.5 | 13730 | %40,66 | %40,00 | +0.0166 | 60/100 | %0,00 |
| 1.0 ATR | 2.0 | 13425 | %34,60 | %33,33 | +0.0380 | 49/100 | %0,00 |
| 1.5 ATR | 0.5 | 13573 | %63,86 | %66,67 | -0.0421 | 85/100 | %0,08 |
| 1.5 ATR | 1.0 | 12575 | %49,72 | %50,00 | -0.0056 | 67/100 | %0,00 |
| 1.5 ATR | 1.5 | 11871 | %40,67 | %40,00 | +0.0168 | 55/100 | %0,00 |
| 1.5 ATR | 2.0 | 11252 | %34,25 | %33,33 | +0.0276 | 50/100 | %0,00 |
| 2.0 ATR | 0.5 | 12359 | %64,79 | %66,67 | -0.0282 | 82/100 | %0,00 |
| 2.0 ATR | 1.0 | 10990 | %49,81 | %50,00 | -0.0038 | 68/100 | %0,00 |
| 2.0 ATR | 1.5 | 10091 | %40,18 | %40,00 | +0.0046 | 57/100 | %0,00 |
| 2.0 ATR | 2.0 | 9280 | %33,62 | %33,33 | +0.0086 | 48/100 | %0,00 |

## Tek başına göstergeler · 1 dk

| Olay | Eğitim | Doğrulama | Test | Karar |
|---|---|---|---|---|
| Connors RSI 10 / 90 bölgesinden çıkış | %51,70 (181406) | %49,65 | %51,07 (88039) | aday |
| Bollinger bandına geri dönüş | %50,48 (307856) | %50,29 | %51,25 (137338) | aday |
| WaveTrend kesişimi (±53 bölgesinde) | %49,71 (109169) | %51,34 | %52,14 (50171) | tersi aday |
| RSI 30 / 70 bölgesinden çıkış | %49,49 (129320) | %50,88 | %52,56 (60434) | tersi aday |
| Ichimoku Tenkan / Kijun kesişimi | %49,45 (250357) | %49,41 | %50,16 (112745) | tersi aday |
| Williams %R −80 / −20 bölgesinden çıkış | %49,13 (719966) | %49,85 | %50,80 (325239) | tersi aday |
| Stokastik RSI K/D kesişimi (20 / 80 bölgesinden) | %49,04 (598509) | %49,46 | %50,39 (277122) | tersi aday |
| CCI ±100 bölgesinden çıkış | %49,02 (487633) | %49,82 | %50,42 (222502) | tersi aday |
| Squeeze Momentum sıfır kesişimi | %48,79 (257022) | %48,94 | %49,77 (116564) | tersi aday |
| Heikin Ashi renk değişimi | %48,44 (1271524) | %49,07 | %49,87 (561989) | tersi aday |
| Zero Lag MACD sinyal kesişimi | %48,03 (682189) | %48,99 | %50,02 (307638) | tersi aday |
| Çift RSI kesişimi (RSI 7 / RSI 14) | %48,01 (1059557) | %49,08 | %50,16 (470192) | tersi aday |
| QQE yön değişimi | %47,79 (304093) | %48,76 | %50,05 (140988) | tersi aday |
| MACD sinyal kesişimi | %47,76 (410097) | %48,68 | %50,20 (186868) | tersi aday |
| HalfTrend al / sat sinyali | %47,70 (266528) | %49,16 | %50,24 (131263) | tersi aday |
| Hull MA eğim dönüşü | %47,66 (569322) | %49,13 | %49,94 (255886) | tersi aday |
| QQE MOD mavi / kırmızı çubuk başladı | %47,57 (410772) | %48,66 | %49,83 (186582) | tersi aday |
| Chandelier Exit al / sat sinyali | %47,32 (223747) | %48,58 | %49,51 (108745) | tersi aday |
| Sine-Weighted MA ATR bant kırılımı | %47,23 (235255) | %48,24 | %49,59 (110882) | tersi aday |
| SSL Hybrid SSL1 yön değişimi | %47,00 (340774) | %48,25 | %49,91 (157564) | tersi aday |
| Supertrend yön değişimi | %46,87 (156183) | %48,27 | %49,55 (76262) | tersi aday |
| SSL Channel yön değişimi | %46,87 (462382) | %48,61 | %49,71 (212621) | tersi aday |
| Range Filter al / sat sinyali | %46,76 (151752) | %48,40 | %48,79 (72112) | tersi aday |
| Twin Range Filter al / sat sinyali | %46,76 (314638) | %48,22 | %49,78 (148235) | tersi aday |

## Tek başına göstergeler · 3 dk

| Olay | Eğitim | Doğrulama | Test | Karar |
|---|---|---|---|---|
| Connors RSI 10 / 90 bölgesinden çıkış | %51,72 (65515) | %52,84 | %51,16 (29476) | aday |
| RSI 30 / 70 bölgesinden çıkış | %51,51 (45936) | %52,52 | %51,42 (20175) | aday |
| WaveTrend kesişimi (±53 bölgesinde) | %51,24 (37502) | %51,51 | %50,65 (17273) | aday |
| Bollinger bandına geri dönüş | %51,18 (106786) | %52,68 | %52,15 (47661) | aday |
| Williams %R −80 / −20 bölgesinden çıkış | %49,88 (248112) | %51,41 | %50,28 (112036) | tersi aday |
| CCI ±100 bölgesinden çıkış | %49,87 (171075) | %50,63 | %49,77 (77381) | tersi aday |
| Stokastik RSI K/D kesişimi (20 / 80 bölgesinden) | %49,80 (212892) | %50,39 | %50,87 (95212) | tersi aday |
| Zero Lag MACD sinyal kesişimi | %49,06 (236389) | %49,20 | %49,38 (107996) | tersi aday |
| Ichimoku Tenkan / Kijun kesişimi | %48,91 (88788) | %48,32 | %48,86 (39395) | tersi aday |
| Heikin Ashi renk değişimi | %48,76 (443734) | %48,99 | %49,24 (197781) | tersi aday |
| MACD sinyal kesişimi | %48,70 (144086) | %48,88 | %48,68 (65488) | tersi aday |
| Hull MA eğim dönüşü | %48,49 (199474) | %48,55 | %49,10 (90102) | tersi aday |
| Çift RSI kesişimi (RSI 7 / RSI 14) | %48,48 (366792) | %49,68 | %49,12 (167324) | tersi aday |
| QQE yön değişimi | %48,41 (109239) | %47,91 | %48,23 (48866) | tersi aday |
| Squeeze Momentum sıfır kesişimi | %48,25 (90925) | %48,36 | %49,06 (40279) | tersi aday |
| QQE MOD mavi / kırmızı çubuk başladı | %47,94 (145058) | %48,11 | %48,39 (65432) | tersi aday |
| SSL Channel yön değişimi | %47,77 (156482) | %48,63 | %48,30 (71434) | tersi aday |
| SSL Hybrid SSL1 yön değişimi | %47,71 (114638) | %48,53 | %48,06 (52432) | tersi aday |
| HalfTrend al / sat sinyali | %47,66 (90698) | %48,03 | %48,28 (42736) | tersi aday |
| Twin Range Filter al / sat sinyali | %47,29 (112038) | %48,72 | %47,51 (50386) | tersi aday |
| Sine-Weighted MA ATR bant kırılımı | %47,21 (79078) | %48,42 | %47,76 (35812) | tersi aday |
| Chandelier Exit al / sat sinyali | %46,65 (67373) | %48,65 | %47,81 (31880) | tersi aday |
| Range Filter al / sat sinyali | %46,58 (54813) | %48,19 | %47,20 (24484) | tersi aday |
| Supertrend yön değişimi | %46,52 (48179) | %48,38 | %47,27 (22644) | tersi aday |

## Tek başına göstergeler · 5 dk

| Olay | Eğitim | Doğrulama | Test | Karar |
|---|---|---|---|---|
| Connors RSI 10 / 90 bölgesinden çıkış | %52,44 (39271) | %51,78 | %50,46 (17429) | aday |
| WaveTrend kesişimi (±53 bölgesinde) | %52,32 (22999) | %50,64 | %52,11 (10411) | aday |
| Bollinger bandına geri dönüş | %51,71 (65021) | %50,59 | %51,41 (28966) | aday |
| RSI 30 / 70 bölgesinden çıkış | %51,62 (27915) | %49,19 | %50,92 (12102) | aday |
| Stokastik RSI K/D kesişimi (20 / 80 bölgesinden) | %50,55 (130696) | %49,56 | %49,61 (57847) | aday |
| CCI ±100 bölgesinden çıkış | %50,49 (104501) | %49,54 | %50,28 (47015) | aday |
| Williams %R −80 / −20 bölgesinden çıkış | %50,38 (150827) | %49,28 | %49,97 (68134) | aday |
| Heikin Ashi renk değişimi | %49,88 (270493) | %48,09 | %49,63 (121084) | tersi aday |
| Zero Lag MACD sinyal kesişimi | %49,31 (145278) | %48,95 | %48,98 (65144) | tersi aday |
| Çift RSI kesişimi (RSI 7 / RSI 14) | %49,18 (224019) | %48,39 | %48,70 (102889) | tersi aday |
| MACD sinyal kesişimi | %48,54 (87524) | %47,94 | %48,21 (38986) | tersi aday |
| Hull MA eğim dönüşü | %48,51 (122304) | %48,34 | %48,18 (54370) | tersi aday |
| SSL Hybrid SSL1 yön değişimi | %48,39 (69188) | %47,60 | %47,17 (31126) | tersi aday |
| Ichimoku Tenkan / Kijun kesişimi | %48,37 (55042) | %49,66 | %49,00 (24384) | tersi aday |
| Squeeze Momentum sıfır kesişimi | %48,22 (55573) | %49,22 | %49,14 (24727) | tersi aday |
| SSL Channel yön değişimi | %48,10 (94517) | %47,60 | %47,54 (42451) | tersi aday |
| QQE MOD mavi / kırmızı çubuk başladı | %47,97 (88971) | %48,03 | %47,50 (39615) | tersi aday |
| HalfTrend al / sat sinyali | %47,86 (54787) | %47,33 | %47,92 (25342) | tersi aday |
| QQE yön değişimi | %47,76 (66505) | %48,02 | %48,34 (29102) | tersi aday |
| Twin Range Filter al / sat sinyali | %47,70 (68689) | %47,23 | %46,96 (30473) | tersi aday |
| Sine-Weighted MA ATR bant kırılımı | %46,63 (47440) | %47,69 | %46,59 (21284) | tersi aday |
| Chandelier Exit al / sat sinyali | %46,31 (39250) | %48,24 | %45,65 (18199) | tersi aday |
| Range Filter al / sat sinyali | %46,04 (33152) | %47,42 | %46,28 (14371) | tersi aday |
| Supertrend yön değişimi | %44,66 (28189) | %48,12 | %45,87 (12988) | tersi aday |

## Robotun geliştirdiği kombinasyonlar (finalistler)

| Vade | Kombinasyon | Eğitim | Doğrulama | Holm p | Test | Test %95 alt | Durum |
|---|---|---|---|---|---|---|---|
| 1 dk | Ters: Stokastik RSI K/D kesişimi (20 / 80 bölgesinden) + Trend Strength Index işareti + Fiyat Bollinger alt / üst bölgesinde | %55,84 (7346) | %56,70 (2208) | 0.191 | %52,98 (3033) | %51,20 | golgede |
| 1 dk | Ters: Stokastik RSI K/D kesişimi (20 / 80 bölgesinden) + Sine-Weighted MA ATR durumu + Fiyat Bollinger alt / üst bölgesinde | %56,85 (1752) | %58,29 (525) | 0.794 | %53,06 (671) | %49,27 | golgede |
| 1 dk | Ters: Stokastik RSI K/D kesişimi (20 / 80 bölgesinden) + Fiyat EMA 100'ün üstünde / altında + Fiyat Bollinger alt / üst bölgesinde | %56,84 (1740) | %52,57 (506) | 1 | %55,07 (661) | %51,26 | golgede |
| 1 dk | Ters: Supertrend yön değişimi + HalfTrend yönü + Fiyat Ichimoku bulutunun üstünde / altında | %55,46 (7873) | %50,91 (2868) | 1 | %52,02 (3556) | %50,38 | golgede |
| 1 dk | Ters: MACD sinyal kesişimi + Fiyat Ichimoku bulutunun üstünde / altında + Fiyat Bollinger alt / üst bölgesinde | %56,04 (3014) | %53,35 (926) | 1 | %50,72 (1256) | %47,95 | golgede |
| 1 dk | Ters: Range Filter al / sat sinyali + HalfTrend yönü + Oynaklık uygun (ATR% yüzdeliği 0,2–0,9) | %55,21 (10261) | %51,90 (3256) | 1 | %52,73 (3869) | %51,15 | golgede |
| 1 dk | Ters: Range Filter al / sat sinyali + Trend Strength Index işareti + RSI dip (< 40) / tepe (> 60) bölgesinde | %55,39 (7010) | %54,27 (2239) | 1 | %53,74 (3221) | %52,02 | golgede |
| 1 dk | Ters: Twin Range Filter al / sat sinyali + HalfTrend yönü + Fiyat Bollinger alt / üst bölgesinde | %54,66 (36153) | %54,16 (10200) | 1 | %52,07 (14079) | %51,24 | golgede |
| 1 dk | Ters: SSL Hybrid SSL1 yön değişimi + HalfTrend yönü + RSI dip (< 40) / tepe (> 60) bölgesinde | %54,97 (13621) | %56,20 (4059) | 0.0962 | %52,05 (5727) | %50,76 | golgede |
| 1 dk | Ters: QQE MOD mavi / kırmızı çubuk başladı + HalfTrend yönü + RSI dip (< 40) / tepe (> 60) bölgesinde | %54,94 (13938) | %53,44 (4055) | 1 | %51,04 (5711) | %49,75 | golgede |
| 3 dk | Ters: Chandelier Exit al / sat sinyali + QQE yönü + RSI dip (< 40) / tepe (> 60) bölgesinde | %58,68 (1970) | %50,50 (598) | 1 | %50,89 (957) | %47,72 | golgede |
| 3 dk | Ters: Heikin Ashi renk değişimi + Supertrend yönü + RSI dip (< 40) / tepe (> 60) bölgesinde | %57,52 (1615) | %52,99 (451) | 1 | %51,77 (622) | %47,84 | golgede |
| 3 dk | Ters: Chandelier Exit al / sat sinyali + MACD sinyalin üstünde / altında + RSI dip (< 40) / tepe (> 60) bölgesinde | %57,38 (1490) | %51,27 (472) | 1 | %54,53 (640) | %50,66 | golgede |
| 3 dk | Ters: SSL Hybrid SSL1 yön değişimi + RSI dip (< 40) / tepe (> 60) bölgesinde + Güçlü Heikin Ashi mumu (fitilsiz) | %55,53 (18120) | %54,67 (5305) | 1 | %54,20 (8024) | %53,11 | golgede |
| 3 dk | Ters: Twin Range Filter al / sat sinyali + HalfTrend yönü + RSI dip (< 40) / tepe (> 60) bölgesinde | %55,68 (6139) | %52,31 (1709) | 1 | %53,46 (2430) | %51,47 | golgede |
| 3 dk | Ters: SSL Hybrid SSL1 yön değişimi + RSI dip (< 40) / tepe (> 60) bölgesinde + Oynaklık uygun (ATR% yüzdeliği 0,2–0,9) | %55,17 (17084) | %54,33 (4949) | 1 | %54,13 (7229) | %52,98 | golgede |
| 3 dk | Ters: SSL Channel yön değişimi + Supertrend yönü + RSI dip (< 40) / tepe (> 60) bölgesinde | %56,97 (1471) | %47,53 (446) | 1 | %53,28 (610) | %49,31 | elendi |
| 3 dk | Ters: Chandelier Exit al / sat sinyali + Trend Strength Index işareti + RSI dip (< 40) / tepe (> 60) bölgesinde | %56,20 (3009) | %52,07 (868) | 1 | %53,75 (1254) | %50,98 | golgede |
| 3 dk | Ters: Twin Range Filter al / sat sinyali + QQE yönü + RSI dip (< 40) / tepe (> 60) bölgesinde | %55,31 (11857) | %51,95 (3392) | 1 | %52,67 (5280) | %51,32 | golgede |
| 3 dk | Ters: Twin Range Filter al / sat sinyali + QQE yönü + Fiyat Bollinger alt / üst bölgesinde | %55,25 (12692) | %52,51 (3691) | 1 | %52,32 (5780) | %51,03 | golgede |
| 5 dk | Ters: Range Filter al / sat sinyali + MACD sıfırın altında (al) / üstünde (sat) + Zero Lag MACD sinyalin üstünde / altında | %58,10 (2370) | %52,09 (645) | 1 | %50,88 (1022) | %47,82 | golgede |
| 5 dk | Ters: Sine-Weighted MA ATR bant kırılımı + RSI dip (< 40) / tepe (> 60) bölgesinde + Trend gücü var (ADX ≥ 20) | %57,27 (5303) | %54,79 (1524) | 1 | %54,83 (2079) | %52,69 | golgede |
| 5 dk | Ters: Range Filter al / sat sinyali + Zero Lag MACD sinyalin üstünde / altında + RSI dip (< 40) / tepe (> 60) bölgesinde | %58,19 (1806) | %51,76 (483) | 1 | %49,38 (727) | %45,76 | golgede |
| 5 dk | Ters: Sine-Weighted MA ATR bant kırılımı + RSI dip (< 40) / tepe (> 60) bölgesinde + Güçlü Heikin Ashi mumu (fitilsiz) | %56,81 (9150) | %54,43 (2515) | 1 | %53,79 (3711) | %52,18 | golgede |
| 5 dk | Ters: Supertrend yön değişimi + HalfTrend yönü + Trend gücü var (ADX ≥ 20) | %57,92 (1975) | %47,79 (565) | 1 | %58,90 (747) | %55,34 | elendi |
| 5 dk | Ters: Supertrend yön değişimi + Fiyat EMA 200'ün üstünde / altında + RSI dip (< 40) / tepe (> 60) bölgesinde | %57,01 (5750) | %52,92 (1595) | 1 | %52,66 (2385) | %50,66 | golgede |
| 5 dk | Ters: Supertrend yön değişimi + Squeeze Momentum işareti + HalfTrend yönü | %57,79 (2066) | %50,15 (652) | 1 | %62,04 (835) | %58,70 | golgede |
| 5 dk | Ters: Sine-Weighted MA ATR bant kırılımı + RSI dip (< 40) / tepe (> 60) bölgesinde + Fiyat Bollinger alt / üst bölgesinde | %56,58 (10976) | %53,75 (2975) | 1 | %54,70 (4355) | %53,21 | golgede |
| 5 dk | Ters: Range Filter al / sat sinyali + Zero Lag MACD sinyalin üstünde / altında + Fiyat Bollinger alt / üst bölgesinde | %57,58 (2388) | %51,42 (667) | 1 | %50,50 (1004) | %47,41 | golgede |
| 5 dk | Ters: QQE yön değişimi + Squeeze Momentum işareti + RSI dip (< 40) / tepe (> 60) bölgesinde | %56,47 (5445) | %54,63 (1534) | 1 | %54,00 (2189) | %51,90 | golgede |

## Yeniden çizim · geleceği görme · sahte sinyal

- Dip-tepe (pivot 5/5), 5 dk: grafikte pivot mumuna çizilen sinyal sonraki mumda %81,55 (208718), canlıda ancak 5 mum sonra görülebilen aynı sinyal %49,50 (207033).
- Heikin Ashi renk dönüşü, 5 dk: HA fiyatıyla dolum %78,63, gerçek fiyatla %49,49 (474770 sinyal).
- Mum kapanmadan görünüp kapanışta kaybolan sinyaller: Heikin Ashi renk dönüşü %23,5 (141326 / 602412); SMA(yüksek, 10) yukarı kesişimi (SSL yön koşulu) %39,1 (83458 / 213645); EMA 50 yukarı kesişimi %36,3 (42321 / 116587).
- Sine-Weighted MA ATR [InvestorUnknown]: sayfa açıklamasındaki Pine örneği ham metinden okundu. SWMA ağırlıkları sin(π·(i+1)/uzunluk), toplamı 1'e normalleştirilir ve close[i] ile toplanır; NEXORA aynı formülü kullanır (klasik SWMA'da payda uzunluk+1'dir). Örnek fonksiyon `src` girdisini kullanmayıp her zaman kapanışı alır; varsayılan kaynak kapanış olduğundan sonuç değişmez. ATR için normal ATR ya da sinüs ağırlıklı ATR seçilebiliyor; varsayılan seçim ve periyotlar sayfada yok, NEXORA normal (Wilder) ATR 14 ve SWMA 20 kullanır. 'Özel zaman dilimi' seçeneği request.security kullanır (canlıda yeniden çizer); NEXORA kullanmaz. Düzeltme: 7.4'ün ilk raporundaki 'örnek kod SWMA'yı kapanışa eşitliyor' tespiti yanlıştı; sayfanın biçimlendirilmiş metninde [i] italik etiketi sayılıp silindiği için öyle görünüyordu.
- request.security(...) ile üst zaman dilimi değeri, o mum kapanana kadar canlıda değişir (gerçek zamanlı yeniden çizim); lookahead açıkken geçmişte geleceği görür. NEXORA üst zaman dilimi verisi kullanmaz, yalnızca kapanmış 1 / 3 / 5 dk mumlarla karar verir.
- Open Close Cross Strategy R5 (3owzcIuylu4 videosundaki göstergelerden): yazarı herkese açık sayfasında ayrı bir "NoRepaint" sürümü yayımlayıp geriye dönük sonucun o kadar iyi olmayacağını belirtiyor. NEXORA bu göstergeyi kullanmaz.

