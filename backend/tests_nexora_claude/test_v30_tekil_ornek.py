"""V30 Görev 4: ikinci aktif robot örneği kontrolleri. YALNIZ yerel/izole: sunucuya bağlanılmaz, systemd'ye dokunulmaz.
(1) Aynı DB'yi eşzamanlı işleyen iki işçi = tek işçi (BEGIN IMMEDIATE + imleç): çift işlem / çift PnL / çift bildirim yok.
(2) systemd drop-in tasarımı: program komutu değişmeden flock -n ile sarmalayıcılı birimler arasında tekil (elle, sarmalayıcısız
    başlatılan süreci kilit DEĞİL ön kontrolün süreç taraması yakalar); kilit yolları yazılabilir alanda ve ayrık.
(3) flock mekanizması: ikinci örnek 75 ile reddedilir; tutan süreç ölünce kilit kendiliğinden düşer.
(4) Salt okunur ön kontrol betiği: aktif/enable birim, başıboş süreç veya tutulan kilit → 3 (başlatma yok)."""
import configparser, json, os, shutil, signal, subprocess, sys, threading, time
from contextlib import closing

import pytest

BURASI = os.path.dirname(os.path.abspath(__file__))
KOK = os.path.dirname(os.path.dirname(BURASI))
sys.path.insert(0, os.path.dirname(BURASI)); sys.path.insert(0, BURASI)
from nexora_claude import depo                                                     # noqa: E402
from test_kontrol_zinciri import LEG_SCALP, LEG_HL                                 # noqa: E402
from test_v25_gercek_motor import M, T, gozlem_kaydi                               # noqa: E402
from test_v26_gercek_bridge import gmotor, temiz_ortam                             # noqa: E402,F401

DEPLOY = os.path.join(KOK, "deploy")
DROPIN = os.path.join(DEPLOY, "v30_tekil_ornek")
ONKONTROL = os.path.join(DEPLOY, "v30_onkontrol.sh")
FLOCK = shutil.which("flock")


# --- 1) Eşzamanlı iki işçi ----------------------------------------------------------------------------------------
def _senaryo(x, db, leg, fiyat, son_dk, paralel):
    cfg = {k: v for k, v in leg.items() if k not in ("group", "action")}
    g = leg["group"]
    kay = [gozlem_kaydi(x.R, T - M, bid=100.0)]
    with x.R.tx(db):                                             # üretim biçimi: motor tabloları + depo v1 (11 tablo)
        pass
    with closing(depo.ac(db)) as c:
        depo.migrate(c)

    def isle(kayitlar, now):
        def bir():
            with x.R.tx(db) as c:
                x.R.process(c, kayitlar, now)
        if not paralel:
            return bir()
        hata, bariyer = [], threading.Barrier(2)

        def kos():
            try:
                bariyer.wait(); bir()
            except BaseException as e:                       # noqa: BLE001 — iş parçacığı hatası teste taşınır
                hata.append(e)
        ip = [threading.Thread(target=kos) for _ in range(2)]
        [i.start() for i in ip]; [i.join() for i in ip]
        assert not hata, hata

    isle(list(kay), T - M + 63_000)
    with x.R.tx(db) as c:
        x.R.command(c, g, "start", cfg, T - M + 63_000)
    for k in range(son_dk + 2):
        kay.append(gozlem_kaydi(x.R, T + k * M, bid=fiyat(k)))
        isle(kay[-25:], T + k * M + 63_000)
    with closing(depo.ac(db)) as c:
        return {"trades": [tuple(r) for r in c.execute("SELECT id,g,data FROM trades ORDER BY id")],
                "robot": [tuple(r) for r in c.execute("SELECT g,data FROM robot ORDER BY g")],
                "outbox": [tuple(r) for r in c.execute("SELECT event_id,trade_id,payload_json FROM nc_outbox "
                                                      "ORDER BY event_id")]}


