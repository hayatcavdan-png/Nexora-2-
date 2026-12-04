# 7.3 Scalping Master Robot — strateji karneleri (backtest)

Kaynak: Binance USDT-M vadeli 1 dk mum arşivi (data.binance.vision), 365 gün. Dönem 2025-12-01 → 2026-11-30. Eğitim 2025-12-03 → 2026-06-30 · doğrulama 2026-07-01 → 2026-08-31 · **dokunulmamış test** 2026-09-01 → 2026-11-30 (sınırlarda 1 saat ambargo).

Coin: BTC. ETH. SOL. BNB. XRP. DOGE. ADA. AVAX. LINK. SUI. TRX. DOT. LTC. BCH. APT. NEAR. ARB. OP. INJ (TON Hyperliquid'de listeden çıkarıldığı için elendi). Toplam simüle edilen sinyal işlemi: **25.114.392**.

Kurallar: her hücrede tek ayar (en düşük sinyal skoru S ∈ {0, 50, 60, 70}) yalnızca eğitimde seçilir; doğrulamada tek yönlü kesin binom testi (H0: kazanma ≤ başa baş) ve Holm düzeltmesi; dokunulmamış testte Wilson %95 alt sınırı başa başın üstünde ve n ≥ 200; walk-forward (önceki 3 ayda seç, sonraki ayı ölç) oranı başa başın üstünde. Hepsi sağlanmadan hücre **onaylanmaz**.

Sonuç birimi: 1 birim tutar; kazanınca +ödeme, kaybedince −1, berabere iade. Net, profit factor (PF), beklenen değer (EV / işlem), en büyük düşüş (birim) ve en uzun kayıp serisi test dönemine aittir. Bu bir backtesttir; gerçek sonuç garantisi değildir. Fiyatlar Binance vadeli işlemleridir; canlı ölçüm Hyperliquid fiyatıyla yapılır; ikisi de Pocket Option'ın gerçek performansı değildir.

## 60 sn vade (ödeme %85, başa baş %54,05)

| Strateji | S | Eğitim | Doğrulama | Holm p | Test | Test %95 GA | Net | PF | EV | Düşüş | Seri | Walk-forward | Likit coin testi | Onay |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Trend Master | 0 | %46.46 (n=82.569) | %48.00 (n=24.375) | 1 | %48.54 (n=34.463) | %48,01–%49,07 | -3514,3 | 0,802 | -0,1020 | 3550,7 | 21 | %47.44 (n=102.866) | %48.05 (n=7.600) | hayır |
| Momentum Hunter | 0 | %46.78 (n=159.029) | %47.18 (n=46.305) | 1 | %49.35 (n=73.444) | %48,99–%49,71 | -6392,6 | 0,828 | -0,0870 | 6414,4 | 27 | %47.56 (n=207.243) | %49.57 (n=16.403) | hayır |
| VWAP Sniper | 0 | %47.86 (n=159.181) | %48.65 (n=43.509) | 1 | %49.96 (n=71.390) | %49,59–%50,33 | -5406,1 | 0,849 | -0,0757 | 5443,1 | 34 | %48.69 (n=194.485) | %50.40 (n=15.825) | hayır |
| Reversal Master | 0 | %53.35 (n=78.950) | %53.37 (n=22.405) | 1 | %52.74 (n=37.245) | %52,23–%53,24 | -907,3 | 0,948 | -0,0244 | 1255,3 | 48 | %53.19 (n=104.069) | %53.30 (n=8.347) | hayır |
| Breakout Hunter | 0 | %45.88 (n=217.331) | %45.43 (n=58.397) | 1 | %48.03 (n=103.167) | %47,73–%48,34 | -11488,4 | 0,786 | -0,1114 | 11499,0 | 52 | %46.51 (n=263.678) | %47.52 (n=25.136) | hayır |
| Volume Intelligence | 0 | %47.28 (n=353.536) | %47.56 (n=95.782) | 1 | %48.74 (n=167.475) | %48,50–%48,98 | -16476,2 | 0,808 | -0,0984 | 16492,5 | 29 | %47.90 (n=459.337) | %47.89 (n=38.241) | hayır |
| Order Flow Sniper | 0 | %47.97 (n=1.889.151) | %49.38 (n=564.239) | 1 | %49.83 (n=900.276) | %49,72–%49,93 | -70430,8 | 0,844 | -0,0782 | 70453,7 | 47 | %49.00 (n=2.555.123) | %49.90 (n=211.125) | hayır |
| Squeeze Detector | 50 | %47.42 (n=25.058) | %48.16 (n=6.098) | 1 | %49.19 (n=8.735) | %48,15–%50,24 | -785,5 | 0,823 | -0,0899 | 809,2 | 13 | %48.22 (n=31.911) | %49.42 (n=1.301) | hayır |
| Divergence Hunter | 0 | %49.08 (n=110.591) | %48.95 (n=28.735) | 1 | %50.82 (n=55.006) | %50,41–%51,24 | -3287,4 | 0,878 | -0,0598 | 3296,1 | 25 | %49.64 (n=145.621) | %50.78 (n=13.312) | hayır |
| Adaptive AI Master | 0 | %54.65 (n=31.017) | %56.81 (n=9.179) | 1.9e-06 | %52.00 (n=11.821) | %51,10–%52,90 | -449,1 | 0,921 | -0,0380 | 649,6 | 66 | %54.10 (n=21.023) | %54.15 (n=2.639) | hayır |
| Kripton · EMA 50 + Stokastik RSI + ATR | 0 | %47.67 (n=146.325) | %48.13 (n=42.253) | 1 | %48.92 (n=65.067) | %48,54–%49,31 | -6177,8 | 0,814 | -0,0949 | 6230,9 | 25 | %47.90 (n=160.785) | %48.95 (n=14.593) | hayır |
| Kripton · EMA + Squeeze Momentum + MACD | 0 | %48.09 (n=117.738) | %48.05 (n=33.699) | 1 | %49.63 (n=53.947) | %49,21–%50,05 | -4415,1 | 0,838 | -0,0818 | 4445,1 | 18 | %48.44 (n=142.052) | %49.16 (n=12.017) | hayır |
| Kripton · Sine-Weighted MA ATR + Stokastik RSI + MACD | 0 | %46.54 (n=20.168) | %46.95 (n=5.887) | 1 | %47.91 (n=8.846) | %46,87–%48,95 | -1005,7 | 0,782 | -0,1137 | 1011,9 | 17 | %46.81 (n=21.878) | %46.81 (n=1.927) | hayır |
| Kripton · SSL Channel + EMA 100 + Trend Strength Index + MACD | 0 | %46.29 (n=51.598) | %46.70 (n=15.432) | 1 | %49.25 (n=22.488) | %48,60–%49,91 | -1997,4 | 0,825 | -0,0888 | 2043,3 | 20 | %47.15 (n=65.211) | %49.56 (n=5.026) | hayır |
| Kripton · Twin Range Filter + Supertrend | 0 | %46.48 (n=123.442) | %46.98 (n=37.455) | 1 | %48.51 (n=56.839) | %48,10–%48,92 | -5827,1 | 0,801 | -0,1025 | 5840,8 | 40 | %47.38 (n=135.132) | %48.47 (n=13.987) | hayır |
| Kripton · Range Filter + WaveTrend (WT_LB) | 0 | %46.68 (n=144.312) | %48.43 (n=42.604) | 1 | %48.86 (n=68.854) | %48,49–%49,24 | -6610,8 | 0,812 | -0,0960 | 6628,4 | 39 | %47.93 (n=177.908) | %49.21 (n=15.234) | hayır |
| Kripton · SSL Hybrid + QQE MOD | 0 | %47.53 (n=371.639) | %48.74 (n=107.481) | 1 | %49.77 (n=168.616) | %49,53–%50,01 | -13369,5 | 0,842 | -0,0793 | 13390,4 | 30 | %48.56 (n=489.922) | %49.72 (n=37.818) | hayır |
| Kripton · Chandelier Exit + MACD + RSI | 0 | %47.06 (n=166.667) | %48.16 (n=49.266) | 1 | %49.49 (n=79.448) | %49,15–%49,84 | -6702,3 | 0,833 | -0,0844 | 6747,1 | 28 | %48.26 (n=197.452) | %49.96 (n=18.862) | hayır |
| Kripton · HalfTrend + Heikin Ashi | 0 | %47.67 (n=264.732) | %49.15 (n=78.624) | 1 | %50.25 (n=130.557) | %49,98–%50,52 | -9187,8 | 0,859 | -0,0704 | 9240,2 | 33 | %48.92 (n=360.091) | %50.78 (n=32.588) | hayır |
| Kripton · Zero Lag MACD + Williams %R | 0 | %46.78 (n=344.742) | %48.08 (n=100.577) | 1 | %49.30 (n=152.365) | %49,05–%49,55 | -13402,2 | 0,827 | -0,0880 | 13422,5 | 31 | %47.91 (n=452.771) | %48.46 (n=33.971) | hayır |
| Kripton · Stokastik RSI + CCI | 0 | %47.21 (n=115.453) | %47.50 (n=32.676) | 1 | %48.90 (n=50.931) | %48,47–%49,34 | -4854,9 | 0,813 | -0,0953 | 4862,9 | 30 | %47.37 (n=110.329) | %48.58 (n=11.295) | hayır |
| Kripton · Hull MA + CCI | 0 | %47.01 (n=309.553) | %48.22 (n=89.917) | 1 | %49.44 (n=137.040) | %49,18–%49,71 | -11689,5 | 0,831 | -0,0853 | 11708,2 | 33 | %48.02 (n=405.192) | %49.07 (n=30.780) | hayır |
| Kripton · RSI + Stokastik RSI (dipte al) | 0 | %50.90 (n=173.029) | %51.26 (n=50.178) | 1 | %52.03 (n=84.076) | %51,69–%52,37 | -3144,1 | 0,922 | -0,0374 | 3415,0 | 41 | %51.60 (n=232.664) | %51.49 (n=18.527) | hayır |
| Kripton · Bollinger + RSI + Stokastik RSI | 0 | %51.18 (n=146.864) | %51.27 (n=42.147) | 1 | %51.98 (n=71.281) | %51,61–%52,35 | -2732,9 | 0,920 | -0,0383 | 2989,8 | 41 | %51.70 (n=196.918) | %51.55 (n=15.882) | hayır |
| Kripton · MACD + EMA 200 | 0 | %47.46 (n=81.202) | %48.80 (n=23.567) | 1 | %50.31 (n=36.828) | %49,80–%50,82 | -2553,1 | 0,860 | -0,0693 | 2570,8 | 17 | %48.65 (n=82.290) | %50.89 (n=8.221) | hayır |
| Kripton · QQE + Supertrend + Connors RSI | 0 | %46.92 (n=101.830) | %46.94 (n=31.154) | 1 | %48.90 (n=46.418) | %48,45–%49,36 | -4424,9 | 0,813 | -0,0953 | 4440,2 | 25 | %47.54 (n=132.009) | %48.78 (n=11.147) | hayır |
| Kripton · Supertrend + Heikin Ashi | 0 | %46.87 (n=156.030) | %48.25 (n=48.305) | 1 | %49.55 (n=76.166) | %49,19–%49,90 | -6347,0 | 0,835 | -0,0833 | 6384,9 | 31 | %48.29 (n=188.618) | %49.65 (n=18.784) | hayır |
| Kripton · WaveTrend kesişimi | 0 | %49.71 (n=109.169) | %51.34 (n=31.647) | 1 | %52.14 (n=50.171) | %51,71–%52,58 | -1773,2 | 0,926 | -0,0353 | 1860,3 | 33 | %50.93 (n=144.427) | %51.86 (n=10.771) | hayır |
| Kripton · Heikin Ashi renk değişimi (güçlü mum) | 0 | %48.19 (n=301.011) | %49.38 (n=86.905) | 1 | %49.96 (n=137.740) | %49,70–%50,23 | -10424,9 | 0,849 | -0,0757 | 10460,5 | 45 | %49.15 (n=400.152) | %49.77 (n=34.628) | hayır |
| Kripton · Ichimoku Tenkan/Kijun + bulut | 0 | %48.59 (n=106.655) | %48.26 (n=31.260) | 1 | %49.78 (n=47.971) | %49,33–%50,22 | -3796,7 | 0,842 | -0,0791 | 3809,6 | 29 | %48.94 (n=140.747) | %48.91 (n=10.871) | hayır |
| Kripton · Stokastik RSI kesişimi | 0 | %49.04 (n=598.509) | %49.46 (n=171.489) | 1 | %50.39 (n=277.122) | %50,20–%50,58 | -18786,2 | 0,863 | -0,0678 | 18911,2 | 41 | %49.71 (n=791.580) | %50.37 (n=61.413) | hayır |
| Kripton · Supertrend yön değişimi | 0 | %46.87 (n=156.183) | %48.27 (n=48.374) | 1 | %49.55 (n=76.262) | %49,20–%49,91 | -6350,5 | 0,835 | -0,0833 | 6389,2 | 31 | %48.30 (n=188.835) | %49.69 (n=18.814) | hayır |
| Kripton · RSI 30 / 70 | 0 | %49.49 (n=129.320) | %50.88 (n=37.929) | 1 | %52.56 (n=60.434) | %52,16–%52,95 | -1674,3 | 0,942 | -0,0277 | 2097,6 | 36 | %50.99 (n=133.364) | %53.09 (n=13.381) | hayır |
| Kripton · Çift RSI kesişimi | 0 | %48.01 (n=1.059.557) | %49.08 (n=300.163) | 1 | %50.16 (n=470.192) | %50,02–%50,30 | -33888,0 | 0,855 | -0,0721 | 33985,1 | 62 | %49.11 (n=1.380.114) | %50.40 (n=103.971) | hayır |

Onaylanmama nedenleri:

- Trend Master: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.01 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Momentum Hunter: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.99 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- VWAP Sniper: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.59 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Reversal Master: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %52.23 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Breakout Hunter: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.73 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Volume Intelligence: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.5 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Order Flow Sniper: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.72 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Squeeze Detector: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.15 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Divergence Hunter: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %50.41 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Adaptive AI Master: test Wilson alt sınırı %51.1 ≤ başa baş %54.05
- Kripton · EMA 50 + Stokastik RSI + ATR: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.54 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · EMA + Squeeze Momentum + MACD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.21 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Sine-Weighted MA ATR + Stokastik RSI + MACD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %46.87 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · SSL Channel + EMA 100 + Trend Strength Index + MACD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.6 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Twin Range Filter + Supertrend: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.1 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Range Filter + WaveTrend (WT_LB): doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.49 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · SSL Hybrid + QQE MOD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.53 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Chandelier Exit + MACD + RSI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.15 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · HalfTrend + Heikin Ashi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.98 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Zero Lag MACD + Williams %R: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.05 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Stokastik RSI + CCI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.47 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Hull MA + CCI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.18 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · RSI + Stokastik RSI (dipte al): doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %51.69 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Bollinger + RSI + Stokastik RSI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %51.61 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · MACD + EMA 200: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.8 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · QQE + Supertrend + Connors RSI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.45 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Supertrend + Heikin Ashi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.19 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · WaveTrend kesişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %51.71 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Heikin Ashi renk değişimi (güçlü mum): doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.7 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Ichimoku Tenkan/Kijun + bulut: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.33 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Stokastik RSI kesişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %50.2 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Supertrend yön değişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.2 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · RSI 30 / 70: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %52.16 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Çift RSI kesişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %50.02 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil

## 180 sn vade (ödeme %85, başa baş %54,05)

| Strateji | S | Eğitim | Doğrulama | Holm p | Test | Test %95 GA | Net | PF | EV | Düşüş | Seri | Walk-forward | Likit coin testi | Onay |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Trend Master | 70 | %46.80 (n=8.624) | %46.80 (n=2.579) | 1 | %47.58 (n=3.321) | %45,88–%49,28 | -398,0 | 0,771 | -0,1198 | 406,9 | 15 | %47.32 (n=34.215) | %46.93 (n=765) | hayır |
| Momentum Hunter | 0 | %47.41 (n=56.165) | %47.74 (n=16.178) | 1 | %48.10 (n=25.584) | %47,49–%48,72 | -2816,1 | 0,788 | -0,1101 | 2827,3 | 26 | %47.62 (n=72.419) | %48.64 (n=5.502) | hayır |
| VWAP Sniper | 0 | %47.39 (n=101.044) | %48.31 (n=27.857) | 1 | %48.78 (n=45.260) | %48,32–%49,24 | -4419,4 | 0,809 | -0,0976 | 4436,9 | 29 | %47.90 (n=132.476) | %47.77 (n=9.946) | hayır |
| Reversal Master | 0 | %53.73 (n=25.412) | %54.73 (n=7.490) | 1 | %53.67 (n=11.445) | %52,75–%54,58 | -82,3 | 0,984 | -0,0072 | 259,8 | 36 | %54.23 (n=33.415) | %55.94 (n=2.399) | hayır |
| Breakout Hunter | 70 | %45.50 (n=57.251) | %45.62 (n=15.792) | 1 | %46.28 (n=26.595) | %45,68–%46,88 | -3825,2 | 0,732 | -0,1438 | 3867,3 | 41 | %45.40 (n=90.000) | %45.34 (n=5.878) | hayır |
| Volume Intelligence | 0 | %47.05 (n=126.917) | %47.78 (n=35.461) | 1 | %47.57 (n=59.596) | %47,17–%47,97 | -7146,6 | 0,771 | -0,1199 | 7179,6 | 27 | %47.30 (n=166.506) | %47.04 (n=12.856) | hayır |
| Order Flow Sniper | 0 | %48.18 (n=570.397) | %48.68 (n=177.590) | 1 | %48.44 (n=263.762) | %48,25–%48,63 | -27374,5 | 0,799 | -0,1038 | 27398,8 | 50 | %48.37 (n=776.481) | %48.53 (n=60.153) | hayır |
| Squeeze Detector | 0 | %47.14 (n=15.836) | %48.45 (n=4.283) | 1 | %48.78 (n=6.291) | %47,55–%50,02 | -613,4 | 0,810 | -0,0975 | 634,0 | 14 | %47.97 (n=15.327) | %48.39 (n=1.147) | hayır |
| Divergence Hunter | 0 | %49.27 (n=46.059) | %48.99 (n=13.116) | 1 | %50.01 (n=22.200) | %49,36–%50,67 | -1659,5 | 0,850 | -0,0748 | 1706,4 | 31 | %49.63 (n=61.280) | %50.77 (n=5.161) | hayır |
| Adaptive AI Master | 0 | %55.96 (n=19.483) | %55.85 (n=5.873) | 0.1 | %53.15 (n=7.914) | %52,05–%54,24 | -132,9 | 0,964 | -0,0168 | 367,6 | 34 | %54.32 (n=13.803) | %55.17 (n=1.655) | hayır |
| Kripton · EMA 50 + Stokastik RSI + ATR | 0 | %48.11 (n=55.095) | %48.29 (n=16.125) | 1 | %50.21 (n=24.074) | %49,58–%50,84 | -1713,0 | 0,857 | -0,0712 | 1759,6 | 31 | %48.64 (n=64.645) | %49.90 (n=5.265) | hayır |
| Kripton · EMA + Squeeze Momentum + MACD | 0 | %47.88 (n=41.445) | %47.74 (n=11.936) | 1 | %48.62 (n=18.385) | %47,90–%49,34 | -1847,8 | 0,804 | -0,1005 | 1857,5 | 26 | %47.90 (n=50.968) | %49.71 (n=4.029) | hayır |
| Kripton · Sine-Weighted MA ATR + Stokastik RSI + MACD | 0 | %48.31 (n=7.127) | %44.91 (n=2.113) | 1 | %49.83 (n=3.189) | %48,09–%51,56 | -249,3 | 0,844 | -0,0782 | 262,0 | 17 | %48.33 (n=6.748) | %50.80 (n=746) | hayır |
| Kripton · SSL Channel + EMA 100 + Trend Strength Index + MACD | 0 | %46.42 (n=17.052) | %47.94 (n=5.079) | 1 | %48.87 (n=7.710) | %47,76–%49,99 | -739,2 | 0,812 | -0,0959 | 763,0 | 20 | %47.10 (n=15.922) | %47.26 (n=1.716) | hayır |
| Kripton · Twin Range Filter + Supertrend | 0 | %46.49 (n=41.428) | %47.96 (n=12.064) | 1 | %46.55 (n=18.521) | %45,83–%47,27 | -2570,3 | 0,740 | -0,1388 | 2582,2 | 35 | %47.02 (n=51.145) | %46.56 (n=4.216) | hayır |
| Kripton · Range Filter + WaveTrend (WT_LB) | 0 | %46.61 (n=51.938) | %48.02 (n=15.101) | 1 | %47.20 (n=23.065) | %46,56–%47,85 | -2924,1 | 0,760 | -0,1268 | 2954,3 | 29 | %47.03 (n=60.035) | %46.87 (n=4.858) | hayır |
| Kripton · SSL Hybrid + QQE MOD | 0 | %47.93 (n=129.474) | %48.11 (n=37.744) | 1 | %48.58 (n=58.453) | %48,17–%48,98 | -5924,1 | 0,803 | -0,1013 | 5924,1 | 23 | %48.19 (n=157.481) | %48.46 (n=12.898) | hayır |
| Kripton · Chandelier Exit + MACD + RSI | 0 | %46.81 (n=53.938) | %48.42 (n=16.109) | 1 | %47.93 (n=25.089) | %47,31–%48,54 | -2844,6 | 0,782 | -0,1134 | 2875,3 | 32 | %47.40 (n=57.735) | %48.55 (n=5.602) | hayır |
| Kripton · HalfTrend + Heikin Ashi | 0 | %47.65 (n=90.102) | %47.98 (n=26.790) | 1 | %48.31 (n=42.459) | %47,83–%48,78 | -4515,5 | 0,794 | -0,1063 | 4524,6 | 31 | %47.97 (n=120.851) | %48.13 (n=9.940) | hayır |
| Kripton · Zero Lag MACD + Williams %R | 0 | %47.38 (n=116.907) | %47.93 (n=35.219) | 1 | %48.31 (n=54.592) | %47,89–%48,73 | -5801,9 | 0,794 | -0,1063 | 5853,6 | 33 | %47.66 (n=151.671) | %48.19 (n=11.903) | hayır |
| Kripton · Stokastik RSI + CCI | 50 | %47.72 (n=29.316) | %46.94 (n=8.761) | 1 | %49.82 (n=13.008) | %48,96–%50,67 | -1020,0 | 0,844 | -0,0784 | 1045,2 | 20 | %48.13 (n=37.883) | %50.17 (n=2.892) | hayır |
| Kripton · Hull MA + CCI | 0 | %47.57 (n=107.363) | %47.69 (n=32.013) | 1 | %48.47 (n=48.916) | %48,03–%48,91 | -5052,5 | 0,800 | -0,1033 | 5071,1 | 34 | %47.78 (n=138.975) | %48.79 (n=10.851) | hayır |
| Kripton · RSI + Stokastik RSI (dipte al) | 0 | %51.92 (n=62.361) | %52.86 (n=17.963) | 1 | %52.07 (n=27.904) | %51,49–%52,66 | -1021,6 | 0,924 | -0,0366 | 1136,6 | 30 | %52.33 (n=81.545) | %53.39 (n=5.954) | hayır |
| Kripton · Bollinger + RSI + Stokastik RSI | 0 | %52.17 (n=53.479) | %52.99 (n=15.345) | 1 | %52.26 (n=23.901) | %51,63–%52,89 | -792,6 | 0,931 | -0,0332 | 900,3 | 30 | %52.54 (n=69.818) | %53.42 (n=5.122) | hayır |
| Kripton · MACD + EMA 200 | 0 | %49.06 (n=28.785) | %50.15 (n=8.563) | 1 | %49.08 (n=13.086) | %48,23–%49,94 | -1203,5 | 0,819 | -0,0920 | 1211,2 | 21 | %49.64 (n=30.320) | %50.34 (n=2.831) | hayır |
| Kripton · QQE + Supertrend + Connors RSI | 0 | %46.60 (n=34.739) | %47.00 (n=10.211) | 1 | %46.68 (n=15.189) | %45,89–%47,47 | -2072,5 | 0,744 | -0,1364 | 2088,6 | 24 | %46.52 (n=44.029) | %47.07 (n=3.363) | hayır |
| Kripton · Supertrend + Heikin Ashi | 0 | %46.52 (n=48.124) | %48.38 (n=14.880) | 1 | %47.25 (n=22.618) | %46,60–%47,90 | -2848,9 | 0,761 | -0,1260 | 2861,4 | 28 | %46.84 (n=59.157) | %47.85 (n=5.129) | hayır |
| Kripton · WaveTrend kesişimi | 0 | %51.24 (n=37.502) | %51.51 (n=11.234) | 1 | %50.65 (n=17.273) | %49,91–%51,40 | -1087,3 | 0,872 | -0,0630 | 1113,5 | 33 | %51.37 (n=50.170) | %50.83 (n=3.622) | hayır |
| Kripton · Heikin Ashi renk değişimi (güçlü mum) | 0 | %48.28 (n=87.721) | %48.22 (n=28.194) | 1 | %48.89 (n=42.357) | %48,42–%49,37 | -4045,3 | 0,813 | -0,0955 | 4110,2 | 41 | %48.53 (n=120.991) | %48.70 (n=9.998) | hayır |
| Kripton · Ichimoku Tenkan/Kijun + bulut | 0 | %47.37 (n=37.476) | %47.42 (n=11.080) | 1 | %48.09 (n=16.419) | %47,33–%48,86 | -1811,4 | 0,787 | -0,1103 | 1816,2 | 31 | %47.54 (n=44.424) | %48.15 (n=3.616) | hayır |
| Kripton · Stokastik RSI kesişimi | 0 | %49.80 (n=212.892) | %50.39 (n=61.882) | 1 | %50.87 (n=95.212) | %50,56–%51,19 | -5603,6 | 0,880 | -0,0589 | 5671,3 | 35 | %50.33 (n=279.357) | %51.27 (n=20.680) | hayır |
| Kripton · Supertrend yön değişimi | 0 | %46.52 (n=48.179) | %48.38 (n=14.899) | 1 | %47.27 (n=22.644) | %46,62–%47,92 | -2843,4 | 0,762 | -0,1256 | 2856,8 | 28 | %46.85 (n=59.229) | %47.84 (n=5.134) | hayır |
| Kripton · RSI 30 / 70 | 0 | %51.51 (n=45.936) | %52.52 (n=13.627) | 1 | %51.42 (n=20.175) | %50,73–%52,11 | -983,1 | 0,900 | -0,0487 | 1080,0 | 30 | %51.62 (n=60.328) | %51.76 (n=4.351) | hayır |
| Kripton · Çift RSI kesişimi | 0 | %48.48 (n=366.792) | %49.68 (n=107.658) | 1 | %49.12 (n=167.324) | %48,88–%49,36 | -15274,4 | 0,821 | -0,0913 | 15350,9 | 53 | %48.87 (n=487.677) | %48.74 (n=36.852) | hayır |

Onaylanmama nedenleri:

- Trend Master: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %45.88 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Momentum Hunter: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.49 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- VWAP Sniper: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.32 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Reversal Master: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %52.75 ≤ başa baş %54.05
- Breakout Hunter: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %45.68 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Volume Intelligence: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.17 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Order Flow Sniper: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.25 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Squeeze Detector: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.55 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Divergence Hunter: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.36 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Adaptive AI Master: doğrulamada başa baş üstü kanıtlanamadı (Holm p=0.101); test Wilson alt sınırı %52.05 ≤ başa baş %54.05
- Kripton · EMA 50 + Stokastik RSI + ATR: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.58 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · EMA + Squeeze Momentum + MACD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.9 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Sine-Weighted MA ATR + Stokastik RSI + MACD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.09 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · SSL Channel + EMA 100 + Trend Strength Index + MACD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.76 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Twin Range Filter + Supertrend: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %45.83 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Range Filter + WaveTrend (WT_LB): doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %46.56 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · SSL Hybrid + QQE MOD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.17 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Chandelier Exit + MACD + RSI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.31 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · HalfTrend + Heikin Ashi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.83 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Zero Lag MACD + Williams %R: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.89 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Stokastik RSI + CCI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.96 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Hull MA + CCI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.03 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · RSI + Stokastik RSI (dipte al): doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %51.49 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Bollinger + RSI + Stokastik RSI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %51.63 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · MACD + EMA 200: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.23 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · QQE + Supertrend + Connors RSI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %45.89 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Supertrend + Heikin Ashi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %46.6 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · WaveTrend kesişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.91 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Heikin Ashi renk değişimi (güçlü mum): doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.42 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Ichimoku Tenkan/Kijun + bulut: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.33 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Stokastik RSI kesişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %50.56 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Supertrend yön değişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %46.62 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · RSI 30 / 70: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %50.73 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Çift RSI kesişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.88 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil

## 300 sn vade (ödeme %85, başa baş %54,05)

| Strateji | S | Eğitim | Doğrulama | Holm p | Test | Test %95 GA | Net | PF | EV | Düşüş | Seri | Walk-forward | Likit coin testi | Onay |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Trend Master | 0 | %47.43 (n=17.899) | %47.73 (n=5.378) | 1 | %47.74 (n=7.411) | %46,60–%48,88 | -865,7 | 0,776 | -0,1168 | 873,6 | 17 | %47.25 (n=22.491) | %46.30 (n=1.704) | hayır |
| Momentum Hunter | 0 | %47.61 (n=34.095) | %46.86 (n=9.894) | 1 | %47.11 (n=15.316) | %46,32–%47,90 | -1968,2 | 0,757 | -0,1285 | 1980,5 | 34 | %47.27 (n=44.554) | %47.09 (n=3.372) | hayır |
| VWAP Sniper | 0 | %47.22 (n=81.697) | %48.05 (n=22.888) | 1 | %48.18 (n=36.091) | %47,67–%48,70 | -3919,5 | 0,790 | -0,1086 | 3937,6 | 32 | %47.66 (n=106.639) | %47.22 (n=7.941) | hayır |
| Reversal Master | 0 | %53.18 (n=14.796) | %54.33 (n=4.430) | 1 | %54.39 (n=6.560) | %53,18–%55,59 | 40,8 | 1,014 | 0,0062 | 151,1 | 37 | %54.05 (n=19.284) | %55.15 (n=1.358) | hayır |
| Breakout Hunter | 50 | %44.84 (n=41.376) | %44.57 (n=11.601) | 1 | %44.57 (n=18.474) | %43,85–%45,28 | -3242,9 | 0,683 | -0,1755 | 3269,2 | 34 | %44.43 (n=55.731) | %43.28 (n=3.919) | hayır |
| Volume Intelligence | 0 | %46.25 (n=79.586) | %46.82 (n=22.388) | 1 | %46.12 (n=36.031) | %45,60–%46,63 | -5291,4 | 0,727 | -0,1469 | 5305,1 | 34 | %46.42 (n=100.728) | %45.58 (n=7.616) | hayır |
| Order Flow Sniper | 0 | %48.21 (n=308.024) | %48.10 (n=98.319) | 1 | %47.80 (n=141.345) | %47,54–%48,06 | -16364,5 | 0,778 | -0,1158 | 16409,2 | 36 | %48.04 (n=422.034) | %47.65 (n=32.012) | hayır |
| Squeeze Detector | 60 | %47.51 (n=6.797) | %47.24 (n=1.903) | 1 | %48.13 (n=2.917) | %46,32–%49,95 | -319,6 | 0,789 | -0,1096 | 322,4 | 13 | %47.56 (n=8.677) | %49.82 (n=550) | hayır |
| Divergence Hunter | 0 | %49.58 (n=30.316) | %49.69 (n=8.418) | 1 | %49.34 (n=14.424) | %48,53–%50,16 | -1257,5 | 0,828 | -0,0872 | 1267,9 | 22 | %49.83 (n=39.866) | %50.24 (n=3.300) | hayır |
| Adaptive AI Master | 0 | %55.50 (n=11.342) | %56.40 (n=2.851) | 0.21 | %54.94 (n=4.534) | %53,49–%56,38 | 74,3 | 1,036 | 0,0164 | 94,9 | 29 | %55.50 (n=7.391) | %57.06 (n=1.020) | hayır |
| Kripton · EMA 50 + Stokastik RSI + ATR | 0 | %48.41 (n=32.992) | %48.01 (n=9.770) | 1 | %46.68 (n=14.395) | %45,86–%47,49 | -1964,8 | 0,744 | -0,1365 | 1985,0 | 24 | %48.32 (n=30.885) | %45.56 (n=3.152) | hayır |
| Kripton · EMA + Squeeze Momentum + MACD | 0 | %47.30 (n=25.173) | %48.18 (n=7.398) | 1 | %48.01 (n=11.175) | %47,08–%48,94 | -1249,8 | 0,785 | -0,1118 | 1257,5 | 19 | %47.84 (n=33.198) | %47.91 (n=2.444) | hayır |
| Kripton · Sine-Weighted MA ATR + Stokastik RSI + MACD | 50 | %45.82 (n=3.145) | %46.50 (n=901) | 1 | %45.58 (n=1.336) | %42,93–%48,26 | -209,3 | 0,712 | -0,1567 | 217,8 | 17 | %47.07 (n=2.458) | %44.65 (n=327) | hayır |
| Kripton · SSL Channel + EMA 100 + Trend Strength Index + MACD | 0 | %47.24 (n=10.398) | %47.47 (n=3.202) | 1 | %46.84 (n=4.690) | %45,42–%48,27 | -625,5 | 0,749 | -0,1334 | 638,6 | 22 | %46.90 (n=12.065) | %46.40 (n=1.082) | hayır |
| Kripton · Twin Range Filter + Supertrend | 0 | %46.19 (n=25.154) | %45.53 (n=7.347) | 1 | %45.64 (n=11.225) | %44,72–%46,56 | -1747,5 | 0,714 | -0,1557 | 1781,5 | 26 | %46.07 (n=24.844) | %45.77 (n=2.484) | hayır |
| Kripton · Range Filter + WaveTrend (WT_LB) | 0 | %46.06 (n=31.498) | %47.36 (n=8.932) | 1 | %46.06 (n=13.682) | %45,23–%46,90 | -2023,3 | 0,726 | -0,1479 | 2037,7 | 49 | %46.48 (n=35.452) | %47.23 (n=2.854) | hayır |
| Kripton · SSL Hybrid + QQE MOD | 0 | %47.97 (n=78.824) | %48.07 (n=23.131) | 1 | %47.58 (n=35.453) | %47,06–%48,10 | -4243,5 | 0,772 | -0,1197 | 4281,4 | 28 | %47.94 (n=103.747) | %47.99 (n=7.739) | hayır |
| Kripton · Chandelier Exit + MACD + RSI | 0 | %46.02 (n=32.071) | %48.58 (n=9.476) | 1 | %45.76 (n=14.801) | %44,96–%46,56 | -2270,9 | 0,717 | -0,1534 | 2274,3 | 34 | %46.49 (n=37.898) | %46.48 (n=3.251) | hayır |
| Kripton · HalfTrend + Heikin Ashi | 0 | %47.86 (n=54.429) | %47.34 (n=16.068) | 1 | %47.93 (n=25.182) | %47,31–%48,55 | -2852,5 | 0,782 | -0,1133 | 2867,3 | 29 | %47.90 (n=72.426) | %47.56 (n=5.727) | hayır |
| Kripton · Zero Lag MACD + Williams %R | 0 | %47.53 (n=71.956) | %47.96 (n=21.142) | 1 | %47.60 (n=33.000) | %47,06–%48,14 | -3938,3 | 0,772 | -0,1193 | 3981,9 | 33 | %47.70 (n=95.575) | %47.23 (n=7.199) | hayır |
| Kripton · Stokastik RSI + CCI | 0 | %47.70 (n=24.532) | %48.02 (n=7.201) | 1 | %47.02 (n=10.877) | %46,08–%47,96 | -1416,1 | 0,754 | -0,1302 | 1441,5 | 22 | %47.73 (n=22.847) | %45.40 (n=2.403) | hayır |
| Kripton · Hull MA + CCI | 0 | %47.73 (n=66.271) | %47.75 (n=19.361) | 1 | %47.38 (n=29.319) | %46,81–%47,95 | -3618,8 | 0,765 | -0,1234 | 3651,9 | 29 | %47.65 (n=83.936) | %47.46 (n=6.422) | hayır |
| Kripton · RSI + Stokastik RSI (dipte al) | 0 | %52.60 (n=37.894) | %51.18 (n=10.700) | 1 | %51.87 (n=16.566) | %51,11–%52,63 | -669,0 | 0,916 | -0,0404 | 714,4 | 33 | %51.90 (n=49.055) | %52.01 (n=3.488) | hayır |
| Kripton · Bollinger + RSI + Stokastik RSI | 0 | %52.70 (n=32.563) | %51.46 (n=9.225) | 1 | %51.97 (n=14.280) | %51,15–%52,79 | -549,3 | 0,920 | -0,0385 | 598,0 | 33 | %52.06 (n=42.196) | %51.89 (n=2.997) | hayır |
| Kripton · MACD + EMA 200 | 0 | %49.78 (n=17.615) | %47.98 (n=5.235) | 1 | %47.53 (n=7.863) | %46,42–%48,63 | -949,5 | 0,770 | -0,1208 | 952,6 | 29 | %48.61 (n=9.565) | %47.36 (n=1.740) | hayır |
| Kripton · QQE + Supertrend + Connors RSI | 0 | %45.77 (n=21.272) | %46.68 (n=6.210) | 1 | %45.86 (n=8.991) | %44,83–%46,89 | -1363,5 | 0,720 | -0,1516 | 1392,3 | 23 | %46.22 (n=17.461) | %46.97 (n=1.995) | hayır |
| Kripton · Supertrend + Heikin Ashi | 0 | %44.67 (n=28.165) | %48.10 (n=8.501) | 1 | %45.86 (n=12.979) | %45,00–%46,72 | -1967,8 | 0,720 | -0,1516 | 1972,4 | 32 | %45.80 (n=30.629) | %46.32 (n=2.828) | hayır |
| Kripton · WaveTrend kesişimi | 0 | %52.32 (n=22.999) | %50.64 (n=6.608) | 1 | %52.11 (n=10.411) | %51,15–%53,07 | -374,8 | 0,925 | -0,0360 | 469,1 | 34 | %51.78 (n=30.144) | %50.63 (n=2.139) | hayır |
| Kripton · Heikin Ashi renk değişimi (güçlü mum) | 0 | %50.42 (n=50.667) | %47.72 (n=16.530) | 1 | %50.72 (n=24.454) | %50,09–%51,34 | -1510,3 | 0,875 | -0,0618 | 1572,2 | 44 | %49.94 (n=70.180) | %50.99 (n=5.609) | hayır |
| Kripton · Ichimoku Tenkan/Kijun + bulut | 0 | %47.22 (n=23.297) | %48.52 (n=6.735) | 1 | %47.82 (n=10.312) | %46,85–%48,78 | -1189,7 | 0,779 | -0,1154 | 1201,7 | 23 | %47.61 (n=27.061) | %47.46 (n=2.263) | hayır |
| Kripton · Stokastik RSI kesişimi | 0 | %50.55 (n=130.696) | %49.56 (n=38.040) | 1 | %49.61 (n=57.847) | %49,20–%50,02 | -4753,9 | 0,837 | -0,0822 | 4826,9 | 35 | %50.13 (n=152.325) | %49.36 (n=12.504) | hayır |
| Kripton · Supertrend yön değişimi | 0 | %44.66 (n=28.189) | %48.12 (n=8.510) | 1 | %45.87 (n=12.988) | %45,02–%46,73 | -1965,7 | 0,720 | -0,1513 | 1970,3 | 32 | %45.81 (n=30.647) | %46.34 (n=2.831) | hayır |
| Kripton · RSI 30 / 70 | 0 | %51.62 (n=27.915) | %49.19 (n=8.114) | 1 | %50.92 (n=12.102) | %50,03–%51,81 | -702,3 | 0,882 | -0,0580 | 733,1 | 42 | %50.58 (n=36.513) | %51.09 (n=2.570) | hayır |
| Kripton · Çift RSI kesişimi | 0 | %49.18 (n=224.019) | %48.39 (n=66.866) | 1 | %48.70 (n=102.889) | %48,40–%49,01 | -10181,8 | 0,807 | -0,0990 | 10238,2 | 57 | %48.87 (n=298.618) | %48.47 (n=22.236) | hayır |

Onaylanmama nedenleri:

- Trend Master: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %46.6 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Momentum Hunter: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %46.32 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- VWAP Sniper: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.67 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Reversal Master: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %53.18 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Breakout Hunter: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %43.85 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Volume Intelligence: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %45.6 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Order Flow Sniper: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.54 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Squeeze Detector: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %46.32 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Divergence Hunter: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.53 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Adaptive AI Master: doğrulamada başa baş üstü kanıtlanamadı (Holm p=0.212); test Wilson alt sınırı %53.49 ≤ başa baş %54.05
- Kripton · EMA 50 + Stokastik RSI + ATR: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %45.86 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · EMA + Squeeze Momentum + MACD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.08 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Sine-Weighted MA ATR + Stokastik RSI + MACD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %42.93 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · SSL Channel + EMA 100 + Trend Strength Index + MACD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %45.42 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Twin Range Filter + Supertrend: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %44.72 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Range Filter + WaveTrend (WT_LB): doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %45.23 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · SSL Hybrid + QQE MOD: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.06 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Chandelier Exit + MACD + RSI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %44.96 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · HalfTrend + Heikin Ashi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.31 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Zero Lag MACD + Williams %R: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %47.06 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Stokastik RSI + CCI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %46.08 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Hull MA + CCI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %46.81 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · RSI + Stokastik RSI (dipte al): doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %51.11 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Bollinger + RSI + Stokastik RSI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %51.15 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · MACD + EMA 200: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %46.42 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · QQE + Supertrend + Connors RSI: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %44.83 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Supertrend + Heikin Ashi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %45.0 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · WaveTrend kesişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %51.15 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Heikin Ashi renk değişimi (güçlü mum): doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %50.09 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Ichimoku Tenkan/Kijun + bulut: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %46.85 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Stokastik RSI kesişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %49.2 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Supertrend yön değişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %45.02 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · RSI 30 / 70: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %50.03 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil
- Kripton · Çift RSI kesişimi: doğrulamada başa baş üstü kanıtlanamadı (Holm p=1); test Wilson alt sınırı %48.4 ≤ başa baş %54.05; walk-forward oranı başa başın üstünde değil

## Ters yön hipotezleri (yalnızca canlı gölge; backtestle onaylanamaz)

Momentum türü uzmanlar (Trend, Momentum, Breakout, Volume) 1–5 dakikada başa başın çok altında kaldı. Ters yönleri testte daha yüksek görünüyor; ancak bu hipotez test verisi GÖRÜLDÜKTEN sonra tanımlandığı için bu tablo kanıt sayılmaz. Bu hipotezler canlıda yalnızca gölge hesapta, yeni (dokunulmamış) Hyperliquid verisiyle sınanır ve aktif işleme açılmaz.

| Hipotez | Vade | Doğrulama | Test | Test %95 GA | Likit coin testi |
|---|---|---|---|---|---|
| Trend Master · ters (gölge hipotezi) | 60 sn | %52.00 (n=24.375) | %51.46 (n=34.463) | %50,93–%51,99 | %51.95 (n=7.600) |
| Momentum Hunter · ters (gölge hipotezi) | 60 sn | %52.82 (n=46.305) | %50.65 (n=73.444) | %50,29–%51,01 | %50.43 (n=16.403) |
| Breakout Hunter · ters (gölge hipotezi) | 60 sn | %54.57 (n=58.397) | %51.97 (n=103.167) | %51,66–%52,27 | %52.48 (n=25.136) |
| Volume Intelligence · ters (gölge hipotezi) | 60 sn | %52.44 (n=95.782) | %51.26 (n=167.475) | %51,02–%51,50 | %52.11 (n=38.241) |
| Trend Master · ters (gölge hipotezi) | 180 sn | %53.20 (n=2.579) | %52.42 (n=3.321) | %50,72–%54,12 | %53.07 (n=765) |
| Momentum Hunter · ters (gölge hipotezi) | 180 sn | %52.26 (n=16.178) | %51.90 (n=25.584) | %51,28–%52,51 | %51.36 (n=5.502) |
| Breakout Hunter · ters (gölge hipotezi) | 180 sn | %54.38 (n=15.792) | %53.72 (n=26.595) | %53,12–%54,32 | %54.66 (n=5.878) |
| Volume Intelligence · ters (gölge hipotezi) | 180 sn | %52.22 (n=35.461) | %52.43 (n=59.596) | %52,03–%52,83 | %52.96 (n=12.856) |
| Trend Master · ters (gölge hipotezi) | 300 sn | %52.27 (n=5.378) | %52.26 (n=7.411) | %51,12–%53,40 | %53.70 (n=1.704) |
| Momentum Hunter · ters (gölge hipotezi) | 300 sn | %53.14 (n=9.894) | %52.89 (n=15.316) | %52,10–%53,68 | %52.91 (n=3.372) |
| Breakout Hunter · ters (gölge hipotezi) | 300 sn | %55.43 (n=11.601) | %55.43 (n=18.474) | %54,72–%56,15 | %56.72 (n=3.919) |
| Volume Intelligence · ters (gölge hipotezi) | 300 sn | %53.18 (n=22.388) | %53.88 (n=36.031) | %53,37–%54,40 | %54.42 (n=7.616) |

## Coin bazında hücreler

Test edilen strateji × vade × coin hücresi: 1937; doğrulamayı (Holm) geçen: 1; onaylı: 0.

Testte en yüksek kazanma oranı (ilk 15; onay ayrıca belirtilmiştir — yüksek oran tek başına kanıt değildir):

| Strateji | Vade | Coin | S | Doğrulama | Holm p | Test | Test %95 GA | Onay |
|---|---|---|---|---|---|---|---|---|
| Reversal Master | 300 sn | LTC | 0 | %57.02 (n=228) | 1 | %60.53 (n=304) | %54,93–%65,86 | hayır |
| Reversal Master | 300 sn | NEAR | 0 | %54.17 (n=192) | 1 | %59.54 (n=304) | %53,94–%64,90 | hayır |
| Reversal Master | 180 sn | ETH | 0 | %52.13 (n=447) | 1 | %59.47 (n=533) | %55,25–%63,56 | hayır |
| Adaptive AI Master | 300 sn | OP | 0 | %54.24 (n=118) | 1 | %59.46 (n=222) | %52,89–%65,70 | hayır |
| Adaptive AI Master | 300 sn | BCH | 0 | %56.16 (n=146) | 1 | %58.70 (n=230) | %52,24–%64,87 | hayır |
| Adaptive AI Master | 300 sn | ETH | 0 | %59.28 (n=194) | 1 | %58.66 (n=254) | %52,52–%64,54 | hayır |
| Reversal Master | 300 sn | SOL | 0 | %54.17 (n=216) | 1 | %58.33 (n=312) | %52,79–%63,67 | hayır |
| Adaptive AI Master | 180 sn | ETH | 0 | %58.25 (n=309) | 1 | %58.28 (n=441) | %53,62–%62,79 | hayır |
| Adaptive AI Master | 180 sn | ADA | 0 | %61.09 (n=311) | 1 | %57.83 (n=415) | %53,03–%62,49 | hayır |
| Adaptive AI Master | 300 sn | SOL | 0 | %62.59 (n=147) | 1 | %57.74 (n=239) | %51,40–%63,83 | hayır |
| Adaptive AI Master | 300 sn | AVAX | 0 | %56.90 (n=174) | 1 | %57.69 (n=234) | %51,29–%63,85 | hayır |
| Adaptive AI Master | 180 sn | BTC | 0 | %53.51 (n=299) | 1 | %57.61 (n=394) | %52,68–%62,40 | hayır |
| Adaptive AI Master | 180 sn | NEAR | 0 | %54.38 (n=217) | 1 | %57.19 (n=292) | %51,46–%62,74 | hayır |
| Reversal Master | 300 sn | BCH | 0 | %56.89 (n=283) | 1 | %56.72 (n=372) | %51,64–%61,66 | hayır |
| Kripton · WaveTrend kesişimi | 300 sn | DOT | 0 | %49.22 (n=321) | 1 | %56.64 (n=535) | %52,40–%60,77 | hayır |

## Rejim karnesi (doğrulama + test; model dışı)

| Strateji | Vade | Yükselen trend | Düşen trend | Yatay | Yüksek oynaklık |
|---|---|---|---|---|---|
| Trend Master | 60 sn | %47.89 (n=15.173) | %48.61 (n=14.860) | %48.59 (n=18.268) | %48.07 (n=10.537) |
| Momentum Hunter | 60 sn | %48.33 (n=14.174) | %47.84 (n=13.780) | %49.04 (n=78.467) | %46.24 (n=13.328) |
| VWAP Sniper | 60 sn | %49.40 (n=17.248) | %49.37 (n=15.145) | %50.04 (n=66.470) | %47.24 (n=16.036) |
| Reversal Master | 60 sn | %52.52 (n=15.844) | %52.98 (n=13.007) | %52.98 (n=11.304) | %53.34 (n=19.495) |
| Breakout Hunter | 60 sn | %47.99 (n=31.505) | %46.33 (n=27.246) | %47.42 (n=76.192) | %45.88 (n=26.621) |
| Volume Intelligence | 60 sn | %48.68 (n=42.691) | %47.89 (n=37.128) | %48.64 (n=152.802) | %46.65 (n=30.636) |
| Order Flow Sniper | 60 sn | %50.05 (n=253.518) | %49.83 (n=241.484) | %49.66 (n=806.995) | %48.77 (n=162.518) |
| Squeeze Detector | 60 sn | %46.29 (n=1.240) | %47.85 (n=1.277) | %49.33 (n=11.050) | %47.24 (n=1.266) |
| Divergence Hunter | 60 sn | %50.27 (n=19.506) | %50.78 (n=18.710) | %50.19 (n=29.120) | %49.36 (n=16.405) |
| Adaptive AI Master | 60 sn | %52.14 (n=3.840) | %52.52 (n=3.648) | %53.83 (n=7.104) | %56.49 (n=6.408) |
| Kripton · EMA 50 + Stokastik RSI + ATR | 60 sn | %48.16 (n=26.060) | %49.47 (n=24.522) | %48.45 (n=56.738) | — |
| Kripton · EMA + Squeeze Momentum + MACD | 60 sn | %49.52 (n=7.882) | %49.01 (n=7.203) | %49.27 (n=64.019) | %46.70 (n=8.542) |
| Kripton · Sine-Weighted MA ATR + Stokastik RSI + MACD | 60 sn | %46.45 (n=2.364) | %47.57 (n=2.266) | %48.89 (n=7.599) | %44.37 (n=2.504) |
| Kripton · SSL Channel + EMA 100 + Trend Strength Index + MACD | 60 sn | %47.62 (n=3.150) | %47.77 (n=2.983) | %48.81 (n=27.973) | %44.65 (n=3.814) |
| Kripton · Twin Range Filter + Supertrend | 60 sn | %47.10 (n=12.464) | %48.46 (n=11.665) | %48.71 (n=53.155) | %45.59 (n=17.010) |
| Kripton · Range Filter + WaveTrend (WT_LB) | 60 sn | %49.55 (n=13.598) | %49.54 (n=12.930) | %48.46 (n=58.743) | %48.37 (n=26.187) |
| Kripton · SSL Hybrid + QQE MOD | 60 sn | %49.73 (n=36.687) | %49.64 (n=34.949) | %49.51 (n=172.588) | %47.89 (n=31.873) |
| Kripton · Chandelier Exit + MACD + RSI | 60 sn | %49.50 (n=14.188) | %49.87 (n=14.807) | %48.97 (n=84.233) | %47.73 (n=15.486) |
| Kripton · HalfTrend + Heikin Ashi | 60 sn | %50.59 (n=31.643) | %50.75 (n=29.389) | %49.66 (n=122.035) | %48.71 (n=26.114) |
| Kripton · Zero Lag MACD + Williams %R | 60 sn | %48.58 (n=38.505) | %49.05 (n=36.851) | %49.10 (n=146.460) | %47.48 (n=31.126) |
| Kripton · Stokastik RSI + CCI | 60 sn | %47.76 (n=18.548) | %49.45 (n=16.367) | %48.61 (n=35.321) | %47.15 (n=13.371) |
| Kripton · Hull MA + CCI | 60 sn | %48.72 (n=30.944) | %49.74 (n=29.260) | %49.02 (n=141.048) | %47.99 (n=25.705) |
| Kripton · RSI + Stokastik RSI (dipte al) | 60 sn | %51.45 (n=34.861) | %52.10 (n=32.817) | %51.28 (n=44.448) | %52.61 (n=22.128) |
| Kripton · Bollinger + RSI + Stokastik RSI | 60 sn | %51.14 (n=27.867) | %52.12 (n=25.867) | %51.37 (n=40.525) | %52.74 (n=19.169) |
| Kripton · MACD + EMA 200 | 60 sn | %49.34 (n=6.226) | %49.47 (n=5.589) | %49.90 (n=44.008) | %48.80 (n=4.572) |
| Kripton · QQE + Supertrend + Connors RSI | 60 sn | %47.71 (n=10.981) | %47.81 (n=9.790) | %48.65 (n=47.461) | %46.19 (n=9.340) |
| Kripton · Supertrend + Heikin Ashi | 60 sn | %49.15 (n=15.784) | %49.88 (n=15.018) | %49.19 (n=78.657) | %47.36 (n=15.012) |
| Kripton · WaveTrend kesişimi | 60 sn | %51.54 (n=26.655) | %51.65 (n=26.486) | %50.89 (n=10.794) | %53.11 (n=17.883) |
| Kripton · Heikin Ashi renk değişimi (güçlü mum) | 60 sn | %50.04 (n=38.046) | %50.60 (n=36.005) | %49.40 (n=122.099) | %49.70 (n=28.495) |
| Kripton · Ichimoku Tenkan/Kijun + bulut | 60 sn | %49.20 (n=7.924) | %48.68 (n=7.257) | %49.54 (n=54.953) | %47.36 (n=9.097) |
| Kripton · Stokastik RSI kesişimi | 60 sn | %49.96 (n=81.710) | %50.66 (n=76.816) | %49.82 (n=229.955) | %50.17 (n=60.130) |
| Kripton · Supertrend yön değişimi | 60 sn | %49.17 (n=15.809) | %49.88 (n=15.046) | %49.20 (n=78.751) | %47.35 (n=15.030) |
| Kripton · RSI 30 / 70 | 60 sn | %51.88 (n=31.617) | %51.85 (n=29.629) | %51.16 (n=13.146) | %52.44 (n=23.971) |
| Kripton · Çift RSI kesişimi | 60 sn | %49.99 (n=128.393) | %49.90 (n=122.000) | %49.69 (n=423.324) | %49.41 (n=96.638) |
| Trend Master | 180 sn | %46.19 (n=1.916) | %48.32 (n=1.722) | %48.11 (n=2.062) | %39.00 (n=200) |
| Momentum Hunter | 180 sn | %46.67 (n=5.093) | %45.45 (n=4.673) | %48.91 (n=28.040) | %45.93 (n=3.956) |
| VWAP Sniper | 180 sn | %46.75 (n=9.012) | %48.03 (n=7.751) | %49.06 (n=48.553) | %48.42 (n=7.801) |
| Reversal Master | 180 sn | %55.61 (n=5.231) | %52.68 (n=4.387) | %54.44 (n=4.236) | %53.43 (n=5.081) |
| Breakout Hunter | 180 sn | %44.61 (n=9.064) | %45.65 (n=7.912) | %46.64 (n=22.059) | %46.81 (n=3.352) |
| Volume Intelligence | 180 sn | %46.31 (n=15.081) | %46.99 (n=12.949) | %48.22 (n=57.501) | %47.20 (n=9.526) |
| Order Flow Sniper | 180 sn | %48.42 (n=73.972) | %48.27 (n=71.212) | %48.76 (n=253.368) | %47.91 (n=42.800) |
| Squeeze Detector | 180 sn | %44.84 (n=872) | %47.74 (n=884) | %48.93 (n=8.051) | %51.11 (n=767) |
| Divergence Hunter | 180 sn | %49.47 (n=8.711) | %49.33 (n=8.103) | %49.54 (n=12.640) | %50.51 (n=5.862) |
| Adaptive AI Master | 180 sn | %54.49 (n=3.344) | %55.34 (n=2.004) | %53.26 (n=4.855) | %54.94 (n=3.584) |
| Kripton · EMA 50 + Stokastik RSI + ATR | 180 sn | %49.05 (n=9.838) | %49.28 (n=9.667) | %49.69 (n=20.694) | — |
| Kripton · EMA + Squeeze Momentum + MACD | 180 sn | %48.23 (n=2.737) | %47.18 (n=2.395) | %48.35 (n=22.650) | %48.64 (n=2.539) |
| Kripton · Sine-Weighted MA ATR + Stokastik RSI + MACD | 180 sn | %44.80 (n=866) | %47.17 (n=761) | %49.34 (n=2.809) | %46.77 (n=866) |
| Kripton · SSL Channel + EMA 100 + Trend Strength Index + MACD | 180 sn | %45.99 (n=1.022) | %49.08 (n=868) | %48.74 (n=9.862) | %48.22 (n=1.037) |
| Kripton · Twin Range Filter + Supertrend | 180 sn | %46.01 (n=3.971) | %46.90 (n=3.625) | %47.75 (n=17.466) | %46.01 (n=5.523) |
| Kripton · Range Filter + WaveTrend (WT_LB) | 180 sn | %48.67 (n=4.890) | %47.23 (n=4.256) | %47.82 (n=20.846) | %46.24 (n=8.174) |
| Kripton · SSL Hybrid + QQE MOD | 180 sn | %47.77 (n=12.886) | %47.65 (n=12.013) | %48.76 (n=61.789) | %47.83 (n=9.509) |
| Kripton · Chandelier Exit + MACD + RSI | 180 sn | %47.13 (n=4.594) | %46.50 (n=4.475) | %48.71 (n=27.641) | %47.13 (n=4.488) |
| Kripton · HalfTrend + Heikin Ashi | 180 sn | %48.30 (n=10.365) | %47.06 (n=9.531) | %48.52 (n=41.777) | %47.57 (n=7.576) |
| Kripton · Zero Lag MACD + Williams %R | 180 sn | %47.87 (n=13.741) | %48.36 (n=12.997) | %48.71 (n=53.737) | %45.14 (n=9.336) |
| Kripton · Stokastik RSI + CCI | 180 sn | %47.71 (n=5.774) | %48.50 (n=5.146) | %49.13 (n=8.734) | %49.65 (n=2.115) |
| Kripton · Hull MA + CCI | 180 sn | %47.38 (n=11.141) | %47.59 (n=10.515) | %48.81 (n=51.502) | %45.73 (n=7.771) |
| Kripton · RSI + Stokastik RSI (dipte al) | 180 sn | %52.65 (n=11.890) | %51.90 (n=10.876) | %52.53 (n=16.006) | %52.33 (n=7.095) |
| Kripton · Bollinger + RSI + Stokastik RSI | 180 sn | %52.84 (n=9.558) | %51.91 (n=8.728) | %52.70 (n=14.789) | %52.63 (n=6.171) |
| Kripton · MACD + EMA 200 | 180 sn | %46.28 (n=2.327) | %50.11 (n=1.876) | %49.91 (n=16.099) | %49.37 (n=1.347) |
| Kripton · QQE + Supertrend + Connors RSI | 180 sn | %44.80 (n=3.355) | %45.04 (n=3.026) | %47.75 (n=16.568) | %45.33 (n=2.451) |
| Kripton · Supertrend + Heikin Ashi | 180 sn | %47.03 (n=4.261) | %47.23 (n=4.067) | %48.15 (n=25.216) | %46.00 (n=3.954) |
| Kripton · WaveTrend kesişimi | 180 sn | %51.29 (n=9.514) | %50.91 (n=9.115) | %49.68 (n=4.040) | %51.54 (n=5.838) |
| Kripton · Heikin Ashi renk değişimi (güçlü mum) | 180 sn | %49.20 (n=12.047) | %47.93 (n=11.251) | %48.53 (n=39.295) | %49.18 (n=7.958) |
| Kripton · Ichimoku Tenkan/Kijun + bulut | 180 sn | %46.99 (n=2.558) | %48.28 (n=2.326) | %47.99 (n=19.651) | %47.06 (n=2.964) |
| Kripton · Stokastik RSI kesişimi | 180 sn | %50.78 (n=28.316) | %50.83 (n=26.614) | %50.49 (n=83.640) | %51.18 (n=18.524) |
| Kripton · Supertrend yön değişimi | 180 sn | %47.06 (n=4.265) | %47.21 (n=4.069) | %48.16 (n=25.250) | %46.02 (n=3.959) |
| Kripton · RSI 30 / 70 | 180 sn | %52.08 (n=11.135) | %51.63 (n=10.135) | %51.84 (n=4.740) | %51.87 (n=7.792) |
| Kripton · Çift RSI kesişimi | 180 sn | %49.05 (n=46.208) | %49.56 (n=42.971) | %49.39 (n=155.712) | %49.23 (n=30.091) |
| Trend Master | 300 sn | %46.92 (n=3.312) | %48.64 (n=3.417) | %47.82 (n=4.036) | %47.38 (n=2.024) |
| Momentum Hunter | 300 sn | %47.06 (n=2.856) | %46.56 (n=2.751) | %47.44 (n=17.044) | %44.55 (n=2.559) |
| VWAP Sniper | 300 sn | %46.75 (n=6.085) | %46.45 (n=5.475) | %48.76 (n=40.632) | %46.94 (n=6.787) |
| Reversal Master | 300 sn | %55.08 (n=2.816) | %55.27 (n=2.551) | %52.48 (n=2.605) | %54.57 (n=3.018) |
| Breakout Hunter | 300 sn | %42.89 (n=5.416) | %43.08 (n=4.817) | %45.81 (n=15.149) | %44.02 (n=4.693) |
| Volume Intelligence | 300 sn | %45.23 (n=9.054) | %45.75 (n=7.582) | %47.03 (n=35.112) | %45.29 (n=6.671) |
| Order Flow Sniper | 300 sn | %47.75 (n=38.528) | %48.02 (n=38.705) | %48.10 (n=136.693) | %47.09 (n=25.738) |
| Squeeze Detector | 300 sn | %44.72 (n=436) | %44.06 (n=429) | %48.54 (n=3.632) | %48.30 (n=323) |
| Divergence Hunter | 300 sn | %50.12 (n=5.469) | %51.01 (n=5.026) | %48.03 (n=8.333) | %49.65 (n=4.014) |
| Adaptive AI Master | 300 sn | %59.52 (n=1.198) | %53.55 (n=1.238) | %54.46 (n=2.903) | %55.82 (n=2.046) |
| Kripton · EMA 50 + Stokastik RSI + ATR | 300 sn | %46.43 (n=5.843) | %47.13 (n=5.894) | %47.63 (n=12.428) | — |
| Kripton · EMA + Squeeze Momentum + MACD | 300 sn | %47.65 (n=1.488) | %47.27 (n=1.521) | %48.18 (n=13.912) | %48.31 (n=1.652) |
| Kripton · Sine-Weighted MA ATR + Stokastik RSI + MACD | 300 sn | %46.26 (n=454) | %44.17 (n=360) | %47.29 (n=1.106) | %42.90 (n=317) |
| Kripton · SSL Channel + EMA 100 + Trend Strength Index + MACD | 300 sn | %46.83 (n=630) | %44.68 (n=526) | %47.56 (n=6.005) | %45.28 (n=731) |
| Kripton · Twin Range Filter + Supertrend | 300 sn | %44.76 (n=2.194) | %43.00 (n=1.963) | %47.00 (n=10.581) | %43.53 (n=3.834) |
| Kripton · Range Filter + WaveTrend (WT_LB) | 300 sn | %46.02 (n=2.590) | %46.62 (n=2.512) | %46.90 (n=12.048) | %46.08 (n=5.464) |
| Kripton · SSL Hybrid + QQE MOD | 300 sn | %46.43 (n=7.467) | %47.83 (n=7.278) | %47.96 (n=37.430) | %48.23 (n=6.409) |
| Kripton · Chandelier Exit + MACD + RSI | 300 sn | %45.17 (n=2.444) | %46.45 (n=2.588) | %47.31 (n=16.149) | %46.19 (n=3.096) |
| Kripton · HalfTrend + Heikin Ashi | 300 sn | %46.71 (n=5.888) | %48.65 (n=5.585) | %47.91 (n=24.822) | %46.76 (n=4.955) |
| Kripton · Zero Lag MACD + Williams %R | 300 sn | %47.39 (n=8.017) | %46.67 (n=7.363) | %48.25 (n=32.259) | %46.86 (n=6.503) |
| Kripton · Stokastik RSI + CCI | 300 sn | %48.02 (n=3.838) | %47.45 (n=3.625) | %47.70 (n=7.747) | %45.82 (n=2.868) |
| Kripton · Hull MA + CCI | 300 sn | %46.16 (n=6.445) | %46.61 (n=6.044) | %48.02 (n=30.891) | %47.36 (n=5.300) |
| Kripton · RSI + Stokastik RSI (dipte al) | 300 sn | %52.03 (n=6.788) | %51.40 (n=6.336) | %52.06 (n=9.429) | %50.31 (n=4.713) |
| Kripton · Bollinger + RSI + Stokastik RSI | 300 sn | %52.26 (n=5.538) | %51.84 (n=5.087) | %52.18 (n=8.755) | %50.18 (n=4.125) |
| Kripton · MACD + EMA 200 | 300 sn | %49.28 (n=1.321) | %46.21 (n=1.147) | %47.85 (n=9.770) | %45.70 (n=860) |
| Kripton · QQE + Supertrend + Connors RSI | 300 sn | %42.49 (n=1.965) | %45.64 (n=1.687) | %47.03 (n=9.964) | %46.12 (n=1.585) |
| Kripton · Supertrend + Heikin Ashi | 300 sn | %46.63 (n=2.346) | %46.58 (n=2.162) | %47.07 (n=14.374) | %45.19 (n=2.598) |
| Kripton · WaveTrend kesişimi | 300 sn | %51.15 (n=5.525) | %52.02 (n=5.246) | %52.12 (n=2.425) | %51.06 (n=3.823) |
| Kripton · Heikin Ashi renk değişimi (güçlü mum) | 300 sn | %49.07 (n=6.647) | %48.12 (n=6.239) | %49.84 (n=22.803) | %50.24 (n=5.295) |
| Kripton · Ichimoku Tenkan/Kijun + bulut | 300 sn | %45.37 (n=1.534) | %46.77 (n=1.486) | %48.42 (n=11.998) | %49.24 (n=2.029) |
| Kripton · Stokastik RSI kesişimi | 300 sn | %49.52 (n=16.519) | %49.43 (n=15.868) | %49.63 (n=51.034) | %49.73 (n=12.466) |
| Kripton · Supertrend yön değişimi | 300 sn | %46.64 (n=2.348) | %46.61 (n=2.165) | %47.08 (n=14.381) | %45.24 (n=2.604) |
| Kripton · RSI 30 / 70 | 300 sn | %50.75 (n=6.282) | %50.39 (n=5.827) | %49.86 (n=2.840) | %49.61 (n=5.267) |
| Kripton · Çift RSI kesişimi | 300 sn | %49.13 (n=27.958) | %48.68 (n=25.593) | %48.73 (n=95.365) | %47.05 (n=20.839) |

## Coin karnesi (veri özellikleri)

| Coin | 1 dk berabere oranı | Medyan dakikalık hacim |
|---|---|---|
| BTC | %2.4 | 3.901.203 $ |
| ETH | %1.4 | 3.013.332 $ |
| SOL | %8.6 | 725.315 $ |
| BNB | %3.0 | 131.101 $ |
| XRP | %6.8 | 294.269 $ |
| DOGE | %8.6 | 164.566 $ |
| ADA | %22.7 | 71.427 $ |
| AVAX | %8.2 | 47.422 $ |
| LINK | %7.4 | 50.512 $ |
| SUI | %6.6 | 78.421 $ |
| TRX | %20.0 | 14.881 $ |
| DOT | %23.5 | 25.147 $ |
| LTC | %15.4 | 27.749 $ |
| BCH | %3.1 | 34.585 $ |
| APT | %6.8 | 14.175 $ |
| NEAR | %22.6 | 65.935 $ |
| ARB | %18.5 | 19.698 $ |
| OP | %21.9 | 12.380 $ |
| INJ | %10.9 | 15.256 $ |

Berabere oranı yüksek coinlerde fiyat adımı hareketin yanında büyüktür; kapanış fiyatı alış ve satış arasında sıçradığı için kısa vadede yapay bir 'dönüş' görülebilir. Bu yüzden karnede likit coinler (1 dk berabere < %5) ayrıca raporlanır ve canlı ölçüm işlem fiyatı yerine en iyi alış/satış ortasıyla yapılır.

## Sinyal skoru kalibrasyonu (model dışı dönem)

Sinyal skoru (0–100) göstergelerin bir yönü ne kadar desteklediğidir; kazanma olasılığı DEĞİLDİR. Aşağıdaki tablo, skor dilimlerinin gerçekleşen kazanma oranını gösterir.

**60 sn** — skor dilimi → gerçekleşen kazanma oranı:

| Skor | n | Kazanma | %95 GA |
|---|---|---|---|
| 0–40 | 2.026.072 | %50.98 | %50.91–%51.05 |
| 40–50 | 791.847 | %49.61 | %49.50–%49.72 |
| 50–60 | 892.715 | %49.29 | %49.19–%49.40 |
| 60–70 | 928.502 | %49.00 | %48.89–%49.10 |
| 70–100 | 1.695.479 | %48.08 | %48.01–%48.16 |

AI Master tahmin gücü dilimi (max(p, 1−p)) → gerçekleşen isabet:

| Dilim | n | İsabet |
|---|---|---|
| 0.50–0.51 | 1.435.411 | %50.17 |
| 0.51–0.52 | 1.108.487 | %50.70 |
| 0.52–0.53 | 678.905 | %51.15 |
| 0.53–0.55 | 458.145 | %51.74 |
| 0.55–1.00 | 66.209 | %53.04 |

**180 sn** — skor dilimi → gerçekleşen kazanma oranı:

| Skor | n | Kazanma | %95 GA |
|---|---|---|---|
| 0–40 | 690.867 | %50.79 | %50.67–%50.91 |
| 40–50 | 270.713 | %48.79 | %48.60–%48.98 |
| 50–60 | 306.661 | %48.65 | %48.47–%48.83 |
| 60–70 | 328.438 | %48.26 | %48.08–%48.43 |
| 70–100 | 574.234 | %47.17 | %47.04–%47.30 |

AI Master tahmin gücü dilimi (max(p, 1−p)) → gerçekleşen isabet:

| Dilim | n | İsabet |
|---|---|---|
| 0.50–0.51 | 384.339 | %50.33 |
| 0.51–0.52 | 345.386 | %51.14 |
| 0.52–0.53 | 271.851 | %51.95 |
| 0.53–0.55 | 266.004 | %52.94 |
| 0.55–1.00 | 46.351 | %53.57 |

**300 sn** — skor dilimi → gerçekleşen kazanma oranı:

| Skor | n | Kazanma | %95 GA |
|---|---|---|---|
| 0–40 | 425.454 | %50.07 | %49.92–%50.22 |
| 40–50 | 163.054 | %48.05 | %47.81–%48.29 |
| 50–60 | 184.186 | %47.70 | %47.47–%47.93 |
| 60–70 | 195.346 | %47.54 | %47.32–%47.76 |
| 70–100 | 332.295 | %46.46 | %46.29–%46.63 |

AI Master tahmin gücü dilimi (max(p, 1−p)) → gerçekleşen isabet:

| Dilim | n | İsabet |
|---|---|---|
| 0.50–0.51 | 232.195 | %50.50 |
| 0.51–0.52 | 213.008 | %51.19 |
| 0.52–0.53 | 173.781 | %51.96 |
| 0.53–0.55 | 156.751 | %53.08 |
| 0.55–1.00 | 24.595 | %54.91 |

## AI Master modeli

- 60 sn: eğitim örneği 2.500.000. seçilen olasılık eşiği 0.56 (eğitimin son 2 ayında seçildi).
- 180 sn: eğitim örneği 1.775.402. seçilen olasılık eşiği 0.56 (eğitimin son 2 ayında seçildi).
- 300 sn: eğitim örneği 1.083.373. seçilen olasılık eşiği 0.56 (eğitimin son 2 ayında seçildi).
