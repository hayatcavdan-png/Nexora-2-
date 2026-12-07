# NEXORA 8 — Master Final Completion raporu (2026-12-06)

Bu rapor `NEXORA_MASTER_KOMUT.md` komutunun (27 bölüm) sonucudur. Dal: `feature/nexora-8-closure`.

Bu teslimde yapılmayanlar:
- Yeni PR açılmadı. PR #54 taslak olarak kaldı ve main'e birleştirilmedi.
- Üretim sunucusuna dokunulmadı.
- Gerçek emir açılmadı.
- Ücretli hizmet kullanılmadı.
- Dot'un Kaggle V4 oturumuna müdahale edilmedi.

## Rapordaki etiketler

- **Durum etiketleri:** FIXED / VERIFIED / PARTIAL / BLOCKED / REJECTED / NOT_TESTED.
- Her kalemde dört katman ayrı yazılır:
  - **Kod:** yazıldı mı.
  - **Test:** sentetik testte geçti mi.
  - **Gerçek veri:** gerçek piyasa verisiyle doğrulandı mı.
  - **Üretim:** sunucuda çalışıyor mu.
- Sentetik sonuç hiçbir yerde gerçek piyasa sonucu gibi sunulmaz.

---

## 1. GitHub durumu (Bölüm 2) — VERIFIED

**Oturum başında PR #54 (REST API ile okundu):**
- Açık ve taslak.
- 23 commit, 82 dosya, +9.153 / −97 satır.
- `mergeable=true`, `mergeable_state=clean`.
- Head `7c4eb0d`, base `audit/nexora-8-final-verification`.

Bu değerler komuttaki "son bilinen" değerlerle birebir aynı.

**Bu oturumda eklenen commit'ler:**

| Commit | İçerik |
|---|---|
| `5a30eb0` | §20 P0/P1 düzeltmeleri: kontrat şeması, içerik imzası, aile v3, ısınma, kuyruk kapanışı, güvenli yükleme |
| `2e9b33a` | Parametre zekâsı: 29 gösterge, aşamalı arama, kapsam raporu |
| `190fcfe` | Parametre zekâsı: +23 gösterge (toplam 52) |
| `4a99b02` | Gölge HL süzgeci: ileri/geriye ayrımı, nötr kök neden, Android kartı |
| (bu commit) | Teslim raporları ve `v8_master_rapor.py` |

**APK CI ("APK Derle"):** `5a30eb0`, `2e9b33a`, `190fcfe` ve `4a99b02` başarılı. Son commit'in sonucu `CI_BILGISI.txt` dosyasında.

---

## 2. Bölüm 20: kaynak kodu kritik bulguları

