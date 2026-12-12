#!/usr/bin/env bash
# NEXORA V23 — fiziksel cihaz testi (kullanıcı kendi bilgisayarında, USB hata ayıklama açık telefonla çalıştırır).
#   bash deploy/v23_cihaz_testi.sh <apk> [beklenen_sha256] [SUNUCU_TS_IP]
# Yaptığı: APK özeti ve imza kontrolü, kurulum (-r: veriler korunur), sürüm/allowBackup/debuggable kontrolü,
#          açılış + 45 sn çökme (FATAL/ANR) taraması, telefondan sunucunun 8000 portuna TCP erişimi.
# YAPMADIĞI: robot başlat/durdur, emir, ayar değişikliği. Robot akışları CIHAZ_TEST_LISTESI.md'deki elle adımlardır
#            ve yalnız kullanıcı onayıyla, PAPER modda yapılır.
set -uo pipefail
APK="${1:?kullanım: $0 <apk> [beklenen_sha256] [SUNUCU_TS_IP]}"; BEKLENEN="${2:-}"; HOST="${3:-${SUNUCU_TS_IP:-}}"
PAKET=com.nexora.app; PORT="${NEXORA_PORT:-8000}"; GECTI=0; KALDI=0
ok()   { echo "GEÇTİ  $*"; GECTI=$((GECTI+1)); }
hata() { echo "KALDI  $*"; KALDI=$((KALDI+1)); }
command -v adb >/dev/null || { echo "adb yok (Android platform-tools kurun)"; exit 2; }
[ "$(adb get-state 2>/dev/null)" = "device" ] || { echo "Bağlı/izinli cihaz yok: adb devices"; exit 2; }
echo "Cihaz: $(adb shell getprop ro.product.model | tr -d '\r') · Android $(adb shell getprop ro.build.version.release | tr -d '\r')"

SHA="$(sha256sum "$APK" | cut -d' ' -f1)"; echo "APK sha256: $SHA"
if [ -n "$BEKLENEN" ]; then [ "$SHA" = "$BEKLENEN" ] && ok "APK özeti beklenenle aynı" || hata "APK özeti FARKLI"; fi
if command -v apksigner >/dev/null; then
  CERT="$(apksigner verify --print-certs "$APK" 2>&1)"; echo "$CERT" | grep -E "Signer #1 certificate (DN|SHA-256)"
  # depodaki herkese açık test anahtarının (android/nexora-debug.keystore) SHA-256 parmak izi
  DEBUG_SHA=33aed552e87f6e4cf327f7a58e3da4bca685e062c1d1fe0ccd4065e78d3f8682
  IMZA_SHA="$(echo "$CERT" | grep -m1 "Signer #1 certificate SHA-256" | awk '{print $NF}' | tr -d ':' | tr 'A-F' 'a-f')"
  if [ -z "$IMZA_SHA" ]; then hata "imza okunamadı"
  elif [ "$IMZA_SHA" = "$DEBUG_SHA" ] || echo "$CERT" | grep -q "CN=Android Debug"; then hata "APK herkese açık TEST anahtarıyla imzalı (dağıtım için uygun değil)"
  else ok "APK test anahtarıyla imzalı değil"; fi
else echo "apksigner yok: imza kontrolü atlandı (ATLANDI, geçti sayılmaz)"; fi

ONCEKI="$(adb shell dumpsys package $PAKET 2>/dev/null | grep -m1 versionCode | tr -d '\r' | sed 's/^ *//')"
echo "Önceki kurulu: ${ONCEKI:-yok}"
if adb install -r "$APK" 2>&1 | tee /dev/stderr | grep -q Success; then ok "kurulum (-r, veriler korunarak)"
else hata "kurulum başarısız (imza uyuşmazlığında KALDIRMAYIN: veriler silinir; doğru anahtarla imzalı APK kullanın)"; fi
BILGI="$(adb shell dumpsys package $PAKET | tr -d '\r')"
echo "$BILGI" | grep -m1 -E "versionCode=" | sed 's/^ */Kurulu: /'
BAYRAK="$(echo "$BILGI" | grep -m1 -E "pkgFlags=\[")"
if [ -z "$BAYRAK" ]; then hata "pkgFlags satırı okunamadı (debuggable/allowBackup DOĞRULANMADI)"
else
  echo "$BAYRAK" | grep -q DEBUGGABLE && hata "uygulama DEBUGGABLE" || ok "debuggable değil"
  echo "$BAYRAK" | grep -q ALLOW_BACKUP && hata "ALLOW_BACKUP açık" || ok "allowBackup kapalı"
fi

adb logcat -c
adb shell monkey -p $PAKET -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1
echo "Uygulama açıldı; 45 sn izleniyor (ekranlar arasında gezinin, robot düğmelerine BASMAYIN)..."; sleep 45
CRASH="$(adb logcat -d -b crash,main 2>/dev/null | grep -E "FATAL EXCEPTION|ANR in $PAKET|Process: $PAKET" | head -5)"
[ -z "$CRASH" ] && ok "45 sn içinde çökme/ANR yok" || { hata "çökme/ANR bulundu"; echo "$CRASH"; }
adb shell pidof $PAKET >/dev/null 2>&1 && ok "süreç ayakta" || hata "süreç ayakta değil"

if [ -n "$HOST" ]; then
  if adb shell "toybox nc -z -w 5 $HOST $PORT" >/dev/null 2>&1; then ok "telefon → sunucu:$PORT TCP erişimi (Tailscale)"
  else hata "telefon → sunucu:$PORT erişilemiyor (telefonda Tailscale açık mı? deploy/v23_salt_okunur_teshis.sh çalıştırın)"; fi
else echo "SUNUCU_TS_IP verilmedi: ağ erişimi ATLANDI"; fi
echo; echo "SONUÇ: $GECTI geçti, $KALDI kaldı"; [ "$KALDI" -eq 0 ]
