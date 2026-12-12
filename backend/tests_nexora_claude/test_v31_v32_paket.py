"""V31: deploy/v32 geçiş paketi — sözdizimi, servis başlatmama, kuru çalışma, tek aktif sunucu işareti, yedek/dağıtım/
devir/geri alma. Hepsi kum havuzunda (geçici dizinler + sahte systemctl/pgrep/journalctl/id). Sunucuya bağlanılmaz."""
import hashlib, os, re, shutil, sqlite3, subprocess, sys, tarfile
from contextlib import closing

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_kontrol_zinciri import LEG_SCALP                               # noqa: E402
from test_v26_gercek_bridge import gmotor, temiz_ortam                   # noqa: E402,F401
from test_v30_tekil_ornek import _senaryo                                # noqa: E402

KOK = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
V32 = os.path.join(KOK, "deploy", "v32")
BETIKLER = ["ortak.sh", "00_onkontrol.sh", "01_yedek.sh", "02_dagit.sh", "03_eski_sunucu_kapat.sh", "09_geri_al.sh"]
pytestmark = pytest.mark.skipif(shutil.which("flock") is None, reason="util-linux flock yok")


def test_betik_sozdizimi():
    for b in BETIKLER:
        r = subprocess.run(["bash", "-n", os.path.join(V32, b)], capture_output=True, text=True)
        assert r.returncode == 0, (b, r.stderr)


IZINLI_FIILLER = {"stop", "disable", "mask", "daemon-reload", "is-active", "is-enabled", "show"}


def test_hicbir_betik_servis_baslatmaz_veya_enable_etmez():
    """Her systemctl çağrısının fiili sabit ve izinli listede olmalı (start/enable/restart/unmask/isolate/değişken fiil
    yasak); --now ve systemctl'in mutlak yolla çağrılması (sahte PATH'i atlar) da yasak."""
    sayac = [0]
    for b in BETIKLER:
        for no, satir in enumerate(open(os.path.join(V32, b), encoding="utf-8"), 1):
            kod = satir.split("#", 1)[0]
            assert "--now" not in kod and "/systemctl" not in kod, f"{b}:{no}: {satir.strip()}"
            for m in re.finditer(r"(?:^|[;&|(`]|\b(?:calistir|dene)\s)\s*systemctl\b((?:\s+-[-\w=]+)*)\s+(\S+)", kod):
                sayac[0] += 1
                assert m.group(2) in IZINLI_FIILLER, f"{b}:{no}: fiil {m.group(2)!r}: {satir.strip()}"
    assert sayac[0] >= 10                                                   # desen gerçekten çağrıları buluyor


def test_surec_deseni_kendi_cagrisini_ve_paket_yolunu_eslemez():
    desen = re.search(r"pgrep -af '([^']+)'", open(os.path.join(V32, "00_onkontrol.sh")).read()).group(1)
    eslesmeli = ["4242 /usr/bin/python3 -u server.py", "77 /usr/bin/flock -n -E 75 /x.lock /usr/bin/python3 -u hl_takip.py",
                 "9 python3 -B /opt/nexora/backend/nexora_robot_worker.py", "10 python3 scalp_takip.py"]
    eslesmemeli = ["5 bash 02_dagit.sh /tmp/nexora_robot_v32.tar.gz abc /yedek", "6 vim server.py",
                   "7 bash /home/u/nexora_robot/deploy/v32/00_onkontrol.sh"]
    r = subprocess.run(["grep", "-E", desen], input="\n".join(eslesmeli + eslesmemeli) + "\n",
                       capture_output=True, text=True)
    assert r.stdout.splitlines() == eslesmeli