@pytest.mark.parametrize("leg,fiyat,son_dk", [
    (LEG_SCALP, lambda k: 100.0 + 0.5 * (k + 1), 3),
    (LEG_HL, lambda k: 100.0 + 0.8 * (k + 1), 17),
], ids=["scalp", "hl"])
def test_ayni_db_eszamanli_iki_isci_tek_isciyle_ayni(tmp_path, gmotor, leg, fiyat, son_dk):
    tek = _senaryo(gmotor, str(tmp_path / "tek.sqlite3"), leg, fiyat, son_dk, paralel=False)
    iki = _senaryo(gmotor, str(tmp_path / "iki.sqlite3"), leg, fiyat, son_dk, paralel=True)
    assert tek["trades"], "senaryo işlem üretmedi (boş karşılaştırma kanıt değildir)"
    assert any(json.loads(d)["status"] == "CLOSED" for _, _, d in tek["trades"])
    assert iki == tek                                            # aynı işlemler, aynı PnL/özsermaye, aynı bildirimler


# --- 2) systemd drop-in tasarımı ------------------------------------------------------------------------------------
def _ini(yol):
    p = configparser.ConfigParser(strict=False, interpolation=None)
    p.optionxform = str
    with open(yol, encoding="utf-8") as f:
        satirlar = [s for s in f if not s.lstrip().startswith("#")]
    # ExecStart= sıfırlama satırı ve tekrar ExecStart: configparser tekrarları ezer; sırayı elle doğrula.
    p.read_string("".join(s for s in satirlar if not s.startswith("ExecStart=")))
    return p, [s.strip() for s in satirlar if s.startswith("ExecStart=")]


@pytest.mark.parametrize("ad", ["sunucu", "scalp", "hl"])
def test_dropin_komutu_degistirmez_flock_ile_tekil(ad):
    birim, birim_exec = _ini(os.path.join(DEPLOY, f"nexora-{ad}.service"))
    dropin, exec_satirlari = _ini(os.path.join(DROPIN, f"nexora-{ad}.service.d-10-tekil.conf"))
    assert exec_satirlari[0] == "ExecStart=" and len(exec_satirlari) == 2       # önce sıfırla, sonra tek komut
    asil = birim_exec[0].split("=", 1)[1]
    yeni = exec_satirlari[1].split("=", 1)[1].split()
    kilit = f"/opt/nexora/backend/.nexora-{ad}.tekil.lock"
    assert yeni[:5] == ["/usr/bin/flock", "-n", "-E", "75", kilit]
    assert " ".join(yeni[5:]) == asil                                             # program komutu birebir aynı
    assert kilit.startswith(birim["Service"]["ReadWritePaths"] + "/")           # ProtectSystem=strict altında yazılabilir
    assert dropin["Service"]["RestartPreventExitStatus"] == "75"                # Restart=always döngüsü kırılır


def test_kilit_yollari_ayrik():
    yollar = set()
    for ad in ("sunucu", "scalp", "hl"):
        _, ex = _ini(os.path.join(DROPIN, f"nexora-{ad}.service.d-10-tekil.conf"))
        yollar.add(ex[1].split()[4])
    assert len(yollar) == 3


