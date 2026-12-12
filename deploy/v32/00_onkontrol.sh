#!/usr/bin/env bash
# V32 ÖN KONTROL — SALT OKUNUR: hiçbir servisi başlatmaz/durdurmaz, hiçbir dosya yazmaz.
# Çıkış: 0 TEMIZ | 3 IKINCI_ORNEK_RISKI (hiçbir adım uygulanmaz) | 5 SOZLESME_EKSIK (yedek/dağıtım
#        yapılabilir — 02_dagit eksikleri giderir — ama servis BAŞLATILAMAZ) | 2 araç eksik.
# Süreç deseni geniştir (editör/tail de eşleşebilir): yanlış pozitif = başlatma YAPILMAZ (fail-closed).
source "$(dirname "${BASH_SOURCE[0]}")/ortak.sh"
risk=0; r() { risk=1; echo "  RISK $*"; }
eksik=0; s() { eksik=1; echo "  SOZLESME_EKSIK $*"; }
for arac in systemctl pgrep flock stat journalctl id; do
  command -v "$arac" >/dev/null 2>&1 || { echo "ARAC_EKSIK $arac"; exit 2; }
done
echo "DONDURMA_ZAMANI 2026-12-11T20:11:19Z  SIMDI $(utc)  MAKINE $(makine)"

for b in $BIRIMLER; do                                     # 1) birimler: çalışmıyor ve enable değil
  a="$(systemctl is-active "$b" 2>/dev/null)"; a="${a:-unknown}"
  e="$(systemctl is-enabled "$b" 2>/dev/null)"; e="${e:-unknown}"
  echo "BIRIM $b active=$a enabled=$e"
  case "$a" in
    inactive|failed) ;;
    active|activating|reloading|deactivating) r "birim çalışıyor: $b";;
    *) r "birim durumu doğrulanamadı ($a): $b";;
  esac
  case "$e" in enabled|enabled-runtime|linked|linked-runtime) r "birim enable: $b";; esac
done

surecler="$(pgrep -af '(python[0-9.]*|flock) .*(scalp_takip|hl_takip|server|nexora_robot_worker)\.py' 2>/dev/null \
     | awk -v a="$$" -v b="$PPID" '$1 != a && $1 != b' || true)"   # 2) elle başlatılmış süreçler (kendi/çağıran hariç)
if [ -n "$surecler" ]; then r "eşleşen süreçler:"; echo "$surecler" | sed 's/^/    /'; else echo "SUREC yok"; fi

for k in "$KOK/.nexora-sunucu.tekil.lock" "$KOK/.nexora-scalp.tekil.lock" "$KOK/.nexora-hl.tekil.lock" \
         "$ROBOT_DIZIN/.nexora-robot-proxy.tekil.lock"; do  # 3) tekil kilitler
  [ -e "$k" ] || { echo "KILIT $(basename "$k") dosya_yok"; continue; }
  flock -n -E 75 "$k" true; kod=$?
  case "$kod" in
    0) echo "KILIT $(basename "$k") serbest";;
    75) r "kilit tutuluyor: $k";;
    *) r "kilit denetlenemedi (kod $kod): $k";;
  esac
done

if [ -e "$ISARET" ]; then                                  # 4) tek aktif sunucu işareti (DB ile taşınır)
  read -r durum sahip zaman < "$ISARET" || true
  echo "ISARET ${durum:-?} ${sahip:-?} ${zaman:-?}"
  if [ "${durum:-}" = "AKTIF" ] && [ "${sahip:-}" != "$(makine)" ]; then
    r "robot DB'si başka makinede AKTIF işaretli (${sahip:-?}): önce o makinede 03_eski_sunucu_kapat.sh"
  fi
else
  echo "ISARET yok (ilk kurulum)"
fi

DB="$ROBOT_DIZIN/robot.sqlite3"                            # 5) robot DB erişim sözleşmesi
if [ -e "$DB" ]; then
  sahip_uid="$(stat -c %u "$DB")"; mod="$(stat -c %a "$DB")"
  echo "DB sahip_uid=$sahip_uid mod=$mod"
  [ "$sahip_uid" = "$PROXY_UID" ] || s "robot DB sahibi $sahip_uid ≠ proxy uid $PROXY_UID"
  su_uid="$(id -u "$SUNUCU_KULLANICI" 2>/dev/null || echo yok)"
  [ "$su_uid" = "$sahip_uid" ] || \
    s "sunucu kullanıcısı ($SUNUCU_KULLANICI uid=$su_uid) DB'yi okuyamaz (proxy UMask=0077, sahip $sahip_uid): /nexora-robot 503"
else
  s "robot DB yok: $DB"
fi

rwp="$(systemctl show -p ReadWritePaths --value nexora-sunucu.service 2>/dev/null || true)"   # 6) sunucu yazma yolu
case " $rwp " in
  *" $ROBOT_DIZIN "*) echo "SUNUCU_RWP robot dizini yazılabilir";;
  *) s "nexora-sunucu ReadWritePaths robot dizinini içermiyor (${rwp:-boş}): başlat/durdur DB'ye yazamaz";;
esac

if [ -r "$ENV_DOSYASI" ] && grep -q '^NEXORA_BBO_OBSERVE=1$' "$ENV_DOSYASI"; then   # 7) gözlem kaynağı (değer basılmaz)
  echo "GOZLEM NEXORA_BBO_OBSERVE=1"
else
  s "NEXORA_BBO_OBSERVE=1 yok ($ENV_DOSYASI): nexora-scalp gözlem üretmez, robot hiç taze olmaz"
fi
j="$(journalctl -q -n 0 --grep=NEXORA_OBSERVATION -u nexora-scalp 2>&1)"; jk=$?
if [ "$jk" -eq 0 ] || { [ "$jk" -eq 1 ] && [ -z "$j" ]; }; then echo "JOURNAL --grep destekli"
else s "journalctl --grep kullanılamıyor (kod $jk): işçi her turda JOURNAL_ERROR"; fi

if [ "$risk" -ne 0 ]; then echo "ONKONTROL: IKINCI_ORNEK_RISKI"; exit 3; fi
if [ "$eksik" -ne 0 ]; then echo "ONKONTROL: SOZLESME_EKSIK (başlatma YOK)"; exit 5; fi
echo "ONKONTROL: TEMIZ"
