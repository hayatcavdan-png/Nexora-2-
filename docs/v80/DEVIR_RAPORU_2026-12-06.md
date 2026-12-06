# NEXORA 8 — Devir Raporu (2026-12-06)

Bu rapor, çalışmayı başka bir hesaptan sürdürebilmek için hazırlandı.

## 1. Nerede kaldık?

| Alan | Değer |
|---|---|
| Depo | `hayatcavdan-png/Nexora-2-` (eski adı `nexora-2-` de yönleniyor) |
| Dal | `feature/nexora-8-closure` |
| Son kod commit'i | `8c0a402` (tümü gönderildi) |
| PR | #54. Taslak durumda, hedef dal `audit/nexora-8-final-verification`. Main'e birleştirme yapılmadı. |
| CI | "APK Derle" `8c0a402` için ✅ |
| Durum | 0 emir. Hiçbir model PAPER_APPROVED değil. Eski checkpoint SHA'sı `e8c7cabc…` korundu. |

## 2. En son ne yaptım? (Dot'un Kaggle sonucu 2 → 4 adım)

Kaynak: `NEXORA_KAGGLE_SONUC_2.zip`
- 25 iş koşuldu.
  - 7 iş REJECTED:
    - İsabet %51,1–51,9.
    - Log-loss 0,6909–0,6922, taban 0,6932.
    - Maliyetler düşüldükten sonra net negatif.
  - 18 iş DATA_BLOCKED: 100'den az örtüşmesiz örnek vardı.
- Veri, boşluklar yüzünden 26–54 parçaya bölündü.
- 121 sinyal kartının hepsi tek aileye çöktü.

| # | Commit | Yapılan iş | Ana dosyalar |
|---|---|---|---|
| 1 | `c5bdcdd` | Dot'un boşluk ve sızıntı düzeltmeleri repoya alındı. Mum boşluğunda ısınmanın sıfırlanması artık **varsayılan**. `rejim_olcusu` içindeki NaN'ler artık 0 ile dolduruluyor; önceki seri medyanı ileriye bakıyordu. Aile haritası yalnız ilk iç kattan kuruluyor. Ayrıca `--dot-contract` bayrağı ve içerik tabanlı `veri_imzasi` eklendi. | `backend/nexora/v8/egitim.py`, `model_yarisi.py`, `backend/kaggle_egitim.py` |
| 2 | `e63a315` | Eksik dakikalar onarılıyor:<br>• O dakikada işlem varsa mum `fills_perp`'ten yeniden kuruluyor.<br>• İşlem yok ama defter kaydı varsa fiyatı değişmeyen düz mum (V=0) yazılıyor.<br>• Kanıt yoksa dakika **doldurulmuyor**.<br>Dış test pencereleri hiçbir zaman onarılmıyor. Yeni bayraklar: `--reservoir`, `--bosluk-gunleri`. Notebook'a gün indirme hücresi eklendi. | `backend/nexora/v8/bosluk_onarim.py` (yeni) |
| 3 | `dd754c4` | Aile kümelemesi v2. Yöntem ortalama bağlantı (UPGMA, ortalama \|ρ\| ≥ 0,5). Korelasyonu 0,8 ve üstü olan kartlar zorla aynı aileye konuyor (kopya kısıtı). 200'den az gözlemi olan kartlar `veri_yok` sayılıp dışarıda bırakılıyor. Çöküşün kök nedeni verisi olmayan `cvd` kartıydı; her şeyi birbirine bağlıyordu. Sentetik veride 1 aile 12 aileye çıktı, Meff 35,9. | `backend/nexora/v8/aile.py`, `havuz_ozellik.py` |
| 4 | `8c0a402` | Scalping maliyet kanıtı. Hydromancer `orderbooks_perps` verisinden spread (bp) ve 1k / 10k / 50k USD için kayma ölçülüyor. `bbo.json` ve `kayma.json` SHA-256 ile manifeste yazılıyor. Eğitimdeki maliyet varsayımı ölçülen p90 ile karşılaştırılıyor. Yeni bayraklar: `--maliyet-kaniti`, `--maliyet-gun 14`. Notebook'a 4A-3 hücresi eklendi. | `backend/nexora/v8/maliyet_kaniti.py` (yeni) |

Ek olarak iki belge güncellendi:
- `docs/v80/kaggle_egitim_duzeltme.md` dosyasına §12 eklendi.
- `docs/v80/kapanis_matrisi.md` içinde E-3 güncellendi ve yeni E-13 engeli eklendi.
- PR #54'e yorum yazıldı.

**Testler** (yalnız etkilenen dosyalar koşuldu):

| Ortam | Geçti | Atlandı |
|---|---|---|
| ML venv (lightgbm, xgboost, river, optuna, sklearn, duckdb) | 371 | 2 |
| Sistem Python | 350 | 23 |

