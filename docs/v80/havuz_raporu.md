# 8.0.1 İndikatör Havuzu laboratuvar raporu

Üretim: 2026-12-05 09:00 UTC · 121 aday yön oyundan en iyi 100 gösterge havuzda (ADX ve ATR kalite, emir defteri yalnız canlı; bunlar yön oyu vermez) · karar için havuzdaki göstergelerden en az 10 tanesi okunur · aynı bilgiyi veren göstergeler tek küme oyu kullanır.

Değerler `havuz_lab.py` çıktısıdır (Binance herkese açık arşivi). Kâr garantisi değildir; geçmiş sonuç geleceği göstermez.

## Havuz seçimi: en iyi 100 (yalnız eğitim verisi)

121 aday; her hücrenin YALNIZ EĞİTİM döneminde tek başına iki yönlü binom |z| → hücre içi yüzdelik sıra; grup ortalamalarının ortalaması; oyu bütün hücrelerde ≥ %99.5 aynı olan adaylardan yalnız sırası yüksek olan; en yüksek 100 havuzda. Doğrulama ve test seçime girmez.

Eğitim dönemleri: Scalping 2025-12-03 → 2026-06-30 · Hyperliquid 2025-12-03 → 2026-06-30 · BTC 2017-08-17 → 2022-12-31

Puan 0–100: hücre içi bilgi sırası (yüzdelik); 100 = o hücrede tek başına en güçlü (doğru ya da ters yönde) bilgi. Seçim yalnız sıralamadır; havuza giren bir göstergenin bütün hücrelerde modele girdiği anlamına gelmez (hücre içi eleme ve kümeler aşağıda).

Kopya çiftleri (eğitimde oyu bütün hücrelerde aynı; yalnız sırası yüksek olan havuzda): ROC (9) = Chande Momentum Oscillator (9) (%100.0); Bollinger Bantları (20, 2) = SMA 20 (%99.86); Keltner Kanalı (20, 1,5 ATR) = EMA 20 (%99.82); Vortex (14) = Random Walk Index (14) (%99.81)