| # | Bulgu | Gerçek hata mı? | Ne yapıldı | Kod | Test | Gerçek veri | Üretim |
|---|---|---|---|---|---|---|---|
| P0-1 | `--dot-contract` gerçek JSON gerektirmeli | **Evet, kısmen** | Eskiden boş `{}` sessizce kontratsız moda geçiyordu; bilinmeyen profil, `[0,1]`, `[1.5,1]` ve `true` kabul ediliyordu. Yeni `kontrat_oku` dosya, nesne, bilinen profil ve 1..1000 tam sayı şartı koyuyor; SHA-256 özete yazılıyor. | FIXED | VERIFIED (3 test) | NOT_TESTED (V4) | — |
| P0-2 | Reservoir checkpoint kimliği içeriği kapsamalı | **Evet** | Anahtar yalnız `abspath(reservoir)` içeriyordu; aynı yolda içerik değişirse eski sonuç kullanılırdı. `icerik_imzasi` her dosya için göreli yol + boyut + SHA-256 alıyor; liste `reservoir_sha256.json`'da. | FIXED | VERIFIED | NOT_TESTED | — |
| P0-2b | `--hak` içeriği anahtarda yoktu | **Evet** | Hak yokken DATA_BLOCKED olan iş, hak eklenince de "ATLANDI" kalıyordu. `hak_imzasi` artık anahtarda. | FIXED | VERIFIED | NOT_TESTED | — |
| P0-3 | Eski/yeni sürüm karışmamalı | Hayır | `HavuzModeli` kural/formül/sözleşme ile hash'leniyor; okumalar modelin formül sürümüyle yapılıyor. Kontrol noktası kod sürümü zinciri yükseltildi: `kaggle-2`, `egitim-3`, `yarisi-2`, `havuz-ozellik-3`. | VERIFIED | VERIFIED | — | — |
| P0-4 | Sızıntı ve ileriye bakış | Hayır (yeni kanıt yok) | Önlemler: purge + embargo, etiket erişim anı, dış blok seçime girmiyor. Yeni 52 göstergenin hepsi önek testinden geçti. DPO'nun nedensel varyantı kullanıldı (merkezli tanım geleceğe bakar). | VERIFIED | VERIFIED | — | — |
| P1-5 | Eksik bilgi ≠ nötr | **Evet** | Hiç verisi olmayan aileye 0 yazılıyordu. `aile_kapsama` maskesiyle bu satırlar eğitime ve tanıya girmiyor; sayısı raporlanıyor. Gölgede `eksik_veri` nötrü ayrı sayılıyor. | FIXED | VERIFIED | NOT_TESTED | NOT_TESTED |
| P1-6 | Sabit sütun ve Meff | **Evet** | Sabit oy sütununda ρ = NaN → 0 oluyordu; bu da sahte bağımsız aile ve +1 Meff demekti. Bu sütunlar artık `bilgisiz` listesine alınıyor. | FIXED | VERIFIED | NOT_TESTED | — |
| P1-7 | Korelasyon geçerliliği | **Evet** | İkili-tam-gözlem matrisi PSD olmayabilir ve `|λ|` Meff'i şişiriyordu (örnek: 3,8 → ≤ 3). Artık PSD projeksiyonu uygulanıyor ve en küçük özdeğer raporlanıyor. | FIXED | VERIFIED | NOT_TESTED | — |
| P1-7b | Aile içi negatif korelasyon | **Evet** | ρ = −1 çifti aynı ailede birbirini siliyordu (özellik hep 0). Artık yön (`yon`) saklanıyor ve özellik yön düzeltmeli. | FIXED | VERIFIED | NOT_TESTED | — |
| P1-8 | SQLite kapanış zaman aşımı | **Evet** | Yazıcı hâlâ çalışırken `kapat()` sessizce dönüyordu. Artık `KapanisZamanAsimi` yükseltiliyor ve bekleyen satır sayısı bildiriliyor. | FIXED | VERIFIED | — | NOT_TESTED |
| P1-9 | Kabul edilip yazılmayan kayıt | **Evet** | Kapanış ile yazıcının çıkışı arasında kuyruğa alınan satır kayboluyordu. Artık kapalılık kontrolü ve kabul tek kilit altında; yarış testinde kabul = disk. | FIXED | VERIFIED | — | NOT_TESTED |
| P1-10 | 121 göstergenin parametrik kapsamı | **Evet (eksiklik)** | §3'e bakın: 79/124 kart parametrik. | PARTIAL | VERIFIED | NOT_TESTED | — |
| P1-11 | Kaggle ve canlı özellik eşitliği | Hayır | Mevcut artımlı = toplu testleri geçiyor. Supertrend 10/3 ≥ %99 (ısınma başı hariç), Ichimoku %100. | VERIFIED | VERIFIED | — | — |
| P1-12 | Ağırlık/sayaç sürüm izolasyonu | Kanıtlanmadı | Eski Adaptive sayaçları sunucu DB'sinde; burada erişim yok. Risk adayı, hata değil. | NOT_TESTED | — | BLOCKED | BLOCKED |
| P1-13 | Güvenli model yükleme | **Evet (kısmi)** | `model_yarisi._yukle` pickle'ı SHA doğrulamadan açıyordu. Artık beklenen SHA tutmazsa dosya açılmıyor. Taşınabilir paket JSON. | FIXED | VERIFIED | — | — |
| P1-14 | Eksik veri/ısınma sonrası sinyal | **Evet** | Kontrat modunda ortak ısınma 400 bardı: 240 dk'da parça başına 66,7 gün atılıyordu. Artık taban 147 bar ve seçilen göstergeye özgü ısınma uygulanıyor; NaN satırları modele girmiyor. 100 örnek eşiği seçimden sonra yeniden sayılıyor ve **düşürülmedi**. | FIXED | VERIFIED | NOT_TESTED | — |
| P1-15 | Android ve sunucu özellik sırası | Hayır | Paket özellik sırasını ve sürümünü taşıyor; Kotlin/Python eşitlik testi var. Havuz-aile modeli taşınabilir pakette yok. | PARTIAL | VERIFIED | — | NOT_TESTED |

Yeni regresyon testleri: `tests/test_v8_master_kapanis.py` (19 test).

---

## 3. Bölüm 5–6: parametre zekâsı — PARTIAL

Durum: kod FIXED, gerçek veri NOT_TESTED.

