"""G12.1 model arşivi kayıt doğrulaması (registry/models.json, artifacts.json, summary.json) — SALT OKUNUR; hiçbir modeli YÜKLEMEZ.

Kontroller: sayı ve benzersiz SHA, sürüm dağılımı = özet, her modelin arşiv dizininde bulunması, aktivasyon/finansal onay kapalı,
biçim → yükleme politikası tutarlılığı (pickle/joblib = BLOCKED_UNTRUSTED_SERIALIZATION; .pt yalnız ağırlık + parite ile),
V6 yalnız başlangıç, ağırlık dosyalarının bu pakette bulunup bulunmadığı (yoksa DATA_BLOCKED), Stage1'deki 12 hafif modelin
V10 kayıtlarıyla SHA eşleşmesi, beyan edilen engelli sayısıyla fark."""
import os, re

GUVENSIZ = {".pkl", ".pickle", ".joblib", ".dill", ".sav"}
AGIRLIK_PARITE = {".pt", ".pth", ".bin"}
V10_YOL = re.compile(r"/(BTC|ETH|SOL)/(\d+)m_student\.json$")


def _uzanti(p): return os.path.splitext(p)[1].lower()


def kayit_dogrula(modeller, artefaktlar, ozet, beyan_engelli=None):
    k = []
    def kontrol(ad, ok, detay=None): k.append(dict(ad=ad, ok=bool(ok), detay=detay))
    shalar = [m["sha256"] for m in modeller]
    kontrol("MODEL_SAYISI", len(modeller) == ozet.get("model_files"), f"{len(modeller)} / özet {ozet.get('model_files')}")
    kontrol("BENZERSIZ_SHA", len(set(shalar)) == len(shalar) == ozet.get("unique_model_sha256"), len(set(shalar)))
    surum = {}
    for m in modeller: surum[m["version"]] = surum.get(m["version"], 0) + 1
    kontrol("SURUM_DAGILIMI", surum == ozet.get("model_versions"), surum)
    kontrol("ARSIV_UYESI", len(artefaktlar) == ozet.get("indexed_archive_members"), len(artefaktlar))
    art = {a["sha256"] for a in artefaktlar}
    kontrol("MODEL_ARSIV_DIZININDE", all(s in art for s in shalar), sum(s in art for s in shalar))
    kontrol("AKTIVASYON_KAPALI", all(m.get("activation") is False and m.get("financial_approval") is False for m in modeller)
            and ozet.get("activation") is False and ozet.get("financial_approval") is False)
    tutarsiz = [m["path"] for m in modeller if (_uzanti(m["path"]) in GUVENSIZ) != (m.get("load_policy") == "BLOCKED_UNTRUSTED_SERIALIZATION")]
    kontrol("BICIM_POLITIKA_TUTARLI", not tutarsiz, tutarsiz[:5])
    kontrol("V6_YALNIZ_BASLANGIC", not any(m["version"] == "V6" for m in modeller) and ozet.get("v6") == "START_ONLY",
            sum(a["version"].startswith("V6") for a in artefaktlar))
    kontrol("BOYUT_POZITIF", all(isinstance(m.get("bytes"), int) and m["bytes"] > 0 for m in modeller))
    engelli = sum(1 for m in modeller if m.get("load_policy") == "BLOCKED_UNTRUSTED_SERIALIZATION")
    bicim = {}
    for m in modeller: bicim[_uzanti(m["path"])] = bicim.get(_uzanti(m["path"]), 0) + 1
    fark = None if beyan_engelli is None else engelli - beyan_engelli
    return dict(kontroller=k, gecti=sum(x["ok"] for x in k), toplam=len(k), surum=surum, bicim=bicim,
                engelli_kayit=engelli, beyan_engelli=beyan_engelli, engelli_farki=fark,
                parite_gerekli=sum(1 for m in modeller if m.get("load_policy") == "ARCHIVE_ONLY_REQUIRES_PARITY"),
                not_="engelli sayısı kayıttan hesaplanır; beyanla fark varsa kayıt esas alınır ve fark raporlanır")


def stage1_eslesme(modeller, stage1):
    """stage1: {(coin, tf): (model, sha)} — Stage1 ham JSON SHA'ları ile V10 kayıtları."""
    v10 = {}
    for m in modeller:
        g = V10_YOL.search(m["path"])
        if m["version"] == "V10" and g: v10[(g.group(1), int(g.group(2)))] = m["sha256"]
    sonuc = {f"{c}/{t}": dict(kayit=v10.get((c, t)), stage1=h, esit=v10.get((c, t)) == h) for (c, t), (_, h) in sorted(stage1.items())}
    return dict(eslesen=sum(v["esit"] for v in sonuc.values()), toplam=len(sonuc), profil=sonuc)


def secim_manifesti(modeller, kok=None, stage1=None):
    """model_secim.aday_listesi biçimi. Dosya pakette yoksa yol yine verilir → dosya_dogrula DATA_BLOCKED üretir.
    Hedef ve doğrulama ölçütü kayıtta YOK → model_secim bunları ELER (uydurma metrik yok)."""
    s1 = {h: k for k, (_, h) in (stage1 or {}).items()}
    out = []
    for m in modeller:
        coin = tf = None
        g = V10_YOL.search(m["path"])
        if g: coin, tf = g.group(1), int(g.group(2))
        else:
            g2 = re.search(r"/(BTC|ETH|SOL|[A-Z]{2,5})_(\d+)_model\.json$", m["path"])
            if g2: coin, tf = g2.group(1), int(g2.group(2))
        out.append(dict(yol=m["path"].replace("!/", "/"), sha256=m["sha256"], boyut=m["bytes"], surum=m["version"], coin=coin, tf_dk=tf,
                        guvenli_yukleme=m.get("load_policy") != "BLOCKED_UNTRUSTED_SERIALIZATION", hedef=None, dogrulama=None,
                        stage1_esit=m["sha256"] in s1))
    return dict(modeller=out, arsiv_uyesi=None)