| Sıra | Gösterge | Aile | Puan | Scalping | Hyperliquid | BTC | Havuzda |
|---|---|---|---|---|---|---|---|
| 1 | KAMA (10, 2, 30) | Trend (hareketli ortalama ve trend sistemleri) | 90.6 | 98.1 | 94.2 | 79.6 | evet |
| 2 | RSI (7) | Momentum osilatörleri | 82.6 | 98.6 | 95.0 | 54.2 | evet |
| 3 | WMA 20 | Trend (hareketli ortalama ve trend sistemleri) | 81.2 | 95.8 | 88.3 | 59.6 | evet |
| 4 | Elder Impulse (EMA 13 + MACD) | Trend (hareketli ortalama ve trend sistemleri) | 80.9 | 95.3 | 64.2 | 83.3 | evet |
| 5 | Heikin Ashi mumları (yalnız sinyal) | Trend (hareketli ortalama ve trend sistemleri) | 79.5 | 74.7 | 80.0 | 83.8 | evet |
| 6 | VWMA 20 | Trend (hareketli ortalama ve trend sistemleri) | 79.1 | 90.3 | 84.2 | 62.9 | evet |
| 7 | Elder Kuvvet Endeksi (13) | Hacim | 78.5 | 90.8 | 100.0 | 44.6 | evet |
| 8 | QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3) | Momentum osilatörleri | 77.8 | 80.6 | 93.3 | 59.6 | evet |
| 9 | T3 (5, 0,7) | Trend (hareketli ortalama ve trend sistemleri) | 76.9 | 81.7 | 57.5 | 91.7 | evet |
| 10 | Keltner Kanalı (20, 1,5 ATR) | Volatilite ve kanallar | 76.5 | 96.2 | 92.1 | 41.2 | evet |
| 11 | EMA 20 | Trend (hareketli ortalama ve trend sistemleri) | 76.5 | 96.2 | 92.1 | 41.2 | hayır (kopya: Keltner Kanalı (20, 1,5 ATR)) |
| 12 | SSL Channel (10) | Trend (hareketli ortalama ve trend sistemleri) | 75.7 | 82.2 | 99.2 | 45.8 | evet |
| 13 | Bollinger Bantları (20, 2) | Volatilite ve kanallar | 73.4 | 88.6 | 90.0 | 41.7 | evet |
| 14 | SMA 20 | Trend (hareketli ortalama ve trend sistemleri) | 73.1 | 88.3 | 89.2 | 41.7 | hayır (kopya: Bollinger Bantları (20, 2)) |
| 15 | McGinley Dinamik (14) | Trend (hareketli ortalama ve trend sistemleri) | 71.9 | 93.3 | 86.7 | 35.8 | evet |
| 16 | Ehlers Süper Yumuşatıcı (10) | Trend (hareketli ortalama ve trend sistemleri) | 71.2 | 52.8 | 96.7 | 64.2 | evet |
| 17 | Williams %R (14) | Momentum osilatörleri | 70.1 | 88.3 | 81.7 | 40.4 | evet |
| 18 | ALMA (9, 0,85, 6) | Trend (hareketli ortalama ve trend sistemleri) | 69.4 | 83.6 | 30.8 | 93.8 | evet |
| 19 | RSI (2) | Momentum osilatörleri | 69.1 | 86.9 | 29.2 | 91.2 | evet |
| 20 | Elder Ray (13) | Momentum osilatörleri | 68.2 | 81.4 | 98.3 | 25.0 | evet |
| 21 | RSI (14) | Momentum osilatörleri | 68.2 | 93.1 | 80.8 | 30.6 | evet |
| 22 | Laguerre RSI (γ 0,5) | Momentum osilatörleri | 66.4 | 65.0 | 97.5 | 36.7 | evet |
| 23 | Schaff Trend Cycle (10, 23, 50) | Momentum osilatörleri | 66.3 | 73.1 | 61.7 | 64.2 | evet |
| 24 | Donchian Kanalı (20) | Volatilite ve kanallar | 66.1 | 85.8 | 82.5 | 30.0 | evet |
| 25 | EMA 5/8/13 şeridi | Trend (hareketli ortalama ve trend sistemleri) | 65.7 | 83.9 | 95.8 | 17.5 | evet |
| 26 | Hull MA (21) | Trend (hareketli ortalama ve trend sistemleri) | 65.5 | 63.6 | 60.8 | 72.1 | evet |
| 27 | ROC (9) | Momentum osilatörleri | 65.3 | 77.1 | 65.4 | 53.5 | evet |
| 28 | Chande Momentum Oscillator (9) | Momentum osilatörleri | 65.3 | 77.1 | 65.4 | 53.5 | hayır (kopya: ROC (9)) |
| 29 | DEMA 20 | Trend (hareketli ortalama ve trend sistemleri) | 64.6 | 75.0 | 27.5 | 91.2 | evet |
| 30 | ZLEMA 20 | Trend (hareketli ortalama ve trend sistemleri) | 63.2 | 69.2 | 33.3 | 87.1 | evet |
| 31 | CCI (20) | Momentum osilatörleri | 62.9 | 80.0 | 85.0 | 23.8 | evet |
| 32 | Fiyat-Hacim Trendi (PVT) | Hacim | 61.6 | 81.9 | 75.8 | 27.1 | evet |
| 33 | Fisher Transform (9) | Momentum osilatörleri | 61.4 | 43.1 | 60.0 | 81.2 | evet |
| 34 | Qstick (8) | Momentum osilatörleri | 60.7 | 57.2 | 50.8 | 74.2 | evet |
| 35 | DMI +DI / −DI (14) | Trend gücü | 59.5 | 76.9 | 66.7 | 35.0 | evet |
| 36 | Relative Momentum Index (20, 5) | Momentum osilatörleri | 58.9 | 50.8 | 70.8 | 55.0 | evet |
| 37 | SMA 50 | Trend (hareketli ortalama ve trend sistemleri) | 58.8 | 76.1 | 68.3 | 32.1 | evet |
| 38 | Ichimoku (9, 26, 52) | Trend (hareketli ortalama ve trend sistemleri) | 58.7 | 61.1 | 79.2 | 35.8 | evet |
| 39 | Connors RSI (3, 2, 100) | Momentum osilatörleri | 58.6 | 65.0 | 11.7 | 99.2 | evet |
| 40 | EMA 100 | Trend (hareketli ortalama ve trend sistemleri) | 58.6 | 51.1 | 83.3 | 41.2 | evet |
| 41 | WaveTrend [LazyBear] (10, 21; ±53) | Momentum osilatörleri | 58.0 | 45.6 | 52.5 | 75.8 | evet |
| 42 | SMA 100 | Trend (hareketli ortalama ve trend sistemleri) | 57.7 | 46.1 | 75.0 | 52.1 | evet |
| 43 | EMA 50 | Trend (hareketli ortalama ve trend sistemleri) | 57.6 | 79.2 | 76.7 | 17.1 | evet |
| 44 | Ultimate Oscillator (7, 14, 28) | Momentum osilatörleri | 57.6 | 47.8 | 71.7 | 53.3 | evet |
| 45 | Hacim Profili (120 mum, POC) | Değer bölgesi (VWAP / hacim profili) | 57.5 | 54.7 | 70.0 | 47.9 | evet |
| 46 | EMA 9/21 | Trend (hareketli ortalama ve trend sistemleri) | 56.4 | 58.9 | 62.5 | 47.9 | evet |
| 47 | Stochastic Momentum Index (10, 3, 3) | Momentum osilatörleri | 55.5 | 43.1 | 35.8 | 87.5 | evet |
| 48 | Kapanış konumu (CLV) | Fiyat hareketi ve mum formasyonları | 55.3 | 60.8 | 5.0 | 100.0 | evet |
| 49 | DPO (20) | Momentum osilatörleri | 55.2 | 76.1 | 73.3 | 16.2 | evet |
| 50 | Momentum (10, ATR ile ölçekli) | Momentum osilatörleri | 54.5 | 74.4 | 54.2 | 35.0 | evet |
| 51 | OBV | Hacim | 53.1 | 64.2 | 45.0 | 50.0 | evet |
| 52 | Göreli Oynaklık Endeksi (10, 14) | Momentum osilatörleri | 53.0 | 54.4 | 23.3 | 81.2 | evet |
| 53 | Sine-Weighted MA ATR (20; ATR 14 × 1,0) | Trend (hareketli ortalama ve trend sistemleri) | 52.7 | 64.4 | 78.3 | 15.4 | evet |
| 54 | PPO / MACD çizgisi (12, 26) | Momentum osilatörleri | 52.2 | 46.9 | 55.0 | 54.6 | evet |
| 55 | VWAP (UTC gün oturumu) | Değer bölgesi (VWAP / hacim profili) | 52.0 | 21.9 | 87.5 | 46.7 | evet |
| 56 | Bollinger bant dışı kapanış (20, 2) | Volatilite ve kanallar | 51.9 | 71.9 | 67.5 | 16.2 | evet |
| 57 | SSL Hybrid — SSL1 (HMA 60) | Trend (hareketli ortalama ve trend sistemleri) | 51.4 | 48.1 | 74.2 | 32.1 | evet |
| 58 | Guppy GMMA (3–15 / 30–60) | Trend (hareketli ortalama ve trend sistemleri) | 51.4 | 47.2 | 56.7 | 50.4 | evet |
| 59 | Son mum yönü | Fiyat hareketi ve mum formasyonları | 51.0 | 48.3 | 6.7 | 98.1 | evet |
| 60 | Günlük açılış (UTC) | Değer bölgesi (VWAP / hacim profili) | 50.9 | 7.8 | 53.3 | 91.5 | evet |
| 61 | Awesome Oscillator (5, 34) | Momentum osilatörleri | 50.7 | 38.9 | 58.3 | 55.0 | evet |
| 62 | Donchian 10 kırılımı | Volatilite ve kanallar | 49.9 | 53.1 | 90.8 | 5.8 | evet |
| 63 | Williams fraktal kırılımı (5 mum) | Fiyat hareketi ve mum formasyonları | 49.4 | 53.3 | 85.8 | 9.2 | evet |
| 64 | TEMA 20 | Trend (hareketli ortalama ve trend sistemleri) | 48.6 | 46.9 | 8.3 | 90.4 | evet |
| 65 | Klasik Pivot (önceki UTC günü) | Değer bölgesi (VWAP / hacim profili) | 48.1 | 5.3 | 49.2 | 90.0 | evet |
| 66 | Volatilite Durağı (20, 2) | Volatilite ve kanallar | 47.2 | 70.8 | 41.7 | 29.2 | evet |
| 67 | Stochastic (14, 3, 3) | Momentum osilatörleri | 46.9 | 33.3 | 16.7 | 90.8 | evet |
| 68 | Ehlers Anlık Trend Çizgisi | Trend (hareketli ortalama ve trend sistemleri) | 46.2 | 53.6 | 72.5 | 12.5 | evet |
| 69 | MACD (12, 26, 9) | Momentum osilatörleri | 45.7 | 36.4 | 40.8 | 60.0 | evet |
| 70 | Coral Trend (21, 0,4) | Trend (hareketli ortalama ve trend sistemleri) | 45.6 | 39.2 | 50.0 | 47.5 | evet |
| 71 | Accelerator Oscillator | Momentum osilatörleri | 44.7 | 20.3 | 42.5 | 71.2 | evet |
| 72 | Ease of Movement (14) | Hacim | 44.6 | 45.0 | 63.3 | 25.4 | evet |
| 73 | Birikim / Dağıtım (A/D) çizgisi | Hacim | 44.4 | 29.7 | 55.8 | 47.5 | evet |
| 74 | HalfTrend (2, 2) | Trend (hareketli ortalama ve trend sistemleri) | 44.2 | 45.8 | 77.5 | 9.2 | evet |
| 75 | EMA 200 | Trend (hareketli ortalama ve trend sistemleri) | 44.1 | 28.1 | 59.2 | 45.0 | evet |
| 76 | True Strength Index (25, 13) | Momentum osilatörleri | 44.1 | 38.1 | 39.2 | 55.0 | evet |
| 77 | Vortex (14) | Trend gücü | 44.0 | 52.8 | 48.3 | 30.8 | evet |
| 78 | Random Walk Index (14) | Trend gücü | 44.0 | 53.6 | 47.5 | 30.8 | hayır (kopya: Vortex (14)) |
| 79 | Doğrusal Regresyon (LSMA 25) | Trend (hareketli ortalama ve trend sistemleri) | 43.6 | 48.6 | 14.2 | 67.9 | evet |
| 80 | Chaikin Osilatörü (3, 10) | Hacim | 43.1 | 25.6 | 44.2 | 59.6 | evet |
| 81 | Twin Range Filter (27 × 1,6 · 55 × 2) | Trend (hareketli ortalama ve trend sistemleri) | 42.9 | 69.2 | 38.3 | 21.2 | evet |
| 82 | Hızlı Stokastik (5, 3) | Momentum osilatörleri | 42.5 | 37.2 | 1.7 | 88.8 | evet |
| 83 | Ardışık kapanış serisi (3) | Fiyat hareketi ve mum formasyonları | 41.4 | 42.5 | 10.8 | 70.8 | evet |
| 84 | Stochastic RSI (14, 14, 3, 3) | Momentum osilatörleri | 40.5 | 27.2 | 4.2 | 90.0 | evet |
| 85 | QQE (RSI 14, 5, 4,238) | Momentum osilatörleri | 40.3 | 28.3 | 34.2 | 58.3 | evet |
| 86 | Chandelier Exit (22, 3, kapanış) | Volatilite ve kanallar | 40.2 | 58.9 | 43.3 | 18.3 | evet |
| 87 | SMA 200 | Trend (hareketli ortalama ve trend sistemleri) | 39.4 | 24.7 | 45.8 | 47.5 | evet |
| 88 | Trend Strength Index (14) | Trend gücü | 39.1 | 45.3 | 69.2 | 2.9 | evet |
| 89 | Önceki gün tepe / dip | Değer bölgesi (VWAP / hacim profili) | 39.1 | 3.1 | 26.7 | 87.5 | evet |
| 90 | Aroon (25) | Trend gücü | 38.5 | 32.2 | 40.0 | 43.3 | evet |
| 91 | Williams Alligator (13/8/5) | Trend (hareketli ortalama ve trend sistemleri) | 37.7 | 23.1 | 32.5 | 57.5 | evet |
| 92 | Parabolic SAR (0,02 / 0,2) | Trend (hareketli ortalama ve trend sistemleri) | 37.6 | 48.6 | 51.7 | 12.5 | evet |
| 93 | Klinger Hacim Osilatörü (34, 55, 13) | Hacim | 37.6 | 24.4 | 20.8 | 67.5 | evet |
| 94 | Göreli Hacim (20) | Hacim | 37.3 | 36.4 | 12.5 | 62.9 | evet |
| 95 | Donchian 55 kırılımı (Turtle) | Volatilite ve kanallar | 37.2 | 14.2 | 31.7 | 65.8 | evet |
| 96 | Pozitif Hacim Endeksi (255) | Hacim | 36.7 | 17.2 | 46.7 | 46.2 | evet |
| 97 | Coppock Eğrisi (10, 14, 11) | Momentum osilatörleri | 36.5 | 40.0 | 9.2 | 60.4 | evet |
| 98 | Ichimoku Tenkan / Kijun | Trend (hareketli ortalama ve trend sistemleri) | 36.4 | 28.3 | 37.5 | 43.3 | evet |
| 99 | Doğrusal Regresyon Eğimi (20) | Momentum osilatörleri | 35.5 | 34.4 | 25.0 | 47.1 | evet |
| 100 | MFI (14) | Hacim | 34.3 | 39.4 | 36.7 | 26.9 | evet |
| 101 | TRIX (15) | Momentum osilatörleri | 34.3 | 21.9 | 30.0 | 50.8 | evet |
| 102 | Center of Gravity (10) | Momentum osilatörleri | 34.1 | 25.3 | 17.5 | 59.6 | evet |
| 103 | Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5) | Volatilite ve kanallar | 32.2 | 30.3 | 35.0 | 31.2 | evet |
| 104 | Supertrend (10, 3) | Trend (hareketli ortalama ve trend sistemleri) | 30.5 | 47.8 | 28.3 | 15.4 | evet |
| 105 | Balance of Power (14) | Momentum osilatörleri | 30.1 | 20.0 | 22.5 | 47.9 | hayır |
| 106 | Haftalık VWAP (Pazartesi UTC) | Değer bölgesi (VWAP / hacim profili) | 27.9 | 3.6 | 25.8 | 54.2 | hayır |
| 107 | Haftalık açılış (UTC) | Değer bölgesi (VWAP / hacim profili) | 27.4 | 1.7 | 21.7 | 58.8 | hayır |
| 108 | Psikolojik Çizgi (12) | Momentum osilatörleri | 26.9 | 22.5 | 13.3 | 45.0 | hayır |
| 109 | Range Filter (100, 3) | Trend (hareketli ortalama ve trend sistemleri) | 26.0 | 42.5 | 15.0 | 20.4 | hayır |
| 110 | Relative Vigor Index (10) | Momentum osilatörleri | 25.3 | 12.2 | 20.0 | 43.8 | hayır |
| 111 | KST (10/15/20/30) | Momentum osilatörleri | 24.4 | 16.7 | 24.2 | 32.5 | hayır |
| 112 | CMF (20) | Hacim | 24.1 | 14.4 | 19.2 | 38.8 | hayır |
| 113 | Çekiç / Kayan yıldız | Fiyat hareketi ve mum formasyonları | 20.6 | 10.3 | 0.8 | 50.8 | hayır |
| 114 | Yutan mum formasyonu | Fiyat hareketi ve mum formasyonları | 20.5 | 13.1 | 3.3 | 45.0 | hayır |
| 115 | EMA 50 / 200 | Trend (hareketli ortalama ve trend sistemleri) | 19.4 | 5.6 | 15.8 | 36.7 | hayır |
| 116 | Zero Lag MACD (12, 26, 9) | Momentum osilatörleri | 18.0 | 21.9 | 7.5 | 24.6 | hayır |
| 117 | SMA 50 / 200 (altın / ölüm kesişimi) | Trend (hareketli ortalama ve trend sistemleri) | 17.6 | 3.3 | 5.8 | 43.8 | hayır |
| 118 | SMA 20 / 50 | Trend (hareketli ortalama ve trend sistemleri) | 15.8 | 15.0 | 18.3 | 14.2 | hayır |
| 119 | Piyasa yapısı (fraktal tepe / dip) | Fiyat hareketi ve mum formasyonları | 15.8 | 13.6 | 10.0 | 23.8 | hayır |
| 120 | Negatif Hacim Endeksi (255) | Hacim | 14.7 | 3.3 | 2.5 | 38.3 | hayır |
| 121 | Kümülatif Hacim Deltası | Emir akışı | 10.4 | 0.0 | 0.0 | 31.2 | hayır |

