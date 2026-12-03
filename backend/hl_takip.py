"""Hyperliquid gölge takip servisi (nexora-hl). SALT OKUNUR: işlem yok, anahtar yok, yalnızca herkese açık info API.
  python3 hl_takip.py            # servis döngüsü
  python3 hl_takip.py kesif      # DNA taraması + kadro + takip listesi (hl_cuzdanlar.txt) şimdi; özet yazdırır
  python3 hl_takip.py dna W      # tek trader'ın DNA'sı
  python3 hl_takip.py kadro      # kadro ve gölge yarış
  python3 hl_takip.py sosyal     # sosyal nabız ve katkı raporu
  python3 hl_takip.py rapor      # ölçüm raporu
  python3 hl_takip.py paper      # PAPER kopya hesabı (HL_PAPER=0 ile kapanır; gerçek işlem YOK)
  python3 hl_takip.py adaylar    # elle kopyaya alınabilecek 'kopyalanabilir' trader'lar (6.0.1)
  python3 hl_takip.py kopyaya-al CUZDAN|hepsi     # yönetici onayı: gölge yarış beklenmeden PAPER kopyaya al
  python3 hl_takip.py kopyadan-cikar CUZDAN       # kopyadan deneniyor'a döndür

5.37 (01.12.2026): liste günde bir kez Trader DNA'ya göre yenilenir (liderlik tablosundan geniş aday havuzu → DNA → kadro).
DNA taraması ve sosyal nabız ARKA PLANDA çalışır (ölçüm döngüsünü bekletmez); kadro saatte bir güncellenir.
Listeden çıkan cüzdanın açık ölçümleri kapanana kadar izlenmeye devam eder."""
import os, sqlite3, sys, threading, time

from nexora import hl, hl_dna, hl_kadro, hl_paper, sosyal

TUR_SN = int(os.getenv("HL_TUR_SN", "75"))
LISTE = "hl_cuzdanlar.txt"
DB = os.getenv("HL_DB", "nexora_hl.db")
CUZDAN = int(os.getenv("HL_CUZDAN", "40"))
DNA_GUNLUK = int(os.getenv("HL_DNA_GUNLUK", "150"))
SOSYAL_COIN = int(os.getenv("HL_SOSYAL_COIN", "6"))           # bir turda en fazla bu kadar coin (günlük sınır ayrıca)


def _db(yol=DB):
    db = sqlite3.connect(yol, timeout=30); db.row_factory = sqlite3.Row
    return db


def kesif(ist=None, db_yol=DB, now=None, limit=DNA_GUNLUK):
    """Aday havuzu → DNA (en fazla `limit` yeni analiz) → kadro → takip listesi. DNA yoksa eski liderlik seçimine düşer."""
    ist = ist or hl.Istemci(); now = now or time.time()
    lider = ist.lider()
    db = _db(db_yol)
    try:
        hl_kadro.kur(db)
        oncelik = list(hl_kadro.durumlar(db)) + hl.liste_oku(LISTE)      # takiptekiler önce yeniden analiz edilir
        n = hl_dna.Dna(db, ist).tara(oncelik + hl.aday_havuzu(lider), limit=limit, now=now)
        k = hl_kadro.guncelle(db, now)
        sec = hl_kadro.secim(db, CUZDAN) or hl.sec(lider, n=CUZDAN)
    finally:
        db.close()
    if sec: hl.liste_yaz(sec, LISTE)
    return dict(analiz=n, secilen=sec, kadro=k)


def sosyal_coinler(db, now, n=SOSYAL_COIN):
    """Sosyal nabzı yenilenecek coin'ler: açık ölçümler ve paper pozisyonları önce, sonra son 24 saatte en çok açılanlar."""
    acik = [r[0] for r in db.execute("SELECT coin FROM hl_sinyal WHERE durum='acik' GROUP BY coin ORDER BY COUNT(*) DESC")]
    try: pp = [r[0] for r in db.execute("SELECT coin FROM hlp_poz WHERE durum='acik'")]
    except sqlite3.OperationalError: pp = []
    son = [r[0] for r in db.execute("SELECT coin FROM hl_sinyal WHERE giris_ts >= ? GROUP BY coin ORDER BY COUNT(*) DESC",
                                    (now - 86400,))]
    return list(dict.fromkeys(pp + acik + son))[:n]


class Arkaplan:
    """Tek seferde tek iş: uzun süren DNA/sosyal turları ayrı iş parçacığında, kendi veritabanı bağlantısıyla."""
    def __init__(self):
        self.is_ = None

    def calisiyor(self):
        return self.is_ is not None and self.is_.is_alive()

    def baslat(self, ad, fn):
        if self.calisiyor(): return False
        def sar():
            try: print(f"{ad}: {fn()}", flush=True)
            except Exception as e: print(f"{ad} hatası: {type(e).__name__}: {str(e)[:120]}", flush=True)
        self.is_ = threading.Thread(target=sar, daemon=True, name=ad); self.is_.start()
        return True


def _sosyal_turu():
    db = _db()
    try:
        now = time.time()
        return sosyal.yenile(db, sosyal_coinler(db, now), now)
    finally:
        db.close()


