# NEXORA 8 · Kaggle eğitim paketi (`nexora-kaggle-2`)

Ayrıntılı analiz: [`docs/v80/kaggle_egitim_duzeltme.md`](../docs/v80/kaggle_egitim_duzeltme.md)

## Dosyalar
| Dosya | Görev |
|---|---|
| `NEXORA_Kaggle_Egitim.ipynb` | Kaggle Notebook: checkpoint envanteri (salt-okunur) → kök neden testi → research_runner tanısı → 4 modeli yeniden eğitim → Android paketi → sonuç zip |
| `research_runner_yamasi.py` | `cannot pickle 'module' object` yaması: `guvenli_kaydet`, `guvenli_yukle`, `yama_uygula` |
| `hak_ornegi.json` | Kullanım hakkı şablonu (`--hak`) |
| `paketle.sh` | `nexora-kod` veri setini commit'ten üretir + `KOD_SURUMU.json` (commit, sürüm, içerik imzası) |
| `../backend/kaggle_egitim.py` | Kontrol noktalı koşucu (Optuna kalıcı, `--atla`, 4 işçi × 7 GiB) |

## Kaggle'da çalıştırma
1. **Add Input → Upload dataset** ile üç veri seti:
   - `nexora-kod`: **`bash kaggle/paketle.sh`** çıktısı `dist/nexora_kod.zip` (içinde `backend/`, `kaggle/`, `KOD_SURUMU.json`).
     Notebook 1. hücre kodu her açılışta tazeler ve `kaggle_egitim.py --surum` ile doğrular: `KOD_SURUMU.json` yoksa ya da
     içerik imzası tutmuyorsa koşu başlamaz. Sonuçtaki `ozet.json` `surum` ve `kod_imzasi` alanları hangi kodun koştuğunu gösterir.
   - `nexora-veri`: `BTC.npz`, `SOL.npz`, … (1 dk UTC mum; `t,o,h,l,c,v`; csv/parquet da olur) + `hak.json` + lisans belgesi
   - `nexora-checkpoint`: `NEXORA_CHECKPOINT.zip` (hiç değiştirilmez)
2. Accelerator **None (CPU)**. Notebook'u baştan sona çalıştırın. Kesilirse aynı hücreyi yeniden çalıştırın: biten işler atlanır,
   Optuna kaldığı denemeden sürer.
3. `ATLA` hücresi 11 başarılı modeli checkpoint özetinden bulamazsa listeyi elle yazın (`["ETH:HL_015", …]`).
4. Çıktı: `/kaggle/working/NEXORA_KAGGLE_SONUC.zip` (kontrol.sqlite, optuna.sqlite, modeller, ozet.json, korunan_envanter.json).

## Komut satırı
```bash
python backend/kaggle_egitim.py --veri /kaggle/input/nexora-veri --hak /kaggle/input/nexora-veri/hak.json \
  --cikti /kaggle/working/nexora --atla /kaggle/working/atla.json            # varsayılan: 4 model
python backend/kaggle_egitim.py ... --havuzsuz --cikti /kaggle/working/nexora_android   # Android JSON paketi
```

## Kurallar
- Hiçbir model `PAPER_APPROVED` olmaz (bağımsız dış test yok → en fazla `VALIDATION_PENDING`).
- Kullanım hakkı belgesi yoksa veri kullanılmaz (`DATA_BLOCKED`). BTC/USD grubu perp veriyle eğitilmez.
- Önceki dış test pencereleri eğitime girmez; yeni dış test yalnız 2026-11-18 sonrası.
- Scalping: yön ön eğitimi ≠ maliyet doğrulaması; fonlama/BBO/kayma kanıtı yoksa PAPER yok.
- Üretim sunucusunda eğitim yapılmaz; sunucu yalnız `model_paketi.sinirli_tahmin` ile hafif çıkarım yapar.