## Scalping

Sabit vadeli ikili işlem (ödeme 0,85, başa baş %54,05); 20 coin, 1 / 3 / 5 dk

| Mum → vade | Durum | Küme | Eşik | Eğitim | Doğrulama (Holm p) | Test | Test alt sınır | Aylar | Okunan gösterge (ort / en az) |
|---|---|---|---|---|---|---|---|---|---|
| 1 dk → 1 dk | gölge | 29 | 0.05 | %54.45 (n=61173) | %56.19 (n=17068) (6.2e-08) | %52.31 (n=24031) | %51.68 | 0 / 3 | 99.5 / 91 |
| 3 dk → 3 dk | gölge | 25 | 0.05 | %55.26 (n=54656) | %54.48 (n=15711) (0.566) | %53.96 (n=22381) | %53.3 | 2 / 3 | 99.5 / 91 |
| 5 dk → 5 dk | gölge | 24 | 0.05 | %54.89 (n=33687) | %54.99 (n=9476) (0.171) | %54.28 (n=14525) | %53.47 | 1 / 3 | 99.5 / 91 |

### Scalping · 1 dk — kümeler ve ağırlıklar

doğrulamada maliyet sonrası artı ama testte alt sınır eşiği geçmedi; canlıda gölgede ölçülür, aktif işlem açmaz

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| Elder Impulse (EMA 13 + MACD) + 14 | Elder Impulse (EMA 13 + MACD), RSI (2), ALMA (9, 0,85, 6), T3 (5, 0,7), RSI (7), Heikin Ashi mumları (yalnız sinyal), KAMA (10, 2, 30), WMA 20, Keltner Kanalı (20, 1,5 ATR), ZLEMA 20, Williams %R (14), VWMA 20, DEMA 20, TEMA 20, Doğrusal Regresyon (LSMA 25) | -0.0801 |
| Bollinger bant dışı kapanış (20, 2) | Bollinger bant dışı kapanış (20, 2) | -0.0482 |
| Önceki gün tepe / dip | Önceki gün tepe / dip | +0.0206 |
| Hızlı Stokastik (5, 3) | Hızlı Stokastik (5, 3) | -0.0204 |
| Pozitif Hacim Endeksi (255) | Pozitif Hacim Endeksi (255) | -0.0203 |
| Göreli Hacim (20) | Göreli Hacim (20) | -0.0176 |
| Twin Range Filter (27 × 1,6 · 55 × 2) | Twin Range Filter (27 × 1,6 · 55 × 2) | -0.0142 |
| Connors RSI (3, 2, 100) + 2 | Connors RSI (3, 2, 100), Son mum yönü, Kapanış konumu (CLV) | -0.0139 |
| Ultimate Oscillator (7, 14, 28) + 1 | Ultimate Oscillator (7, 14, 28), Chaikin Osilatörü (3, 10) | +0.0127 |
| Schaff Trend Cycle (10, 23, 50) + 7 | Schaff Trend Cycle (10, 23, 50), Hull MA (21), Qstick (8), SSL Hybrid — SSL1 (HMA 60), Parabolic SAR (0,02 / 0,2), MACD (12, 26, 9), True Strength Index (25, 13), QQE (RSI 14, 5, 4,238) | +0.0113 |
| EMA 100 + 5 | EMA 100, SMA 100, EMA 200, SMA 200, TRIX (15), Donchian 55 kırılımı (Turtle) | -0.0113 |
| Göreli Oynaklık Endeksi (10, 14) | Göreli Oynaklık Endeksi (10, 14) | +0.0088 |
| Aroon (25) + 3 | Aroon (25), Ichimoku Tenkan / Kijun, Williams Alligator (13/8/5), Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5) | -0.0086 |
| Hacim Profili (120 mum, POC) + 1 | Hacim Profili (120 mum, POC), Ichimoku (9, 26, 52) | -0.0080 |
| OBV | OBV | -0.0077 |
| Klinger Hacim Osilatörü (34, 55, 13) | Klinger Hacim Osilatörü (34, 55, 13) | +0.0069 |
| VWAP (UTC gün oturumu) + 1 | VWAP (UTC gün oturumu), Günlük açılış (UTC) | +0.0065 |
| Birikim / Dağıtım (A/D) çizgisi | Birikim / Dağıtım (A/D) çizgisi | +0.0055 |
| HalfTrend (2, 2) | HalfTrend (2, 2) | +0.0055 |
| Center of Gravity (10) | Center of Gravity (10) | -0.0053 |
| Ease of Movement (14) | Ease of Movement (14) | +0.0049 |
| Stochastic Momentum Index (10, 3, 3) + 3 | Stochastic Momentum Index (10, 3, 3), Fisher Transform (9), Stochastic (14, 3, 3), WaveTrend [LazyBear] (10, 21; ±53) | -0.0047 |
| Williams fraktal kırılımı (5 mum) | Williams fraktal kırılımı (5 mum) | -0.0036 |
| Ehlers Süper Yumuşatıcı (10) + 1 | Ehlers Süper Yumuşatıcı (10), Accelerator Oscillator | +0.0028 |
| RSI (14) + 32 | RSI (14), McGinley Dinamik (14), Elder Kuvvet Endeksi (13), Bollinger Bantları (20, 2), QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), Donchian Kanalı (20), EMA 50, Fiyat-Hacim Trendi (PVT), EMA 5/8/13 şeridi, Elder Ray (13), DMI +DI / −DI (14), ROC (9), SMA 50, SSL Channel (10), CCI (20), DPO (20), Momentum (10, ATR ile ölçekli), Volatilite Durağı (20, 2), Chandelier Exit (22, 3, kapanış), Sine-Weighted MA ATR (20; ATR 14 × 1,0), Laguerre RSI (γ 0,5), Supertrend (10, 3), EMA 9/21, Guppy GMMA (3–15 / 30–60), Relative Momentum Index (20, 5), PPO / MACD çizgisi (12, 26), Donchian 10 kırılımı, Vortex (14), Ehlers Anlık Trend Çizgisi, Awesome Oscillator (5, 34), Coral Trend (21, 0,4), Doğrusal Regresyon Eğimi (20), Trend Strength Index (14) | +0.0022 |
| MFI (14) | MFI (14) | +0.0011 |
| Coppock Eğrisi (10, 14, 11) | Coppock Eğrisi (10, 14, 11) | +0.0008 |
| Stochastic RSI (14, 14, 3, 3) | Stochastic RSI (14, 14, 3, 3) | +0.0004 |
| Ardışık kapanış serisi (3) | Ardışık kapanış serisi (3) | +0.0002 |