# --- kum havuzu ---------------------------------------------------------------------------------------------------
class Kum:
    def __init__(self, t, aktif=(), etkin=(), rwp=True, grep_destek=True, uid=None, basarisiz=()):
        self.t = t
        self.kok, self.robot, self.sd, self.yedek = (t / a for a in ("opt/backend", "robot", "systemd", "yedek"))
        for d in (self.kok, self.robot, self.sd, self.yedek):
            d.mkdir(parents=True)
        self.env = t / "nexora.env"; self.env.write_text("NEXORA_BBO_OBSERVE=1\n")
        self.log = t / "systemctl.log"
        b = t / "bin"; b.mkdir()
        rw = str(self.robot) if rwp else "/opt/nexora/backend"
        (b / "systemctl").write_text(
            "#!/bin/sh\n"
            f'case "$1" in is-active) for u in {" ".join(aktif) or "_"}; do [ "$u" = "$2" ] && echo active && exit 0; done;'
            ' echo inactive; exit 3;;\n'
            f' is-enabled) for u in {" ".join(etkin) or "_"}; do [ "$u" = "$2" ] && echo enabled && exit 0; done;'
            ' echo disabled; exit 1;;\n'
            f' show) echo "/opt/nexora/backend {rw}"; exit 0;;\n'
            f' *) echo "$*" >> "{self.log}";'
            f' for f in {" ".join(basarisiz) or "_"}; do [ "$f" = "$1" ] && echo "Unit $2 failed" >&2 && exit 1; done; exit 0;;'
            ' esac\n')
        (b / "pgrep").write_text("#!/bin/sh\nexit 1\n")
        (b / "journalctl").write_text("#!/bin/sh\nexit 1\n" if grep_destek else
                                      "#!/bin/sh\necho 'Compiled without pattern matching support' >&2\nexit 1\n")
        (b / "id").write_text(f"#!/bin/sh\necho {os.getuid() if uid is None else uid}\n")
        for f in ("systemctl", "pgrep", "journalctl", "id"):
            (b / f).chmod(0o755)
        self.path = f"{b}:{os.environ['PATH']}"

    def calistir(self, betik, *a):
        env = {"PATH": self.path, "HOME": str(self.t), "NEXORA_KOK": str(self.kok), "NEXORA_ROBOT_DIZIN": str(self.robot),
               "NEXORA_SYSTEMD_DIZIN": str(self.sd), "NEXORA_YEDEK_KOK": str(self.yedek),
               "NEXORA_ENV_DOSYASI": str(self.env), "NEXORA_PROXY_UID": str(os.getuid()),
               "NEXORA_SUNUCU_KULLANICI": "nexora"}
        r = subprocess.run(["bash", os.path.join(V32, betik), *a], capture_output=True, text=True, env=env, timeout=120)
        return r.returncode, r.stdout + r.stderr

    def systemctl_degisiklikleri(self):
        return self.log.read_text().splitlines() if self.log.exists() else []

    def agac(self):
        return sorted(str(p.relative_to(self.t)) for p in self.t.rglob("*") if p.name != "systemctl.log")


@pytest.fixture
def robot_db(tmp_path, gmotor):
    _senaryo(gmotor, gmotor.db, LEG_SCALP, lambda k: 100.0 + 0.5 * (k + 1), 3, False)
    with closing(sqlite3.connect(gmotor.db)) as c:
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)"); c.execute("PRAGMA journal_mode=DELETE")
    return gmotor.db


def _kum(tmp_path, robot_db=None, **kw):
    k = Kum(tmp_path / "kum", **kw)
    if robot_db:
        shutil.copy(robot_db, k.robot / "robot.sqlite3")
        os.chmod(k.robot / "robot.sqlite3", 0o600)
    (k.kok / "server.py").write_text("eski\n")
    (k.kok / "nexora_scalp_master.db").write_text("canli-veri\n")
    (k.sd / "nexora-scalp.service").write_text("[Service]\n")
    return k


# --- 00 ön kontrol ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kw,isaret_dosyasi,kod,beklenen", [
    ({}, None, 0, "ONKONTROL: TEMIZ"),
    ({}, "DEVREDILDI eski-makine 2026-12-11T00:00:00Z", 0, "ONKONTROL: TEMIZ"),
    ({}, "AKTIF eski-makine 2026-12-11T00:00:00Z", 3, "başka makinede AKTIF"),
    ({"aktif": ["nexora-robot-proxy.timer"]}, None, 3, "RISK birim çalışıyor: nexora-robot-proxy.timer"),
    ({"rwp": False}, None, 5, "ReadWritePaths robot dizinini içermiyor"),
    ({"grep_destek": False}, None, 5, "journalctl --grep kullanılamıyor"),
    ({"uid": 12345}, None, 5, "DB'yi okuyamaz"),
], ids=["temiz", "devredildi", "baska_makine_aktif", "timer_calisiyor", "rwp_yok", "grep_yok", "uid_farkli"])
def test_onkontrol(tmp_path, robot_db, kw, isaret_dosyasi, kod, beklenen):
    k = _kum(tmp_path, robot_db, **kw)
    if isaret_dosyasi:
        (k.robot / "AKTIF_SUNUCU").write_text(isaret_dosyasi + "\n")
    once = k.agac()
    rc, out = k.calistir("00_onkontrol.sh")
    assert rc == kod and beklenen in out, out
    assert k.agac() == once and k.systemctl_degisiklikleri() == []          # salt okunur


