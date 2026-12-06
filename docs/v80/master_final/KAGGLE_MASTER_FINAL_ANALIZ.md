# Kaggle Master Final sonucu — denetim (2026-12-06)

Kaynak: `NEXORA_KAGGLE_MASTER_FINAL_RESULT.zip` (SHA-256 `8b00b08fa04c3c143762931d12dd65f1b00594f3829f6bec7b187f1e90971b8d`).

Veri: Hydromancer Reservoir (CC BY 4.0) 1 dk HL perp mumları.

| Coin | Mum |
|---|---|
| BTC | 525.492 |
| ETH | 525.488 |
| SOL | 525.445 |

Bu sonuçlar **gerçek eğitim sonucudur**, ancak **bağımsız yeni dış test değildir**: dış blok, geliştirme döneminin son bölümüdür.

## 1. Bütünlük ve köken — VERIFIED

| Kontrol | Sonuç |
|---|---|
| ZIP CRC, yol güvenliği | geçti |
| SHA256SUMS | 129 / 129 dosya tutuyor |
| Commit | `57e350d` (`feature/nexora-8-closure`). Pilot BTC:HL_001, `f8a4589` ile koşan önceki oturumdan miras alındı |
| `f8a4589` → `57e350d` farkı | yalnız sürüm/imza kaydı (`kod_surumu`, `kod_imzasi`, `--surum`); **eğitim mantığı aynı** |
| Kod imzası | `355adecc…0459ed`: `57e350d` kaynağından yeniden hesaplandı → **tutuyor** |
| Kod sürüm zinciri | kaggle-2-icerik-imza · egitim-3 · model-yarisi-2 · havuz-ozellik-3 · bosluk-onarim-1 · maliyet-kaniti-1 · aile v3 (düzeltilmiş kod) |
| Kontrat | SHA `fd9eb6c1…f1e48`, 18 profil |
| Reservoir | 71 dosya, içerik imzası `20ca1f3e…1a5e` |
| `kontrol.sqlite`, `optuna.sqlite` | `integrity_check = ok` |
| Optuna | 396 çalışma, 9.504 tamamlanmış deneme |
| Model dosyaları | 19 / 19 SHA tutuyor; yeniden yükleme 19 / 19 (n = 256, fark 0) |
| Korunan 11 eski model | yeniden eğitilmedi (eski kodun sonuçları) |
| River | ENV_BLOCKED: Kaggle'da kurulu değil; diğer 6 aday çalıştı |
| Gerçek emir / PAPER_APPROVED | 0 / hayır |

## 2. Sonuçlar — 34 iş: 19 REJECTED, 15 DATA_BLOCKED, 0 teknik hata

Tablodaki ölçüler:
- **net:** karar başına ortalama maliyet sonrası getiri (%); işlemsiz karar 0 sayılır.
- **[alt, üst]:** blok bootstrap %95 güven aralığı.
- **Kabul şartı:** alt > 0 ve Holm p < 0,05.
- **ll / taban:** log-loss / baz oran log-loss.

| İş | Mum/ufuk dk | Dış örnek | En iyi aday | net [alt, üst] | ll / taban | Aile / Meff |
|---|---|---|---|---|---|---|
| BTC:HL_001 | 1/3 | 7.995 | optuna_lgbm | −0,0141 [−0,0147, −0,0136] | 0,6925 / 0,6932 | 19 / 50 |
| SOL:HL_001 | 1/3 | 7.266 | optuna_lgbm | −0,0225 [−0,0234, −0,0217] | 0,6925 / 0,6931 | 22 / 51 |
| SOL:HL_005 | 5/15 | 1.444 | optuna_lgbm | −0,0196 [−0,0261, −0,0145] | 0,6914 / 0,6933 | 22 / 51 |
| SOL:HL_030 | 30/90 | 233 | optuna_lgbm | −0,0287 [−0,0732, +0,0154] | 0,6994 / 0,6988 | 20 / 48 |
| BTC:HL_060 | 60/60 | 281 | optuna_lgbm | −0,0439 [−0,0696, −0,0213] | 0,7017 / 0,6939 | 16 / 44 |
| ETH:HL_060 | 60/60 | 137 | lightgbm | −0,0131 [−0,0609, +0,0332] | 0,6848 / 0,6946 | harita yok |
| SOL:HL_060 | 60/60 | 315 | xgboost | −0,0244 [−0,0547, +0,0057] | 0,7605 / 0,6931 | 21 / 48 |
| SOL:HL_120 | 120/120 | 129 | lightgbm | **+0,0480** [−0,0616, +0,1381] | 0,7324 / 0,7035 | harita yok |
| ETH:SC_001 | 1/5 | 7.359 | optuna_lgbm | −0,0077 [−0,0090, −0,0064] | 0,6910 / 0,6932 | 24 / 51 |
| ETH:SC_003 | 3/15 | 2.457 | optuna_lgbm | −0,0104 [−0,0148, −0,0065] | 0,6903 / 0,6932 | 25 / 52 |
| ETH:SC_005 | 5/25 | 1.476 | optuna_lgbm | −0,0141 [−0,0196, −0,0073] | 0,6909 / 0,6932 | 23 / 52 |
| ETH:SC_015 | 15/60 | 590 | optuna_lgbm | −0,0195 [−0,0344, −0,0064] | 0,6904 / 0,6931 | 25 / 51 |
| ETH:SC_030 | 30/120 | 282 | rejim_uyarlamali | −0,0281 [−0,0654, +0,0035] | 0,7608 / 0,6950 | 24 / 50 |
| SOL:SC_001 | 1/5 | 7.361 | optuna_lgbm | −0,0104 [−0,0117, −0,0090] | 0,6920 / 0,6932 | 22 / 51 |
| SOL:SC_003 | 3/15 | 2.457 | optuna_lgbm | −0,0078 [−0,0116, −0,0037] | 0,6913 / 0,6932 | 20 / 51 |
| SOL:SC_005 | 5/25 | 1.475 | optuna_lgbm | −0,0085 [−0,0140, −0,0029] | 0,6910 / 0,6932 | 22 / 50 |
| SOL:SC_015 | 15/60 | 590 | optuna_lgbm | −0,0010 [−0,0172, +0,0179] | 0,6895 / 0,6930 | 21 / 50 |
| SOL:SC_030 | 30/120 | 282 | optuna_lgbm | −0,0198 [−0,0686, +0,0209] | 0,6922 / 0,6935 | 21 / 50 |
| SOL:SC_060 | 60/240 | 102 | optuna_lgbm | −0,0434 [−0,2278, +0,0935] | 0,7117 / 0,7070 | 20 / 45 |

