"""NEW-BTC-PNL: ücret dahil K/Z ATIF raporu (SALT OKUNUR). Kayıtlı `trades.pnl` DEĞİŞTİRİLMEZ ve geriye dönük düzeltilmez.

core.Paper satışta K/Z = net satış − pozisyon maliyeti hesaplar; alış ücreti nakitten düşülmüş ama satış K/Z'sine girmemiştir.
Bu modül işlem defterinden (trades, KOPYALANDI) token başına açık döngüyü izler, alış ücretlerini satılan miktar oranında satışa
dağıtır ve şu mutabakatı ölçer:
    başlangıç nakdi + Σ ücret dahil gerçekleşen K/Z − açık pozisyonların maliyeti − açık pozisyonlara düşen alış ücreti = nakit
Fark 0 değilse (dışarıdan nakit hareketi, eski şema, eksik satır) fark AÇIKÇA raporlanır; tarihsel kayıp miktarının kanıtı değildir.
btc_rejim / cuzdan_karne kayıtlı pnl'i okumaya devam eder (Solana / BTC davranışı korunur)."""
import sqlite3


def atif(satirlar, baslangic=None, nakit=None, tol=1e-6):
    """satirlar: trades satırları (dict benzeri: ts, token, side, qty, price, fee, pnl, decision) — zaman sırasıyla işlenir."""
    acik = {}                                   # token → dict(qty, cost, ucret)
    kapanan = []; kayitli = dahil = 0.0
    for r in sorted(satirlar, key=lambda x: (x["ts"] or 0, x.get("id") or 0)):
        if r["decision"] != "KOPYALANDI" or not r["qty"]: continue
        a = acik.setdefault(r["token"], dict(qty=0.0, cost=0.0, ucret=0.0))
        if r["side"] == "buy":
            a["qty"] += r["qty"]; a["cost"] += r["qty"] * r["price"]; a["ucret"] += r["fee"] or 0.0
            continue
        if r["side"] != "sell": continue
        pay = min(1.0, r["qty"] / a["qty"]) if a["qty"] > 0 else 1.0
        u = a["ucret"] * pay; m = a["cost"] * pay
        p = r["pnl"] or 0.0
        kapanan.append(dict(id=r.get("id"), ts=r["ts"], token=r["token"], kayitli_pnl=p, alis_ucreti=u, ucret_dahil_pnl=p - u))
        kayitli += p; dahil += p - u
        a["qty"] -= r["qty"] if pay < 1.0 else a["qty"]; a["cost"] -= m; a["ucret"] -= u
        if a["qty"] <= 1e-12: acik.pop(r["token"])
    acik_maliyet = sum(a["cost"] for a in acik.values()); acik_ucret = sum(a["ucret"] for a in acik.values())
    out = dict(kapanan=len(kapanan), kayitli_pnl=kayitli, ucret_dahil_pnl=dahil, alis_ucreti_farki=kayitli - dahil,
               acik_maliyet=acik_maliyet, acik_alis_ucreti=acik_ucret, satirlar=kapanan, yazma=False)
    if baslangic is not None and nakit is not None:
        bek = baslangic + dahil - acik_maliyet - acik_ucret
        out.update(beklenen_nakit=bek, nakit=nakit, mutabakat_farki=nakit - bek, mutabik=abs(nakit - bek) <= tol)
    return out


def oku(db_yol, token=None):
    """Canlı veritabanını SALT OKUNUR açar (mode=ro); hiçbir satır yazılmaz."""
    k = sqlite3.connect(f"file:{db_yol}?mode=ro", uri=True); k.row_factory = sqlite3.Row
    try:
        q = "SELECT id, ts, token, side, qty, price, fee, pnl, decision FROM trades" + (" WHERE token=?" if token else "")
        rows = [dict(r) for r in k.execute(q, (token,) if token else ())]
        st = {r["k"]: r["v"] for r in k.execute("SELECT k, v FROM state WHERE k IN ('cash')")} if token is None else {}
    finally:
        k.close()
    return rows, (float(st["cash"]) if st.get("cash") is not None else None)


def ucret_dahil(paper):
    """Tüketiciler için (btc_ongoru.ozet): satış id → alış ücreti dağıtılmış K/Z ve mutabakat. SALT OKUNUR: tüm KOPYALANDI satırları
    okunur, hiçbir satır yazılmaz / güncellenmez (geçmiş kayıt korunur; `trades.pnl` yalnız 'kayıtlı' olarak gösterilir)."""
    rows = [dict(r) for r in paper.db.execute("SELECT id, ts, token, side, qty, price, fee, pnl, decision FROM trades "
                                               "WHERE decision='KOPYALANDI' ORDER BY ts, id")]
    a = atif(rows, paper.start_cash, paper.cash())
    return {r["id"]: r["ucret_dahil_pnl"] for r in a["satirlar"]}, a