def test_onkontrol_gozlem_bayragi_yoksa_sozlesme_eksik_deger_basilmaz(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db)
    k.env.write_text("NEXORA_BBO_OBSERVE=0\nGIZLI_ANAHTAR=cok-gizli-deger\n")
    rc, out = k.calistir("00_onkontrol.sh")
    assert rc == 5 and "NEXORA_BBO_OBSERVE=1 yok" in out and "cok-gizli-deger" not in out


# --- 01 yedek -----------------------------------------------------------------------------------------------------
def _yedek(k):
    rc, out = k.calistir("01_yedek.sh", "--uygula")
    assert rc == 0, out
    (hedef,) = list(k.yedek.iterdir())
    return hedef


def test_yedek_kuru_calisma_hicbir_sey_yazmaz(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db); once = k.agac()
    rc, out = k.calistir("01_yedek.sh")
    assert rc == 0 and "MOD: KURU ÇALIŞMA" in out and "+ python3" in out
    assert k.agac() == once


def test_yedek_uygula_backup_api_manifest_ve_defter_denetimi(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db)
    db_once = hashlib.sha256((k.robot / "robot.sqlite3").read_bytes()).hexdigest()
    hedef = _yedek(k)
    assert oct(hedef.stat().st_mode & 0o777) == "0o700"
    assert subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=hedef).returncode == 0
    assert "defter_denetim.json" in (hedef / "SHA256SUMS").read_text()          # karar sonradan değiştirilemez
    assert '"karar": "TUTARLI"' in (hedef / "defter_denetim.json").read_text()
    with closing(sqlite3.connect(hedef / "robot.sqlite3")) as c:
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert hashlib.sha256((k.robot / "robot.sqlite3").read_bytes()).hexdigest() == db_once   # kaynak değişmedi
    assert k.systemctl_degisiklikleri() == []


def test_yedek_ikinci_ornek_varsa_durur(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db, aktif=["nexora-sunucu.service"])
    rc, out = k.calistir("01_yedek.sh", "--uygula")
    assert rc != 0 and "DUR:" in out and list(k.yedek.iterdir()) == []


def test_yedek_robot_db_yoksa_bos_dizin_birakmaz(tmp_path):
    k = _kum(tmp_path)
    rc, out = k.calistir("01_yedek.sh", "--uygula")
    assert rc == 3 and "robot DB yok" in out and list(k.yedek.iterdir()) == []


def test_yedek_tutarsiz_defterde_basarisiz(tmp_path, robot_db):
    with closing(sqlite3.connect(robot_db)) as c:
        c.execute("INSERT INTO nc_trade(trade_id,owner,grp,signal_id,asset,direction,horizon_min,amount_usd,leverage,"
                  "config_rev,status,requested_ms) VALUES('t','o','scalp','s','BTC','LONG',5,'10',1,1,'OPEN',1)")
        c.commit()
    k = _kum(tmp_path, robot_db)
    rc, out = k.calistir("01_yedek.sh", "--uygula")
    assert rc == 4 and "DEFTER_DENETIMI TUTARSIZ" in out, out


def test_yedek_bos_defter_kanit_yok_6(tmp_path, gmotor):
    with gmotor.R.tx(gmotor.db):                                            # motor tabloları, işlem yok
        pass
    from nexora_claude import depo
    with closing(depo.ac(gmotor.db)) as c:
        depo.migrate(c)
    with gmotor.R.tx(gmotor.db) as c:                                       # iki grup satırı oluşsun
        gmotor.R.process(c, [], 1)
    k = _kum(tmp_path, gmotor.db)
    rc, out = k.calistir("01_yedek.sh", "--uygula")
    assert rc == 6 and "DEFTER_DENETIMI KANIT_YOK" in out, out


# --- 02 dağıtım ---------------------------------------------------------------------------------------------------
def _paket(tmp_path, koruma=True, db_ekle=None):
    kaynak = tmp_path / "paketkaynak" / "backend"
    (kaynak / "nexora").mkdir(parents=True)
    for f in ("nexora_robot_worker.py", "nexora_robot.py", "server.py"):
        (kaynak / f).write_text("yeni\n")
    for f in ("hl.py", "hl_paper.py"):
        (kaynak / "nexora" / f).write_text("GELECEK_TOLERANS_SN = 5\n" if koruma else "eski\n")
    if db_ekle:
        (kaynak / db_ekle).write_text("paket-db\n")
    p = tmp_path / "paket.tar.gz"
    with tarfile.open(p, "w:gz") as t:
        t.add(kaynak, arcname="backend")
    return str(p), hashlib.sha256(p.read_bytes()).hexdigest()


