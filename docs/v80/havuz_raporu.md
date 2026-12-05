# 8.0 İndikatör Havuzu laboratuvar raporu

Üretim: 2026-12-05 08:05 UTC · Havuzda 47 gösterge (44 yön oyu; ADX ve ATR kalite, emir defteri yalnız canlı) · karar için en az 10 gösterge okunur · aynı bilgiyi veren göstergeler tek küme oyu kullanır.

Değerler `havuz_lab.py` çıktısıdır (Binance herkese açık arşivi). Kâr garantisi değildir; geçmiş sonuç geleceği göstermez.

## Scalping

Sabit vadeli ikili işlem (ödeme 0,85, başa baş %54,05); 20 coin, 1 / 3 / 5 dk

| Mum → vade | Durum | Küme | Eşik | Eğitim | Doğrulama (Holm p) | Test | Test alt sınır | Aylar | Okunan gösterge (ort / en az) |
|---|---|---|---|---|---|---|---|---|---|
| 1 dk → 1 dk | elendi | 17 | 0.03 | %53.33 (n=878517) | %52.97 (n=239476) (1) | %51.41 (n=383957) | %51.25 | 0 / 3 | 43.7 / 38 |
| 3 dk → 3 dk | gölge | 13 | 0.05 | %55.33 (n=21079) | %54.93 (n=6230) (0.511) | %54.51 (n=8127) | %53.43 | 2 / 3 | 43.7 / 38 |
| 5 dk → 5 dk | elendi | 13 | 0.03 | %53.91 (n=269626) | %53.35 (n=75917) (1) | %53.47 (n=115169) | %53.19 | 0 / 3 | 43.7 / 38 |

### Scalping · 1 dk — kümeler ve ağırlıklar

doğrulamada başa baş altında (örneklem dışında kâr etmedi)

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| RSI (7) + 14 | RSI (7), Keltner Kanalı (20, 1,5 ATR), RSI (14), Williams %R (14), Bollinger Bantları (20, 2), QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), Donchian Kanalı (20), EMA 5/8/13 şeridi, DMI +DI / −DI (14), ROC (9), SSL Channel (10), CCI (20), Momentum (10, ATR ile ölçekli), Hull MA (21), SSL Hybrid — SSL1 (HMA 60) | -0.0372 |
| Connors RSI (3, 2, 100) | Connors RSI (3, 2, 100) | -0.0337 |
| Göreli Hacim (20) | Göreli Hacim (20) | -0.0298 |
| Parabolic SAR (0,02 / 0,2) + 3 | Parabolic SAR (0,02 / 0,2), MACD (12, 26, 9), Trend Strength Index (14), QQE (RSI 14, 5, 4,238) | +0.0248 |
| Hacim Profili (120 mum, POC) + 1 | Hacim Profili (120 mum, POC), Ichimoku (9, 26, 52) | -0.0164 |
| Stochastic (14, 3, 3) + 1 | Stochastic (14, 3, 3), Stochastic RSI (14, 14, 3, 3) | -0.0157 |
| Heikin Ashi mumları (yalnız sinyal) + 1 | Heikin Ashi mumları (yalnız sinyal), WaveTrend [LazyBear] (10, 21; ±53) | -0.0155 |
| EMA 50 + 5 | EMA 50, EMA 100, Chandelier Exit (22, 3, kapanış), Sine-Weighted MA ATR (20; ATR 14 × 1,0), Supertrend (10, 3), EMA 9/21 | -0.0152 |
| Twin Range Filter (27 × 1,6 · 55 × 2) | Twin Range Filter (27 × 1,6 · 55 × 2) | -0.0134 |
| HalfTrend (2, 2) | HalfTrend (2, 2) | +0.0104 |
| CMF (20) | CMF (20) | +0.0090 |
| OBV | OBV | -0.0054 |
| Zero Lag MACD (12, 26, 9) | Zero Lag MACD (12, 26, 9) | -0.0050 |
| EMA 200 + 1 | EMA 200, VWAP (UTC gün oturumu) | -0.0041 |
| Range Filter (100, 3) | Range Filter (100, 3) | -0.0040 |
| MFI (14) | MFI (14) | -0.0018 |
| Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5) | Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5) | +0.0016 |

Elenen (1): Kümülatif Hacim Deltası

### Scalping · 3 dk — kümeler ve ağırlıklar

