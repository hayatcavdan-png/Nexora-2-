"""Kapanış görevi 9: 27 profil yük testi (İZOLE; düşük RAM sınırı altında). Üretim sunucusu ölçümü DEĞİLDİR.

Kullanım: python3 v8_kapasite.py --cikti /tmp/kap [--ram-mb 1024] [--gun 10] [--butce 3]
Alt süreç RLIMIT_AS ile sınırlanır; tek işçi (sıralı), paylaşımlı veri önbelleği. Çıktı: kapasite.json (süre, en yüksek RSS,
profil başına süre, sayaçlar) + `yazma`: 27 üreticili SQLite geri basınç ölçümü (kilit altında satır kaybı). Ağ / emir / üretim DB yok."""
import argparse, json, os, resource, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _cocuk(cikti, gun, butce):
    from nexora.v8 import egitim as E, master as MS
    bas = time.time()
    s = MS.Master(cikti, dict(fixture=60 * 24 * gun, butce=butce)).calistir(E.profil_listesi())
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return dict(profil=s["profil"], sayac=s["sayac"], sure_sn=round(time.time() - bas, 1), en_yuksek_rss_kib=rss)


def yazma_yuku(satir_profil=2000, kuyruk=500):
    """27 üretici aynı SQLite dosyasına YazmaKuyrugu ile yazar; aynı anda başka bir bağlantı dosyayı aralıklarla kilitler.
    Ölçülen: geri basınç, kilit tekrarı, en çok kuyruk, satır kaybı (beklenen 0)."""
    import sqlite3, tempfile, threading
    from nexora.v8 import yazma_kuyrugu as YK
    yol = os.path.join(tempfile.mkdtemp(), "golge.db")
    k = sqlite3.connect(yol); k.execute("PRAGMA journal_mode=WAL")
    k.execute("CREATE TABLE t(profil TEXT, karar_at REAL, p REAL, PRIMARY KEY(profil, karar_at))"); k.commit(); k.close()
    q = YK.YazmaKuyrugu(yol, "INSERT INTO t VALUES(?,?,?)", maks=kuyruk, toplu=200); dur = threading.Event()

    def kilitci():
        c = sqlite3.connect(yol, isolation_level=None)
        while not dur.is_set():
            c.execute("BEGIN IMMEDIATE"); time.sleep(0.02); c.execute("COMMIT"); time.sleep(0.01)
        c.close()

    def uretici(i):
        for j in range(satir_profil):
            while not q.koy((f"P{i:02d}", float(j), 0.5), zaman_asimi=0.01): time.sleep(0.001)   # geri basınç → yavaşla
    bas = time.time(); kt = threading.Thread(target=kilitci); kt.start()
    ts = [threading.Thread(target=uretici, args=(i,)) for i in range(27)]
    for t in ts: t.start()
    for t in ts: t.join()
    r = q.kapat(); dur.set(); kt.join()
    n = sqlite3.connect(yol).execute("SELECT COUNT(*) FROM t").fetchone()[0]
    return dict(r, sure_sn=round(time.time() - bas, 2), uretilen=27 * satir_profil, veritabaninda=n, kayip=27 * satir_profil - n)


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--cikti", required=True); ap.add_argument("--ram-mb", type=int, default=1024)
    ap.add_argument("--gun", type=int, default=10); ap.add_argument("--butce", type=int, default=3); ap.add_argument("--_cocuk", action="store_true")
    a = ap.parse_args(argv)
    os.makedirs(a.cikti, exist_ok=True)
    if a._cocuk:
        print(json.dumps(_cocuk(a.cikti, a.gun, a.butce))); return 0
    lim = a.ram_mb * 1024 * 1024
    def sinirla(): resource.setrlimit(resource.RLIMIT_AS, (lim, lim))
    bas = time.time()
    p = subprocess.run([sys.executable, __file__, "--cikti", a.cikti, "--gun", str(a.gun), "--butce", str(a.butce), "--_cocuk"],
                       capture_output=True, text=True, preexec_fn=sinirla, env=dict(os.environ, OMP_NUM_THREADS="1",
                                                                                    OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1"))
    out = dict(ram_siniri_mb=a.ram_mb, isci=1, gun=a.gun, butce=a.butce, cikis_kodu=p.returncode, toplam_sn=round(time.time() - bas, 1),
               olcum_turu="izole yerel (RLIMIT_AS); üretim RSS'i değil", hata=p.stderr[-800:] if p.returncode else None)
    if p.returncode == 0: out.update(json.loads(p.stdout.strip().splitlines()[-1]))
    out["yazma"] = yazma_yuku()
    with open(os.path.join(a.cikti, "kapasite.json"), "w", encoding="utf-8") as f: json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False)); return p.returncode


if __name__ == "__main__":
    sys.exit(main())