**Ne eklendi.** `nexora/v8/parametre_zekasi.py` (`v8-parametre-zekasi-1`) **52 parametrik gösterge** ekliyor. Her gösterge için:
- sürümlü güvenli arama aralığı ve varsayılan değer;
- göstergeye özgü ısınma formülü;
- nedensel vektörel hesap (NaN ısınma demektir, nötr değildir).

**İstenen 24 göstergenin durumu:**
- CVD dışında hepsi eklendi.
- CVD: VERI_YOK. 1 dk OHLCV'de taker alış hacmi yok.
- QQE MOD parametrik sürümü BB filtresi olmayan bir **varyant**; kartta açıkça yazılı.

**Arama düzeni.** `egit(kapsam="genis")` veya `kaggle_egitim --parametre-kapsami genis` ile:
- Aşama 1: her geniş aile varsayılanla bir kez çalışır.
- Aşama 2: Optuna bütçesi yalnız en iyi 6 aileye verilir.
- Kombinasyon patlaması olmaz.
- `varsayilan` ve `secilen` ayrı tutulur; `optimize` bayrağı vardır.

**Mevcut davranış.** Varsayılan "temel" davranış değişmedi. Geniş kapsam ayrı bir araştırma hipotezidir.

| 124 kart | Sayı | Açıklama |
|---|---|---|
| TEMEL_PARAMETRIK | 23 | eski 12 ailenin kartları |
| GENIS_PARAMETRIK | 56 | yeni |
| PARAMETRESIZ | 14 | yapay parametre eklenmedi |
| BEKLIYOR | 27 | Alligator, Guppy, ALMA, T3, KST, STC, SMI, Fisher, Laguerre, Hacim profili, NVI/PVI vb. |
| VERI_YOK | 2 | CVD, OBI |
| KAPSAM_DISI | 2 | ADX, ATR (kalite rolü) |

**Gerçek veri:** optimize edilmiş parametre **yok**. Envanter (`gosterge_envanteri.json`) bu alanı "kayitta_yok" olarak gösteriyor.

---

## 4. Bölüm 7: bağımsız aileler — kod FIXED / gerçek veri NOT_TESTED

**Kural (eşikler değişmedi):**
- Ortalama bağlantı, eşik 0,5.
- Kopya kısıtı 0,8: kopyalar aile sayılmaz.
- En az 200 ortak satır.
- Aile ≥ 10 **ve** Meff ≥ 10.

**v3'te eklenenler:**
- sabit sütun eleme;
- tanımsız ρ bağımsızlık sayılmaz;
- PSD düzeltmeli işaretli Meff;
- yön;
- yığılma raporu;
- `rejim_kararliligi()`.

**Gerçek veri:**
- Dot sonuç 3'te (v1 kodu) 121 kart tek aileye çöktü; Meff 51,9–55,0.
- v2/v3 gerçek veride henüz koşmadı.
- Sentetik "1 → 12" sonucu gerçek kanıt değildir.

---

## 5. Bölüm 8–9: HL canlı gölge filtresi — FIXED (kod) / BLOCKED (üretim verisi)

**Bulunan hata:** `hl_ozet`, geriye dönük kayıtları canlı ölçümle karıştırıyordu. Android'deki 384 kapanan, 21 aynı / 11 ters ve p 0,169 değerleri bu karışık kümeye ait.

**Düzeltme:**
- İleri ve geriye kayıtlar ayrı dilimlerde raporlanıyor.
- 100 / 30 kuralı ve Welch hükmü **yalnız ileri** kayıtlarla veriliyor. Eşikler korundu.
- Getiri, kapanan sinyal başına **ortalama** %; toplam değil.
- Net yoksa brüt kullanılıyor ve ayrıca sayılıyor (`brut_yedek`).
- Yeni satırlarda `notr_neden` tutuluyor: model_yok / eksik_veri / aile_yetersiz / celiskili / dusuk_guven.
- Eski satırlar doldurulmadı; `kayitsiz_eski_satir` olarak sayılıyor.
- Model hash dağılımı ve zaman tutarlılığı raporlanıyor.
- Android Canlı gölge kartı yeni alanları gösteriyor.
- HL kopya motoru **değiştirilmedi**.

**Engel:** üretim DB okunamıyor ve yeni kod dağıtılmadı. Bu yüzden durum BLOCKED.

---

## 6. Bölüm 14: uzun zaman dilimleri — FIXED (bir neden) / BLOCKED (veri)

