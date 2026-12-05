"""Scalping servisi (nexora-scalp) — NEXORA 8 Scalping: Hyperliquid perp PAPER (BTC/ETH/SOL, LONG/SHORT, kaldıraçsız, maliyetli K/Z;
nexora.v8.scalp_paper). 7.3 sabit ödemeli Master ARŞİVDE (arsiv=True: yeni işlem yok; geçmiş kayıt/muhasebe korunur).
TAMAMEN PAPER: gerçek emir yok, borsa anahtarı yok, gerçek para yok.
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
from collections import deque

from nexora import hl, scalp, scalp_master as M, scalp_robot
from nexora.scalp_motor import CoinMotor
from nexora.scalp_mum import DakikaMum
from nexora.scalp_strateji import TF_SN
from nexora.ws_client import WSClient, WSClosed
from nexora.v8 import scalp_lab_perp as SLP, scalp_paper as SP, scalp_urun as SU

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
SAAT_ILERI_SN = 2.0                # borsa zaman damgası yerel saatten en çok bu kadar ileride olabilir (M.SAAT_SAPMA_SN)
SESSIZ_WS_SN = 20


def kotasyon_reddi(bp, ap, bs, as_, ts, alinma, son_ts=None):
    """BBO kabul kuralı. Dönüş: red nedeni ya da None.
    ters: alış ≥ satış (kilitli/ters defter, orta fiyat anlamsız) · bozuk: fiyat/miktar sonlu ve pozitif değil ·
    bayat: kotasyon alınmadan BBO_BAYAT_SN önce üretilmiş (saat kayması ya da kuyruk) · gelecek: borsa saati yerelden ileride
    (SAAT_ILERI_SN) · sirasiz: önceki kotasyondan eski."""
    for x in (bp, ap, bs, as_, ts):
        if x is None or not math.isfinite(x): return "bozuk"
    if bp <= 0 or ap <= 0 or bs < 0 or as_ < 0: return "bozuk"
    if bp >= ap: return "ters"
    if alinma - ts > BBO_BAYAT_SN: return "bayat"
    if ts - alinma > SAAT_ILERI_SN: return "gelecek"
    if son_ts is not None and ts < son_ts: return "sirasiz"
    return None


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


L2_TAZE_SN = 2.0


def l2_coz(d):
    """HL l2Book verisi → (alışlar, satışlar, ts) [(px, sz)] en iyiden kötüye. Bozuk / çapraz / boş defter → None."""
    try:
        lv = d.get("levels") or []
        al = [(float(x["px"]), float(x["sz"])) for x in lv[0]]; sat = [(float(x["px"]), float(x["sz"])) for x in lv[1]]
        ts = float(d["time"]) / 1000
    except (KeyError, IndexError, TypeError, ValueError):
        return None
    if not al or not sat or al[0][0] >= sat[0][0]: return None
    if any(p <= 0 or q <= 0 or not math.isfinite(p) or not math.isfinite(q) for p, q in al + sat): return None
    if any(al[i][0] < al[i + 1][0] for i in range(len(al) - 1)) or any(sat[i][0] > sat[i + 1][0] for i in range(len(sat) - 1)): return None
    return al, sat, ts


class Coin:
    def __init__(self, ad, modeller, kombolar=None, havuz=None):
        self.ad = ad; self.motor = CoinMotor(ad, modeller, kombolar, havuz); self.dmum = None; self.hazir = False; self.tampon = []
        self.dolgu_ts = None; self.son_bbo = None; self.son_mid = None; self.obi = None; self.getiri = deque(maxlen=240)
        self.defter = None; self.defter_ts = None           # canlı L2 (HL l2Book): perp dolumunda kayma VWAP ile ÖLÇÜLÜR


class Servis:
    def __init__(self, db, ist, saat=time.time, eski_db=None, bekle=time.sleep, arsiv=True, perp_db=None):
        self.db, self.ist, self.saat, self.bekle = db, ist, saat, bekle
        # NEXORA 8: sabit ödemeli Master ARŞİVDE (yeni işlem yok; açıklar kesin vadeyle kapanır). Yeni motor: HL perp PAPER (perp_db).
        self.m = M.Master(db, saat=saat, arsiv=arsiv)
        self.perp = SP.PaperMotor(perp_db, saat=saat) if perp_db is not None else None
        self.uzman = SP.Uzmanlar(self.perp.karne) if self.perp is not None else None
        modeller = {tf: self.m.model(tf) for tf in TF_SN if self.m.model(tf)}
        self.coin = {c: Coin(c, modeller, self.m.kombolar, self.m.havuz) for c in ADAYLAR}
        self.uygun = []; self.likidite = {}
        self.bekleyen = {}; self.gecikme = deque(maxlen=300); self.son_mesaj = 0.0
        self.red = {}                                       # kotasyon red sayaçları (ters/bozuk/bayat/gelecek/sirasiz)
        self.eski = scalp.Scalp(eski_db) if eski_db is not None else None
        self.robot = scalp_robot.Robot(eski_db) if eski_db is not None else None
        self._son = dict(nabiz=0.0, likidite=0.0, saatlik=saat(), ping=0.0, gosterge=0.0)
        self.arsiv_bitti = self.eski is None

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
            c.motor = CoinMotor(c.ad, c.motor.modeller, c.motor.kombolar, c.motor.havuz)
            eski = [m for m in self._onbellek(c.ad) if bas <= m[0] <= son_dk]
            # önbellek kesintisizse onu kullan
            if eski and eski[0][0] == bas and all(b[0] - a[0] == 60 for a, b in zip(eski, eski[1:])):
                for m in eski:
                    c.motor.mum(m); c.getiri.append(m[4] / m[1] - 1 if m[1] else 0.0)
        sonraki = (c.motor.son_t + 60) if c.motor.son_t is not None else bas
        yeni = []
        if sonraki <= son_dk:
            yeni = _mum_rest(self.ist, c.ad, sonraki, son_dk)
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
            self.m.akis_kesildi(c.ad, now, self.son_mesaj or None)      # kopukluk aralığı: son mesajdan yeniden bağlanmaya
        self.son_mesaj = now

    def abone_ol(self, ws):
        for c in self.uygun:
            ws.send_text(json.dumps({"method": "subscribe", "subscription": {"type": "trades", "coin": c}}))
            ws.send_text(json.dumps({"method": "subscribe", "subscription": {"type": "bbo", "coin": c}}))
            if c in SU.COINLER:                                 # yalnız perp PAPER coinleri (BTC/ETH/SOL): canlı L2 defter
                ws.send_text(json.dumps({"method": "subscribe", "subscription": {"type": "l2Book", "coin": c}}))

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
    def mesaj(self, m, alinma):
        self.son_mesaj = alinma
        ch = m.get("channel")
        if ch == "trades":
            for t in m.get("data") or []:
                c = self.coin.get(t.get("coin"))
                if c is None or c.dmum is None: continue
                for mum in c.dmum.islem(t["time"] / 1000, float(t["px"]), float(t["sz"]), t.get("side") == "B"):
                    self._mum(c, mum, alinma)
        elif ch == "l2Book":
            d = m.get("data") or {}
            c = self.coin.get(d.get("coin"))
            df = l2_coz(d)
            if c is not None and df is not None and (c.defter_ts is None or df[2] >= c.defter_ts):
                c.defter, c.defter_ts = (df[0], df[1]), df[2]
        elif ch == "bbo":
            d = m.get("data") or {}
            c = self.coin.get(d.get("coin"))
            if c is None: return
            b, a = (d.get("bbo") or [None, None])[:2]
            if not b or not a: return
            ts = d["time"] / 1000; bp, ap = float(b["px"]), float(a["px"]); bs, as_ = float(b["sz"]), float(a["sz"])
            red = kotasyon_reddi(bp, ap, bs, as_, ts, alinma, c.son_bbo)
            if red:                                           # NEW-SC-GAPS: ters/bozuk/bayat/sırasız kotasyon fiyat sayılmaz
                self.red[red] = self.red.get(red, 0) + 1
                if red in ("ters", "bayat"): self.m.akis_kesildi(c.ad, alinma)
                return
            mid = (bp + ap) / 2
            c.son_bbo, c.son_mid = ts, mid
            c.obi = (bs - as_) / (bs + as_) if bs + as_ > 0 else None
            self.gecikme.append(alinma - ts)
            self.m.fiyat(c.ad, ts, mid)
            if getattr(self, "perp", None) is not None and c.ad in SU.COINLER:
                df = c.defter if c.defter_ts is not None and abs(ts - c.defter_ts) <= L2_TAZE_SN else None   # bayat defter kullanılmaz
                try: self.perp.kotasyon(c.ad, ts, bp, ap, alinma, defter=df)
                except Exception as e: print(f"perp kotasyon hatası: {type(e).__name__}: {str(e)[:120]}", flush=True)

    def _mum(self, c, mum, now):
        self._mum_kaydet(c.ad, [mum])
        if not c.hazir: c.tampon.append(mum); return
        self._canli_mum(c, mum, now)

    def _canli_mum(self, c, mum, now):
        c.getiri.append(mum[4] / mum[1] - 1 if mum[1] else 0.0)
        for k in c.motor.mum(mum, obi=c.obi):
            self.bekleyen.setdefault(k.t, []).append(k)
        if getattr(self, "perp", None) is not None and c.ad in SU.COINLER:
            self._perp_mum(c, mum, now)

    def _perp_mum(self, c, mum, now):
        """v8 perp uzmanları: profil barı kapanınca trailing güncellenir; adaylar AI seçici + kanıt + risk + portföy kapısından geçer.
        Karar anından BAYAT_KARAR_SN sonra işlenen mumla işlem açılmaz; veri sağlığı (likidite, saat, bayat fiyat) motorda da denetlenir."""
        try:
            adaylar, atrs, kapanan = self.uzman.mum(c.ad, mum)
            for pid, t, kapanis in kapanan: self.perp.bar(c.ad, pid, t, kapanis)
            if not adaylar: return
            v = self.veri(now).get(c.ad) or {}
            T = mum[0] + 60
            if not v.get("ok") or now - T > BAYAT_KARAR_SN:
                for a in adaylar: self.perp.db.execute("INSERT INTO sp_karar(ts, profil, coin, yon, strateji, izin, neden) VALUES(?,?,?,?,?,?,?)",
                                                         (now, a["profil"], a["coin"], a["yon"], a["strateji"], 0, f"veri: {v.get('neden') or 'geç karar'}"))
                self.perp.db.commit(); return
            r = self.perp.karar(adaylar, now, atrs, korelasyon=self.korelasyon)
            if r["acilan"]: print(f"perp PAPER pozisyon: {len(r['acilan'])} · gölge {len(r['golge'])}", flush=True)
        except Exception as e:
            print(f"perp karar hatası: {type(e).__name__}: {str(e)[:120]}", flush=True)

    # ------------------------------------------------------------ sağlık
    def saat_ok(self):
        if len(self.gecikme) < 20: return True
        g = sorted(self.gecikme)[len(self.gecikme) // 2]
        return -M.SAAT_SAPMA_SN < g < M.SAAT_SAPMA_SN

    def veri(self, now):
        ws_ok = now - self.son_mesaj < SESSIZ_WS_SN
        out = {}
        for c in self.coin.values():
            if c.ad not in self.uygun: neden = (self.likidite.get(c.ad) or {}).get("neden", "likidite bilinmiyor")
            elif not ws_ok: neden = "fiyat akışı sessiz"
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
        return {c.ad: ws_ok and c.son_bbo is not None and now - c.son_bbo <= M.BAYAT_SN for c in self.coin.values()}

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
        if getattr(self, "perp", None) is not None: self.perp.zaman(now)
        self._arsiv(now)
        self.dolgu(now)
        if now - self._son["gosterge"] >= 60: self._gosterge_yaz(now); self._son["gosterge"] = now
        if now - self._son["nabiz"] >= NABIZ_SN:
            self.m.nabiz(now, dict(ws_ok=now - self.son_mesaj < SESSIZ_WS_SN, saat_ok=self.saat_ok(),
                                   gecikme_ms=round(1000 * sorted(self.gecikme)[len(self.gecikme) // 2]) if self.gecikme else None,
                                   uygun=self.uygun, hazir=[c.ad for c in self.coin.values() if c.hazir],
                                   kotasyon_red=dict(self.red)))
            self._son["nabiz"] = now
            self.db.execute("DELETE FROM sm_mum WHERE t < ?", (now - MUM_SAKLA_DK * 60,)); self.db.commit()
        if now - self._son["saatlik"] >= SAATLIK_SN:
            degisen = self.m.saatlik(now); self._son["saatlik"] = now
            if degisen: print(f"saatlik değerlendirme: {degisen}", flush=True)
            if getattr(self, "perp", None) is not None: self._perp_fonlama(now)

    def _perp_fonlama(self, now):
        """HL fundingHistory (son 6 saat) → perp motoru. Alınamazsa oran bilinmiyor kalır (sıfır kabul edilmez, varsayım düşülür)."""
        for coin in SU.COINLER:
            try:
                for h, o in SLP.hl_fonlama(self.ist, coin, now - 6 * 3600, now).items(): self.perp.fonlama_orani(coin, h, o)
            except Exception as e:
                print(f"fonlama alınamadı ({coin}): {type(e).__name__}", flush=True)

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
            q.put((json.loads(ws.recv()), time.time()))
    except Exception as e:
        q.put((None, e))


def main(argv):
    if argv[:1] == ["rapor"]:
        rapor(); return
    db = sqlite3.connect(M.DB, timeout=30, check_same_thread=False)
    db.execute("PRAGMA journal_mode=WAL"); db.execute("PRAGMA synchronous=NORMAL")
    eski_db = sqlite3.connect(scalp.DB, timeout=30) if os.path.exists(scalp.DB) else None
    ist = hl.Istemci(zaman_asimi=15)
    perp_db = sqlite3.connect(SP.DB, timeout=30, check_same_thread=False)
    perp_db.execute("PRAGMA journal_mode=WAL")
    s = Servis(db, ist, eski_db=eski_db, arsiv=True, perp_db=perp_db)
    print(f"Scalping v8 başladı (HL perp PAPER · BTC/ETH/SOL · LONG/SHORT · kaldıraçsız; sabit ödemeli Master ARŞİVDE; "
          f"perp karne hücresi {sum(len(v) for v in ((s.perp.karne or {}).get('hucreler') or {}).values())}; gerçek işlem yok)", flush=True)
    bekle = 5
    while True:
        try:
            s.likidite_guncelle(time.time())
            print(f"radar: {len(s.uygun)} coin ({', '.join(s.uygun)})", flush=True)
            ws = WSClient.connect(WS, timeout=60); q = queue.Queue(maxsize=20000); dur = threading.Event()
            threading.Thread(target=_okuyucu, args=(ws, q, dur), daemon=True).start()
            s.abone_ol(ws); s.baglandi(time.time()); bekle = 5
            son_ping = son_lik = time.time(); son_tik = 0.0
            try:
                while True:
                    try:
                        m, ek = q.get(timeout=0.5)
                        if m is None: raise ek if isinstance(ek, Exception) else WSClosed("okuyucu durdu")
                        s.mesaj(m, ek)
                    except queue.Empty:
                        pass
                    now = time.time()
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
            for c in s.coin.values(): s.m.akis_kesildi(c.ad, time.time(), s.son_mesaj or None)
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
