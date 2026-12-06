# NEXORA 8.0 — Gerçek eğitim hatalarının kapatılması (Kaggle)

Tarih: 2026-12-05 · Dal: `feature/nexora-8-closure` (PR #54) · Koşucu sürümü: `nexora-kaggle-1`
Hiçbir model `PAPER_APPROVED` yapılmadı. Gerçek emir yok, üretim sunucusuna dokunulmadı, ücretli servis kullanılmadı.

## 0. Erişim engeli (dürüst kayıt)

| Girdi | Durum |
|---|---|
| `NEXORA_CHECKPOINT.zip` (Dot'un Kaggle çıktısı) | Bu oturumdan **erişilemedi**: Drive bağlayıcısı indirmede 10 MB sınırını aştı, zip içerik okuma desteklenmiyor; "Try again" sonrası da aynı. |
| `research_runner.py` kaynağı | Repoda yok; checkpoint içinde olduğu varsayılıyor → erişilemedi. |
| Dot'un ham arşivi (1.576.425 mum) | Erişilemedi (E-9). |

Sonuç: kök neden **repodaki `ml_adaptor.py` üzerinde yeniden üretildi ve düzeltildi**. `research_runner.py` için kaynağı görmeden
uygulanabilen yama (`kaggle/research_runner_yamasi.py`) ve checkpoint'i salt-okunur envanterleyen Notebook verildi. 11 başarılı
model ve Optuna depoları bu oturumda görülemediği için **Notebook içinde** korunur (SHA-256 envanteri + `--atla` + yeni depo ayrı dosya).

## 1. `TypeError: cannot pickle 'module' object` — kök neden

`ml_adaptor.LightGBM / XGBoost / River` kurucuları kütüphaneyi örnek özniteliğinde tutuyordu (`self.lgb = lightgbm`,
`self.xgb = xgboost`, `self.rv = river`). `pickle`/`joblib` modül nesnesini serileştiremez → eğitim bittikten sonra **kayıt adımında**
çöküş (BTC HL_001, SOL HL_001, SOL HL_005, SOL HL_030). Yeniden üretim: `tests/test_v8_kaggle_fix.py::KokNeden`.

Düzeltme (5517848 + bu görev):
1. Adaptörler modül saklamaz; kullanım anında `_gerekli(ad, modul)` ile içe aktarır.
2. `ml_adaptor.kaydet`: LightGBM → `.lgb.txt`, XGBoost → `.xgb.json` (Booster; sklearn 1.9 `_estimator_type` sorunu yok),
   diğerleri → `modul_ara` taraması (modül varsa `ModulNesnesi`, **yarım dosya yazılmaz**) + pickle. Her kayıtta SHA-256.
3. `kaggle/research_runner_yamasi.py`: `guvenli_kaydet / guvenli_yukle` (ham `LGBMClassifier`/`XGBClassifier`, adaptörler, sklearn,
   River); yeniden yükleme sonrası **tahmin eşitliği zorunlu** (XGBoost float32 toplama → tol 1e-6, diğerleri 1e-9).
   `yama_uygula()` pickle/joblib dump öncesi modül yolu listesiyle açık hata verir (idempotent; `yama_kaldir()` ile geri alınır).

## 2. Dört modelin yeniden eğitimi
`backend/kaggle_egitim.py` (varsayılan `--sadece BTC:HL_001,SOL:HL_001,SOL:HL_005,SOL:HL_030`):
- `kontrol.sqlite`: (iş, kod sürümü, ayar, veri imzası) anahtarı tamamlanmışsa **tekrar eğitilmez**; HATA kayıtları yeniden denenir, silinmez.
- `--atla` (liste ya da JSON): Dot'un 11 başarılı modeli hiç çalıştırılmaz.
- Optuna: `optuna.sqlite` RDBStorage + `load_if_exists` → yalnız eksik denemeler (`kalan = bütçe − tamamlanan`). Kanıt: ikinci koşu
  "yeni 0", aynı `model_hash`, 6,0 sn → 0,9 sn. Dot'un önceki Optuna deposu **ayrı ve salt-okunur** (Notebook envanteri).
- Paralel işçi yarışında bulunan hata: 4 süreç aynı anda Optuna şeması kurunca `alembic_version UNIQUE` hatası → şema artık havuzdan
  önce bir kez kurulur; SQLite kilit beklemesi 60 sn (`egitim.optuna_deposu`). Notebook simülasyonunda 4 iş paralel, 0 HATA.

## 3. Kaynak yalıtımı (Kaggle 4 CPU / 30 GiB; sunucu yalnız hafif çıkarım)
- En çok 4 işçi; işçi başına `RLIMIT_AS` (varsayılan 7 GiB → 28 GiB < 30 GiB).
- Sunucu çıkarımı: `model_paketi.sinirli_tahmin` ayrı süreçte `RLIMIT_AS` 256 MB + `RLIMIT_CPU` 20 sn; JSON paketi saf NumPy ile
  değerlendirilir → **lightgbm/xgboost/sklearn/river/optuna yüklenmez** (test: `agir == []`). Paket ≤ 8 MB, ağaç ≤ 2000, düğüm ≤ 400 bin.

## 4. 60/120/180/240 dk profillerde yetersiz örneklem
Bağımsız dış örnek = dış karar sayısı ÷ (ufuk barı ÷ karar barı). Kabul eşiği **≥ 100 bağımsız dış örnek; düşürülmedi.**
147 bar ısınma her kopuk parçada ayrı ödenir; etiket olgunlaşması (ufuk) her parçanın sonunu keser.

| Profil | Ufuk (4 bar) | 75 gün (V06 geliştirme) | 179 gün, 5 kopuk parça | Eşik |
|---|---|---|---|---|
| 60 dk | 240 dk | 82 | **177** | ≥ 100 |
| 120 dk | 480 dk | 37 | 69 | ≥ 100 |
| 180 dk | 720 dk | 22 | 33 | ≥ 100 |
| 240 dk | 960 dk | 14 | 15 | ≥ 100 |

Bilimsel seçenekler (hiçbiri uygulanmadı, karar sahibindir):
1. **Arşiv sonrası yeni veri** (2026-11-18 sonrası): 240 dk için yaklaşık bir yıllık ek temiz veri gerekir.
2. **Örtüşmeyen ufuk** (ufuk = 1 bar): 75 günde 60 dk → 330, 120 dk → 150 (eşiği geçer), 180 → 90, 240 → 60. Bu **ürün sözleşmesini**
   (tahmin ufkunu) değiştirir; onaysız uygulanmaz.
3. Coinler arası havuzlama bağımsız örnek sayısını artırmaz (aynı saatteki BTC/ETH/SOL kararları bağımlıdır); sayılmadı.

## 5. Neden 1.576.425 mumun yalnız 323.903'ü geliştirmede?
Tarih defterindeki (`backend/veri/v8_tarih_defteri.json`) **tüm** önceki dış test pencereleri, hangi varlık için açılmış olursa olsun,
eğitim/optimizasyon dışıdır. V06 geliştirme penceresi 2025-11-18 → 2026-02-01 = 75 gün × 1440 × 3 coin = **324.000** dk; eksik dakikalar
çıkınca 323.903. Arşivin geri kalanı dış pencerelerde (186 gün) ya da hiç kullanılmamış aralıklardadır.

| Dış pencere (eğitime girmez) | Gün |
|---|---|
| 2026-02-01 → 2026-04-15 | 73 |
| 2026-06-01 → 2026-07-01 | 30 |
| 2026-08-01 → 2026-10-01 | 61 |
| 2026-10-26 → 2026-11-06 | 11 |
| 2026-11-07 → 2026-11-18 | 11 |

**Bağımsızlığı bozmayan ek eğitim verisi** (`veri_kapsami.kapsam()`): 2026-04-15→06-01 (47 g), 07-01→08-01 (31 g), 10-01→10-26 (25 g),
11-06→11-07 (1 g) → **+104 gün ≈ 449.280 dk** (3 coin); toplam 179 gün. Yeni dış test yalnız **2026-11-18 sonrası** açılabilir.
Koşucu bu ayrımı `dis_pencere_disinda()` ile mum düzeyinde uygular.

## 6. Neden yalnız 12 aday sinyal? 124 kartın bağlanması
12 = `egitim.OZELLIKLER` parametrik aileleri (parametre araması bunlarda yapılır); 124 gösterge kartı optimizasyon havuzuna bağlı değildi.
`havuz_ozellik.uygun_kartlar()` **121** kartı bağlar (yön rolü, canlı-yalnız değil, yeniden çizim yok, 8.0.2 ölçülmüş ısınma);
dışarıda kalanlar: `adx`, `atr` (yön oyu değil), `obi` (canlı-yalnız). Oy matrisi artımlı ve **önek-nedensel** (test: gelecek bar geçmiş
oyu değiştirmez). Kopya sinyaller **ayrı aile sayılmaz**: aileler geliştirme verisinde |ρ| ≥ 0,5 bağlı bileşenleriyle ve Meff (Li & Ji)
ile veriden kurulur; kabul için ≥ 10 aile **ve** Meff ≥ 10. Şart sağlanmazsa politika `islemsiz` → `REJECTED` (sentetik veride
1 aile → reddedildi, beklenen davranış).

## 7. Scalping (9 model)
`veri_hakki.scalping_asamalari()` iki ayrı aşama döndürür:
- **Yön ön eğitimi**: kullanım hakkı doğrulanmış ve ürün sözleşmesi tam olarak `hyperliquid/perp` → araştırma amaçlı izinli.
- **Gerçekçi maliyet doğrulaması**: manifest `maliyet_kaniti` içinde `fonlama`, `bbo`, `kayma` (dosya + SHA-256). Eksikse
  `motor27.durum_belirle(..., maliyet_kaniti=False)` → en fazla `SHADOW_READY`; **PAPER onayı yok** (manuel onay verilse bile).

## 8. BTC/USD
`veri_hakki.manifest_hakki`: `btc` grubunda ürünü `perp` olan herhangi bir girdi reddedilir ("BTC/USD grubu perpetual veriyle eğitilmez").
Koşucuda `BTC:BTC_060` HL perp verisiyle `DATA_BLOCKED` (test edildi).

## 9. Android'e aktarılabilir sürümlü artefakt
`model_paketi`, biçim `nexora-model/1` JSON: pickle ve modül yok; `gostergeler[{kod, p, isinma_bar}]`, `ozellik_sirasi`, `model`
(`agac_toplami` LightGBM/XGBoost ya da `lojistik` sklearn), `kalibrasyon` (Platt), `esik`, `egitim` meta, gövde `sha256`.
Eşitlik: LightGBM/sklearn ~1e-16, XGBoost ~2e-7 (float32 eşik/yaprak; tol 1e-6). Kurcalama → `paket SHA-256 tutmuyor`.
Android değerlendiricisi: `android/app/src/main/java/com/nexora/app/NexoraModel.kt` (saf Kotlin + org.json; yalnız P(yukarı),
durum/emir üretmez). Cihaz, sunucunun bildirdiği **dosya SHA-256**'sını doğrular; boyut/ağaç/düğüm sınırları, özellik indeksi ve
ön-sıra çocuk indeksi denetimi (döngü imkânsız). Python ↔ Kotlin eşitliği (`android/esitlik/calistir.sh`, 500 satır, %5–10 NaN,
200 ağaç): LightGBM 2,8e-17 · XGBoost 1,1e-16 · sklearn+Platt 4,4e-16; kurcalanmış dosya, döngülü ağaç ve yanlış sürüm reddedildi.
Uygulama ekranları bu sınıfı henüz çağırmaz (model indirme akışı ayrı iş).
121 kart havuzu açıkken artefakt yereldir (topluluk/rejim taşınabilir değil); Android paketi için `--havuzsuz` ile ayrı çıktı.

## 10. Testler (yalnız etkilenenler)
| Ortam | Kapsam | Sonuç |
|---|---|---|
| venv (lightgbm 4.6, xgboost 3.0.2, river 0.22, optuna 4.4, sklearn 1.9.1) | `test_v8_kaggle_fix.py` (yeni, 14 test) | 14 geçti |
| venv | değişen modülleri içe aktaran 8 dosya | 153 geçti, 2 atlandı |
| sistem Python (ML yok) | aynı 8 + yeni dosya | 151 geçti, 18 atlandı (ML gerektirenler) |
| venv | egitim değişikliği sonrası 4 dosya | 53 geçti, 1 atlandı |
| Notebook simülasyonu | sahte checkpoint (Optuna 3 deneme) + sentetik veri, `/kaggle` yolları geçici köke | 0 HATA; envanter korundu; ikinci koşu ATLANDI |

## 11. Kalan engeller
- E-9 / E-12: Ham arşiv, `NEXORA_CHECKPOINT.zip` ve `research_runner.py` bu oturumdan erişilemedi → gerçek yeniden eğitim Dot'un
  Kaggle oturumunda Notebook ile yapılır.
- E-2: Kullanım hakkı belgesi yoksa her iş `DATA_BLOCKED` (tasarım gereği).
- E-11: Yeni bağımsız dış test penceresi yok → en iyi durum `VALIDATION_PENDING`.
- 120/180/240 dk: ≥ 100 bağımsız örnek eşiği mevcut temiz veriyle sağlanamıyor (§4).

## 12. Dot Kaggle sonucu 2 (`NEXORA_KAGGLE_SONUC_2.zip`) ve dört düzeltme adımı
**Sonuç:** 25 iş → 7 REJECTED (isabet %51,1–51,9; log-loss 0,6909–0,6922, taban 0,6932; maliyet sonrası net negatif), 18 DATA_BLOCKED
(< 100 örtüşmesiz örnek). Eski checkpoint SHA `e8c7cabc…` korundu, 0 emir, PAPER yok. Veri boşluklar yüzünden 26–54 parçaya bölündü.
121 kart tek aileye çöktü (Meff ≈ 52).

| Adım | Commit | Ne yapıldı |
|---|---|---|
| 1 · Dot'un boşluk/sızıntı düzeltmeleri | `c5bdcdd` | `egitim.parcalar/koruma`: boşlukta ısınma sıfırlanır (artık **varsayılan**, Dot'ta isteğe bağlıydı); `rejim_olcusu` NaN → 0 (seri medyanı ileriye bakıyordu); aile haritası yalnız ilk iç kattan; `--dot-contract` (katı örtüşmesiz sayım, eşik 100); içerik tabanlı `veri_imzasi` |
| 2 · Eksik dakikaların onarımı | `e63a315` | `bosluk_onarim.py`: eksik dakika işlem varsa `fills_perp`'ten yeniden kurulur; işlem yok ama defter görüntüsü varsa düz mum (V=0, önceki kapanış); kanıt yoksa **doldurulmaz** (kesinti). Dış pencereler onarılmaz. `--reservoir`, `bosluk_raporu.json`; Notebook yalnız gereken günleri indirir |
| 3 · Aile kümelemesi | `dd754c4` | Tek bağlantı → ortalama bağlantı (UPGMA, ort. \|ρ\| ≥ 0,5) + kopya kısıtı (\|ρ\| ≥ 0,8 zorunlu birleşme); < 200 gözlemli kartlar `veri_yok` (çöküşün kök nedeni: verisiz `cvd` kartı her şeyi zincirliyordu). Sentetik 121 kart: 1 → 12 aile, Meff 35,9 |
| 4 · Scalping maliyet kanıtı | (bu commit) | `maliyet_kaniti.py`: `orderbooks_perps` 20 kademeden spread (bp) ve 1k/10k/50k USD defter-yürütme kayması; `bbo.json` + `kayma.json` SHA-256 ile manifest `maliyet_kaniti`'ne. `--maliyet-kaniti --maliyet-gun 14` (yalnız geliştirme günleri, 2025-12-15 sonrası). Eğitim varsayımı ölçülen p90 ile karşılaştırılır (`muhafazakar`) |

**Fonlama:** Hydromancer Reservoir fonlama **oranı** geçmişi içermiyor (yalnız aylık pozisyon `funding_pnl`). Oran türetilmedi / uydurulmadı →
`scalping_asamalari` maliyet aşaması `eksik: ["fonlama: yok"]` ile kapalı kalır, **scalping PAPER onayı yok** (tasarım gereği).

Devir raporu: [DEVIR_RAPORU_2026-12-06.md](DEVIR_RAPORU_2026-12-06.md)

**Atıf:** Onarım ve maliyet verisi Hydromancer Reservoir (CC BY 4.0) — https://hydromancer.xyz. Çıktı JSON'larında `kaynak` alanı.

**Testler (adım 4 sonrası, etkilenen dosyalar):** venv 371 geçti / 2 atlandı; sistem Python 350 geçti / 23 atlandı.
Yeni sınıflar: BoslukSifirlama (5), BoslukOnarim (4), AileKumeleme (3), MaliyetKaniti (5).
Gerçek veriyle yeniden koşu Dot'un Kaggle oturumunda (Notebook hücreleri 4A-2, 4A-3) yapılmalı; bu oturumda gerçek arşiv yok.

## 13. Dot Kaggle sonucu 3 (`NEXORA_KAGGLE_SONUC_3.zip`) — analiz

**Bütünlük:** `SHA256SUMS.txt` içindeki tüm dosyalar doğrulandı. Eski checkpoint SHA `e8c7cabc…` korundu, 11 eski model `keep` listesinde.
0 emir, `independent_holdout=false`, `PAPER_APPROVED=false`. Koşunun 14 testi geçti (`TEST_14_KAGGLE.log`). Toplam süre 3928 sn.
En yüksek RSS 725 MiB (BTC:SC_001).

**Bu koşu dört adımı sınamıyor.** Koşulan kod sürümü `nexora-kaggle-1-dot-gap-1 | v8-havuz-ozellik-1`, yani yalnız adım 1:
- `dot_code.tar.xz` içinde `bosluk_onarim.py` ve `maliyet_kaniti.py` yok.
- Havuz sürümü `v8-havuz-ozellik-1`; dalda `-2` var.
- Bu yüzden `bosluk_raporu.json` ve `maliyet_ozeti.json` yok.
- Parça sayısı değişmedi: BTC/ETH 26, SOL 39–54.
- 121 kart yine tek aile, Meff 51,9–55,0.

Adım 2–4'ün gerçek veride etkisi **hâlâ ölçülmedi**.

**Sonuç (sonuç 2 ile aynı tablo):** 25 iş → 7 REJECTED, 18 DATA_BLOCKED.

| İş | n | Taban log-loss | En iyi aday | Log-loss | İsabet | Maliyet sonrası net (ort. [blok %95]) |
|---|---|---|---|---|---|---|
| BTC:HL_001 | 48 752 | 0,69316 | optuna_lightgbm | 0,69224 | 51,6% | −0,0112 [−0,0117, −0,0108] |
| SOL:HL_001 | 46 666 | 0,69314 | lojistik | 0,69210 | 51,9% | −0,0256 [−0,0264, −0,0249] |
| SOL:HL_005 | 7 170 | 0,69322 | optuna_lightgbm | 0,69190 | 52,2% | −0,0229 [−0,0265, −0,0194] |
| BTC:SC_001 | 147 140 | 0,69316 | optuna_lightgbm | 0,69182 | 51,9% | −0,0077 [−0,0083, −0,0071] |
| BTC:SC_003 | 45 353 | 0,69319 | optuna_lightgbm | 0,69095 | 52,8% | −0,0086 [−0,0114, −0,0065] |
| BTC:SC_005 | 24 933 | 0,69317 | optuna_lightgbm | 0,69060 | 52,9% | −0,0112 [−0,0151, −0,0069] |
| BTC:SC_015 | 4 818 | 0,69352 | optuna_lightgbm | 0,69097 | 53,5% | −0,0151 [−0,0282, −0,0017] |

- **Yorum:** Log-loss tabanın en çok %0,4 altına iniyor; zayıf ama tutarlı bir yön bilgisi var. Bu bilgi her işte maliyetten küçük kalıyor: net güven aralığının üst sınırı bile sıfırın altında. Holm düzeltmeli p her adayda 1,0.
- **Maliyet kanıtı (adım 4):** Varsayımı ancak yükseltebilir (p90). Bu nedenle net sonucu iyileştirmesi beklenmez.
- **Boşluk onarımı (adım 2):** Kenarı değil, uzun barlardaki örnek sayısını etkiler.

**DATA_BLOCKED nedeni:** örtüşmesiz örnek sayısı 100 eşiğinin altında.
- 60–240 dk HL ve 60–240 dk SC işlerinin çoğunda 0 örnek var.
- SOL:HL_030'da 52, BTC:SC_030'da 64 örnek var.
- PREFLIGHT üst sınırları: 60 dk'da en çok 61–69 örtüşmesiz tanı örneği; 180/240 dk'da geliştirme kararı 0.
- `independent_external_n` her işte 0.

Yani bu işler onarımla bile 100'e çıkmayabilir. Asıl engel 179 günlük geliştirme penceresi ve hiç yeni dış dönem olmaması (E-11).

**Karar:** Güvenlik eşikleri gevşetilmedi; hiçbir model terfi etmedi. Yeni kodla (Notebook 4A-2, 4A-3, `--reservoir --dot-contract`) yeniden koşu yapılmadıkça adım 2–4 için sonuç yazılamaz. Yeni koşu da aynı tabloyu verirse 1–15 dk işleri dürüstçe **REJECTED (maliyet sonrası kenar yok)** olarak kapatılacak.

## 14. Entegrasyon (iki hesabın çalışması birleşti)
Dalda iki hesabın commit'leri var:
- Adım 1–4: `c5bdcdd` … `8c0a402`.
- Diğer hesabın 7 commit'i (`2341f90` … `f8a4589`): master §20 bulguları, aile v3, parametre zekâsı, yazma kuyruğu, master final raporu.
- `/canli` düzeltmesi: `3bddc8b`.

Çakışma yok. Aile v3, v2'nin üstüne kurulu: ortalama bağlantı + kopya kısıtı + `veri_yok` korundu; sabit sütun, işaretli Meff ve aile içi yön eklendi.
Etkilenen 43 test dosyası birlikte koşuldu: venv 512 geçti / 2 atlandı, sistem Python 491 geçti / 23 atlandı.

**Bulunan entegrasyon açığı ve düzeltmesi:** Sonuç 3 eski `nexora-kod` paketiyle koşuldu. İki neden vardı:
1. Notebook kodu yalnız `/kaggle/working/nexora_kod` yoksa kopyalıyordu. Kaggle oturumunda eski kopya kaldığında yeni kod hiç gelmiyordu.
2. `kod_surumu()` onarım, maliyet ve aile sürümlerini içermiyordu. Adım 2–4'ün koşmadığı sonuçtan anlaşılmıyordu.

Düzeltme:
- `kod_surumu()` artık `ONARIM_SURUM`, `MALIYET_SURUM` ve `aile.YONTEM` sürümlerini içeriyor.
- `kod_imzasi()` v8 modülleri, koşucu ve yamanın içerik SHA-256'sını hesaplıyor. `ozet.json` dosyasına `surum` ve `kod_imzasi` yazılıyor.
- `kaggle/paketle.sh`, `nexora-kod` veri setini **commit'ten** üretiyor ve `KOD_SURUMU.json` (commit, sürüm, imza) yazıyor.
- Notebook 1. hücre kodu her açılışta tazeliyor ve `kaggle_egitim.py --surum` ile doğruluyor. `KOD_SURUMU.json` yoksa ya da imza tutmuyorsa koşu başlamıyor.

**Dot için yeni koşu sırası:**
1. `bash kaggle/paketle.sh` → `dist/nexora_kod.zip` → Kaggle'da `nexora-kod` veri setini **yeni sürüm** olarak yükle.
2. Notebook'u baştan çalıştır. 1. hücre `KOD: <commit> …|v8-bosluk-onarim-1|v8-maliyet-kaniti-1|…-v3` yazmalı.
3. 4A-2 (onarım günleri), 4A-3 (maliyet kanıtı), 4B (eğitim; `--reservoir` otomatik).
4. Sonuç zip'inde `ozet.json` `surum` / `kod_imzasi`, `bosluk_raporu.json` ve `maliyet_ozeti.json` bulunmalı. Bunlar yoksa adım 2–4 yine koşulmamıştır.
