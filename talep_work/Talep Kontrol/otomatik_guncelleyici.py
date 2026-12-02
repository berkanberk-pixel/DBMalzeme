# -*- coding: utf-8 -*-
"""Talep Kontrol - verified update client for network Aktif publications.

Installs before GUI launch whenever the remote Aktif SHA differs from the local
receipt. While the GUI is running, use --check-only (safe): never swaps files
under a live install. Stale local services on 8765-8769 are asked to shut down
before an apply attempt so leftover ports do not silently defer forever.

Security boundary: manifest hashes verify integrity, not publisher identity.
Production requires administrator-only SMB/NTFS write ACLs and BT approval.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import shutil
import socket
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile

PRODUCT = "Talep Kontrol"
REQUIRED = {
    "Talep Kontrol.vbs", "AUTO_BASLAT.ps1", "otomatik_guncelleyici.py",
    "START_GUI.ps1", "server.py", "index.html", "config.json",
    "windows_launcher.py", "http_source_adapter.py", "hermes_ai.py", "github_aktif_pull.py",
    "PYTHON_BOOTSTRAP.ps1", "WEBVIEW2_HAZIRLA.ps1",
    "amount-analysis.css", "app.js", "assets/brand/talep-kontrol-kurumsal.png", "assets/brand/talep-kontrol.ico", "assets/brand/talep-kontrol.ico.png", "brand-v1.css", "desktop-status.css", "desktop-status.js", "export-utils.js", "form-elements.css", "help-ui.css", "help-ui.js", "operations-experience.css", "operations-experience.js", "operations-tables.js", "operations-work.css", "operations-work.js", "responsive.css", "startup_runner.py", "styles.css", "ux28j.css", "ux28j.js", "webgl-themes28l.css", "webgl-themes28l.js",
    "control_read_index.py", "data_architecture_v2.py", "f604_summary.py", "form_excel.py", "kesif_drafts28q.py", "project_ids28r.py",
    "mb51_reconciliation.py", "commitment_balances.py", "capacity_projection.py", "capacity_source_facts.py", "operations_aggregation.py", "central_security.py", "central_index_snapshot.py", "indexed_engine.py", "parquet_minimal.py",
    "source_row_diff.py",
}
KEEP_DIRS = (
    "_runtime", "_runtime_packages", "csv", "kayitlar", "cache",
    "local_data", "local_cache", "logs", "quarantine", "data_v2", "data", "veri",
)
MAX_EXPANDED_BYTES = 1_000_000_000
MAX_ENTRIES = 3000
RELEASE_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,100}\Z")
LOCAL_PORTS = range(8765, 8770)


def canonical_unc(value):
    return isinstance(value,str) and value.startswith('\\\\') and not value.startswith('\\\\\\') and '\\\\' not in value[2:] and len(value[2:].split('\\'))>=2


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def log(destination: pathlib.Path, message: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    line = f"{dt.datetime.now().isoformat(timespec='seconds')} | {message}\n"
    with destination.open("a", encoding="utf-8") as handle:
        handle.write(line)
    print(message, flush=True)


def resolve_share_root(share: pathlib.Path) -> pathlib.Path:
    """Accept either ...\\9-Uygulama or ...\\9-Uygulama\\Aktif as share input."""
    share = pathlib.Path(share)
    if (share / "Aktif" / "manifest.json").is_file():
        return share
    if share.name.casefold() == "aktif" and (share / "manifest.json").is_file():
        return share.parent
    return share


def valid_manifest(share: pathlib.Path) -> tuple[dict, pathlib.Path]:
    root = resolve_share_root(share)
    manifest_path = root / "Aktif" / "manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    if data.get("schema") != 1 or data.get("product") != PRODUCT:
        raise ValueError("Aktif yayin formati gecersiz.")
    path = data.get("package")
    if not isinstance(path, str):
        raise ValueError("Yayin paket yolu eksik.")
    parts = path.split("/")
    if (len(parts) != 3 or parts[0] != "Paketler" or
        not RELEASE_PATTERN.fullmatch(parts[1]) or parts[2] != "TalepKontrol.zip"):
        raise ValueError("Yayin paket yolu izin verilen yapida degil.")
    if data.get("release_id") != parts[1]:
        raise ValueError("Yayin kimligi paket yoluyla eslesmiyor.")
    digest = data.get("sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("Yayin SHA-256 alani gecersiz.")
    size = data.get("size_bytes")
    if type(size) is not int or not 0 < size <= MAX_EXPANDED_BYTES:
        raise ValueError("Yayin boyutu gecersiz.")
    return data, root / "Aktif" / "Paketler" / parts[1] / "TalepKontrol.zip"


def validate_zip(archive: pathlib.Path) -> None:
    total = 0
    seen: set[str] = set()
    count = 0
    with zipfile.ZipFile(archive) as source:
        if source.testzip() is not None:
            raise ValueError("ZIP CRC testi basarisiz.")
        for member in source.infolist():
            if member.is_dir():
                continue
            name = member.filename
            parts = pathlib.PurePosixPath(name).parts
            if (len(parts) < 2 or parts[0] != PRODUCT or
                pathlib.PurePosixPath(name).is_absolute() or
                any(p in (".", "..") or ":" in p or "\\" in p for p in parts)):
                raise ValueError("ZIP icinde guvensiz dosya yolu: " + name)
            if (member.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError("ZIP sembolik bag iceremez.")
            relative = "/".join(parts[1:])
            key = relative.casefold()
            if key in seen:
                raise ValueError("ZIP icinde tekrar eden dosya yolu: " + relative)
            seen.add(key)
            total += member.file_size
            if total > MAX_EXPANDED_BYTES or count > MAX_ENTRIES:
                raise ValueError("ZIP boyut veya dosya adedi sinirini asiyor.")
            count += 1
        missing = {p.casefold() for p in REQUIRED} - seen
        if missing:
            raise ValueError("Guncelleme icin zorunlu dosyalar eksik: " + ", ".join(sorted(missing)))


def unpack(archive: pathlib.Path, stage: pathlib.Path) -> None:
    validate_zip(archive)
    with zipfile.ZipFile(archive) as source:
        for member in source.infolist():
            if member.is_dir():
                continue
            parts = pathlib.PurePosixPath(member.filename).parts[1:]
            output = stage.joinpath(*parts)
            output.parent.mkdir(parents=True, exist_ok=True)
            with source.open(member) as inp, output.open("wb") as dest:
                shutil.copyfileobj(inp, dest)
    # Distinguish a valid archive from an application with broken configuration.
    cfg = json.loads((stage / "config.json").read_text(encoding="utf-8-sig"))
    if cfg.get("product_name") != PRODUCT:
        raise ValueError("Yeni paket Talep Kontrol yapilandirmasina sahip degil.")
    if cfg.get("auto_install_updates") is not True:
        raise ValueError("Yeni pakette otomatik guncelleme kapali.")
    if not canonical_unc(cfg.get("update_share")) or not cfg["update_share"].endswith("\\9-Uygulama\\Aktif"):
        raise ValueError("Yeni paketin guncelleme yolu gecersiz.")
    raw = (stage / "Talep Kontrol.vbs").read_bytes()
    launcher = raw.decode("utf-16" if raw.startswith(b"\xff\xfe") else "utf-8-sig")
    if "AUTO_BASLAT.ps1" not in launcher:
        raise ValueError("Yeni paketin baslaticisi otomatik guncellemeye bagli degil.")
    if cfg.get("shared_writes_enabled") is True:
        raise ValueError("Guvenli merkezi kayit hizmeti olmadan yazma acan paket reddedildi.")
    # Package may not silently repoint live corporate data to an arbitrary local dir.
    if not canonical_unc(cfg.get("external_root", "")):
        raise ValueError("Yeni paket ortak ag kaynak adresini kullanmiyor.")


def preserve_user_files(old: pathlib.Path, stage: pathlib.Path) -> None:
    # Mutable user data wins over package defaults; application code is outside KEEP_DIRS.
    # The entire old install stays as a rollback backup after the swap.
    for dirname in KEEP_DIRS:
        original = old / dirname
        if not original.is_dir() or original.is_symlink():
            continue
        for root, folders, files in os.walk(original, followlinks=False):
            folders[:] = [name for name in folders
                          if not pathlib.Path(root, name).is_symlink()]
            base = pathlib.Path(root)
            for filename in files:
                src = base / filename
                if src.is_symlink():
                    continue
                rel = src.relative_to(old)
                dest = stage / rel
                if dirname in ("_runtime", "_runtime_packages") and dest.exists():
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dest)


def write_receipt(path: pathlib.Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@contextlib.contextmanager
def locked(path: pathlib.Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as e:
                raise RuntimeError("Baska guncelleme islemi calisiyor.") from e
        else:
            import fcntl
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as e:
                raise RuntimeError("Baska guncelleme islemi calisiyor.") from e
        try:
            yield
        finally:
            if os.name == "nt":
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _http_json(url: str, method: str = "GET", timeout: float = 0.7):
    req = urllib.request.Request(url, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw else {}
    except (OSError, urllib.error.URLError, ValueError, json.JSONDecodeError):
        return None


def talep_service_on_port(port: int) -> bool:
    data = _http_json(f"http://127.0.0.1:{port}/api/health", timeout=0.5)
    return isinstance(data, dict) and data.get("app") == PRODUCT


def stop_stale_local_services(logfile: pathlib.Path | None = None, *, rounds: int = 3) -> int:
    """Ask leftover Talep Kontrol listeners to shut down before package swap."""
    stopped = 0
    for round_no in range(max(1, int(rounds))):
        round_hits = 0
        for port in LOCAL_PORTS:
            if not talep_service_on_port(port):
                continue
            _http_json(f"http://127.0.0.1:{port}/api/shutdown", method="POST", timeout=1.5)
            round_hits += 1
            stopped += 1
            if logfile is not None:
                log(logfile, f"Eski yerel hizmet kapatma istendi: port {port} (tur {round_no + 1})")
        if round_hits:
            time.sleep(0.9)
        elif not other_service_running():
            break
        else:
            time.sleep(0.5)
    return stopped


def other_service_running() -> bool:
    for port in LOCAL_PORTS:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return True
        except OSError:
            pass
    return False


def installed_release_id(target: pathlib.Path) -> str:
    """Release id baked into the installed config.json (authoritative for local bits)."""
    cfg_path = pathlib.Path(target) / "config.json"
    try:
        cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, TypeError):
        return ""
    return str(cfg.get("release_id") or "").strip()


def local_is_current(receipt: dict, manifest: dict, target: pathlib.Path) -> bool:
    if not target.is_dir():
        return False
    remote_release = str(manifest.get("release_id") or "").strip()
    installed = installed_release_id(target)
    # Prefer live install identity over a possibly stale son_kurulum.json.
    if remote_release and installed:
        return remote_release == installed
    if receipt.get("sha256") != manifest.get("sha256"):
        return False
    local_release = str(receipt.get("release_id") or "").strip()
    if remote_release and local_release and remote_release != local_release:
        return False
    return bool(receipt.get("sha256")) and receipt.get("sha256") == manifest.get("sha256")


def verify_package_file(manifest: dict, package: pathlib.Path) -> str:
    """Empty string if OK; otherwise a Turkish reason (SHA/path/size)."""
    if not package.is_file():
        return f"Aktif ZIP bulunamadı: {package}"
    size = package.stat().st_size
    expected = manifest.get("size_bytes")
    if size != expected:
        return f"ZIP boyutu uyuşmuyor (dosya={size}, manifest={expected}): {package}"
    digest = sha256(package)
    if digest != manifest.get("sha256"):
        return (
            f"ZIP SHA-256 uyuşmuyor (dosya={digest[:12]}…, "
            f"manifest={str(manifest.get('sha256') or '')[:12]}…): {package}"
        )
    return ""


def heal_receipt(receipt: pathlib.Path, manifest: dict, target: pathlib.Path) -> None:
    write_receipt(receipt, {
        "product": PRODUCT,
        "sha256": manifest.get("sha256"),
        "release_id": str(manifest.get("release_id") or ""),
        "installed_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "install_dir": str(target),
        "healed": True,
        "previous_install_backup": None,
    })


def run(share: pathlib.Path, target: pathlib.Path, userdata: pathlib.Path, *, check_only=False) -> str:
    """Return one of: guncel, guncellendi, guncelleme_hazir, paket_bozuk, yayin_yok, servis_acik.

    On unexpected error raise. Caller logs and continues with existing installation.
    """
    logfile = userdata / "Guncelleme" / "guncelleme.log"
    receipt = userdata / "Guncelleme" / "son_kurulum.json"
    marker = userdata / "Guncelleme" / "paket_kontrolu.json"
    with locked(userdata / "Guncelleme" / "islem.lock"):
        root = resolve_share_root(share)
        manifest_path = root / "Aktif" / "manifest.json"
        if not manifest_path.is_file():
            log(logfile, "Aktif yayin yok veya ag erisilemiyor. Yerel uygulama korunuyor.")
            return "yayin_yok"
        manifest, package = valid_manifest(root)
        try:
            local = json.loads(receipt.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            local = {}
        remote_release = str(manifest.get("release_id") or "").strip()
        installed = installed_release_id(target)
        if local_is_current(local, manifest, target):
            # Keep son_kurulum.json aligned with Aktif so mid-session status stays quiet.
            if (local.get("sha256") != manifest.get("sha256")
                    or str(local.get("release_id") or "") != remote_release):
                heal_receipt(receipt, manifest, target)
                log(logfile, "Kurulu surum Aktif ile ayni; son_kurulum.json senkronlandi.")
            marker.unlink(missing_ok=True)
            return "guncel"
        pkg_error = verify_package_file(manifest, package)
        if pkg_error:
            log(logfile, "UYARI: " + pkg_error)
            if check_only:
                write_receipt(marker, {
                    "result": "paket_bozuk",
                    "error": pkg_error,
                    "remoteReleaseId": remote_release,
                    "remoteSha256": manifest.get("sha256"),
                    "checked_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                })
                return "paket_bozuk"
            raise RuntimeError(pkg_error)
        if check_only:
            return "guncelleme_hazir"
        # Leftover ports from a previous crash would otherwise defer forever.
        if other_service_running():
            stop_stale_local_services(logfile, rounds=4)
        if other_service_running():
            log(logfile, "Yerel uygulama hizmeti acik; guncelleme sonraki acilisa ertelendi.")
            return "servis_acik"
        parent = target.parent
        parent.mkdir(parents=True, exist_ok=True)
        stage = parent / (".TalepKontrol-hazirlik-" + uuid.uuid4().hex)
        archive = parent / (".TalepKontrol-paket-" + uuid.uuid4().hex + ".zip")
        backup = None
        try:
            log(logfile, "Onayli yayinin kopyasi aliniyor: " + remote_release
                + (f" (kurulu={installed or 'yok'})" if installed != remote_release else ""))
            shutil.copyfile(package, archive)
            copy_err = verify_package_file(manifest, archive)
            if copy_err:
                raise RuntimeError("Kopya " + copy_err)
            stage.mkdir(parents=True)
            unpack(archive, stage)
            if target.is_dir():
                preserve_user_files(target, stage)
                backup = parent / (".TalepKontrol-yedek-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])
                os.replace(target, backup)
            try:
                os.replace(stage, target)
            except Exception:
                if backup is not None and backup.exists() and not target.exists():
                    os.replace(backup, target)
                raise
            write_receipt(receipt, {
                "product": PRODUCT, "sha256": manifest["sha256"],
                "release_id": remote_release,
                "installed_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "install_dir": str(target), "previous_install_backup": str(backup) if backup else None,
            })
            marker.unlink(missing_ok=True)
            log(logfile, "Yerel Talep Kontrol paketi dogrulandi ve guncellendi.")
            return "guncellendi"
        finally:
            archive.unlink(missing_ok=True)
            if stage.exists():
                shutil.rmtree(stage, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--share-root", type=pathlib.Path, required=True)
    parser.add_argument("--install-dir", type=pathlib.Path, required=True)
    parser.add_argument("--user-data", type=pathlib.Path, required=True)
    parser.add_argument("--status-file", type=pathlib.Path)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    logfile = args.user_data / "Guncelleme" / "guncelleme.log"
    try:
        result = run(args.share_root, args.install_dir, args.user_data, check_only=args.check_only)
        payload = {
            "result": result,
            "checked_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "checkOnly": bool(args.check_only),
        }
        if args.check_only:
            write_receipt(logfile.with_name("paket_kontrolu.json"), payload)
        log(logfile, "SONUC: " + result)
        if args.status_file is not None:
            write_receipt(args.status_file, payload)
        return 0
    except Exception as e:
        try:
            log(logfile, "UYARI: " + str(e))
            payload = {
                "result": "kontrol_basarisiz",
                "error": str(e),
                "checked_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "checkOnly": bool(args.check_only),
            }
            if args.check_only:
                write_receipt(logfile.with_name("paket_kontrolu.json"), payload)
            if args.status_file is not None:
                write_receipt(args.status_file, payload)
        except OSError:
            pass
        return 2


if __name__ == "__main__":
    sys.exit(main())
