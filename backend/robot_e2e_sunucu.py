"""V22-12: izole APK–API–motor uçtan uca test sunucusu (YALNIZ test/geliştirme).

Gerçek server.py işleyicisini (H) geçici dizinde, 127.0.0.1'de, rastgele portta ve kontrol zinciri AÇIK çalıştırır.
Üretim veritabanına/servisine dokunmaz: tüm DB'ler geçici dizindedir. Motor: GelistirmeMotoru (sentetik, emir yolu yok).
Anahtar argüman/ortamdan gelir (NEXORA_E2E_KEY) ve hiçbir yere yazılmaz. Çıktı: tek satır "PORT <n>".
Kullanım: NEXORA_E2E_KEY=... python3 robot_e2e_sunucu.py
"""
import os
import sys
import tempfile
import threading

BURASI = os.path.dirname(os.path.abspath(__file__))


def kur(anahtar: str, kok: str, model_hash: str = "dev-synthetic-model"):
    os.environ.update({"NEXORA_API_KEY": anahtar, "NEXORA_DB": os.path.join(kok, "paper.db"),
                       "NEXORA_KONTROL_ZINCIRI": "1", "NEXORA_CLAUDE_DB": os.path.join(kok, "claude.sqlite3"),
                       "NEXORA_GELISTIRME_MODEL_HASH": model_hash, "NEXORA_HOST": "127.0.0.1",
                       "NEXORA_ROBOT_MOTOR": "gelistirme", "NEXORA_ORTAM": "gelistirme"})   # V23: sentetik motor açık izinle
    os.environ.pop("API_ANAHTARI_KAPALI", None)
    if BURASI not in sys.path:
        sys.path.insert(0, BURASI)
    os.chdir(kok)                                     # göreli yollu yardımcı DB'ler de geçici dizine düşer
    sys.modules.pop("server", None)
    import server                                     # noqa: E402
    from http.server import ThreadingHTTPServer       # noqa: E402
    return ThreadingHTTPServer(("127.0.0.1", 0), server.H)


if __name__ == "__main__":
    anahtar = os.environ.get("NEXORA_E2E_KEY", "")
    if len(anahtar) < 16:
        raise SystemExit("NEXORA_E2E_KEY en az 16 karakter olmalı")
    srv = kur(anahtar, tempfile.mkdtemp(prefix="nexora_e2e_"))
    print(f"PORT {srv.server_address[1]}", flush=True)
    threading.Thread(target=lambda: (sys.stdin.read(), srv.shutdown()), daemon=True).start()   # stdin kapanınca dur
    srv.serve_forever()