doğrulamada maliyet sonrası artı ama Holm düzeltmeli anlamlılık yok; canlıda gölgede ölçülür, aktif işlem açmaz

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3) + 23 | QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), RSI (7), Keltner Kanalı (20, 1,5 ATR), EMA 5/8/13 şeridi, RSI (14), Bollinger Bantları (20, 2), Williams %R (14), Donchian Kanalı (20), CCI (20), Momentum (10, ATR ile ölçekli), SSL Channel (10), ROC (9), DMI +DI / −DI (14), Sine-Weighted MA ATR (20; ATR 14 × 1,0), Twin Range Filter (27 × 1,6 · 55 × 2), Hull MA (21), EMA 9/21, Trend Strength Index (14), Parabolic SAR (0,02 / 0,2), HalfTrend (2, 2), SSL Hybrid — SSL1 (HMA 60), Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5), MACD (12, 26, 9), QQE (RSI 14, 5, 4,238) | -0.0527 |
| Connors RSI (3, 2, 100) | Connors RSI (3, 2, 100) | -0.0345 |
| Hacim Profili (120 mum, POC) + 1 | Hacim Profili (120 mum, POC), Ichimoku (9, 26, 52) | -0.0342 |
| Göreli Hacim (20) | Göreli Hacim (20) | -0.0275 |
| CMF (20) | CMF (20) | +0.0255 |
| Range Filter (100, 3) | Range Filter (100, 3) | -0.0123 |
| Stochastic (14, 3, 3) + 1 | Stochastic (14, 3, 3), Stochastic RSI (14, 14, 3, 3) | -0.0123 |
| EMA 50 + 3 | EMA 50, Chandelier Exit (22, 3, kapanış), EMA 100, Supertrend (10, 3) | -0.0073 |
| Heikin Ashi mumları (yalnız sinyal) + 1 | Heikin Ashi mumları (yalnız sinyal), WaveTrend [LazyBear] (10, 21; ±53) | -0.0066 |
| MFI (14) | MFI (14) | -0.0060 |
| OBV | OBV | -0.0041 |
| VWAP (UTC gün oturumu) + 1 | VWAP (UTC gün oturumu), EMA 200 | +0.0014 |
| Zero Lag MACD (12, 26, 9) | Zero Lag MACD (12, 26, 9) | +0.0003 |

Elenen (1): Kümülatif Hacim Deltası

### Scalping · 5 dk — kümeler ve ağırlıklar

doğrulamada başa baş altında (örneklem dışında kâr etmedi)

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3) + 23 | QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), EMA 5/8/13 şeridi, RSI (7), Keltner Kanalı (20, 1,5 ATR), RSI (14), SSL Channel (10), Donchian Kanalı (20), Williams %R (14), Bollinger Bantları (20, 2), CCI (20), Momentum (10, ATR ile ölçekli), ROC (9), Twin Range Filter (27 × 1,6 · 55 × 2), DMI +DI / −DI (14), Hull MA (21), Sine-Weighted MA ATR (20; ATR 14 × 1,0), EMA 9/21, HalfTrend (2, 2), SSL Hybrid — SSL1 (HMA 60), Trend Strength Index (14), Parabolic SAR (0,02 / 0,2), MACD (12, 26, 9), QQE (RSI 14, 5, 4,238), Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5) | -0.0582 |
| Stochastic (14, 3, 3) + 1 | Stochastic (14, 3, 3), Stochastic RSI (14, 14, 3, 3) | -0.0215 |
| Göreli Hacim (20) | Göreli Hacim (20) | -0.0206 |
| EMA 50 + 4 | EMA 50, Chandelier Exit (22, 3, kapanış), Supertrend (10, 3), EMA 100, VWAP (UTC gün oturumu) | -0.0204 |
| Connors RSI (3, 2, 100) | Connors RSI (3, 2, 100) | -0.0175 |
| Range Filter (100, 3) | Range Filter (100, 3) | -0.0140 |
| Hacim Profili (120 mum, POC) + 1 | Hacim Profili (120 mum, POC), Ichimoku (9, 26, 52) | -0.0135 |
| Zero Lag MACD (12, 26, 9) | Zero Lag MACD (12, 26, 9) | -0.0123 |
| CMF (20) | CMF (20) | -0.0101 |
| EMA 200 | EMA 200 | +0.0092 |
| OBV | OBV | -0.0040 |
| Heikin Ashi mumları (yalnız sinyal) + 1 | Heikin Ashi mumları (yalnız sinyal), WaveTrend [LazyBear] (10, 21; ±53) | -0.0040 |
| MFI (14) | MFI (14) | +0.0028 |

Elenen (1): Kümülatif Hacim Deltası