# --- 3) flock mekanizması -------------------------------------------------------------------------------------------
def _tut(kilit):
    """Kilidi tutan program (systemd'deki gibi ayrı süreç grubu). El sıkışma: 'R' satırı kilit alındıktan SONRA yazılır."""
    p = subprocess.Popen([FLOCK, "-n", "-E", "75", kilit, "sh", "-c", "echo R; exec sleep 30"],
                         start_new_session=True, stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "R", "tutucu kilidi alamadı"
    return p


def _oldur(p, kilit):
    os.killpg(p.pid, signal.SIGKILL); p.wait(); p.stdout.close()
    son = time.monotonic() + 5                                   # çocuk (sleep) da ölene dek kilit düşmeyebilir
    while time.monotonic() < son and subprocess.run([FLOCK, "-n", kilit, "true"]).returncode != 0:
        time.sleep(0.02)


@pytest.mark.skipif(FLOCK is None, reason="util-linux flock yok")
def test_flock_ikinci_ornegi_75_ile_reddeder_ve_olumde_birakir(tmp_path):
    kilit = str(tmp_path / ".nexora-scalp.tekil.lock")
    birinci = _tut(kilit)
    try:
        ikinci = subprocess.run([FLOCK, "-n", "-E", "75", kilit, "true"])
        assert ikinci.returncode == 75
    finally:
        _oldur(birinci, kilit)
    assert subprocess.run([FLOCK, "-n", "-E", "75", kilit, "true"]).returncode == 0   # bayat dosya engel değil


# --- 4) Ön kontrol betiği (sahte systemctl/pgrep; gerçek flock) --------------------------------------------------------
def _sahte_bin(tmp_path, aktif=(), etkin=(), surec="", flock_var=True, systemd_yok=False):
    b = tmp_path / "bin"; b.mkdir()
    (b / "systemctl").write_text(
        "#!/bin/sh\n"
        f'case "$1" in is-active) for u in {" ".join(aktif) or "_"}; do [ "$u" = "$2" ] && echo active && exit 0; done;'
        ' echo inactive; exit 3;;\n'
        f' is-enabled) for u in {" ".join(etkin) or "_"}; do [ "$u" = "$2" ] && echo enabled && exit 0; done;'
        ' echo disabled; exit 1;; esac\n')
    if systemd_yok:                                              # systemd'ye ulaşılamıyor: çıktı yok
        (b / "systemctl").write_text("#!/bin/sh\nexit 1\n")
    (b / "pgrep").write_text("#!/bin/sh\n" + (f"echo '{surec}'\nexit 0\n" if surec else "exit 1\n"))
    for ad in ("bash", "sh", "date", "grep", "sed", "true") + (("flock",) if flock_var else ()):
        os.symlink(shutil.which(ad), b / ad)
    for f in ("systemctl", "pgrep"):
        (b / f).chmod(0o755)
    return str(b)


def _onkontrol(tmp_path, **kw):
    kok = tmp_path / "kok"; kok.mkdir(exist_ok=True)
    yol = _sahte_bin(tmp_path, **kw)
    r = subprocess.run([os.path.join(yol, "bash"), ONKONTROL], capture_output=True, text=True,
                       env={"PATH": yol, "NEXORA_KOK": str(kok)})
    return r.returncode, r.stdout, str(kok)


@pytest.mark.skipif(FLOCK is None, reason="util-linux flock yok")
@pytest.mark.parametrize("kw,kod,isaret", [
    ({}, 0, "ONKONTROL: TEMIZ"),
    ({"aktif": ["nexora-scalp.service"]}, 3, "RISK birim çalışıyor: nexora-scalp.service"),
    ({"etkin": ["nexora-robot-proxy.timer"]}, 3, "RISK birim enable: nexora-robot-proxy.timer"),
    ({"surec": "4242 /usr/bin/python3 -u hl_takip.py"}, 3, "RISK eşleşen süreçler"),
    ({"flock_var": False}, 2, "ARAC_EKSIK flock"),
    ({"systemd_yok": True}, 3, "RISK birim durumu doğrulanamadı"),
], ids=["temiz", "aktif_birim", "enable_timer", "elle_surec", "arac_eksik", "systemd_ulasilamaz"])
def test_onkontrol_betigi(tmp_path, kw, kod, isaret):
    k, out, _ = _onkontrol(tmp_path, **kw)
    assert k == kod and isaret in out, out


@pytest.mark.skipif(FLOCK is None, reason="util-linux flock yok")
def test_onkontrol_tutulan_kilidi_yakalar_ve_dosya_yazmaz(tmp_path):
    kok = tmp_path / "kok"; kok.mkdir()
    kilit = str(kok / ".nexora-hl.tekil.lock")
    tutan = _tut(kilit)
    try:
        once = sorted(os.listdir(kok))
        k, out, _ = _onkontrol(tmp_path)
        assert k == 3 and "RISK kilit tutuluyor" in out and ".nexora-hl.tekil.lock" in out, out
        assert sorted(os.listdir(kok)) == once                    # salt okunur: yeni kilit dosyası yaratmaz
    finally:
        _oldur(tutan, kilit)


@pytest.mark.skipif(FLOCK is None, reason="util-linux flock yok")
def test_onkontrol_serbest_kilit_dosyasi_temiz(tmp_path):
    kok = tmp_path / "kok"; kok.mkdir()
    (kok / ".nexora-scalp.tekil.lock").write_text("")             # önceki çalışmadan kalan bayat dosya
    k, out, _ = _onkontrol(tmp_path)
    assert k == 0 and "KILIT scalp serbest" in out and "KILIT hl dosya_yok" in out, out
