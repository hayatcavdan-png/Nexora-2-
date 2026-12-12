"""Scalping servisi (nexora-scalp) — 7.3 Scalping AI Master Robot. TAMAMEN PAPER: gerçek emir yok, borsa anahtarı yok, gerçek para yok.
  python3 scalp_takip.py          # servis
  python3 scalp_takip.py rapor    # karne özeti, canlı aktif/gölge durum ve 7.1 arşivi

Veri (Hyperliquid, herkese açık): tek WebSocket bağlantısı; her radar coini için `trades` (1 dk mum, taker alış/satış hacmi → CVD)
ve `bbo` (en iyi alış/satış → zaman damgalı orta fiyat: giriş ve kesin vade fiyatı; 1. kademe emir defteri dengesizliği → OBI).
REST yalnızca açılışta / yeniden bağlanınca eksik mumlar için (candleSnapshot, ISTEK_ARA_SN aralıkla; mumlar SQLite'ta önbellekte)
ve saatte bir likidite süzgeci için (metaAndAssetCtxs) kullanılır. HL REST ağırlık sınırı (IP başına dakikada 1200) nexora-hl ve
nexora-scalphavuz ile paylaşılır.

Karar: her 1 / 3 / 5 dk mum kapanışında (UTC sınırı) bütün uygun coinlerin mumu gelince (en çok KARAR_BEKLE_SN) Master karar verir.
Önceki sürüm (7.1) ARŞİVDE: yeni işlem açmaz; açık kalan işlemleri kesin vade kuralıyla (vadeden en çok 3 sn sonra okunan fiyat,
yoksa iade) sonuçlanır."""
import json, math, os, queue, socket, sqlite3, sys, threading, time
from collections import Counter, deque

from nexora import hl, scalp, scalp_master as M, scalp_robot
from nexora.scalp_motor import CoinMotor
from nexora.scalp_mum import DakikaMum
from nexora.scalp_strateji import TF_SN
from nexora.ws_scalp_safe import WSClient, WSClosed
from nexora import akis_baglanti as AB

WS = "wss://api.hyperliquid.xyz/ws"
ADAYLAR = ("BTC", "ETH", "SOL", "BNB", "XRP", "DOGE", "ADA", "AVAX", "LINK", "SUI", "TON", "TRX", "DOT", "LTC", "BCH", "APT", "NEAR", "ARB",
           "OP", "INJ")
LIKIDITE_MIN_USD = 5e6            # 24 saatlik nominal hacim
TOHUM_DK = 1100                   # EMA 200 (5 dk mum) için 1000 dk + pay
MUM_SAKLA_DK = 1200
ISTEK_ARA_SN = 8
PING_SN, NABIZ_SN, LIKIDITE_SN, SAATLIK_SN = 30, 30, 3600, 3600
KARAR_BEKLE_SN = 4
BAYAT_KARAR_SN = 12               # karar anından bu kadar sonra işlenen mumla işlem açılmaz
BBO_BAYAT_SN = 15
SESSIZ_WS_SN = 20
# G12: bağlantı modu. "eski" (varsayılan) = mevcut tek bağlantı döngüsü, davranış DEĞİŞMEZ. "tek" / "cift" = akis_baglanti yöneticisi
# (nesil, bağımsız ping/pong, abonelik onayı, sınırlı kuyruk, jitter'lı geri çekilme, coin başına kapsama; kapsama yoksa WAIT).
AKIS_MODLARI = ("eski", "tek", "cift")


