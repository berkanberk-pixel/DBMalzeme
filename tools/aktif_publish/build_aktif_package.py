#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build Aktif/Paketler/<release_id>/TalepKontrol.zip + Aktif/manifest.json.

Overlays talep_work/Talep Kontrol onto the previous Aktif ZIP (keeps
_runtime_packages and other binary payload that is not in source git).
Clients still update only from UNC Aktif via otomatik_guncelleyici.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import secrets
import shutil
import sys
import zipfile

PRODUCT = "Talep Kontrol"
SKIP_DIR_NAMES = {"__pycache__", ".git", ".pytest_cache"}
SKIP_SUFFIXES = {".pyc", ".pyo"}


def repo_root_from_here() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[2]


def new_release_id() -> str:
    return "talep-" + secrets.token_hex(8)


def find_base_zip(aktif_root: pathlib.Path, explicit: pathlib.Path | None) -> pathlib.Path:
    if explicit is not None:
        path = explicit.resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Base ZIP bulunamadı: {path}")
        return path
    matches = sorted((aktif_root / "Paketler").glob("talep-*/TalepKontrol.zip"))
    if not matches:
        raise FileNotFoundError(
            "Aktif/Paketler altında temel TalepKontrol.zip yok. "
            "Önce bir paket koyun veya --base-zip verin."
        )
    return matches[-1]


def load_zip_files(base_zip: pathlib.Path) -> dict[str, bytes]:
    data: dict[str, bytes] = {}
    with zipfile.ZipFile(base_zip) as zf:
        for name in zf.namelist():
            if not name.startswith(PRODUCT + "/") or name.endswith("/"):
                continue
            rel = name[len(PRODUCT) + 1 :]
            data[rel] = zf.read(name)
    if not data:
        raise RuntimeError(f"Temel ZIP ürün kökü boş: {base_zip}")
    return data


def overlay_source(data: dict[str, bytes], source_root: pathlib.Path) -> None:
    if not source_root.is_dir():
        raise FileNotFoundError(f"Kaynak klasör yok: {source_root}")
    for path in source_root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        if path.suffix in SKIP_SUFFIXES:
            continue
        rel = path.relative_to(source_root).as_posix()
        data[rel] = path.read_bytes()


