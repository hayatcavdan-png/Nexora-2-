#!/usr/bin/env bash
# V30 geçiş ÖN KONTROLÜ — SALT OKUNUR. Hiçbir servisi başlatmaz/durdurmaz/enable etmez, hiçbir dosya yazmaz.
# Amaç: yeni robot örneği başlatılmadan ÖNCE bu makinede başka bir aktif örnek (birim, elle süreç veya tutulan kilit)
# olmadığını kanıtlamak. Çıkış: 0 = TEMIZ, 3 = IKINCI_ORNEK_RISKI (başlatma YAPILMAZ), 2 = araç eksik.
# Süreç deseni geniştir (editör/tail/pytest de eşleşebilir): yanlış pozitif = başlatma YAPILMAZ (fail-closed).
# Kullanım: NEXORA_KOK=/opt/nexora/backend bash v30_onkontrol.sh
set -u
KOK="${NEXORA_KOK:-/opt/nexora/backend}"
DONDURMA="2026-12-11T20:11:19Z"
BIRIMLER="nexora-sunucu.service nexora-scalp.service nexora-hl.service nexora-robot-proxy.timer nexora-robot-proxy.service"
SUREC_DESENI='scalp_takip\.py|hl_takip\.py|server\.py|nexora_robot|indicator_observer'
KILITLER="sunucu scalp hl robot-proxy"
risk=0

for arac in systemctl pgrep flock; do
  command -v "$arac" >/dev/null 2>&1 || { echo "ARAC_EKSIK $arac"; exit 2; }
done

echo "DONDURMA_ZAMANI $DONDURMA  SIMDI $(date -u +%Y-%m-%dT%H:%M:%SZ)"

for b in $BIRIMLER; do
  aktif="$(systemctl is-active "$b" 2>/dev/null)"; aktif="${aktif:-unknown}"
  etkin="$(systemctl is-enabled "$b" 2>/dev/null)"; etkin="${etkin:-unknown}"
  echo "BIRIM $b active=$aktif enabled=$etkin"
  case "$aktif" in
    active|activating|reloading|deactivating) risk=1; echo "  RISK birim çalışıyor: $b";;
    inactive|failed) ;;
    *) risk=1; echo "  RISK birim durumu doğrulanamadı ($aktif): $b";;   # systemd'ye ulaşılamadı → temiz SAYILMAZ
  esac
  case "$etkin" in enabled|enabled-runtime|linked|linked-runtime) risk=1; echo "  RISK birim enable: $b";; esac
done

surecler="$(pgrep -af "$SUREC_DESENI" 2>/dev/null | grep -v -e 'v30_onkontrol' -e 'pgrep' || true)"
if [ -n "$surecler" ]; then
  risk=1; echo "RISK eşleşen süreçler:"; echo "$surecler" | sed 's/^/  /'
else
  echo "SUREC yok"
fi

for k in $KILITLER; do
  f="$KOK/.nexora-$k.tekil.lock"
  [ -e "$f" ] || { echo "KILIT $k dosya_yok"; continue; }
  flock -n -E 75 "$f" true; kod=$?
  case "$kod" in
    0) echo "KILIT $k serbest";;
    75) risk=1; echo "  RISK kilit tutuluyor: $f";;
    *) risk=1; echo "  RISK kilit denetlenemedi (kod $kod): $f";;
  esac
done

if [ "$risk" -ne 0 ]; then echo "ONKONTROL: IKINCI_ORNEK_RISKI"; exit 3; fi
echo "ONKONTROL: TEMIZ"