Elenen (1): Klasik Pivot (önceki UTC günü)

### Scalping · 3 dk — kümeler ve ağırlıklar

doğrulamada maliyet sonrası artı ama Holm düzeltmeli anlamlılık yok; canlıda gölgede ölçülür, aktif işlem açmaz

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| Elder Impulse (EMA 13 + MACD) + 15 | Elder Impulse (EMA 13 + MACD), RSI (7), KAMA (10, 2, 30), Keltner Kanalı (20, 1,5 ATR), WMA 20, VWMA 20, Williams %R (14), RSI (2), ALMA (9, 0,85, 6), T3 (5, 0,7), DEMA 20, Heikin Ashi mumları (yalnız sinyal), ZLEMA 20, Doğrusal Regresyon (LSMA 25), WaveTrend [LazyBear] (10, 21; ±53), TEMA 20 | -0.0557 |
| Bollinger bant dışı kapanış (20, 2) | Bollinger bant dışı kapanış (20, 2) | -0.0405 |
| Ultimate Oscillator (7, 14, 28) + 2 | Ultimate Oscillator (7, 14, 28), Birikim / Dağıtım (A/D) çizgisi, Chaikin Osilatörü (3, 10) | +0.0334 |
| QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3) + 35 | QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), EMA 5/8/13 şeridi, McGinley Dinamik (14), RSI (14), Bollinger Bantları (20, 2), Elder Kuvvet Endeksi (13), Elder Ray (13), Donchian Kanalı (20), CCI (20), Momentum (10, ATR ile ölçekli), SSL Channel (10), ROC (9), DMI +DI / −DI (14), DPO (20), Volatilite Durağı (20, 2), Laguerre RSI (γ 0,5), Sine-Weighted MA ATR (20; ATR 14 × 1,0), Twin Range Filter (27 × 1,6 · 55 × 2), Schaff Trend Cycle (10, 23, 50), Vortex (14), Hull MA (21), EMA 9/21, Trend Strength Index (14), Ehlers Anlık Trend Çizgisi, Ease of Movement (14), Parabolic SAR (0,02 / 0,2), Donchian 10 kırılımı, HalfTrend (2, 2), Coral Trend (21, 0,4), Qstick (8), Doğrusal Regresyon Eğimi (20), SSL Hybrid — SSL1 (HMA 60), Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5), MACD (12, 26, 9), True Strength Index (25, 13), QQE (RSI 14, 5, 4,238) | -0.0265 |
| Hacim Profili (120 mum, POC) + 1 | Hacim Profili (120 mum, POC), Ichimoku (9, 26, 52) | -0.0232 |
| EMA 50 + 12 | EMA 50, Fiyat-Hacim Trendi (PVT), SMA 50, Chandelier Exit (22, 3, kapanış), Relative Momentum Index (20, 5), Guppy GMMA (3–15 / 30–60), EMA 100, PPO / MACD çizgisi (12, 26), SMA 100, Awesome Oscillator (5, 34), Supertrend (10, 3), Williams Alligator (13/8/5), TRIX (15) | -0.0219 |
| Göreli Hacim (20) | Göreli Hacim (20) | -0.0197 |
| Connors RSI (3, 2, 100) + 2 | Connors RSI (3, 2, 100), Son mum yönü, Kapanış konumu (CLV) | -0.0192 |
| Hızlı Stokastik (5, 3) | Hızlı Stokastik (5, 3) | -0.0157 |
| Stochastic Momentum Index (10, 3, 3) + 1 | Stochastic Momentum Index (10, 3, 3), Stochastic (14, 3, 3) | -0.0110 |
| Coppock Eğrisi (10, 14, 11) | Coppock Eğrisi (10, 14, 11) | -0.0109 |
| Ardışık kapanış serisi (3) | Ardışık kapanış serisi (3) | +0.0096 |
| Williams fraktal kırılımı (5 mum) | Williams fraktal kırılımı (5 mum) | -0.0088 |
| Stochastic RSI (14, 14, 3, 3) | Stochastic RSI (14, 14, 3, 3) | +0.0078 |
| Göreli Oynaklık Endeksi (10, 14) | Göreli Oynaklık Endeksi (10, 14) | +0.0065 |
| VWAP (UTC gün oturumu) + 3 | VWAP (UTC gün oturumu), EMA 200, SMA 200, Günlük açılış (UTC) | +0.0063 |
| OBV | OBV | -0.0063 |
| Donchian 55 kırılımı (Turtle) | Donchian 55 kırılımı (Turtle) | -0.0060 |
| Ehlers Süper Yumuşatıcı (10) + 2 | Ehlers Süper Yumuşatıcı (10), Fisher Transform (9), Accelerator Oscillator | +0.0056 |
| Klinger Hacim Osilatörü (34, 55, 13) | Klinger Hacim Osilatörü (34, 55, 13) | +0.0055 |
| Klasik Pivot (önceki UTC günü) | Klasik Pivot (önceki UTC günü) | +0.0043 |
| MFI (14) | MFI (14) | -0.0040 |
| Pozitif Hacim Endeksi (255) | Pozitif Hacim Endeksi (255) | -0.0030 |
| Center of Gravity (10) | Center of Gravity (10) | -0.0019 |
| Ichimoku Tenkan / Kijun + 1 | Ichimoku Tenkan / Kijun, Aroon (25) | +0.0012 |

