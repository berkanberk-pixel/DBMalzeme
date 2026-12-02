# -*- coding: utf-8 -*-
"""Unit tests for tools/aktif_publish/build_aktif_package.py."""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD_PATH = ROOT / "tools" / "aktif_publish" / "build_aktif_package.py"
YONETIM = ROOT / "Yonetim"

SPEC = importlib.util.spec_from_file_location("build_aktif_package", BUILD_PATH)
bp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bp)

sys.path.insert(0, str(YONETIM))
import yayin_yonetimi as yy  # noqa: E402


PRODUCT = "Talep Kontrol"
VBS = "Set x = CreateObject(\"WScript.Shell\")\n' AUTO_BASLAT.ps1 linked\n"


def _valid_config(release_id: str = "talep-base00000000") -> dict:
    return {
        "product_name": PRODUCT,
        "release_id": release_id,
        "shared_writes_enabled": False,
        "external_root": "\\\\cedas.com\\paylasim\\demo",
        "auto_install_updates": True,
        "update_share": "\\\\cedas.com\\paylasim\\demo\\9-Uygulama\\Aktif",
    }


def _write_valid_base_zip(path: Path, release_id: str = "talep-base00000000") -> None:
    cfg = json.dumps(_valid_config(release_id), indent=2).encode("utf-8")
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(yy.REQUIRED):
            payload = cfg if name == "config.json" else (
                VBS.encode("utf-8") if name == "Talep Kontrol.vbs" else b"x"
            )
            zf.writestr(f"{PRODUCT}/{name}", payload)
        zf.writestr(f"{PRODUCT}/_runtime_packages/KEEP.bin", b"runtime-bytes")


class BuildAktifPackageTests(unittest.TestCase):
    def test_new_release_id_shape(self):
        rid = bp.new_release_id()
        self.assertTrue(rid.startswith("talep-"))
        self.assertEqual(len(rid), len("talep-") + 16)
        self.assertTrue(all(c.isalnum() or c == "-" for c in rid))

    def test_overlay_and_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            aktif = root / "Aktif" / "Paketler" / "talep-base00000000"
            aktif.mkdir(parents=True)
            base_zip = aktif / "TalepKontrol.zip"
            _write_valid_base_zip(base_zip)

            src = root / "talep_work" / "Talep Kontrol"
            src.mkdir(parents=True)
            for name in yy.REQUIRED:
                path = src / name
                path.parent.mkdir(parents=True, exist_ok=True)
                if name == "config.json":
                    path.write_text(json.dumps(_valid_config(), indent=2) + "\n", encoding="utf-8")
                elif name == "Talep Kontrol.vbs":
                    path.write_text(VBS, encoding="utf-8")
                else:
                    path.write_bytes(b"source-" + name.encode("ascii", "ignore")[:40])
            (src / "app.js").write_text("// patched\n", encoding="utf-8")
            (src / "__pycache__" / "x.pyc").parent.mkdir(parents=True, exist_ok=True)
            (src / "__pycache__" / "x.pyc").write_bytes(b"nope")

            # packaging helper lives under tools; copy yayin into fake root layout
            (root / "Yonetim").mkdir()
            for py in YONETIM.glob("*.py"):
                (root / "Yonetim" / py.name).write_bytes(py.read_bytes())

            result = bp.build_package(
                root,
                release_id="talep-testpub000001",
                build="test-build",
                notes="unit",
                published_by="unittest",
                write_source_config=False,
                prune_old=True,
                validate=True,
            )
            self.assertEqual(result["release_id"], "talep-testpub000001")
            out_zip = Path(result["package_path"])
            self.assertTrue(out_zip.is_file())
            with zipfile.ZipFile(out_zip) as zf:
                names = set(zf.namelist())
                self.assertIn(f"{PRODUCT}/app.js", names)
                self.assertIn(f"{PRODUCT}/_runtime_packages/KEEP.bin", names)
                self.assertNotIn(f"{PRODUCT}/__pycache__/x.pyc", names)
                cfg = json.loads(zf.read(f"{PRODUCT}/config.json").decode("utf-8"))
                self.assertEqual(cfg["release_id"], "talep-testpub000001")
                self.assertEqual(cfg["build"], "test-build")
                self.assertEqual(zf.read(f"{PRODUCT}/app.js"), b"// patched\n")
                self.assertEqual(
                    zf.read(f"{PRODUCT}/_runtime_packages/KEEP.bin"), b"runtime-bytes"
                )

            manifest = json.loads((root / "Aktif" / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["release_id"], "talep-testpub000001")
            self.assertEqual(manifest["sha256"], result["sha256"])
            self.assertEqual(manifest["approval"], "CI_AUTO_PUBLISH")
            self.assertFalse((root / "Aktif" / "Paketler" / "talep-base00000000").exists())


if __name__ == "__main__":
    unittest.main()