def test_dagit_sha_uyusmazsa_durur(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db); y = _yedek(k); p, _ = _paket(tmp_path)
    rc, out = k.calistir("02_dagit.sh", p, "0" * 64, str(y), "--uygula")
    assert rc == 3 and "SHA256 uyuşmuyor" in out and (k.kok / "server.py").read_text() == "eski\n"


def test_dagit_dogrulanmis_yedek_olmadan_durur(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db); p, sha = _paket(tmp_path)
    bos = tmp_path / "sahte_yedek"; bos.mkdir()
    rc, out = k.calistir("02_dagit.sh", p, sha, str(bos), "--uygula")
    assert rc == 3 and "yedek doğrulanamadı" in out and (k.kok / "server.py").read_text() == "eski\n"
    y = _yedek(k)
    (y / "defter_denetim.json").write_text('{"karar": "TUTARLI", "kurcalandi": 1}')   # manifest bozulur
    rc, out = k.calistir("02_dagit.sh", p, sha, str(y), "--uygula")
    assert rc == 3 and "yedek doğrulanamadı" in out


@pytest.mark.parametrize("kw,mesaj", [({"koruma": False}, "V22 gelecek-zaman kilidi"),
                                      ({"db_ekle": "nexora_scalp_master.db"}, "veritabanı dosyası var"),
                                      ({"db_ekle": "robot.sqlite"}, "veritabanı dosyası var"),
                                      ({"db_ekle": "x.db3"}, "veritabanı dosyası var")],
                         ids=["v22_yok", "db_var", "sqlite_var", "db3_var"])
def test_dagit_guvensiz_paketi_reddeder(tmp_path, robot_db, kw, mesaj):
    k = _kum(tmp_path, robot_db); y = _yedek(k); p, sha = _paket(tmp_path, **kw)
    rc, out = k.calistir("02_dagit.sh", p, sha, str(y), "--uygula")
    assert rc == 3 and mesaj in out and (k.kok / "server.py").read_text() == "eski\n"


def test_dagit_kuru_calisma_degistirmez(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db); y = _yedek(k); p, sha = _paket(tmp_path); once = k.agac()
    rc, out = k.calistir("02_dagit.sh", p, sha, str(y))
    assert rc == 0 and "+ systemctl daemon-reload" in out
    assert k.agac() == once and k.systemctl_degisiklikleri() == []


def test_dagit_uygula_kod_dropin_isaret_servis_baslatmaz(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db, rwp=False)                                 # sözleşme eksik (5) dağıtımı engellemez
    y = _yedek(k); p, sha = _paket(tmp_path)
    rc, out = k.calistir("02_dagit.sh", p, sha, str(y), "--uygula")
    assert rc == 0, out
    assert (k.kok / "server.py").read_text() == "yeni\n"
    assert (k.kok / "nexora_scalp_master.db").read_text() == "canli-veri\n"   # canlı veri korunur
    for yol in ("nexora-sunucu.service.d/10-tekil.conf", "nexora-sunucu.service.d/20-robot-db.conf",
                "nexora-scalp.service.d/10-tekil.conf", "nexora-hl.service.d/10-tekil.conf",
                "nexora-robot-proxy.service.d/10-tekil.conf"):
        assert (k.sd / yol).is_file(), yol
    assert k.systemctl_degisiklikleri() == ["daemon-reload"]                # start/enable YOK
    assert (k.robot / "AKTIF_SUNUCU").read_text().startswith("AKTIF ")


def test_dagit_kanitsiz_defter_yalniz_bayrakla(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db); y = _yedek(k); p, sha = _paket(tmp_path)
    (y / "defter_denetim.json").write_text('{"karar": "KANIT_YOK", "neden": "defter boş"}')
    subprocess.run("sha256sum robot.sqlite3 backend.tar.gz systemd.tar.gz defter_denetim.json > SHA256SUMS",
                   shell=True, cwd=y, check=True)
    rc, out = k.calistir("02_dagit.sh", p, sha, str(y), "--uygula")
    assert rc == 3 and "KANIT_YOK" in out and (k.kok / "server.py").read_text() == "eski\n"
    rc, out = k.calistir("02_dagit.sh", p, sha, str(y), "--kanitsiz-defter-kabul", "--uygula")
    assert rc == 0 and (k.kok / "server.py").read_text() == "yeni\n", out


# --- 03 devir ------------------------------------------------------------------------------------------------------
MAKINE = subprocess.run(["sh", "-c", "hostname -s 2>/dev/null || uname -n"], capture_output=True, text=True).stdout.strip()


