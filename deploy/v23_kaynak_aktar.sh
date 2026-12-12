#!/usr/bin/env bash
# NEXORA V23/V25/V26 — eksik motor kaynaklarını GÜVENLİ şekilde paketleme (kullanıcı sunucuda çalıştırır).
#   sudo bash deploy/v23_kaynak_aktar.sh [ARAMA_KOKU=/opt/nexora]
# Yaptığı: aşağıdaki kaynakları bulur, gizli bilgi taraması yapar, yalnız .py/.service/.timer/.sh/.md kopyalar,
#          ~/nexora_v23_kaynak_<zaman>.tar.gz + .sha256 üretir. Servislere, veritabanlarına, ayarlara DOKUNMAZ.
# Aktarım (birini seçin; ikisi de kullanıcı tarafından yapılır):
#   A) Bu sunucuda/depo klasöründe `claude remote-control` açın; oturum klasörü okuyabilir.
#   B) Paketi açıp özel bir dala ekleyin: git checkout -b kaynak/v23-motor && cp ... backend/ && git add && git commit && git push
#      (yalnız gizli tarama TEMİZ ise; .env, *.db, anahtar ve ağırlık dosyaları ASLA eklenmez).
set -euo pipefail
umask 077                                   # paket yalnız sahibince okunur (gözden geçirilene kadar)
KOK="${1:-/opt/nexora}"
ZAMAN="$(date -u +%Y%m%dT%H%M%SZ)"
CIKIS="${HOME}/nexora_v23_kaynak_${ZAMAN}"
LISTE="$(mktemp)"; trap 'rm -f "$LISTE"' EXIT

# 1) Gerekli kaynaklar (backend/nexora_claude/gercek_motor.py GEREKLI_KAYNAKLAR ile aynı)
find "$KOK" -xdev -type f \( -name 'nexora_robot*.py' -o -name 'indicator_observer.py' -o -name 'robot_bridge.py' \
     -o -name 'indicator_bbo.py' -o -name 'indicator_pool_research.py' -o -name 'models_bbo.json' -o -name 'scalp_takip.py' \
     -o -name 'report_snapshot.py' -o -name 'nexora_observation_api.py' -o -name 'ws_scalp_safe.py' -o -name 'akis_baglanti.py' \) \
     -not -path '*/.git/*' -not -path '*/venv/*' -not -path '*/site-packages/*' 2>/dev/null >> "$LISTE" || true
# 2) /nexora-robot yolunu sunan süreç tanımı / giriş betiği
grep -rlE 'nexora-robot|nexora_robot|indicator_observer' /etc/systemd/system "$KOK" \
     --include='*.service' --include='*.py' --include='*.sh' 2>/dev/null | grep -v '/.git/' >> "$LISTE" || true
# 2b) V26: birim + zamanlayıcı tanımları (60/180 sn sözleşmesi için işçi aralığı kanıtı)
find /etc/systemd/system /lib/systemd/system -maxdepth 1 -type f \( -name 'nexora-*.service' -o -name 'nexora-*.timer' \) \
     2>/dev/null >> "$LISTE" || true
sort -u -o "$LISTE" "$LISTE"
if [ ! -s "$LISTE" ]; then echo "HATA: hiçbir kaynak bulunamadı ($KOK). Farklı kök verin: sudo bash $0 /yol"; exit 2; fi
mkdir -p "$CIKIS/kaynak"

# 3) Yasak türler ve gizli bilgi taraması
YASAK='\.(env|db|sqlite3?|pem|key|p12|jks|keystore|pt|pth|onnx|pkl|joblib|npz|h5)$|(^|/)\.env'
GIZLI='(BEGIN [A-Z ]*PRIVATE KEY|PRIVATE_KEY|(api[_-]?key|secret|token|passw(or)?d|parola|authorization|x-api-key|bearer)["'"'"']?[[:space:]]*[=:][[:space:]]*["'"'"']?[^[:space:]"'"'"',}]{8,}|0x[0-9a-fA-F]{64}|xox[bp]-|ghp_[A-Za-z0-9]{20,}|tskey-|NEXORA_[A-Z_]*(KEY|TOKEN|SECRET|PASS)[A-Z_]*=)'
SORUN=0
while IFS= read -r f; do
  if echo "$f" | grep -Eq "$YASAK"; then echo "ATLANDI (yasak tür): $f"; continue; fi
  case "$f" in *.py|*.service|*.timer|*.sh|*.md|*/models_bbo.json) ;; *) echo "ATLANDI (tür): $f"; continue;; esac
  if grep -EqiI "$GIZLI" "$f"; then
    echo "GİZLİ BİLGİ ŞÜPHESİ — KOPYALANMADI: $f (satırlar: $(grep -EniI "$GIZLI" "$f" | cut -d: -f1 | tr '\n' ' '))"; SORUN=1; continue
  fi
  hedef="$CIKIS/kaynak${f}"; mkdir -p "$(dirname "$hedef")"
  case "$f" in
    *.service|*.timer)   # birim dosyası: Environment=/EnvironmentFile= ASLA kopyalanmaz; yalnız yapı satırları
      grep -E '^\[|^(Description|After|Wants|Requires|ExecStart|ExecStartPre|WorkingDirectory|User|Group|Restart|RestartSec|Type|WantedBy|OnCalendar|Unit|OnUnitActiveSec|OnUnitInactiveSec|OnBootSec|OnActiveSec|AccuracySec|RandomizedDelaySec|Persistent|TimeoutStartSec|RuntimeMaxSec)=' "$f" > "$hedef";;
    *) cp -p "$f" "$hedef";;
  esac
done < "$LISTE"

# 4) Paket + özet
( cd "$CIKIS" && find kaynak -type f -exec sha256sum {} + | sort -k2 > SHA256SUMS )
tar -C "$(dirname "$CIKIS")" -czf "${CIKIS}.tar.gz" "$(basename "$CIKIS")"
sha256sum "${CIKIS}.tar.gz" > "${CIKIS}.tar.gz.sha256"
echo; echo "Paket: ${CIKIS}.tar.gz"; cut -c1-64 "${CIKIS}.tar.gz.sha256"
echo "Kopyalanan dosya: $(wc -l < "$CIKIS/SHA256SUMS")"
if [ "$SORUN" -eq 0 ]; then echo "Gizli tarama: TEMİZ"; else echo "Gizli tarama: ŞÜPHELİ dosyalar pakete KONULMADI; elle temizleyip yeniden çalıştırın."; fi
[ "$SORUN" -eq 0 ] || exit 3
echo "Aktarmadan önce SHA256SUMS listesini gözden geçirin (IP, anahtar, kullanıcı bilgisi olmamalı)."
