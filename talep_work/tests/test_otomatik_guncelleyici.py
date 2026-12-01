# -*- coding: utf-8 -*-
"""Network Aktif → local auto-update client."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import importlib.util

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
SPEC = importlib.util.spec_from_file_location('otomatik_guncelleyici', ROOT / 'otomatik_guncelleyici.py')
ug = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ug)


class OtomatikGuncelleyiciTests(unittest.TestCase):
    def test_resolve_share_root_accepts_aktif_or_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            aktif = base / 'Aktif'
            aktif.mkdir()
            (aktif / 'manifest.json').write_text('{"schema":1}', encoding='utf-8')
            self.assertEqual(ug.resolve_share_root(base), base)
            self.assertEqual(ug.resolve_share_root(aktif), base)

    def test_local_is_current_requires_sha_and_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'install'
            target.mkdir()
            manifest = {'sha256': 'abc', 'release_id': 'talep-1'}
            self.assertTrue(ug.local_is_current({'sha256': 'abc', 'release_id': 'talep-1'}, manifest, target))
            self.assertFalse(ug.local_is_current({'sha256': 'zzz', 'release_id': 'talep-1'}, manifest, target))
            self.assertFalse(ug.local_is_current({'sha256': 'abc', 'release_id': 'talep-2'}, manifest, target))

    def test_run_check_only_reports_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            share = root / 'share'
            aktif = share / 'Aktif' / 'Paketler' / 'talep-demo'
            aktif.mkdir(parents=True)
            pkg = aktif / 'TalepKontrol.zip'
            pkg.write_bytes(b'not-a-real-zip-but-size-matters')
            digest = ug.sha256(pkg)
            manifest = {
                'schema': 1,
                'product': 'Talep Kontrol',
                'release_id': 'talep-demo',
                'package': 'Paketler/talep-demo/TalepKontrol.zip',
                'sha256': digest,
                'size_bytes': pkg.stat().st_size,
            }
            (share / 'Aktif' / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
            target = root / 'install'
            target.mkdir()
            userdata = root / 'userdata'
            result = ug.run(share, target, userdata, check_only=True)
            self.assertEqual(result, 'guncelleme_hazir')

    def test_stop_stale_calls_shutdown(self):
        calls = []

        def fake_json(url, method='GET', timeout=0.7):
            calls.append((url, method))
            if url.endswith('/api/health'):
                return {'app': 'Talep Kontrol', 'ok': True}
            return {}

        with mock.patch.object(ug, '_http_json', side_effect=fake_json), \
             mock.patch.object(ug.time, 'sleep'):
            n = ug.stop_stale_local_services()
        self.assertGreaterEqual(n, 1)
        self.assertTrue(any('/api/shutdown' in u and m == 'POST' for u, m in calls))

    def test_auto_baslat_applies_on_launch(self):
        text = (ROOT / 'AUTO_BASLAT.ps1').read_text(encoding='utf-8')
        self.assertIn('Merkezi Aktif paketi kontrol edilip gerekiyorsa kuruluyor', text)
        self.assertNotIn("seen.result -eq 'guncelleme_hazir'", text)

    def test_server_package_update_status_wired(self):
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn('def package_update_status', py)
        self.assertIn("/api/package-update/status", py)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('startPackageUpdateWatch', js)
        self.assertIn('/api/package-update/status', js)


if __name__ == '__main__':
    unittest.main()
