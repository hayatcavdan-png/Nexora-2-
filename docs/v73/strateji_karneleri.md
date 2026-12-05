# 7.3 Scalping Master Robot — strateji karneleri (backtest)

Kaynak: Binance USDT-M vadeli 1 dk mum arşivi (data.binance.vision), 365 gün. Dönem 2025-12-01 → 2026-11-30. Eğitim 2025-12-03 → 2026-06-30 · doğrulama 2026-07-01 → 2026-08-31 · **dokunulmamış test** 2026-09-01 → 2026-11-30 (sınırlarda 1 saat ambargo).

Coin: BTC. ETH. SOL. BNB. XRP. DOGE. ADA. AVAX. LINK. SUI. TRX. DOT. LTC. BCH. APT. NEAR. ARB. OP. INJ (TON Hyperliquid'de listeden çıkarıldığı için elendi). Toplam simüle edilen sinyal işlemi: **9.282.556**.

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
| Adaptive AI Master | 0 | %54.65 (n=31.017) | %56.81 (n=9.179) | 5.6e-07 | %52.00 (n=11.821) | %51,10–%52,90 | -449,1 | 0,921 | -0,0380 | 649,6 | 66 | %54.10 (n=21.023) | %54.15 (n=2.639) | hayır |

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
| Adaptive AI Master | 0 | %55.96 (n=19.483) | %55.85 (n=5.873) | 0.03 | %53.15 (n=7.914) | %52,05–%54,24 | -132,9 | 0,964 | -0,0168 | 367,6 | 34 | %54.32 (n=13.803) | %55.17 (n=1.655) | hayır |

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
- Adaptive AI Master: test Wilson alt sınırı %52.05 ≤ başa baş %54.05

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
| Adaptive AI Master | 0 | %55.50 (n=11.342) | %56.40 (n=2.851) | 0.062 | %54.94 (n=4.534) | %53,49–%56,38 | 74,3 | 1,036 | 0,0164 | 94,9 | 29 | %55.50 (n=7.391) | %57.06 (n=1.020) | hayır |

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
- Adaptive AI Master: doğrulamada başa baş üstü kanıtlanamadı (Holm p=0.0623); test Wilson alt sınırı %53.49 ≤ başa baş %54.05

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

Test edilen strateji × vade × coin hücresi: 570; doğrulamayı (Holm) geçen: 2; onaylı: 0.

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
| Reversal Master | 300 sn | DOT | 0 | %56.02 (n=216) | 1 | %56.59 (n=364) | %51,46–%61,59 | hayır |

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
| 0–40 | 533.124 | %51.11 | %50.98–%51.25 |
| 40–50 | 282.062 | %49.94 | %49.75–%50.12 |
| 50–60 | 321.282 | %49.43 | %49.26–%49.61 |
| 60–70 | 343.822 | %49.21 | %49.04–%49.37 |
| 70–100 | 885.677 | %48.17 | %48.07–%48.27 |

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
| 0–40 | 183.748 | %50.69 | %50.46–%50.92 |
| 40–50 | 95.491 | %48.85 | %48.54–%49.17 |
| 50–60 | 110.399 | %48.64 | %48.35–%48.94 |
| 60–70 | 121.636 | %48.41 | %48.13–%48.69 |
| 70–100 | 295.252 | %47.04 | %46.86–%47.22 |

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
| 0–40 | 112.587 | %50.05 | %49.76–%50.34 |
| 40–50 | 56.846 | %48.10 | %47.69–%48.51 |
| 50–60 | 66.640 | %47.89 | %47.51–%48.27 |
| 60–70 | 73.499 | %47.68 | %47.32–%48.04 |
| 70–100 | 167.713 | %46.28 | %46.04–%46.52 |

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