## Hyperliquid

15 dk mum, saat başı karar, 1 saat tutulan pozisyon (uzun / kısa / nakit); pozisyon değişiminde %0,13 gidiş-dönüş maliyet; 20 coin

| Mum → vade | Durum | Küme | Eşik | Eğitim | Doğrulama (Holm p) | Test | Test alt sınır | Aylar | Okunan gösterge (ort / en az) |
|---|---|---|---|---|---|---|---|---|---|
| 15 dk → 1 saat | elendi | 12 | 0.05 | -0.0033% / dönem (pozisyonlu 3211 / 100780, isabet %52.69) | -0.0043% / dönem (pozisyonlu 1013 / 29720, isabet %54.79) (1) | -0.0050% / dönem (pozisyonlu 1287 / 43660, isabet %53.54) | -0.0068% | 0 / 3 | 43.7 / 38 |

### Hyperliquid · 15 dk — kümeler ve ağırlıklar

doğrulamada maliyet sonrası eksi (örneklem dışında tutmadı)

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| Hacim Profili (120 mum, POC) + 2 | Hacim Profili (120 mum, POC), Ichimoku (9, 26, 52), EMA 100 | -0.0662 |
| QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3) + 24 | QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), EMA 5/8/13 şeridi, SSL Channel (10), RSI (7), Keltner Kanalı (20, 1,5 ATR), Bollinger Bantları (20, 2), CCI (20), Donchian Kanalı (20), Williams %R (14), RSI (14), Sine-Weighted MA ATR (20; ATR 14 × 1,0), HalfTrend (2, 2), SSL Hybrid — SSL1 (HMA 60), Trend Strength Index (14), ROC (9), DMI +DI / −DI (14), EMA 9/21, Hull MA (21), Momentum (10, ATR ile ölçekli), Parabolic SAR (0,02 / 0,2), MACD (12, 26, 9), Twin Range Filter (27 × 1,6 · 55 × 2), MFI (14), Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5), QQE (RSI 14, 5, 4,238) | -0.0519 |
| Heikin Ashi mumları (yalnız sinyal) + 1 | Heikin Ashi mumları (yalnız sinyal), WaveTrend [LazyBear] (10, 21; ±53) | -0.0373 |
| Supertrend (10, 3) + 1 | Supertrend (10, 3), Range Filter (100, 3) | +0.0308 |
| EMA 200 | EMA 200 | -0.0204 |
| Göreli Hacim (20) | Göreli Hacim (20) | -0.0204 |
| Stochastic (14, 3, 3) | Stochastic (14, 3, 3) | -0.0081 |
| OBV | OBV | +0.0061 |
| VWAP (UTC gün oturumu) + 2 | VWAP (UTC gün oturumu), EMA 50, Chandelier Exit (22, 3, kapanış) | -0.0049 |
| CMF (20) | CMF (20) | -0.0043 |
| Zero Lag MACD (12, 26, 9) | Zero Lag MACD (12, 26, 9) | +0.0027 |
| Connors RSI (3, 2, 100) | Connors RSI (3, 2, 100) | -0.0026 |

Elenen (2): Stochastic RSI (14, 14, 3, 3), Kümülatif Hacim Deltası

## BTC

BTCUSDT 4 saat ve günlük mum; bir sonraki mum boyunca tutulan pozisyon (uzun / kısa / nakit); pozisyon değişiminde %0,2 gidiş-dönüş maliyet

| Mum → vade | Durum | Küme | Eşik | Eğitim | Doğrulama (Holm p) | Test | Test alt sınır | Aylar | Okunan gösterge (ort / en az) |
|---|---|---|---|---|---|---|---|---|---|
| 4 saat → 4 saat | elendi | 7 | 0.08 | -0.0069% / dönem (pozisyonlu 1967 / 11728, isabet %59.33) | -0.0148% / dönem (pozisyonlu 610 / 3282, isabet %56.39) (1) | -0.0243% / dönem (pozisyonlu 942 / 5298, isabet %55.31) | -0.0350% | 5 / 29 | 43.8 / 43 |
| 1 gün → 1 gün | elendi | 2 | 0.05 | +0.0357% / dönem (pozisyonlu 588 / 1949, isabet %57.99) | -0.0170% / dönem (pozisyonlu 172 / 547, isabet %57.56) (1) | -0.0300% / dönem (pozisyonlu 286 / 883, isabet %50.7) | -0.1235% | 16 / 29 | 43.0 / 43 |

### BTC · 4 saat — kümeler ve ağırlıklar

