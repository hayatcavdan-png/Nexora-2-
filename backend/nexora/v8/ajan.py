"""Yerel hafif ajan (LangGraph / LLM YOK): graphlib ile adım grafiği + SQLite kontrol noktası, yeniden deneme ve yeniden başlatma.

  - Her adım saf bir Python fonksiyonudur: f(baglam) → JSON'a yazılabilir sonuç. Bağımlılıklar graphlib.TopologicalSorter ile.
  - Tamamlanan adımın sonucu ve girdi özeti (hash) SQLite'a atomik yazılır; süreç ölse de yeniden başlatınca tamamlanan adımlar
    TEKRAR ÇALIŞMAZ (girdi değişmediyse), kalan adımlardan devam edilir.
  - Hata: adım `en_cok_deneme` kez denenir; sonra 'hata' kalır, bağımlıları çalışmaz (sessiz geçiş yok).
  - Kontrol noktası anahtarı = bağımlı sonuçlar + girdi + adım KOD hash'i + KONFİG hash'i: kod ya da konfig değişince adım yeniden
    çalışır. Her deneme `ajan_gunluk` tablosuna (başlangıç, bitiş, pid, kod/konfig hash, hata) eklenir.
  - Ağ, emir, üretim veritabanı yazımı yoktur: ajan yalnız verilen adımları çalıştırır.
"""
import graphlib, hashlib, inspect, json, os, sqlite3, time

SEMA = """CREATE TABLE IF NOT EXISTS ajan_adim(is_ TEXT, adim TEXT, durum TEXT, deneme INTEGER DEFAULT 0, girdi TEXT, sonuc TEXT,
  hata TEXT, ts REAL, PRIMARY KEY(is_, adim));
CREATE TABLE IF NOT EXISTS ajan_gunluk(id INTEGER PRIMARY KEY AUTOINCREMENT, is_ TEXT, adim TEXT, deneme INTEGER, durum TEXT,
  baslangic REAL, bitis REAL, pid INTEGER, kod TEXT, konfig TEXT, girdi TEXT, hata TEXT);"""


def kod_hash(f):
    """Adım fonksiyonunun kaynak kodu hash'i (kod değişirse kontrol noktası geçersiz → adım yeniden çalışır)."""
    try:
        return hashlib.sha256(inspect.getsource(f).encode()).hexdigest()[:16]
    except (OSError, TypeError):
        return hashlib.sha256(repr(getattr(f, "__qualname__", f)).encode()).hexdigest()[:16]


def _hash(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


class Ajan:
    def __init__(self, yol, is_adi, saat=time.time):
        self.db = sqlite3.connect(yol); self.db.row_factory = sqlite3.Row; self.db.executescript(SEMA)
        self.is_, self.saat = is_adi, saat

    def durum(self):
        return {r["adim"]: dict(r) for r in self.db.execute("SELECT * FROM ajan_adim WHERE is_=?", (self.is_,))}

    def calistir(self, adimlar, baglam=None, en_cok_deneme=2):
        """adimlar: {ad: (fonksiyon, [bağımlılıklar])}. Dönüş: dict(tamam, hata, atlandi, calisan)."""
        baglam = dict(baglam or {}); calisan = []; hata = []; atlandi = []
        ts = graphlib.TopologicalSorter({a: set(b) for a, (_, b) in adimlar.items()})
        onceki = self.durum()
        for ad in ts.static_order():
            f, bag = adimlar[ad]
            if any(b in hata or b in atlandi for b in bag): atlandi.append(ad); continue
            kod, konfig = kod_hash(f), _hash(baglam.get("_konfig"))
            girdi = _hash({b: baglam.get(b) for b in bag} | {"_": baglam.get("_girdi"), "_kod": kod, "_konfig": konfig})
            o = onceki.get(ad)
            if o and o["durum"] == "tamam" and o["girdi"] == girdi:          # kontrol noktası: tekrar çalışmaz
                baglam[ad] = json.loads(o["sonuc"]); continue
            deneme = (o["deneme"] if o and o["girdi"] == girdi else 0)
            while True:
                deneme += 1; bas = self.saat()
                try:
                    sonuc = f(baglam); json.dumps(sonuc)
                except Exception as e:
                    h = f"{type(e).__name__}: {str(e)[:200]}"
                    self._yaz(ad, "hata", deneme, girdi, None, h); self._gunluk(ad, deneme, "hata", bas, kod, konfig, girdi, h)
                    if deneme >= en_cok_deneme: hata.append(ad); break
                    continue
                self._yaz(ad, "tamam", deneme, girdi, sonuc, None); self._gunluk(ad, deneme, "tamam", bas, kod, konfig, girdi, None)
                baglam[ad] = sonuc; calisan.append(ad); break
        return dict(tamam=[a for a, r in self.durum().items() if r["durum"] == "tamam"], hata=hata, atlandi=atlandi, calisan=calisan)

    def _gunluk(self, ad, deneme, durum, bas, kod, konfig, girdi, hata):
        """Gerçek iş günlüğü: her deneme ayrı satır (yalnız eklenir)."""
        with self.db:
            self.db.execute("INSERT INTO ajan_gunluk(is_, adim, deneme, durum, baslangic, bitis, pid, kod, konfig, girdi, hata) "
                            "VALUES(?,?,?,?,?,?,?,?,?,?,?)", (self.is_, ad, deneme, durum, bas, self.saat(), os.getpid(), kod, konfig, girdi, hata))

    def gunluk(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM ajan_gunluk WHERE is_=? ORDER BY id", (self.is_,))]

    def _yaz(self, ad, durum, deneme, girdi, sonuc, hata):
        with self.db:                                                     # atomik: yarım kalan adım 'tamam' görünmez
            self.db.execute("INSERT OR REPLACE INTO ajan_adim VALUES(?,?,?,?,?,?,?,?)",
                            (self.is_, ad, durum, deneme, girdi, None if sonuc is None else json.dumps(sonuc, ensure_ascii=False),
                             hata, self.saat()))