**Önemli sınır:** Kod yalnız sentetik veriyle doğrulandı. Bu oturumda gerçek arşiv ve Hydromancer dosyaları yoktu. Dört adımın gerçek veride ne değiştirdiği henüz **bilinmiyor**.

## 3. Açık engeller

- **Fonlama yok (E-13):** Hydromancer Reservoir'da fonlama oranı geçmişi yok; yalnız aylık `funding_pnl` var. Oran uydurulmadı, bu yüzden scalping PAPER kapısı kapalı.
- **E-2 / E-9:** Veri kullanım hakkı belgesi yok. Belge olmadan işler DATA_BLOCKED kalır.
- **E-11:** Yeni bağımsız dış test penceresi yok. En iyi durum VALIDATION_PENDING.
- **E-1:** Hyperliquid ücret kademesi doğrulanmadı. Taker %0,045 varsayım olarak kullanılıyor.
- **120/180/240 dk profiller:** 100 örnek eşiği hâlâ zor. Onarım (adım 2) sonrasında yeniden bakılmalı.

## 4. Bundan sonra ne yapılacak? (sırayla)

0. **Güncelleme (aynı gün, entegrasyon):** Diğer hesabın 7 commit'i ve `/canli` düzeltmesi (`3bddc8b`) dalda birleşti. Sonuç 3'ün eski
   kodla koşulduğu anlaşıldı; nedeni ve düzeltmesi `kaggle_egitim_duzeltme.md` §14'te. Kod paketi artık **`bash kaggle/paketle.sh`** ile
   üretilmeli; Notebook eski ya da elle kopyalanmış kodu reddeder.
1. **Dot Kaggle'da Notebook'u yeniden koşmalı:** `kaggle/NEXORA_Kaggle_Egitim.ipynb`, 22 hücre.
   - **4A-2:** Gereken günleri listeler. Ardından yalnız o günler `Hydromancer/hyperliquid-reservoir`'dan indirilir.
   - **4A-3:** Maliyet kanıtı ölçümünü çalıştırır.
   - **4B ve sonrası:** Eğitim. Komut `--reservoir` bayrağını otomatik ekler; `--dot-contract` ile katı sayım yapılması önerilir.
2. **Dot'tan beklenen çıktılar:** `RESULT.json`, `bosluk_raporu.json`, `maliyet_ozeti.json`, aile sayısı / Meff ve `kontrol.sqlite`.
3. **Çıktılar analiz edilecek.** Sorular:
   - Parça sayısı düştü mü?
   - DATA_BLOCKED işlerin kaçı açıldı?
   - Kaç aile çıktı ve Meff kaç?
   - Varsayım `muhafazakar: true` mu?
   - Maliyet sonrası net hâlâ negatif mi?
4. **Varsayım muhafazakâr değilse** `scalp_urun` içindeki spread ve kayma varsayımları ölçülen p90'a yükseltilecek. Bu değişiklik ayrı bir commit olacak.
5. **Fonlama için hak doğrulanmış bir kaynak** bulunacak (ör. HL `fundingHistory`, kullanım hakkı onaylanırsa). O zamana kadar scalping PAPER kapalı kalır.
6. **Hâlâ "kenar yok" çıkarsa** dürüstçe REJECTED raporlanacak. Güvenlik şartları sırf model çıksın diye gevşetilmeyecek.

## 5. Değişmeyen kurallar

- Kullanım hakkı doğrulanmamış veri kullanılmaz.
- Sentetik eğitim, gerçek eğitim gibi gösterilmez.
- Hyperliquid kopyalama motoru, BTC motorları ve manuel terfi kapısı izinsiz değiştirilmez.
- Gerçek emir açılmaz. Üretim sunucusuna dokunulmaz.
- Main'e birleştirme yapılmaz. Yeni PR açılmaz.
- Codex veya Work başlatılmaz. Ücretli hizmet kullanılmaz.
- Bağımsız dış test olmadan PAPER_APPROVED verilmez.
- Kopya sinyaller bağımsız aile sayılmaz.
- Kârlılık garantisi verilmez.
- Yalnız etkilenen testler koşulur.
- `srknlc73/-creator-nexus-ai` deposu bu işin parçası değildir.

## 6. Yeni hesapta başlangıç

```bash
git clone https://github.com/hayatcavdan-png/Nexora-2-.git && cd Nexora-2-
git checkout feature/nexora-8-closure
cd backend && python3 -m pytest -q tests/test_v8_kaggle_fix.py
```

İlk mesaj olarak şu yazılabilir:

> "NEXORA 8 devir raporu `docs/v80/DEVIR_RAPORU_2026-12-06.md`. Dalı `feature/nexora-8-closure`. Dot'un yeni Kaggle sonucunu analiz et."

Veri kaynağı: Hydromancer Reservoir (CC BY 4.0) — https://hydromancer.xyz