def test_eski_sunucu_devri(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db)
    rc, _ = k.calistir("03_eski_sunucu_kapat.sh", MAKINE)
    assert rc == 0 and k.systemctl_degisiklikleri() == [] and not (k.robot / "AKTIF_SUNUCU").exists()
    rc, out = k.calistir("03_eski_sunucu_kapat.sh", MAKINE, "--uygula")
    eylemler = {s.split()[0] for s in k.systemctl_degisiklikleri()}
    assert rc == 0 and eylemler == {"stop", "disable", "mask"}, out
    assert (k.robot / "AKTIF_SUNUCU").read_text().startswith("DEVREDILDI ")


def test_eski_sunucu_yanlis_makinede_reddeder(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db)
    rc, out = k.calistir("03_eski_sunucu_kapat.sh", "baska-makine", "--uygula")
    assert rc == 2 and k.systemctl_degisiklikleri() == []


def test_eski_sunucu_mask_ve_eksik_birim_hatasi_devri_kesmez(tmp_path, robot_db):
    """/etc altında gerçek birim dosyası → mask başarısız; eksik birim → stop/disable başarısız. Birimler kapalı
    doğrulandığı için işaret yazılır; hata UYARI olarak raporlanır."""
    k = _kum(tmp_path, robot_db, basarisiz=("mask", "stop", "disable"))
    rc, out = k.calistir("03_eski_sunucu_kapat.sh", MAKINE, "--uygula")
    assert rc == 0 and "UYARI: komut başarısız (sürdürülüyor): systemctl mask" in out, out
    assert (k.robot / "AKTIF_SUNUCU").read_text().startswith("DEVREDILDI ")


def test_eski_sunucu_birim_acik_kalirsa_isaret_yazilmaz(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db, aktif=["nexora-hl.service"])
    rc, out = k.calistir("03_eski_sunucu_kapat.sh", MAKINE, "--uygula")
    assert rc == 3 and "nexora-hl.service" in out and not (k.robot / "AKTIF_SUNUCU").exists()


# --- 09 geri alma --------------------------------------------------------------------------------------------------
def test_geri_alma_kod_geri_db_yalniz_bayrakla(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db)
    yedek = _yedek(k)
    p, sha = _paket(tmp_path)
    assert k.calistir("02_dagit.sh", p, sha, str(yedek), "--uygula")[0] == 0
    (k.robot / "robot.sqlite3").write_bytes(b"bozuk")                       # dağıtım sonrası bozulma benzetimi
    (k.robot / "robot.sqlite3-wal").write_bytes(b"bayat-wal")
    (k.kok / "nexora_scalp_master.db").write_text("yeni-canli\n")
    rc, out = k.calistir("09_geri_al.sh", str(yedek), "--uygula")
    assert rc == 0, out
    assert (k.kok / "server.py").read_text() == "eski\n"
    assert (k.kok / "nexora_scalp_master.db").read_text() == "yeni-canli\n"  # servis DB'si üzerine yazılmaz
    assert (k.robot / "robot.sqlite3").read_bytes() == b"bozuk"              # bayraksız DB geri yüklenmez
    assert not list(k.sd.glob("*.d/*.conf"))
    assert not any(s.split()[0] in ("start", "enable") for s in k.systemctl_degisiklikleri())
    rc, out = k.calistir("09_geri_al.sh", str(yedek), "--db-geri-yukle", "--uygula")
    assert rc == 0, out
    with closing(sqlite3.connect(k.robot / "robot.sqlite3")) as c:
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    kenar = sorted(f.name.split(".geri-alma-")[0] for f in k.robot.glob("*.geri-alma-*"))
    assert kenar == ["robot.sqlite3", "robot.sqlite3-wal"]                   # canlı DB + bayat WAL silinmedi, kenarda
    assert not (k.robot / "robot.sqlite3-wal").exists()


def test_geri_alma_eksik_birim_yarida_kesmez(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db, basarisiz=("stop", "disable"))
    yedek = _yedek(k)
    (k.kok / "server.py").write_text("bozuk-yeni\n")
    rc, out = k.calistir("09_geri_al.sh", str(yedek), "--uygula")
    assert rc == 0 and "UYARI" in out and (k.kok / "server.py").read_text() == "eski\n", out


def test_geri_alma_bozuk_yedegi_reddeder(tmp_path, robot_db):
    k = _kum(tmp_path, robot_db)
    yedek = _yedek(k)
    with open(yedek / "backend.tar.gz", "ab") as f:
        f.write(b"x")
    rc, out = k.calistir("09_geri_al.sh", str(yedek), "--uygula")
    assert rc == 3 and "yedek bütünlüğü bozuk" in out and k.systemctl_degisiklikleri() == []