Elenen (1): Önceki gün tepe / dip

### Scalping · 5 dk — kümeler ve ağırlıklar

doğrulamada maliyet sonrası artı ama Holm düzeltmeli anlamlılık yok; canlıda gölgede ölçülür, aktif işlem açmaz

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| Bollinger bant dışı kapanış (20, 2) | Bollinger bant dışı kapanış (20, 2) | -0.0417 |
| Elder Impulse (EMA 13 + MACD) + 15 | Elder Impulse (EMA 13 + MACD), KAMA (10, 2, 30), RSI (7), Keltner Kanalı (20, 1,5 ATR), WMA 20, VWMA 20, Williams %R (14), T3 (5, 0,7), RSI (2), DEMA 20, ALMA (9, 0,85, 6), Heikin Ashi mumları (yalnız sinyal), ZLEMA 20, WaveTrend [LazyBear] (10, 21; ±53), Doğrusal Regresyon (LSMA 25), TEMA 20 | -0.0247 |
| Stochastic Momentum Index (10, 3, 3) + 1 | Stochastic Momentum Index (10, 3, 3), Stochastic (14, 3, 3) | -0.0237 |
| QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3) + 35 | QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), EMA 5/8/13 şeridi, McGinley Dinamik (14), RSI (14), Elder Kuvvet Endeksi (13), SSL Channel (10), Donchian Kanalı (20), Bollinger Bantları (20, 2), CCI (20), Schaff Trend Cycle (10, 23, 50), Qstick (8), Momentum (10, ATR ile ölçekli), ROC (9), DPO (20), Elder Ray (13), Volatilite Durağı (20, 2), Twin Range Filter (27 × 1,6 · 55 × 2), DMI +DI / −DI (14), Laguerre RSI (γ 0,5), Hull MA (21), Sine-Weighted MA ATR (20; ATR 14 × 1,0), Ehlers Anlık Trend Çizgisi, EMA 9/21, Donchian 10 kırılımı, HalfTrend (2, 2), SSL Hybrid — SSL1 (HMA 60), Vortex (14), True Strength Index (25, 13), Trend Strength Index (14), Parabolic SAR (0,02 / 0,2), Ease of Movement (14), MACD (12, 26, 9), Coral Trend (21, 0,4), QQE (RSI 14, 5, 4,238), Doğrusal Regresyon Eğimi (20), Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5) | -0.0212 |
| Chandelier Exit (22, 3, kapanış) + 7 | Chandelier Exit (22, 3, kapanış), Supertrend (10, 3), Awesome Oscillator (5, 34), Guppy GMMA (3–15 / 30–60), Ichimoku Tenkan / Kijun, Aroon (25), Williams Alligator (13/8/5), TRIX (15) | -0.0209 |
| Kapanış konumu (CLV) + 2 | Kapanış konumu (CLV), Connors RSI (3, 2, 100), Son mum yönü | -0.0207 |
| Ultimate Oscillator (7, 14, 28) + 2 | Ultimate Oscillator (7, 14, 28), Birikim / Dağıtım (A/D) çizgisi, Chaikin Osilatörü (3, 10) | -0.0186 |
| Fiyat-Hacim Trendi (PVT) + 5 | Fiyat-Hacim Trendi (PVT), SMA 50, EMA 50, OBV, Relative Momentum Index (20, 5), PPO / MACD çizgisi (12, 26) | -0.0177 |
| Önceki gün tepe / dip | Önceki gün tepe / dip | +0.0159 |
| Hacim Profili (120 mum, POC) + 1 | Hacim Profili (120 mum, POC), Ichimoku (9, 26, 52) | -0.0116 |
| Ehlers Süper Yumuşatıcı (10) + 2 | Ehlers Süper Yumuşatıcı (10), Fisher Transform (9), Accelerator Oscillator | -0.0106 |
| Williams fraktal kırılımı (5 mum) | Williams fraktal kırılımı (5 mum) | -0.0085 |
| Hızlı Stokastik (5, 3) | Hızlı Stokastik (5, 3) | -0.0077 |
| EMA 100 + 5 | EMA 100, SMA 100, VWAP (UTC gün oturumu), EMA 200, SMA 200, Donchian 55 kırılımı (Turtle) | +0.0062 |
| Ardışık kapanış serisi (3) | Ardışık kapanış serisi (3) | -0.0057 |
| Göreli Hacim (20) | Göreli Hacim (20) | -0.0054 |
| MFI (14) | MFI (14) | +0.0044 |
| Stochastic RSI (14, 14, 3, 3) | Stochastic RSI (14, 14, 3, 3) | +0.0041 |
| Pozitif Hacim Endeksi (255) | Pozitif Hacim Endeksi (255) | -0.0040 |
| Göreli Oynaklık Endeksi (10, 14) | Göreli Oynaklık Endeksi (10, 14) | +0.0038 |
| Center of Gravity (10) | Center of Gravity (10) | +0.0035 |
| Günlük açılış (UTC) + 1 | Günlük açılış (UTC), Klasik Pivot (önceki UTC günü) | +0.0023 |
| Klinger Hacim Osilatörü (34, 55, 13) | Klinger Hacim Osilatörü (34, 55, 13) | +0.0023 |
| Coppock Eğrisi (10, 14, 11) | Coppock Eğrisi (10, 14, 11) | +0.0023 |