def _mum_rest(ist, coin, bas, son):
    """[bas, son] (dakika başlangıçları, dahil) aralığındaki 1 dk mumlar. İşlem olmayan dakika HL'de yoksa düz mum (hacim 0) olur."""
    r = ist.info({"type": "candleSnapshot", "req": {"coin": coin, "interval": "1m", "startTime": int(bas * 1000), "endTime": int((son + 59) * 1000)}}) or []
    k = {int(m["t"]) // 1000: m for m in r}
    out, onceki = [], None
    for t in range(int(bas), int(son) + 1, 60):
        m = k.get(t)
        if m is not None:
            c = float(m["c"]); out.append((t, float(m["o"]), float(m["h"]), float(m["l"]), c, float(m["v"]), None)); onceki = c
        elif onceki is not None:
            out.append((t, onceki, onceki, onceki, onceki, 0.0, None))
    return out


class Coin:
    def __init__(self, ad, modeller, kombolar=None, havuz=None):
        self.ad = ad; self.motor = CoinMotor(ad, modeller, kombolar, havuz, canli=True); self.dmum = None; self.hazir = False; self.tampon = []
        self.dolgu_ts = None; self.son_bbo = None; self.son_mid = None; self.obi = None; self.bbo_gecmisi = deque(maxlen=256); self.getiri = deque(maxlen=240)


class Servis:
    def __init__(self, db, ist, saat=time.time, eski_db=None, bekle=time.sleep):
        self.db, self.ist, self.saat, self.bekle = db, ist, saat, bekle
        self.m = M.Master(db, saat=saat)
        modeller = {tf: self.m.model(tf) for tf in TF_SN if self.m.model(tf)}
        self.coin = {c: Coin(c, modeller, self.m.kombolar, self.m.havuz) for c in ADAYLAR}
        self.uygun = []; self.likidite = {}
        self.bekleyen = {}; self.gecikme = deque(maxlen=300); self.son_mesaj = 0.0
        self.mum_kaynak = Counter()        # G12.1: mum kaynağı etiketi (canli / onbellek / rest / rest_duz = işlemsiz dakika dolgusu)
        self.eski = scalp.Scalp(eski_db) if eski_db is not None else None
        self.robot = scalp_robot.Robot(eski_db) if eski_db is not None else None
        self._son = dict(nabiz=0.0, likidite=0.0, saatlik=saat(), ping=0.0, gosterge=0.0)
        self.arsiv_bitti = self.eski is None
        self.akis = None                      # G12: AkisYoneticisi (tek/cift modda); None = eski mod

    # ------------------------------------------------------------ likidite süzgeci
    def likidite_guncelle(self, now):
        meta, ctx = self.ist.info({"type": "metaAndAssetCtxs"})
        evren = {u["name"]: (u, ctx[i]) for i, u in enumerate(meta["universe"])}
        tablo = {}
        for c in ADAYLAR:
            if c not in evren: tablo[c] = dict(uygun=False, neden="Hyperliquid'de yok"); continue
            u, x = evren[c]
            hacim = float(x.get("dayNtlVlm") or 0)
            if u.get("isDelisted"): tablo[c] = dict(uygun=False, neden="listeden çıkarıldı", hacim=hacim)
            elif hacim < LIKIDITE_MIN_USD: tablo[c] = dict(uygun=False, neden=f"24 saat hacim {hacim / 1e6:.1f} M$ < 5 M$", hacim=hacim)
            else: tablo[c] = dict(uygun=True, hacim=hacim)
        self.likidite = tablo
        self.uygun = [c for c in ADAYLAR if tablo[c]["uygun"]]
        self.m._yaz("likidite", json.dumps(dict(ts=now, esik_usd=LIKIDITE_MIN_USD, coinler=tablo), separators=(",", ":"))); self.db.commit()
        return self.uygun

    # ------------------------------------------------------------ mum önbelleği ve tohumlama
    def _onbellek(self, coin):
        return [tuple(r) for r in self.db.execute("SELECT t, o, h, l, c, v, vb FROM sm_mum WHERE coin=? ORDER BY t DESC LIMIT ?",
                                                  (coin, TOHUM_DK)).fetchall()][::-1]

    def _mum_kaydet(self, coin, mumlar):
        self.db.executemany("INSERT OR REPLACE INTO sm_mum VALUES(?,?,?,?,?,?,?,?)", [(coin, *m) for m in mumlar])

    def tohumla(self, c, son_dk):
        """Motoru son_dk (dahil) dakikasına kadar getirir: önce önbellek, eksik kısım REST. Dönüş: eklenen mum sayısı."""
        bas = son_dk - (TOHUM_DK - 1) * 60
        if c.motor.son_t is None or c.motor.son_t < bas - 60:
            c.motor = CoinMotor(c.ad, c.motor.modeller, c.motor.kombolar, c.motor.havuz, canli=True)
            eski = [m for m in self._onbellek(c.ad) if bas <= m[0] <= son_dk]
            # önbellek kesintisizse onu kullan
            if eski and eski[0][0] == bas and all(b[0] - a[0] == 60 for a, b in zip(eski, eski[1:])):
                self.mum_kaynak["onbellek"] += len(eski)
                for m in eski:
                    c.motor.mum(m); c.getiri.append(m[4] / m[1] - 1 if m[1] else 0.0)
        sonraki = (c.motor.son_t + 60) if c.motor.son_t is not None else bas
        yeni = []
        if sonraki <= son_dk:
            yeni = _mum_rest(self.ist, c.ad, sonraki, son_dk)
            for m in yeni: self.mum_kaynak["rest_duz" if m[5] == 0.0 and m[1] == m[2] == m[3] == m[4] else "rest"] += 1
            for m in yeni:
                c.motor.mum(m); c.getiri.append(m[4] / m[1] - 1 if m[1] else 0.0)
            self._mum_kaydet(c.ad, yeni)
        return len(yeni)

    # ------------------------------------------------------------ bağlantı
    def baglandi(self, now):
        """Yeni (ya da yeniden kurulan) bağlantı: canlı mumlar bir sonraki tam dakikadan başlar; aradaki dakikalar REST ile doldurulur."""
        B = math.ceil(now / 60) * 60
        for c in self.coin.values():
            c.dmum = DakikaMum(son_t=B - 60, baslangic=B); c.hazir = False; c.tampon = []; c.dolgu_ts = B + 5
            self.m.akis_kesildi(c.ad, now)
            c.bbo_gecmisi.clear()
            c.son_bbo = c.son_mid = c.obi = None
        self.son_mesaj = now

    def abone_ol(self, ws):
        for c in self.uygun:
            ws.send_text(json.dumps({"method": "subscribe", "subscription": {"type": "trades", "coin": c}}))
            ws.send_text(json.dumps({"method": "subscribe", "subscription": {"type": "bbo", "coin": c}}))

    def dolgu(self, now):
        """Zamanı gelen coinler için boşluk doldurma (ISTEK_ARA_SN aralıkla en çok bir REST isteği)."""
        for c in self.coin.values():
            if c.ad not in self.uygun or c.hazir or c.dolgu_ts is None or now < c.dolgu_ts: continue
            B = c.dmum.baslangic
            try:
                self.tohumla(c, B - 60)
            except Exception as e:
                print(f"{c.ad} mum doldurma hatası: {type(e).__name__}", flush=True); c.dolgu_ts = now + 30; return
            if c.dmum.son_t == B - 60 and c.dmum.son_c is None:
                son = self.db.execute("SELECT c FROM sm_mum WHERE coin=? AND t=?", (c.ad, B - 60)).fetchone()
                c.dmum.son_c = son[0] if son else None
            c.hazir = True
            for m in c.tampon: self._canli_mum(c, m, now)
            c.tampon = []; self.db.commit()
            c.dolgu_ts = now + ISTEK_ARA_SN
            for d in self.coin.values():                      # sonraki coin en erken ISTEK_ARA_SN sonra
                if not d.hazir and d.dolgu_ts is not None: d.dolgu_ts = max(d.dolgu_ts, now + ISTEK_ARA_SN)
            return

    # ------------------------------------------------------------ mesajlar
    def mesaj(self, m, alinma, *, isleme=None):
        self.son_mesaj = max(self.son_mesaj, alinma)
        ch = m.get("channel")
        if ch == "trades":
            for t in m.get("data") or []:
                c = self.coin.get(t.get("coin"))
                if c is None or c.dmum is None: continue
                try:
                    ts, price, qty = t["time"] / 1000, float(t["px"]), float(t["sz"])
                except (KeyError, TypeError, ValueError, OverflowError):
                    continue
                if (not all(map(math.isfinite, (ts, price, qty))) or ts > alinma + M.SAAT_SAPMA_SN
                        or price <= 0 or qty <= 0 or t.get("side") not in ("B", "A")):
                    continue
                for mum in c.dmum.islem(ts, price, qty, t["side"] == "B"):
                    self._mum(c, mum, alinma)
        elif ch == "bbo":
            d = m.get("data") or {}
            c = self.coin.get(d.get("coin"))
            if c is None: return
            try:
                b, a = d["bbo"]
                ts = d["time"] / 1000
                bp, ap, bs, ask_size = (float(b["px"]), float(a["px"]),
                                       float(b["sz"]), float(a["sz"]))
            except (KeyError, TypeError, ValueError, OverflowError):
                return
            if not all(map(math.isfinite, (ts, alinma, bp, ap, bs, ask_size))):
                return
            if not (0 < bp <= ap and bs > 0 and ask_size > 0):
                return
            if not -M.SAAT_SAPMA_SN < alinma - ts <= BBO_BAYAT_SN:
                return
            if c.son_bbo is not None and ts <= c.son_bbo:
                return
            if self.akis is not None and self.akis.karar(c.ad) != "OK":
                return
            mid = bp + (ap - bp) / 2
            c.son_bbo, c.son_mid = ts, mid
            c.obi = (bs - ask_size) / (bs + ask_size)
            spread = (ap - bp) / mid * 10000
            c.bbo_gecmisi.append((ts, c.obi, spread))
            self.gecikme.append(alinma - ts)
            self.m.fiyat(c.ad, ts, mid, alinma=isleme if isleme is not None else alinma)

    def _mum(self, c, mum, now):
        self.mum_kaynak["canli"] += 1
        self._mum_kaydet(c.ad, [mum])
        if not c.hazir: c.tampon.append(mum); return
        self._canli_mum(c, mum, now)

    def _canli_mum(self, c, mum, now):
        c.getiri.append(mum[4] / mum[1] - 1 if mum[1] else 0.0)
        kapanis = mum[0] + 60
        quote = next((q for q in reversed(c.bbo_gecmisi) if q[0] <= kapanis), None)
        obi = quote[1] if quote and kapanis - quote[0] <= BBO_BAYAT_SN else None
        if self.akis is not None and self.akis.karar(c.ad) != "OK":
            obi = None
        for k in c.motor.mum(mum, obi=obi):
            self.bekleyen.setdefault(k.t, []).append(k)

    # ------------------------------------------------------------ sağlık
    def saat_ok(self):
        if len(self.gecikme) < 20: return True
        samples = sorted(self.gecikme.copy())
        g = samples[len(samples) // 2]
        return -M.SAAT_SAPMA_SN < g < M.SAAT_SAPMA_SN

    def veri(self, now):
        ws_ok = now - self.son_mesaj < SESSIZ_WS_SN
        out = {}
        for c in self.coin.values():
            if c.ad not in self.uygun: neden = (self.likidite.get(c.ad) or {}).get("neden", "likidite bilinmiyor")
            elif not ws_ok: neden = "fiyat akışı sessiz"
            elif self.akis is not None and self.akis.karar(c.ad) != "OK": neden = "akış kapsaması yok"
            elif not c.hazir: neden = "mum geçmişi dolduruluyor"
            elif c.son_bbo is None or now - c.son_bbo > BBO_BAYAT_SN: neden = "bayat fiyat"
            elif not self.saat_ok(): neden = "saat uyumsuzluğu"
            else: neden = None
            out[c.ad] = dict(ok=neden is None, neden=neden)
        out["_saat_ok"] = self.saat_ok()
        out["_korelasyon"] = self.korelasyon
        return out

    def korelasyon(self, a, b):
        return M.korelasyon(list(self.coin[a].getiri), list(self.coin[b].getiri))

    def saglikli(self, now):
        ws_ok = now - self.son_mesaj < SESSIZ_WS_SN
        return {c.ad: ws_ok and c.son_bbo is not None and now - c.son_bbo <= M.BAYAT_SN
                and self.saat_ok()
                and (self.akis is None or self.akis.karar(c.ad) == "OK") for c in self.coin.values()}

    # ------------------------------------------------------------ zamanlayıcı
    def tik(self, now):
        for c in self.coin.values():
            if c.dmum is not None:
                for mum in c.dmum.kapat(now): self._mum(c, mum, now)
        hazir = sum(1 for c in self.coin.values() if c.ad in self.uygun and c.hazir)
        for T in sorted(self.bekleyen):
            ks = self.bekleyen[T]
            if len({k.coin for k in ks}) < hazir and now < T + KARAR_BEKLE_SN: break
            del self.bekleyen[T]
            if now - T > BAYAT_KARAR_SN: continue           # geç işlenen mumla işlem açılmaz
            try:
                firsat, acilan = self.m.karar(ks, self.veri(now), now)
                if acilan: print(f"aktif işlem açıldı: {len(acilan)} · fırsat {len(firsat)}", flush=True)
            except Exception as e:
                print(f"karar hatası: {type(e).__name__}: {str(e)[:120]}", flush=True)
        self.m.kontrol(now, self.saglikli(now))
        self._arsiv(now)
        self.dolgu(now)
        if now - self._son["gosterge"] >= 60: self._gosterge_yaz(now); self._son["gosterge"] = now
        if now - self._son["nabiz"] >= NABIZ_SN:
            ek = dict(ws_ok=now - self.son_mesaj < SESSIZ_WS_SN, saat_ok=self.saat_ok(),
                      gecikme_ms=round(1000 * sorted(self.gecikme)[len(self.gecikme) // 2]) if self.gecikme else None,
                      uygun=self.uygun, hazir=[c.ad for c in self.coin.values() if c.hazir])
            if self.akis is not None: ek["akis"] = akis_ozet(self.akis, now)
            ek["bbo"] = {c.ad: dict(ts=c.bbo_gecmisi[-1][0], spread_bps=c.bbo_gecmisi[-1][2])
                         for c in self.coin.values() if c.bbo_gecmisi and now - c.bbo_gecmisi[-1][0] <= BBO_BAYAT_SN}
            ek["mum_kaynak"] = dict(self.mum_kaynak)
            self.m.nabiz(now, ek)
            self._son["nabiz"] = now
            self.db.execute("DELETE FROM sm_mum WHERE t < ?", (now - MUM_SAKLA_DK * 60,)); self.db.commit()
        if now - self._son["saatlik"] >= SAATLIK_SN:
            degisen = self.m.saatlik(now); self._son["saatlik"] = now
            if degisen: print(f"saatlik değerlendirme: {degisen}", flush=True)

    def _gosterge_yaz(self, now):
        out = {}
        from nexora.scalp_gosterge import ozet_degerler, rejim
        for c in self.coin.values():
            if not c.hazir: continue
            out[c.ad] = {str(tf): dict(t=g.g["t"], rejim=rejim(g.g), d=ozet_degerler(g.g)) for tf, g in c.motor.gos.items() if g.g}
        self.m._yaz("gostergeler", json.dumps(dict(ts=now, coinler=out), separators=(",", ":"))); self.db.commit()

    def _arsiv(self, now):
        """7.1 arşivi: açık kalan işlemler yalnızca vadeden en çok 3 sn sonra okunan (taze) orta fiyatla sonuçlanır, yoksa iade."""
        if self.arsiv_bitti: return
        acik = self.eski.acik(); robot_acik = self.robot.aktif() or any(self.robot.acik_islem(k) for k, _ in scalp_robot.HESAPLAR)
        if not acik and not robot_acik:
            self.arsiv_bitti = True; return
        f = {c.ad: c.son_mid for c in self.coin.values() if c.son_mid and c.son_bbo and now - c.son_bbo <= 2}
        self.eski.sonuclandir(f, now); self.robot.adim(f, now)


def _okuyucu(ws, q, dur):
    try:
        while not dur.is_set():
            q.put((json.loads(ws.recv()), time.time()), timeout=2)
    except Exception as e:
        try:
            q.put((None, e), timeout=2)
        except queue.Full:
            dur.set()


def akis_ozet(y, now):
    """Nabız için kısa akış özeti (sm_durum 'saglik' JSON'u içinde; yeni tablo yok)."""
    o = y.ozet()
    return dict(mod=o["mod"], cift_engel=o["cift_engel"], kapsama=sum(o["kapsama"].values()), coin=len(o["kapsama"]),
                baglanti={ad: dict(ok=b["ok"], neden=b["neden"], nesil=b["nesil"], tasma=b["tasma"]) for ad, b in o["baglantilar"].items()},
                kuyruk=o["kuyruk"], gecikme_ms=o["kuyruk_gecikme_ms"], birlestirme=o["birlestirme"], eski_nesil=o["eski_nesil"],
                bayat=o["bayat"], deneme=o["baglanti_denemesi"], kapsama_kaybi=o["kapsama_kaybi"])


def akis_adimi(s, y, now, mono=None):
    """Yönetici olaylarını servise uygular. Kesinti coin başına kaydedilir; HİÇ bağlantı kalmadıysa yeni bağlantıda mumlar
    yeniden kurulur (aradaki dakikalar REST ile doldurulur). Bir akış ayaktayken diğerinin kopması mum sürekliliğini bozmaz."""
    onceki = len(y.b)
    olay = y.adim(mono)
    akis_olaylarini_uygula(s,now,olay,onceki,len(y.b))
    return olay


def akis_olaylarini_uygula(s,now,olay,onceki,sonraki):
    for tur, ad, ek in olay:
        if tur == "kesinti":
            s.m.akis_kesildi(ad, now)
            if ad in s.coin: s.coin[ad].bbo_gecmisi.clear()
        elif tur == "baglanti_kapandi": print(f"akış {ad} kapandı: {ek}", flush=True)
    if onceki == 0 and sonraki > 0: s.baglandi(now)
    if sonraki == 0:
        for c in s.uygun: s.m.akis_kesildi(c, now)


def akis_mesajlari(s, y, timeout=0.5, observer=None):
    """Bayat BBO fiyat olarak kullanılmaz (işlem fiyatı/vade fiyatı olamaz); trade'ler kendi zaman damgalarıyla mum'a girer."""
    batch = y.al(timeout=timeout)
    if observer is not None:
        try:
            observer.observe(y, batch, now_ms=int(s.saat()*1000+0.5), clock_ok=s.saat_ok())
        except Exception as e:
            # Research observer must not disrupt the existing price/decision path.
            observer = None
            s._research_observer_failed = True
            print("NEXORA_OBSERVER_DISABLED " + type(e).__name__, flush=True)
    return akis_mesajlarini_uygula(s,y,batch)


def akis_mesajlarini_uygula(s,y,batch):
    n = 0
    for ad, m, t, bayat in batch:
        if m.get("channel") == "bbo":
            isleme = s.saat()
            if bayat or isleme - t > y.bayat_sn:
                continue
            s.mesaj(m, t, isleme=isleme)
        else:
            s.mesaj(m, t)
        n += 1
    return n


class AkisToplayici:
    """The socket consumer stays independent of legacy SQLite, REST and decision work."""
    def __init__(self,manager,observer,saat,saat_ok):
        self.manager=manager
        self.observer=observer
        self.saat=saat
        self.saat_ok=saat_ok
        self.legacy=queue.Queue(maxsize=48)
        self.dur=threading.Event()
        self.hata=None
        self.thread=threading.Thread(target=self._topla,name="nexora-ws-collector",daemon=True)
        self.thread.start()

    def _topla(self):
        y=self.manager
        try:
            while not self.dur.is_set():
                onceki=len(y.b)
                events=y.adim()
                sonraki=len(y.b)
                batch=y.al(timeout=0.25)
                now=self.saat()
                if self.observer is not None:
                    try:
                        self.observer.observe(y,batch,now_ms=int(now*1000+0.5),clock_ok=self.saat_ok())
                    except Exception as exc:
                        print("NEXORA_OBSERVER_BATCH_ERROR "+type(exc).__name__,flush=True)
                        self.observer=None
                if not (events or batch or onceki!=sonraki):continue
                try:
                    self.legacy.put_nowait((now,events,onceki,sonraki,batch,False))
                except queue.Full:
                    while True:
                        try:self.legacy.get_nowait()
                        except queue.Empty:break
                    self.legacy.put_nowait((now,events,0,sonraki,batch,True))
        except Exception as exc:
            self.hata=exc
        finally:
            y.kapat()

    def uygula(self,s):
        if self.hata is not None:raise OSError("WebSocket collector failed") from self.hata
        try:
            now,events,onceki,sonraki,batch,gap=self.legacy.get(timeout=0.25)
        except queue.Empty:
            return
        if gap:
            print("NEXORA_LEGACY_QUEUE_GAP",flush=True)
        akis_olaylarini_uygula(s,now,events,onceki,sonraki)
        akis_mesajlarini_uygula(s,self.manager,batch)

    def close(self):
        self.dur.set()
        self.thread.join(timeout=3)


def main_akis(s, mod):
    print(f"G12 akış modu: {mod}", flush=True)
    bekle = 5
    while True:
        y = observer = collector = None
        try:
            s.likidite_guncelle(time.time())
            print(f"radar: {len(s.uygun)} coin ({', '.join(s.uygun)})", flush=True)
            y = AB.AkisYoneticisi(WS, s.uygun, cift=(mod == "cift"), arka_baglanti=True); s.akis = y
            if y.cift_engel: print(f"ikinci akış açılmadı: {y.cift_engel}", flush=True)
            observer = None
            s._research_observer_failed = False
            if os.environ.get("NEXORA_BBO_OBSERVE", "0") == "1":
                try:
                    from nexora.indicator_observer import ObserverQueue
                    observer = ObserverQueue()
                except Exception as e:
                    print("NEXORA_OBSERVER_DISABLED " + type(e).__name__, flush=True)
            collector=AkisToplayici(y,observer,s.saat,s.saat_ok)
            son_lik = time.time(); son_tik = 0.0; bekle = 5
            while True:
                collector.uygula(s)
                now = time.time()
                if now - son_tik >= 0.25: s.tik(now); son_tik = now
                if now - son_lik >= LIKIDITE_SN:
                    son_lik = now; once = list(s.uygun); s.likidite_guncelle(now)
                    if s.uygun != once:
                        print(f"radar değişti: {once} → {s.uygun}; akış yeniden kuruluyor", flush=True); break
        except (OSError, WSClosed, ValueError, socket.timeout, KeyError, TypeError) as e:
            print(f"akış döngüsü hatası: {type(e).__name__}: {str(e)[:100]}; {bekle} sn sonra yeniden", flush=True)
            for c in s.coin.values(): s.m.akis_kesildi(c.ad, time.time())
            time.sleep(bekle); bekle = min(bekle * 2, 300)
        finally:
            if collector is not None: collector.close()
            elif y is not None: y.kapat()
            if observer is not None: observer.close()
            s.akis = None


def main(argv):
    if argv[:1] == ["rapor"]:
        rapor(); return
    mod = os.environ.get("SCALP_AKIS_MODU", "eski").strip().lower()
    if mod not in AKIS_MODLARI:
        print(f"Geçersiz SCALP_AKIS_MODU={mod!r}; izin verilen {AKIS_MODLARI}. Başlatılmadı.", flush=True); sys.exit(2)
    db = sqlite3.connect(M.DB, timeout=30, check_same_thread=False)
    db.execute("PRAGMA journal_mode=WAL"); db.execute("PRAGMA synchronous=NORMAL")
    eski_db = sqlite3.connect(scalp.DB, timeout=30) if os.path.exists(scalp.DB) else None
    ist = hl.Istemci(zaman_asimi=15)
    s = Servis(db, ist, eski_db=eski_db)
    print(f"Scalping Master Robot başladı (7.3 · PAPER; vade 60/180/300 sn; ödeme %{100 * M.ODEME[60]:.0f}; "
          f"onaylı hücre {len(s.m.onayli)}; gerçek işlem yok)", flush=True)
    if mod != "eski":
        main_akis(s, mod); return
    bekle = 5
    while True:
        try:
            s.likidite_guncelle(time.time())
            print(f"radar: {len(s.uygun)} coin ({', '.join(s.uygun)})", flush=True)
            ws = WSClient.connect(WS, timeout=60); q = queue.Queue(maxsize=20000); dur = threading.Event()
            threading.Thread(target=_okuyucu, args=(ws, q, dur), daemon=True).start()
            s.abone_ol(ws); s.baglandi(time.time()); baglanti_bas = time.monotonic()
            son_ping = son_lik = time.time(); son_tik = 0.0
            try:
                while True:
                    try:
                        if dur.is_set():
                            raise WSClosed("okuyucu kuyruk hatasi")
                        m, ek = q.get(timeout=0.5)
                        if m is None: raise ek if isinstance(ek, Exception) else WSClosed("okuyucu durdu")
                        s.mesaj(m, ek)
                    except queue.Empty:
                        pass
                    now = time.time()
                    if time.monotonic() - baglanti_bas >= 120: bekle = 5
                    if now - son_tik >= 0.25: s.tik(now); son_tik = now
                    if now - son_ping >= PING_SN: ws.send_text('{"method":"ping"}'); son_ping = now
                    if now - s.son_mesaj > SESSIZ_WS_SN * 3: raise WSClosed("akış sessiz")
                    if now - son_lik >= LIKIDITE_SN:
                        son_lik = now; once = list(s.uygun); s.likidite_guncelle(now)
                        if s.uygun != once:
                            print(f"radar değişti: {once} → {s.uygun}; yeniden bağlanılıyor", flush=True); break
            finally:
                dur.set(); ws.close()
        except (OSError, WSClosed, ValueError, socket.timeout, KeyError, TypeError) as e:
            print(f"bağlantı hatası: {type(e).__name__}: {str(e)[:100]}; {bekle} sn sonra yeniden", flush=True)
            for c in s.coin.values(): s.m.akis_kesildi(c.ad, time.time())
            time.sleep(bekle); bekle = min(bekle * 2, 300)


def rapor():
    k = M.karne_yukle()
    if k:
        print(f"Karne: {k['donem']['baslangic']} → {k['donem']['bitis']} · simüle sinyal işlemi {k['toplam_simule']:,} · onaylı hücre "
              f"{sum(1 for h in k['hucreler'] if h.get('onay'))} / {len(k['hucreler'])} (coin hücresi {sum(1 for h in k['coin_hucreleri'] if h.get('onay'))})")
    if not os.path.exists(M.DB): print("Master veritabanı yok."); return
    c = sqlite3.connect(f"file:{M.DB}?mode=ro", uri=True)
    try:
        nakit = c.execute("SELECT v FROM sm_durum WHERE k='nakit'").fetchone()
        print(f"aktif hesap nakit {nakit[0] if nakit else '—'} $")
        for h, s_, tf, k_, l_, b_, g_, kz in c.execute("SELECT hesap, strateji, tf, kazandi, kaybetti, berabere, gecersiz, kz FROM sm_ozet ORDER BY hesap, strateji, tf"):
            n = k_ + l_
            print(f"  {h:<6} {s_:<16} {tf:>3} sn  n={n:<6} kazanma %{(100 * k_ / n if n else 0):.1f}  berabere {b_}  geçersiz {g_}  K/Z {kz:+.2f}")
    finally:
        c.close()


if __name__ == "__main__":
    try: main(sys.argv[1:])
    except KeyboardInterrupt: pass
