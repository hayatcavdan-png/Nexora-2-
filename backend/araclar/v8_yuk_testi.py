"""Madde 9: 27 profil yük testi + kaynak raporu (SENTETİK fixture; sunucu ölçümü DEĞİLDİR).

İki bölüm:
  1. egitim: `v8_egitim.py --fixture --hepsi` ayrı alt süreçte, RLIMIT_AS ile sınırlı bellekte (27 profil, ortak bar önbelleği,
     sınırlı deneme) → süre, en yüksek RSS, önbellek isabeti, aktivasyon izni (beklenen 0).
  2. yazma: 27 üretici iş parçacığı gölge tahmini satırlarını tek SQLite dosyasına `YazmaKuyrugu` ile yazar; aynı anda başka bir
     bağlantı dosyayı aralıklarla kilitler → geri basınç / kilit tekrarı sayıları, satır kaybı (beklenen 0).
Kullanım (backend klasöründen): NEXORA_RUNTIME=dev python3 araclar/v8_yuk_testi.py --cikti /tmp/yuk --bellek-mb 1024
"""
import argparse, json, os, platform, resource, sqlite3, subprocess, sys, tempfile, threading, time

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)


def _sinirla(mb):
    def f():
        lim = mb * 1024 * 1024; resource.setrlimit(resource.RLIMIT_AS, (lim, resource.getrlimit(resource.RLIMIT_AS)[1]))
    return f


def egitim_yuku(cikti, bellek_mb, deneme):
    bas = time.time()
    p = subprocess.run([sys.executable, os.path.join(KOK, "v8_egitim.py"), "--fixture", "--hepsi", "--deneme", str(deneme),
                        "--ablasyon-yok", "--motor", "yerel", "--bellek-mb", "0", "--cikti", cikti],
                       cwd=KOK, env=dict(os.environ, NEXORA_RUNTIME="test", PYTHONDONTWRITEBYTECODE="1"),
                       preexec_fn=_sinirla(bellek_mb), capture_output=True, text=True, timeout=3600)
    oz = {}
    try:
        with open(os.path.join(cikti, "ozet.json"), encoding="utf-8") as f: oz = json.load(f)
    except (OSError, ValueError):
        pass
    pr = oz.get("profiller") or []
    return dict(cikis_kodu=p.returncode, sure_sn=round(time.time() - bas, 2), profil=len(pr),
                tamam=sum(1 for x in pr if x.get("durum") == "tamam"), hata=[x for x in pr if x.get("durum") != "tamam"][:5],
                maksimum_rss_kib=oz.get("maksimum_rss_kib"), bellek_siniri_mb=bellek_mb, bar_onbellek=oz.get("bar_onbellek"),
                aktivasyon_izni=sum(1 for x in pr if x.get("aktivasyon")), stderr_son=p.stderr[-400:] if p.returncode else "")


def yazma_yuku(satir_profil=2000, kuyruk=500):
    from nexora.v8 import onbellek as OB
    d = tempfile.mkdtemp(); yol = os.path.join(d, "golge.db")
    k = sqlite3.connect(yol); k.execute("PRAGMA journal_mode=WAL")
    k.execute("CREATE TABLE t(profil TEXT, karar_at REAL, p REAL, PRIMARY KEY(profil, karar_at))"); k.commit(); k.close()
    q = OB.YazmaKuyrugu(yol, "INSERT INTO t VALUES(?,?,?)", maks=kuyruk, toplu=200)
    dur = threading.Event()

    def kilitci():                                    # başka bir bağlantı yazıyormuş gibi dosyayı kısa süre kilitler
        c = sqlite3.connect(yol, isolation_level=None)
        while not dur.is_set():
            c.execute("BEGIN IMMEDIATE"); time.sleep(0.02); c.execute("COMMIT"); time.sleep(0.01)
        c.close()

    def uretici(i):
        for j in range(satir_profil):
            while not q.koy((f"P{i:02d}", float(j), 0.5), zaman_asimi=0.01): time.sleep(0.001)   # geri basınç → yavaşla, kaybetme
    bas = time.time(); kt = threading.Thread(target=kilitci); kt.start()
    ts = [threading.Thread(target=uretici, args=(i,)) for i in range(27)]
    for t in ts: t.start()
    for t in ts: t.join()
    r = q.kapat(); dur.set(); kt.join()
    n = sqlite3.connect(yol).execute("SELECT COUNT(*) FROM t").fetchone()[0]
    return dict(r, sure_sn=round(time.time() - bas, 2), uretilen=27 * satir_profil, veritabaninda=n, kayip=27 * satir_profil - n)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--cikti", required=True); a.add_argument("--bellek-mb", type=int, default=1024)
    a.add_argument("--deneme", type=int, default=3); a.add_argument("--satir", type=int, default=2000)
    a.add_argument("--yalniz-yazma", action="store_true")
    x = a.parse_args(argv)
    if os.getenv("NEXORA_RUNTIME") not in ("dev", "test"): raise SystemExit("yük testi yalnız NEXORA_RUNTIME=dev|test (üretimde çalışmaz)")
    os.makedirs(x.cikti, exist_ok=True)
    rapor = dict(kanit_turu="sentetik test (fixture) — sunucu / üretim ölçümü değildir", zaman=int(time.time()),
                 ortam=dict(python=platform.python_version(), cpu=os.cpu_count(), sistem=platform.system(), makine=platform.machine()),
                 yazma=yazma_yuku(x.satir))
    if not x.yalniz_yazma: rapor["egitim"] = egitim_yuku(os.path.join(x.cikti, "egitim"), x.bellek_mb, x.deneme)
    with open(os.path.join(x.cikti, "kaynak_raporu.json"), "w", encoding="utf-8") as f: json.dump(rapor, f, ensure_ascii=False, indent=1)
    print(json.dumps(rapor, ensure_ascii=False))
    return rapor


if __name__ == "__main__":
    r = main()
    sys.exit(0 if r["yazma"]["kayip"] == 0 and r.get("egitim", {}).get("cikis_kodu", 0) == 0 else 1)
