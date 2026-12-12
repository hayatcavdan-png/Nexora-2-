# V32 ortak tanımlar — diğer betiklerce `source` edilir. Tek başına çalıştırılmaz.
# Varsayılan KURU ÇALIŞMA: durum değiştiren her komut yalnız yazdırılır; uygulamak için betiğe --uygula verilir.
# Hiçbir V32 betiği servis BAŞLATMAZ veya ENABLE ETMEZ (başlatma ayrı, elle ve onaylı adımdır).
set -u
KOK="${NEXORA_KOK:-/opt/nexora/backend}"
ROBOT_DIZIN="${NEXORA_ROBOT_DIZIN:-/var/lib/nexora-robot}"
SYSTEMD_DIZIN="${NEXORA_SYSTEMD_DIZIN:-/etc/systemd/system}"
YEDEK_KOK="${NEXORA_YEDEK_KOK:-/var/backups/nexora}"
ENV_DOSYASI="${NEXORA_ENV_DOSYASI:-/etc/nexora.env}"
PROXY_UID="${NEXORA_PROXY_UID:-997}"
SUNUCU_KULLANICI="${NEXORA_SUNUCU_KULLANICI:-nexora}"
BIRIMLER="nexora-sunucu.service nexora-scalp.service nexora-hl.service nexora-robot-proxy.timer nexora-robot-proxy.service"
ISARET="$ROBOT_DIZIN/AKTIF_SUNUCU"          # tek aktif sunucu işareti: "<DURUM> <makine> <utc>"
BURASI_DIZIN="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UYGULA=0
for a in "$@"; do [ "$a" = "--uygula" ] && UYGULA=1; done

calistir() {                                 # durum değiştiren komut: kuru çalışmada yalnız yazdırılır
  echo "+ $*"
  if [ "$UYGULA" -eq 1 ]; then "$@" || { echo "HATA: komut başarısız: $*" >&2; exit 4; }; fi
}
dene() {                                     # birim yoksa/zaten durmuşsa bile sürmesi gereken adım: hata UYARI olur,
  echo "+ $*"                                # sonuç sonradan durum doğrulamasıyla (birim_kapali) kanıtlanır
  if [ "$UYGULA" -eq 1 ]; then "$@" || echo "UYARI: komut başarısız (sürdürülüyor): $*" >&2; fi
}
birim_kapali() {                             # çalışmıyor ve enable değil mi? (mask başarısız olsa bile asıl güvence bu)
  local a e
  a="$(systemctl is-active "$1" 2>/dev/null)"; e="$(systemctl is-enabled "$1" 2>/dev/null)"
  case "$a" in active|activating|reloading|deactivating) return 1;; esac
  case "$e" in enabled|enabled-runtime|linked|linked-runtime) return 1;; esac
  return 0
}
denetim_karari() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("karar",""))' "$1" 2>/dev/null; }
dur() { echo "DUR: $*" >&2; exit "${2:-3}"; }
makine() { hostname -s 2>/dev/null || uname -n; }
utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }
onkontrol_temiz() {                          # ikinci örnek riski (3) veya araç eksikliği (2) varsa hiçbir adım uygulanmaz;
  bash "$BURASI_DIZIN/00_onkontrol.sh"; local k=$?   # 5 (SOZLESME_EKSIK) yedek/dağıtımı engellemez, başlatmayı engeller
  case "$k" in 0|5) ;; *) dur "ön kontrol: ikinci örnek riski veya araç eksik (kod $k)";; esac
}
[ "$UYGULA" -eq 1 ] && echo "MOD: UYGULA" || echo "MOD: KURU ÇALIŞMA (değişiklik yok; uygulamak için --uygula)"