Analitik tahmin, gerçek eğitim sonucu değildir (`uzun_tf_orneklem.json`). Pencere 179 gün, ölçü örtüşmeyen dış örnek. Her hücre "eski 400 bar → yeni 147 bar ısınma" örnek sayısını gösterir.

| Mum | 26 parça (bugün) | 10 parça | 5 parça | 1 parça |
|---|---|---|---|---|
| 60 dk | 0 → 89 | 57 → **563** | 458 → 711 | 779 → 829 |
| 120 dk | 0 → 0 | 0 → **133** | 28 → **281** | 349 → 400 |
| 180 dk | 0 → 0 | 0 → 0 | 0 → **138** | 206 → 256 |
| 240 dk | 0 → 0 | 0 → 0 | 0 → 66 | 134 → 185 |

**Sonuç:**
- Asıl engel **26 kopuk parça** ve 179 günlük pencere.
- Boşluk onarımı parçaları azaltırsa 60–180 dk açılabilir.
- 240 dk için daha uzun izinli veri gerekir (E-11).
- 100 örnek şartı düşürülmedi.
- Mum periyodu, ufuk ve karar sıklığı kontrat JSON'unda ayrı tutuluyor.

---

## 7. Bölüm 4: Kaggle V4 — NOT_TESTED

- `NEXORA_KAGGLE_V4_SONUC.zip` bu oturuma gelmedi.
- Gelince şunlar denetlenecek: commit, yapılandırma, kontrat SHA, reservoir imzası, model kimlikleri, aile/Meff, örnek sayıları, net getiri, REJECTED / DATA_BLOCKED ve yeniden yükleme eşitliği.
- V4 bu düzeltmelerden **önceki** kodla koşuyor. Bu yüzden yeni kodun gerçek veri kanıtı sayılmaz.
- Eğitim yeniden başlatılmadı.

---

## 8. Bölüm 10–12: 27 uzman motor

Kaynak: Dot sonuç 3 (gerçek eğitim, eski kod).

| Profil | Durum | Gerekçe |
|---|---|---|
| HL_001 | REJECTED (BTC, SOL) | Log-loss tabandan yalnızca ≤ %0,4 iyi; maliyet sonrası net < 0 |
| HL_003 | NOT_TESTED | koşu listesinde yok |
| HL_005 | REJECTED (SOL) | net −0,0229 [−0,0265, −0,0194] |
| HL_015 | NOT_TESTED | 8.0.1 havuz modeli (15 dk → 1 sa) elendi: test −0,0079, Holm p 1 |
| HL_030 | DATA_BLOCKED (SOL) | 52 < 100 örnek |
| HL_060–240 | DATA_BLOCKED (BTC, ETH, SOL) | 0 örnek |
| BTC_001–240 | DATA_BLOCKED | Hakkı doğrulanmış BTC/USD yok; **perp kullanılmaz** |
| SC_001/003/005/015 | REJECTED (BTC) | net < 0 |
| SC_030–240 | DATA_BLOCKED (BTC) | 64 / 0 örnek |
| SC_* ETH, SOL | NOT_TESTED | koşmadı; kod engeli yok |

**Özet sayılar:** PAPER_APPROVED 0/27, SHADOW_READY 0.

**Mimari:**
- 27 profil tek süreçte ortak önbellek kullanıyor (motor27); 27 ağır servis yok.
- İşlemsiz seçeneği karşılaştırmada var (`no-trade`).
- Göreli güç (BTC/ETH/SOL) ayrı gösterge olarak eklenmedi: çapraz varlık hizalı veri hattı gerekiyor (PARTIAL).

---

## 9. Bölüm 13: veri ve maliyet

| Konu | Durum | Not |
|---|---|---|
| OHLCV bütünlüğü | FIXED + VERIFIED (sentetik) | `veri_butunlugu` |
| 71 Reservoir SHA → checkpoint | **FIXED** | içerik imzası |
| Spread / slippage | PARTIAL | 14 gün kuyruk rejimini temsil etmeyebilir |
| Funding | **BLOCKED** (E-13) | gizlenmiyor; Scalping PAPER kapalı |
| Oracle, L2 tarihçe | BLOCKED | izinli kaynak yok |
| Komisyon | BLOCKED (E-1) | %0,045 taker **varsayımdır**, doğrulanmış kademe değil |
| BTC/USD arşivi | BLOCKED | perp ≠ fiat |
| Kullanım hakkı | PARTIAL | manifest `kullanim_hakki` alanı Dot tarafından doldurulmalı |

---

## 10. Bölüm 15–16: Scalping