DATA_BLOCKED işler (örtüşmeyen dış örnek < 100; eşik düşürülmedi):

| İş | Dış örnek |
|---|---|
| BTC:HL_120 | 98 |
| ETH:HL_120 | 96 |
| BTC/ETH/SOL:HL_180 | 64 |
| BTC/ETH/SOL:HL_240 | 20 |
| ETH:SC_060 | 84 |
| ETH/SOL:SC_120 | 53 |
| ETH/SOL:SC_180 | 25 |
| ETH/SOL:SC_240 | 7 |

**Hüküm:**
- 34 işin **hiçbirinde** maliyet sonrası alt güven sınırı > 0 değil.
- Tüm REJECTED işlerde seçilen politika "işlemsiz".
- SOL:HL_120'nin ortalaması pozitif, ancak güven aralığı sıfırı geniş biçimde kapsıyor ve örnek sayısı 129. Bu sonuç bir **kanıt değil**; yeni bağımsız dönemde izlenecek bir hipotez.

## 3. Düzeltmelerin gerçek veri etkisi

| Düzeltme | Önce (sonuç 3, eski kod) | Şimdi (gerçek veri) | Durum |
|---|---|---|---|
| Aile / Meff (P1-6/7, aile v3) | 121 kart → **1 aile**, aile kabulü geçmiyordu | **16–25 aile, Meff 44–52**; kabul (≥10 / ≥10) geçiyor. En büyük aile kartların %27–73'ü. Sabit sütun yok, PSD düzeltmesi gerekmedi | **VERIFIED (gerçek veri)** |
| Isınma (P1-14) | HL_060–240: **0 örnek** | HL_060: 137–315 örnek, **eğitildi**. HL_120: 96–129 örnek; SOL eğitildi, BTC/ETH eşiğin hemen altında | **VERIFIED (gerçek veri)** |
| Boşluk onarımı | parça: BTC 51, ETH 53, SOL 99 | parça: BTC 37, ETH 39, SOL 43 | VERIFIED |
| Eksik bilgi ≠ nötr (P1-5) | aile verisi olmayan satırlar nötr (0) sayılıyordu | bu satırlar ayıklandı ve sayıldı; ör. ETH:SC_001'de geliştirme 33.298, dış 6.311 satır | **VERIFIED (gerçek veri)** |
| Parametre zekâsı | 12 aile, temel kapsam | 52 geniş aile aşama 1'de, en iyi 6 aile aşama 2'de Optuna ile arandı; `varsayilan` ve `secilen` ayrı kayıtlı | VERIFIED (çalıştı); kazanç **yok**, hepsi REJECTED |
| Kontrat / reservoir / hak imzası | anahtarda yoktu | özette ve anahtarda var | VERIFIED |
| Model yükleme | SHA'sız pickle | 19 / 19 SHA doğrulaması + yeniden yükleme | VERIFIED |

Not: ETH:HL_060 ve SOL:HL_120'de veri güdümlü aile haritası çıkmadı. Bu iki işte 121 kart özelliği kapalıydı; model yalnız seçilen göstergelerle eğitildi.

## 4. Maliyet (ölçülen, 14 geliştirme günü)

| Coin | Spread medyanı | Ölçülen gidiş-dönüş maliyet | Varsayılan |
|---|---|---|---|
| BTC | 0,12 bp | %0,091 (p99 %0,106) | %0,112 |
| ETH | 0,43 bp | %0,094 | %0,113 |

- Varsayılan değer ölçülenden yüksek; yani muhafazakâr ve maliyet abartılmadı.
- **Fonlama ölçülmedi:** kaynakta yok, yerine değer uydurulmadı.
- Taker %0,045 hâlâ **doğrulanmamış kademe**.

## 5. Sonuç ve sonraki adımlar

1. **Bu veri, bu ufuklar ve bu maliyetle** HL yön tahmini ve Scalping için PAPER kanıtı **yok**. Scalping'in işlem açmaması doğru davranış.
2. Modeller tabandan çok az iyi: log-loss farkı 0,001–0,003, isabet %51–54. Maliyet bu küçük avantajı siliyor.
3. Eşikler düşürülmemeli. Anlamlı yollar şunlar:
   - yeni bağımsız dönem (2026-11-18 sonrası, E-11);
   - fonlama verisi;
   - gerçek komisyon kademesi;
   - HL_120 ve üstü için daha uzun, kullanım hakkı olan geçmiş veri.
4. Kapsam dışı kalanlar:
   - BTC Scalping (SC_*) yeni kodla koşmadı; eski kodla REJECTED / DATA_BLOCKED.
   - Korunan 11 HL modeli eski kodla eğitilmiş.
5. PAPER_APPROVED 0. Üretim ve karne değiştirilmedi.
