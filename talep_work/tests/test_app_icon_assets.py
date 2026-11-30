# -*- coding: utf-8 -*-
"""Brand ICO must ship in source, package validation lists, and Aktif ZIP."""
from __future__ import annotations

import json
import struct
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BRAND = ROOT / "talep_work" / "Talep Kontrol" / "assets" / "brand"
ICO = BRAND / "talep-kontrol.ico"
ICO_PNG = BRAND / "talep-kontrol.ico.png"
MANIFEST = ROOT / "Aktif" / "manifest.json"
UPDATER = ROOT / "talep_work" / "Talep Kontrol" / "otomatik_guncelleyici.py"
YAYIN = ROOT / "Yonetim" / "yayin_yonetimi.py"
SETUP = ROOT / "installer_src" / "Setup.cs"
START_GUI = ROOT / "talep_work" / "Talep Kontrol" / "START_GUI.ps1"
EXE = ROOT / "Talep_Kontrol.exe"


class AppIconAssetsTests(unittest.TestCase):
    def test_source_brand_ico_present(self):
        self.assertTrue(ICO.is_file(), "missing source brand ICO")
        self.assertTrue(ICO_PNG.is_file(), "missing source brand PNG icon")
        data = ICO.read_bytes()
        reserved, typ, count = struct.unpack_from("<HHH", data, 0)
        self.assertEqual(reserved, 0)
        self.assertEqual(typ, 1)
        self.assertGreaterEqual(count, 4)
        self.assertGreater(ICO.stat().st_size, 10_000)

    def test_required_lists_include_ico(self):
        self.assertIn("assets/brand/talep-kontrol.ico", UPDATER.read_text(encoding="utf-8"))
        self.assertIn("assets/brand/talep-kontrol.ico", YAYIN.read_text(encoding="utf-8"))
        self.assertIn("assets/brand/talep-kontrol.ico", SETUP.read_text(encoding="utf-8"))

    def test_start_gui_sets_taskbar_icon(self):
        text = START_GUI.read_text(encoding="utf-8")
        self.assertIn("Set-TalepWindowIcon", text)
        self.assertIn("SetCurrentProcessExplicitAppUserModelID", text)
        self.assertIn("talep-kontrol.ico", text)

    def test_aktif_zip_contains_ico(self):
        man = json.loads(MANIFEST.read_text(encoding="utf-8"))
        pkg = ROOT / "Aktif" / man["package"]
        self.assertTrue(pkg.is_file())
        with zipfile.ZipFile(pkg) as z:
            names = set(z.namelist())
        self.assertIn("Talep Kontrol/assets/brand/talep-kontrol.ico", names)
        self.assertIn("Talep Kontrol/assets/brand/talep-kontrol.ico.png", names)

    def test_installer_exe_embeds_icon_bytes(self):
        self.assertTrue(EXE.is_file())
        # Win32 ApplicationIcon / embedded brand resource must include an ICO signature.
        data = EXE.read_bytes()
        self.assertNotEqual(data.find(b"\x00\x00\x01\x00"), -1)
        self.assertIn(b"TalepKontrol.ico", data)


if __name__ == "__main__":
    unittest.main()
