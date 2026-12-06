#!/usr/bin/env bash
# Kaggle `nexora-kod` veri setini dalın İŞLENMİŞ (commit) halinden üretir. Çalışma ağacındaki işlenmemiş değişiklikler girmez.
# Çıktı: <hedef>/nexora_kod/ (backend/, kaggle/, KOD_SURUMU.json) ve <hedef>/nexora_kod.zip
# KOD_SURUMU.json: commit, dal, kod_surumu, kod_imzasi. Notebook 1. hücre (`kaggle_egitim.py --surum`) bunu doğrular:
# eski ya da karışık kodla koşu başlamaz (sonuç 3'te adım 2–4 eski paket yüzünden koşulmamıştı).
# Kullanım: bash kaggle/paketle.sh [hedef_klasör]   (varsayılan: ./dist)
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1          # paket içinde denetim çalışır; __pycache__ zip'e girmesin
kok=$(git rev-parse --show-toplevel)
hedef=$(realpath -m "${1:-$kok/dist}")
mkdir -p "$hedef"
paket="$hedef/nexora_kod"
if [ -e "$paket" ]; then
  echo "HATA: $paket zaten var; başka bir hedef verin ya da önce kaldırın" >&2; exit 1
fi
commit=$(git -C "$kok" rev-parse HEAD)
dal=$(git -C "$kok" rev-parse --abbrev-ref HEAD)
if [ -n "$(git -C "$kok" status --porcelain -- backend kaggle)" ]; then
  echo "UYARI: backend/ ya da kaggle/ içinde işlenmemiş değişiklik var; pakete yalnız $commit girer" >&2
fi
mkdir -p "$paket"
git -C "$kok" archive --format=tar "$commit" backend kaggle | tar -x -C "$paket"
python3 - "$paket" "$commit" "$dal" <<'EOF'
import json, os, subprocess, sys
paket, commit, dal = sys.argv[1:]
r = subprocess.run([sys.executable, os.path.join(paket, "backend", "kaggle_egitim.py"), "--surum"], capture_output=True, text=True)
d = json.loads(r.stdout)
if not d.get("kod_surumu"): sys.exit(f"HATA: paket içe aktarılamadı: {d.get('sorunlar')}")
with open(os.path.join(paket, "KOD_SURUMU.json"), "w", encoding="utf-8") as fh:
    json.dump(dict(commit=commit, dal=dal, kod_surumu=d["kod_surumu"], kod_imzasi=d["kod_imzasi"]), fh, ensure_ascii=False, indent=1)
print(json.dumps(dict(commit=commit[:12], kod_surumu=d["kod_surumu"], kod_imzasi=d["kod_imzasi"][:16]), ensure_ascii=False))
EOF
python3 "$paket/backend/kaggle_egitim.py" --surum > /dev/null || { echo "HATA: paket kendi denetiminden geçmedi" >&2; exit 1; }
(cd "$hedef" && rm -f nexora_kod.zip && python3 -c "import shutil; shutil.make_archive('nexora_kod', 'zip', '.', 'nexora_kod')")
sha256sum "$hedef/nexora_kod.zip"