Elenen (0): yok

## Hyperliquid

15 dk mum, saat başı karar, 1 saat tutulan pozisyon (uzun / kısa / nakit); pozisyon değişiminde %0,13 gidiş-dönüş maliyet; 20 coin

| Mum → vade | Durum | Küme | Eşik | Eğitim | Doğrulama (Holm p) | Test | Test alt sınır | Aylar | Okunan gösterge (ort / en az) |
|---|---|---|---|---|---|---|---|---|---|
| 15 dk → 1 saat | elendi | 19 | 0.05 | -0.0049% / dönem (pozisyonlu 7848 / 100780, isabet %54.87) | -0.0117% / dönem (pozisyonlu 2474 / 29720, isabet %51.86) (1) | -0.0079% / dönem (pozisyonlu 3040 / 43660, isabet %54.24) | -0.0106% | 0 / 3 | 99.5 / 91 |

### Hyperliquid · 15 dk — kümeler ve ağırlıklar

doğrulamada maliyet sonrası eksi (örneklem dışında tutmadı)

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| Bollinger bant dışı kapanış (20, 2) | Bollinger bant dışı kapanış (20, 2) | -0.0688 |
| Ehlers Süper Yumuşatıcı (10) + 2 | Ehlers Süper Yumuşatıcı (10), Fisher Transform (9), Accelerator Oscillator | -0.0687 |
| QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3) + 43 | QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), Elder Kuvvet Endeksi (13), EMA 5/8/13 şeridi, SSL Channel (10), Elder Ray (13), Laguerre RSI (γ 0,5), RSI (7), KAMA (10, 2, 30), Keltner Kanalı (20, 1,5 ATR), Donchian 10 kırılımı, Bollinger Bantları (20, 2), WMA 20, McGinley Dinamik (14), Williams fraktal kırılımı (5 mum), CCI (20), VWMA 20, Donchian Kanalı (20), Williams %R (14), RSI (14), Sine-Weighted MA ATR (20; ATR 14 × 1,0), HalfTrend (2, 2), SSL Hybrid — SSL1 (HMA 60), DPO (20), Ehlers Anlık Trend Çizgisi, Trend Strength Index (14), ROC (9), DMI +DI / −DI (14), Ease of Movement (14), EMA 9/21, Schaff Trend Cycle (10, 23, 50), Hull MA (21), Momentum (10, ATR ile ölçekli), Qstick (8), Parabolic SAR (0,02 / 0,2), Coral Trend (21, 0,4), Vortex (14), Volatilite Durağı (20, 2), MACD (12, 26, 9), True Strength Index (25, 13), Twin Range Filter (27 × 1,6 · 55 × 2), MFI (14), Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5), QQE (RSI 14, 5, 4,238), Doğrusal Regresyon Eğimi (20) | -0.0506 |
| EMA 200 + 4 | EMA 200, Klasik Pivot (önceki UTC günü), Pozitif Hacim Endeksi (255), SMA 200, Donchian 55 kırılımı (Turtle) | -0.0446 |
| Doğrusal Regresyon (LSMA 25) + 1 | Doğrusal Regresyon (LSMA 25), Coppock Eğrisi (10, 14, 11) | +0.0390 |
| Ardışık kapanış serisi (3) | Ardışık kapanış serisi (3) | +0.0388 |
| Hacim Profili (120 mum, POC) + 3 | Hacim Profili (120 mum, POC), Ichimoku (9, 26, 52), EMA 100, SMA 100 | -0.0350 |
| VWAP (UTC gün oturumu) + 9 | VWAP (UTC gün oturumu), EMA 50, Fiyat-Hacim Trendi (PVT), Relative Momentum Index (20, 5), SMA 50, Awesome Oscillator (5, 34), Guppy GMMA (3–15 / 30–60), PPO / MACD çizgisi (12, 26), Günlük açılış (UTC), Chandelier Exit (22, 3, kapanış) | +0.0274 |
| Stochastic Momentum Index (10, 3, 3) + 1 | Stochastic Momentum Index (10, 3, 3), Stochastic (14, 3, 3) | -0.0237 |
| Connors RSI (3, 2, 100) + 2 | Connors RSI (3, 2, 100), Son mum yönü, Kapanış konumu (CLV) | -0.0221 |
| Ultimate Oscillator (7, 14, 28) + 2 | Ultimate Oscillator (7, 14, 28), Birikim / Dağıtım (A/D) çizgisi, Chaikin Osilatörü (3, 10) | -0.0195 |
| Göreli Oynaklık Endeksi (10, 14) | Göreli Oynaklık Endeksi (10, 14) | +0.0150 |
| Önceki gün tepe / dip | Önceki gün tepe / dip | +0.0089 |
| Williams Alligator (13/8/5) + 4 | Williams Alligator (13/8/5), Aroon (25), Ichimoku Tenkan / Kijun, TRIX (15), Supertrend (10, 3) | -0.0087 |
| Center of Gravity (10) | Center of Gravity (10) | +0.0081 |
| Klinger Hacim Osilatörü (34, 55, 13) | Klinger Hacim Osilatörü (34, 55, 13) | -0.0037 |
| Göreli Hacim (20) | Göreli Hacim (20) | -0.0035 |
| Elder Impulse (EMA 13 + MACD) + 8 | Elder Impulse (EMA 13 + MACD), Heikin Ashi mumları (yalnız sinyal), T3 (5, 0,7), WaveTrend [LazyBear] (10, 21; ±53), ZLEMA 20, ALMA (9, 0,85, 6), RSI (2), DEMA 20, TEMA 20 | +0.0013 |
| OBV | OBV | +0.0005 |