def main(argv):
    if argv[:1] == ["kesif"]:
        r = kesif(); print(f"{r['analiz']} trader analiz edildi; kadro {r['kadro']['sayim']}; {len(r['secilen'])} takipte -> {LISTE}")
        for w in r["secilen"]: print(" ", w)
        return
    if argv[:1] == ["dna"] and len(argv) > 1:
        db = _db(); r = hl_dna.Dna(db).analiz_et(argv[1]); db.close(); print(r); return
    if argv[:1] == ["kadro"]:
        db = _db(); hl_kadro.kur(db); l = hl_kadro.lab(db); db.close()
        print(f"analiz {l['analiz']} · kopyalanabilir {l['kopyalanabilir']} · kopya {l['kopya']} · deneniyor {l['deneniyor']} · elendi {l['elendi']}")
        for y in l["yaris"]: print(f"  {y['wallet'][:10]} {str(y['durum'] or '-'):<10} n={y['n']:<3} %{y['getiri_pct']:+.2f} düşüş %{y['dusus_pct']}")
        return
    if argv[:1] == ["sosyal"]:
        db = _db(); sosyal.kur(db); e = sosyal.ekran(db); db.close()
        for c in e["coinler"]: print(f"  {c['coin']:<8} {c['duygu']:+d} {c['ozet']}")
        print(f"katkı: {e['katki']}"); return
    if argv[:1] == ["rapor"]:
        print("\n".join(hl.satirlar(hl.rapor(DB)))); return
    if argv[:1] == ["adaylar"]:
        db = _db(); a = hl_kadro.adaylar(db); db.close()
        for x in a["adaylar"]:
            print(f"  {x['wallet']}  DNA {x['puan']}  {str(x['durum'] or '-'):<10} gölge n={x['golge_islem']} %{x['golge_getiri_pct']:+.2f} "
                  f"düşüş %{x['golge_dusus_pct']}  {'ALINABİLİR' if x['kopyalanabilir'] else ''}")
        return
    if argv[:1] in (["kopyaya-al"], ["kopyadan-cikar"]) and len(argv) > 1:
        db = _db()
        try:
            r = hl_kadro.elle_hepsi(db) if argv[0] == "kopyaya-al" and argv[1] == "hepsi" else [hl_kadro.elle_ata(db, argv[1], argv[0] == "kopyaya-al")]
        except ValueError as e:
            print(f"Yapılmadı: {e}"); return
        finally:
            db.close()
        for x in r: print(f"  {x['wallet']}: {x['eski']} → {x['yeni']} ({x['neden']})")
        if not r: print("Kopyaya alınabilecek trader yok.")
        return
    if argv[:1] == ["paper"]:
        print("\n".join(hl_paper.satirlar(hl_paper.ozet(DB)))); return
    o = hl.Olcer(DB); son_kesif = son_kadro = son_sosyal = son_yaz = 0
    p = hl_paper.HlPaper(o.db) if hl_paper.acik_mi() else None
    dna_is, sosyal_is = Arkaplan(), Arkaplan()
    print("Hyperliquid gölge takip başladı (PAPER ölçüm, işlem yok)", flush=True)
    while True:
        now = time.time()
        if now - son_kesif > 86400 or not hl.liste_oku(LISTE):
            if dna_is.baslat("DNA keşfi", lambda: {k: (v if k != "secilen" else len(v)) for k, v in kesif().items()}):
                son_kesif = now
        if now - son_kadro > 3600:
            try:
                k = hl_kadro.guncelle(o.db, now)
                for w, eski, yeni, neden in k["degisen"]: print(f"Kadro: {w[:10]} {eski} → {yeni} ({neden})", flush=True)
            except Exception as e:
                print(f"Kadro hatası: {type(e).__name__}: {str(e)[:100]}", flush=True)
            son_kadro = now
        if now - son_sosyal > 3600 and sosyal.acik():
            if sosyal_is.baslat("Sosyal nabız", _sosyal_turu): son_sosyal = now
        acik = [r[0] for r in o.db.execute("SELECT DISTINCT wallet FROM hl_sinyal WHERE durum='acik'")]
        cuz = list(dict.fromkeys(hl.liste_oku(LISTE) + acik))
        try:
            r = o.tur(cuz)
            if p is not None:
                try:
                    pr = p.adim(o.son_ortalar)
                    if pr.get("acilan") or pr.get("kapanan") or pr.get("tasfiye"):
                        print(f"PAPER kopya: açılan {pr['acilan']}, kapanan {pr['kapanan']}, tasfiye {pr['tasfiye']}, varlık {pr['varlik']} $", flush=True)
                except Exception as e:
                    print(f"PAPER kopya hatası: {type(e).__name__}: {str(e)[:100]}", flush=True)
            if now - son_yaz > 1800 or r["acilan"] or r["kapanan"]:
                print(f"{time.strftime('%H:%M')} {len(cuz)} cüzdan: açılan {r['acilan']}, kapanan {r['kapanan']}, hata {r['hata']}", flush=True)
                son_yaz = now
        except Exception as e:
            print(f"Tur hatası: {type(e).__name__}: {str(e)[:100]}", flush=True)
        time.sleep(max(5, TUR_SN - (time.time() - now)))


if __name__ == "__main__":
    main(sys.argv[1:])