**Yeni Scalping (normal kripto PERP PAPER):**
- Kod var: LONG/SHORT, dinamik SL/TP, trailing, azami süre ve maliyet alanları.
- %85 ödeme ve %54,05 başa baş kuralı PERP muhasebesine uygulanmıyor.
- **PAPER aktivasyonu yok:** fonlama ve maliyet kanıtı eksik.

**Eski arşiv (Adaptive Master ve karantina):**
- 46 kayıt ve sayaçlar sunucu DB'sinde. Okunamadı, değiştirilmedi, aktarılmadı (BLOCKED).
- Gözlem (risk adayı, hata kanıtı değil): bildirilen 5 dk kaydı (841 / 197) eski terfi kriterini karşılamıyor. Buna rağmen terfi edildiği söyleniyor. Terfi geçmişi DB'den okunmadan sonuç çıkarılamaz.

---

## 11. Bölüm 17: Kripton envanteri — VERIFIED (kayıttan)

| Kalem | Sayı |
|---|---|
| Kataloglanmamış video | 305 |
| Test edilmeyen strateji | 13 |
| Tespit edilip eklenmeyen gösterge | 53 |

- **Gösterge durumları:** eklendi 17, mevcut 15, eşdeğer 8, eklenmedi 24, elendi 4, erişilmedi 1, bulunamadı 1.
- Altyazılar alınamadı (giriş gerekiyor).
- Yeni YouTube araştırması yapılmadı.

---

## 12. Bölüm 18–19: Master AI ve risk

**Master AI:**
- `master.py` + `ajan.py` mevcut.
- Gerçek işi olmayan ajan aktif gösterilmiyor.
- River adaptörü canlı akışa bağlı değil (NOT_TESTED).
- **Otomatik terfi yok.**

**Risk (eşikler değişmedi):**
- İşlem başı %0,5, günlük %3, kaldıraç 1x.
- En çok 3 açık pozisyon, coin başına 1.
- Martingale yok.
- AI risk limitini artıramaz.

---

## 13. Bölüm 21–23: Android, API ve sunucu

**Android:**
- APK CI derlemesi başarılı.
- **Fiziksel cihaz testi yapılmadı** (NOT_TESTED).
- "İndirilemezse eski modeli koru" akışı NOT_TESTED. Paket SHA ve sürümü var.

**8.0.1 görünmesinin nedeni:** depodaki `havuz_karne.json` sürümü 8.0.1. Sunucu yeni karne üretmedikçe bu görünür. Bu karne kaynaklıdır, uygulama hatası değildir. Sunucunun gerçek commit'i doğrulanamadı.

**API ve sunucu:**
- `/havuz` ve sunucu commit'i bu ortamdan okunamıyor (BLOCKED).
- Kapasite: sentetik yazma yükü testinde 27 üretici, kayıp 0. Bu **üretim ölçümü değildir**; gerçek ölçüm BLOCKED.

---

## 14. Bölüm 24: bilimsel kabul

**Yöntem:**
- Walk-forward, purge, embargo.
- Örtüşmeyen örnek, blok bootstrap, Holm.
- Log-loss, Brier, ECE.
- Maliyet sonrası net, MDD.
- Referans ve işlemsiz politika karşılaştırması.

**Kurallar:**
- Bağımsız dış test olmadan PAPER_APPROVED verilmez.
- V04–V06 yeni holdout sayılmaz.

**Sonuç:** 7 iş REJECTED.

---

## 15. Kalan dış veri ve erişim engelleri

1. Kaggle V4 sonucu (Dot).
2. Kullanım hakkı belgesi (E-2 / E-9).
3. Fonlama geçmişi (E-13).
4. Komisyon kademesi (E-1).
5. Yeni bağımsız dış dönem, 2026-11-18 sonrası (E-11).
6. Hakkı doğrulanmış BTC/USD arşivi.
7. Üretimde salt okunur erişim: `/havuz`, commit, Adaptive sayaçları, kapasite.
8. Fiziksel cihaz testi.

## 16. Sonraki adımlar

1. **Dot, V4 bittikten sonra** `4a99b02`+ commit'iyle koşar:
   - `--reservoir --dot-contract contract.json`;
   - isteğe bağlı `--parametre-kapsami genis`, ayrı çıktı klasörüyle;
   - ETH/SOL Scalping için `--sadece ETH:SC_001,...`.
2. Dönen zip'te şunlar incelenir: aile v3 alanları, `dis_ortusmeyen` ve onarım sonrası parça sayısı.
3. Maliyet sonrası negatif kalan kısa ufuklar REJECTED olarak kapanır.
4. Üretime dağıtım ayrı onay ister.
