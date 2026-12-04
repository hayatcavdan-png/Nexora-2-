# 7.3 Scalping Master Robot — risk raporu

## Risk Koruyucu (PAPER başlangıç ayarları; model değiştiremez)

| Kural | Değer |
|---|---|
| İşlem başına tutar | güncel varlığın %0,5'i (en az 1 $) |
| Aynı anda açık işlem | en çok 3 |
| Aynı coinde açık işlem | en çok 1 |
| Günlük azami zarar | %3 (gerçekleşen kayıp + açık işlemlerin tamamı kaybedilirse) |
| Yüksek korelasyon | 1 dk getiri korelasyonu ≥ 0,8 olan coinlerde aynı yönlü en çok 1 açık işlem |
| Kayıp serisi | art arda 3 kayıpta 15 dk yeni işlem yok |
| Veri | bayat fiyat, eksik mum, akış kesintisi, saat uyumsuzluğu (> 2 sn) → işlem yok; vade fiyatı doğrulanamazsa iade |
| Martingale | yok; kayıptan sonra tutar büyümez (varlık küçülür, %0,5 da küçülür); sermaye sıfırlanmaz |

Araştırma karşılaştırması: sabit vadeli işlemde Kelly oranı f* = (b·p − (1 − p)) / b (b = ödeme). %85 ödemede p ≤ %54,05 iken f* ≤ 0, yani doğru tutar SIFIRDIR; p = %56'da f* ≈ %4,2, p = %55'te ≈ %2,1. %0,5, kanıtlanmış bir kenar olsa bile Kelly'nin çeyreğinin altında kalır. Bu yüzden limitler araştırma sonucuyla YÜKSELTİLMEDİ.

## Portföy simülasyonu (test dönemi) — ONAYSIZ ÖRNEK (doğrulamada en iyi 5 hücre; gerçek işlemde kullanılmaz)

Hücreler: Adaptive AI Master 1 dk, Adaptive AI Master 5 dk, Adaptive AI Master 3 dk, Reversal Master 3 dk, Reversal Master 5 dk.

| Ölçü | Değer |
|---|---|
| İşlem | 6177 |
| Kazanma | %52,54 |
| Getiri (1.000 $) | %-59,14 |
| En büyük düşüş | %62,10 |
| En uzun kayıp serisi | 14 |
| Zararlı gün / gün | 77 / 92 |
| Günlük sınıra yaklaşan gün (≤ −%2,5) | 3 |
| Risk Koruyucu reddi | aynı coinde açık işlem var: 722, yüksek korelasyonlu: 802, en çok 3 açık işlem: 1968, art arda N kayıp: 15 dk bekleme: 7071, günlük zarar sınırı %3: 27077 |

Monte Carlo (5000 tekrar, gün blokları): getiri %5 / %50 / %95 = %-62,72 / %-46,34 / %-19,63; zarar olasılığı %99,3; en büyük düşüş medyan %49,65, %95'lik %63,76; en uzun kayıp serisi medyan 12.0, %95'lik 16.0.

Korelasyon eğitim dönemi 1 dk getiri matrisinden (canlıda 4 saatlik kayan pencere).