Elenen (2): Hızlı Stokastik (5, 3), Stochastic RSI (14, 14, 3, 3)

## BTC

BTCUSDT 4 saat ve günlük mum; bir sonraki mum boyunca tutulan pozisyon (uzun / kısa / nakit); pozisyon değişiminde %0,2 gidiş-dönüş maliyet

| Mum → vade | Durum | Küme | Eşik | Eğitim | Doğrulama (Holm p) | Test | Test alt sınır | Aylar | Okunan gösterge (ort / en az) |
|---|---|---|---|---|---|---|---|---|---|
| 4 saat → 4 saat | elendi | 13 | 0.08 | -0.0140% / dönem (pozisyonlu 2088 / 11734, isabet %58.72) | -0.0121% / dönem (pozisyonlu 663 / 3282, isabet %58.67) (1) | -0.0205% / dönem (pozisyonlu 1061 / 5298, isabet %56.36) | -0.0321% | 5 / 29 | 99.8 / 99 |
| 1 gün → 1 gün | gölge | 5 | 0.08 | +0.0421% / dönem (pozisyonlu 450 / 1956, isabet %61.56) | +0.0280% / dönem (pozisyonlu 146 / 547, isabet %59.59) (0.909) | -0.0564% / dönem (pozisyonlu 239 / 883, isabet %48.95) | -0.1416% | 14 / 29 | 99.0 / 99 |

### BTC · 4 saat — kümeler ve ağırlıklar

doğrulamada maliyet sonrası eksi (örneklem dışında tutmadı)

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| Kapanış konumu (CLV) + 2 | Kapanış konumu (CLV), Connors RSI (3, 2, 100), Son mum yönü | -0.1986 |
| Stochastic (14, 3, 3) + 1 | Stochastic (14, 3, 3), Stochastic RSI (14, 14, 3, 3) | -0.0845 |
| Önceki gün tepe / dip | Önceki gün tepe / dip | +0.0522 |
| Schaff Trend Cycle (10, 23, 50) + 1 | Schaff Trend Cycle (10, 23, 50), QQE (RSI 14, 5, 4,238) | -0.0506 |
| Coppock Eğrisi (10, 14, 11) | Coppock Eğrisi (10, 14, 11) | +0.0373 |
| Ultimate Oscillator (7, 14, 28) | Ultimate Oscillator (7, 14, 28) | -0.0303 |
| TEMA 20 + 6 | TEMA 20, DEMA 20, Stochastic Momentum Index (10, 3, 3), Klinger Hacim Osilatörü (34, 55, 13), Doğrusal Regresyon (LSMA 25), Fisher Transform (9), WaveTrend [LazyBear] (10, 21; ±53) | -0.0284 |
| Center of Gravity (10) | Center of Gravity (10) | +0.0249 |
| ALMA (9, 0,85, 6) + 6 | ALMA (9, 0,85, 6), RSI (2), Elder Impulse (EMA 13 + MACD), VWAP (UTC gün oturumu), T3 (5, 0,7), Heikin Ashi mumları (yalnız sinyal), ZLEMA 20 | -0.0206 |
| Ardışık kapanış serisi (3) | Ardışık kapanış serisi (3) | -0.0146 |
| Klasik Pivot (önceki UTC günü) + 6 | Klasik Pivot (önceki UTC günü), Günlük açılış (UTC), KAMA (10, 2, 30), Qstick (8), RSI (7), WMA 20, ROC (9) | +0.0143 |
| Hızlı Stokastik (5, 3) | Hızlı Stokastik (5, 3) | -0.0129 |
| Göreli Oynaklık Endeksi (10, 14) | Göreli Oynaklık Endeksi (10, 14) | +0.0060 |