doğrulamada maliyet sonrası eksi (örneklem dışında tutmadı)

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| Connors RSI (3, 2, 100) | Connors RSI (3, 2, 100) | -0.1576 |
| Stochastic (14, 3, 3) + 1 | Stochastic (14, 3, 3), Stochastic RSI (14, 14, 3, 3) | -0.0987 |
| WaveTrend [LazyBear] (10, 21; ±53) | WaveTrend [LazyBear] (10, 21; ±53) | +0.0587 |
| QQE (RSI 14, 5, 4,238) | QQE (RSI 14, 5, 4,238) | -0.0539 |
| Heikin Ashi mumları (yalnız sinyal) | Heikin Ashi mumları (yalnız sinyal) | -0.0495 |
| VWAP (UTC gün oturumu) | VWAP (UTC gün oturumu) | +0.0152 |
| RSI (7) + 1 | RSI (7), ROC (9) | +0.0046 |

Elenen (35): EMA 5/8/13 şeridi, EMA 9/21, EMA 50, EMA 200, Hull MA (21), Supertrend (10, 3), Ichimoku (9, 26, 52), Parabolic SAR (0,02 / 0,2), DMI +DI / −DI (14), RSI (14), MACD (12, 26, 9), CCI (20), Williams %R (14), Momentum (10, ATR ile ölçekli), Bollinger Bantları (20, 2), Keltner Kanalı (20, 1,5 ATR), Donchian Kanalı (20), OBV, MFI (14), CMF (20), Hacim Profili (120 mum, POC), Göreli Hacim (20), Kümülatif Hacim Deltası, Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5), QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), Sine-Weighted MA ATR (20; ATR 14 × 1,0), SSL Channel (10), SSL Hybrid — SSL1 (HMA 60), Range Filter (100, 3), Twin Range Filter (27 × 1,6 · 55 × 2), Trend Strength Index (14), Chandelier Exit (22, 3, kapanış), HalfTrend (2, 2), Zero Lag MACD (12, 26, 9), EMA 100

### BTC · 1 gün — kümeler ve ağırlıklar

doğrulamada maliyet sonrası eksi (örneklem dışında tutmadı)

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| Connors RSI (3, 2, 100) | Connors RSI (3, 2, 100) | -0.1613 |
| Stochastic RSI (14, 14, 3, 3) | Stochastic RSI (14, 14, 3, 3) | -0.0754 |

Elenen (42): EMA 5/8/13 şeridi, EMA 9/21, EMA 50, EMA 200, Hull MA (21), Supertrend (10, 3), Ichimoku (9, 26, 52), Parabolic SAR (0,02 / 0,2), DMI +DI / −DI (14), RSI (14), Stochastic (14, 3, 3), MACD (12, 26, 9), CCI (20), Williams %R (14), ROC (9), Momentum (10, ATR ile ölçekli), Bollinger Bantları (20, 2), Keltner Kanalı (20, 1,5 ATR), Donchian Kanalı (20), VWAP (UTC gün oturumu), OBV, MFI (14), CMF (20), Hacim Profili (120 mum, POC), Göreli Hacim (20), Kümülatif Hacim Deltası, Heikin Ashi mumları (yalnız sinyal), WaveTrend [LazyBear] (10, 21; ±53), Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5), QQE (RSI 14, 5, 4,238), QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), Sine-Weighted MA ATR (20; ATR 14 × 1,0), SSL Channel (10), SSL Hybrid — SSL1 (HMA 60), Range Filter (100, 3), Twin Range Filter (27 × 1,6 · 55 × 2), Trend Strength Index (14), Chandelier Exit (22, 3, kapanış), HalfTrend (2, 2), Zero Lag MACD (12, 26, 9), EMA 100, RSI (7)

## Notlar

- Ağırlığı eksi olan küme TERS yönde kullanılır (ör. kısa vadede trend göstergesi yukarı derken aşağı). Bu da aynı ölçütlerle örneklem dışında sınanır.
- Scalping ve Hyperliquid'de 20 coin aynı anda ölçülür; coinler birlikte hareket ettiği için işlemler tam bağımsız değildir. Bu yüzden onay için ayrıca test aylarının en az %60'ında olumlu sonuç aranır.
- Hyperliquid kopya süzgeci (havuz kopyalanan işlemle aynı yöndeyken / ters yöndeyken sonuç) laboratuvarda sınanamaz: kopya geçmişi sunucudadır. `havuz_takip.py` sunucuda bunu gölgede ölçer.
