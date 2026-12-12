"""V30 Görev 5: Android (APK) ↔ backend sözleşme karşılaştırması. Android kodu DEĞİŞTİRİLMEZ; Kotlin kaynağı metin olarak
okunur. (1) APK'nın çağırdığı her yol backend'de yönlendirilmiş olmalı. (2) Sistem sağlık ekranının (Sistem.kt) okuduğu
/sistem alanları gerçek sunucu yanıtında doğru türde bulunmalı; systemd'siz test ortamında
servis durumu 'aktif' raporlanmaz (sahte başarı yok). Rota denetimi bir duman testidir: metin eşleşmesi, yöntem ayrımı yapmaz."""
import glob, os, re, sys

BURASI = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(BURASI)
APK = os.path.join(os.path.dirname(BACKEND), "android", "app", "src", "main", "java")
sys.path.insert(0, BACKEND); sys.path.insert(0, BURASI)
from test_v28_gercek_motor import _cagir, sunucu                                   # noqa: E402,F401

YOL = re.compile(r'"(/[a-z][a-zA-Z0-9_\-]*(?:/[a-zA-Z0-9_\-]+)*)')
YORUM = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)


def _kotlin():
    dosyalar = glob.glob(os.path.join(APK, "**", "*.kt"), recursive=True)
    assert len(dosyalar) > 20, "Android kaynağı bulunamadı"
    return {os.path.basename(f): YORUM.sub("", open(f, encoding="utf-8").read()) for f in dosyalar}


def _backend_rotalari():
    return "".join(open(os.path.join(BACKEND, *p), encoding="utf-8").read()
                   for p in (("server.py",), ("nexora_claude", "sunucu_baglama.py"), ("nexora_claude", "robot_bridge.py")))


def test_apk_her_yol_backendde_yonlendirilir():
    kaynak, rota = _kotlin(), _backend_rotalari()
    apk_yollari = {m.group(1) for metin in kaynak.values() for m in YOL.finditer(metin)}
    assert {"/nexora-robot", "/nexora-robot/control", "/sistem", "/hl", "/hl-paper", "/havuz"} <= apk_yollari
    eksik = sorted(p for p in apk_yollari if f'"{p}"' not in rota and f"'{p}'" not in rota)
    assert eksik == [], f"APK'nın çağırdığı ama backend'in yönlendirmediği yollar: {eksik}"


def test_sistem_ekrani_alanlari_gercek_yanitta(sunucu):
    s, d = _cagir(sunucu, "/sistem")
    assert s == 200
    for ad, tur in (("surum", dict), ("paper", dict), ("servisler", list), ("zamanlar", dict), ("panel", dict)):
        assert isinstance(d.get(ad), tur), (ad, type(d.get(ad)))
    for k in ("ozkaynak", "gunluk_kayip_pct", "limit_pct", "limit_doldu", "acil_durdurma", "acik_poz"):
        assert k in d["paper"], k
    for k in ("kurulan", "mesaj", "ts"):
        assert k in d["surum"], k
    for k in ("kesif", "kesif_durum", "yz_sonuc", "son_sinyal", "son_etiket", "hl_son"):
        assert k in d["zamanlar"], k
    assert {"dolu_pct", "bos_gb"} <= set(d["panel"]["disk"]) and "paper_db_mb" in d["panel"]
    birimler = {x["birim"]: x for x in d["servisler"]}
    assert {"nexora-sunucu", "nexora-scalp", "nexora-hl"} <= set(birimler), sorted(birimler)
    for x in d["servisler"]:
        assert isinstance(x["ad"], str) and isinstance(x["durum"], str)
    # Test ortamında systemd yok: durum 'bilinmiyor' kalmalı, sahte 'aktif' üretilmemeli (eksik kanıt PASS değildir).
    assert all(x["durum"] != "aktif" for x in d["servisler"]), d["servisler"]