Elenen (65): VWMA 20, Elder Kuvvet Endeksi (13), QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), Keltner Kanalı (20, 1,5 ATR), SSL Channel (10), Bollinger Bantları (20, 2), McGinley Dinamik (14), Ehlers Süper Yumuşatıcı (10), Williams %R (14), Elder Ray (13), RSI (14), Laguerre RSI (γ 0,5), Donchian Kanalı (20), EMA 5/8/13 şeridi, Hull MA (21), CCI (20), Fiyat-Hacim Trendi (PVT), DMI +DI / −DI (14), Relative Momentum Index (20, 5), SMA 50, Ichimoku (9, 26, 52), EMA 100, SMA 100, EMA 50, Hacim Profili (120 mum, POC), EMA 9/21, DPO (20), Momentum (10, ATR ile ölçekli), OBV, Sine-Weighted MA ATR (20; ATR 14 × 1,0), PPO / MACD çizgisi (12, 26), Bollinger bant dışı kapanış (20, 2), SSL Hybrid — SSL1 (HMA 60), Guppy GMMA (3–15 / 30–60), Awesome Oscillator (5, 34), Donchian 10 kırılımı, Williams fraktal kırılımı (5 mum), Volatilite Durağı (20, 2), Ehlers Anlık Trend Çizgisi, MACD (12, 26, 9), Coral Trend (21, 0,4), Accelerator Oscillator, Ease of Movement (14), Birikim / Dağıtım (A/D) çizgisi, HalfTrend (2, 2), EMA 200, True Strength Index (25, 13), Vortex (14), Chaikin Osilatörü (3, 10), Twin Range Filter (27 × 1,6 · 55 × 2), Chandelier Exit (22, 3, kapanış), SMA 200, Trend Strength Index (14), Aroon (25), Williams Alligator (13/8/5), Parabolic SAR (0,02 / 0,2), Göreli Hacim (20), Donchian 55 kırılımı (Turtle), Pozitif Hacim Endeksi (255), Ichimoku Tenkan / Kijun, Doğrusal Regresyon Eğimi (20), MFI (14), TRIX (15), Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5), Supertrend (10, 3)

### BTC · 1 gün — kümeler ve ağırlıklar

doğrulamada maliyet sonrası artı ama Holm düzeltmeli anlamlılık yok; canlıda gölgede ölçülür, aktif işlem açmaz

| Küme (tek oy) | Üyeler | Ağırlık |
|---|---|---|
| Kapanış konumu (CLV) | Kapanış konumu (CLV) | -0.1676 |
| DEMA 20 + 1 | DEMA 20, TEMA 20 | -0.0723 |
| Stochastic Momentum Index (10, 3, 3) | Stochastic Momentum Index (10, 3, 3) | -0.0383 |
| Stochastic RSI (14, 14, 3, 3) | Stochastic RSI (14, 14, 3, 3) | -0.0323 |
| Önceki gün tepe / dip + 5 | Önceki gün tepe / dip, Connors RSI (3, 2, 100), Son mum yönü, Günlük açılış (UTC), Klasik Pivot (önceki UTC günü), ALMA (9, 0,85, 6) | -0.0118 |

Elenen (89): KAMA (10, 2, 30), RSI (7), WMA 20, Elder Impulse (EMA 13 + MACD), Heikin Ashi mumları (yalnız sinyal), VWMA 20, Elder Kuvvet Endeksi (13), QQE MOD [Mihkel00] (6/5/3 · 6/5/1,61 · BB 50 × 0,35 · eşik 3), T3 (5, 0,7), Keltner Kanalı (20, 1,5 ATR), SSL Channel (10), Bollinger Bantları (20, 2), McGinley Dinamik (14), Ehlers Süper Yumuşatıcı (10), Williams %R (14), RSI (2), Elder Ray (13), RSI (14), Laguerre RSI (γ 0,5), Schaff Trend Cycle (10, 23, 50), Donchian Kanalı (20), EMA 5/8/13 şeridi, Hull MA (21), ROC (9), ZLEMA 20, CCI (20), Fiyat-Hacim Trendi (PVT), Fisher Transform (9), Qstick (8), DMI +DI / −DI (14), Relative Momentum Index (20, 5), SMA 50, Ichimoku (9, 26, 52), EMA 100, WaveTrend [LazyBear] (10, 21; ±53), SMA 100, EMA 50, Ultimate Oscillator (7, 14, 28), Hacim Profili (120 mum, POC), EMA 9/21, DPO (20), Momentum (10, ATR ile ölçekli), OBV, Göreli Oynaklık Endeksi (10, 14), Sine-Weighted MA ATR (20; ATR 14 × 1,0), PPO / MACD çizgisi (12, 26), VWAP (UTC gün oturumu), Bollinger bant dışı kapanış (20, 2), SSL Hybrid — SSL1 (HMA 60), Guppy GMMA (3–15 / 30–60), Awesome Oscillator (5, 34), Donchian 10 kırılımı, Williams fraktal kırılımı (5 mum), Volatilite Durağı (20, 2), Stochastic (14, 3, 3), Ehlers Anlık Trend Çizgisi, MACD (12, 26, 9), Coral Trend (21, 0,4), Accelerator Oscillator, Ease of Movement (14), Birikim / Dağıtım (A/D) çizgisi, HalfTrend (2, 2), EMA 200, True Strength Index (25, 13), Vortex (14), Doğrusal Regresyon (LSMA 25), Chaikin Osilatörü (3, 10), Twin Range Filter (27 × 1,6 · 55 × 2), Hızlı Stokastik (5, 3), Ardışık kapanış serisi (3), QQE (RSI 14, 5, 4,238), Chandelier Exit (22, 3, kapanış), SMA 200, Trend Strength Index (14), Aroon (25), Williams Alligator (13/8/5), Parabolic SAR (0,02 / 0,2), Klinger Hacim Osilatörü (34, 55, 13), Göreli Hacim (20), Donchian 55 kırılımı (Turtle), Pozitif Hacim Endeksi (255), Coppock Eğrisi (10, 14, 11), Ichimoku Tenkan / Kijun, Doğrusal Regresyon Eğimi (20), MFI (14), TRIX (15), Center of Gravity (10), Squeeze Momentum [LazyBear] (20 · KC 20 × 1,5), Supertrend (10, 3)

## Notlar

- Ağırlığı eksi olan küme TERS yönde kullanılır (ör. kısa vadede trend göstergesi yukarı derken aşağı). Bu da aynı ölçütlerle örneklem dışında sınanır.
- Scalping ve Hyperliquid'de 20 coin aynı anda ölçülür; coinler birlikte hareket ettiği için işlemler tam bağımsız değildir. Bu yüzden onay için ayrıca test aylarının en az %60'ında olumlu sonuç aranır.
- Hyperliquid kopya süzgeci (havuz kopyalanan işlemle aynı yöndeyken / ters yöndeyken sonuç) laboratuvarda sınanamaz: kopya geçmişi sunucudadır. `havuz_takip.py` sunucuda bunu gölgede ölçer.