def stamp_config(
    data: dict[str, bytes],
    *,
    release_id: str,
    build: str | None,
    source_config: pathlib.Path | None,
    write_source: bool,
) -> dict:
    raw = data.get("config.json")
    if raw is None and source_config and source_config.is_file():
        raw = source_config.read_bytes()
    if raw is None:
        raise RuntimeError("config.json paket veya kaynakta yok.")
    cfg = json.loads(raw.decode("utf-8-sig"))
    cfg["release_id"] = release_id
    if build:
        cfg["build"] = build
    stamped = (json.dumps(cfg, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    data["config.json"] = stamped
    if write_source and source_config is not None:
        source_config.write_text(stamped.decode("utf-8"), encoding="utf-8")
    return cfg


def write_zip(data: dict[str, bytes], dest_zip: pathlib.Path) -> None:
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest_zip.with_name(".TalepKontrol.tmp")
    try:
        with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
            for rel in sorted(data):
                info = zipfile.ZipInfo(PRODUCT + "/" + rel)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.date_time = dt.datetime.now(dt.timezone.utc).timetuple()[:6]
                zf.writestr(info, data[rel])
        os.replace(tmp, dest_zip)
    finally:
        tmp.unlink(missing_ok=True)


def prune_other_packages(packages_root: pathlib.Path, keep_release: str) -> list[str]:
    removed: list[str] = []
    if not packages_root.is_dir():
        return removed
    for entry in packages_root.iterdir():
        if entry.is_dir() and entry.name != keep_release:
            shutil.rmtree(entry)
            removed.append(entry.name)
    return removed


def write_manifest(
    aktif_root: pathlib.Path,
    *,
    release_id: str,
    sha256: str,
    size_bytes: int,
    notes: str,
    published_by: str,
) -> dict:
    manifest = {
        "schema": 1,
        "product": PRODUCT,
        "release_id": release_id,
        "package": f"Paketler/{release_id}/TalepKontrol.zip",
        "sha256": sha256,
        "size_bytes": size_bytes,
        "published_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "notes": notes,
        "published_by": published_by,
        "approval": "CI_AUTO_PUBLISH",
    }
    path = aktif_root / "manifest.json"
    tmp = path.with_name(".manifest." + secrets.token_hex(8) + ".tmp")
    try:
        tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return manifest


def build_package(
    root: pathlib.Path,
    *,
    release_id: str | None = None,
    build: str | None = None,
    notes: str = "",
    published_by: str = "aktif-publish-ci",
    base_zip: pathlib.Path | None = None,
    write_source_config: bool = False,
    prune_old: bool = True,
    validate: bool = True,
) -> dict:
    root = root.resolve()
    aktif = root / "Aktif"
    source = root / "talep_work" / "Talep Kontrol"
    release = release_id or new_release_id()
    if not release.startswith("talep-") or not all(
        c.isalnum() or c in "-_" for c in release
    ):
        raise ValueError(f"Geçersiz release_id: {release}")

    base = find_base_zip(aktif, base_zip)
    data = load_zip_files(base)
    overlay_source(data, source)
    stamp_config(
        data,
        release_id=release,
        build=build,
        source_config=source / "config.json",
        write_source=write_source_config,
    )

    dest_dir = aktif / "Paketler" / release
    if dest_dir.exists():
        raise RuntimeError(f"Yayın klasörü zaten var: {dest_dir}")
    dest_dir.mkdir(parents=True, exist_ok=False)
    dest_zip = dest_dir / "TalepKontrol.zip"
    write_zip(data, dest_zip)

    sys.path.insert(0, str(root / "Yonetim"))
    import yayin_yonetimi as yy  # noqa: WPS433 — local packaging module

    if validate:
        yy.validate_zip(dest_zip)
    sha = yy.digest(dest_zip)
    size = dest_zip.stat().st_size
    removed = prune_other_packages(aktif / "Paketler", release) if prune_old else []
    manifest = write_manifest(
        aktif,
        release_id=release,
        sha256=sha,
        size_bytes=size,
        notes=notes or f"CI package {release}",
        published_by=published_by,
    )
    return {
        "release_id": release,
        "package_path": str(dest_zip),
        "sha256": sha,
        "size_bytes": size,
        "base_zip": str(base),
        "removed_packages": removed,
        "manifest": manifest,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Talep Kontrol Aktif paket üretimi")
    parser.add_argument("--root", type=pathlib.Path, default=None, help="Depo kökü")
    parser.add_argument("--release-id", default=None, help="Örn. talep-abcdef0123456789")
    parser.add_argument("--build", default=None, help="config.build damgası")
    parser.add_argument("--notes", default="", help="manifest.notes")
    parser.add_argument("--published-by", default="aktif-publish-ci")
    parser.add_argument("--base-zip", type=pathlib.Path, default=None)
    parser.add_argument(
        "--write-source-config",
        action="store_true",
        help="Kaynak config.json release_id/build alanlarını da güncelle",
    )
    parser.add_argument(
        "--keep-old-packages",
        action="store_true",
        help="Aktif/Paketler altındaki eski talep-* klasörlerini silme",
    )
    parser.add_argument(
        "--skip-validate",
        action="store_true",
        help="Yalnızca acil durum; yayin_yonetimi.validate_zip atlanır",
    )
    parser.add_argument(
        "--json-out",
        type=pathlib.Path,
        default=None,
        help="Sonuç özetini JSON dosyasına yaz",
    )
    args = parser.parse_args(argv)
    root = (args.root or repo_root_from_here()).resolve()
    result = build_package(
        root,
        release_id=args.release_id,
        build=args.build,
        notes=args.notes,
        published_by=args.published_by,
        base_zip=args.base_zip,
        write_source_config=args.write_source_config,
        prune_old=not args.keep_old_packages,
        validate=not args.skip_validate,
    )
    text = json.dumps(result, indent=2, ensure_ascii=False)
    print(text)
    if args.json_out:
        args.json_out.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001 — CLI boundary
        print("[ISLEM DURDURULDU]", exc, file=sys.stderr)
        raise SystemExit(1)
