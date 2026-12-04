# -*- coding: utf-8 -*-
"""Dilim B: Veri Merkezi rol-kapılı Aktif admin paneli."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))


class AktifAdminPanelTests(unittest.TestCase):
    def test_ui_and_routes_wired(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('data-dc-tab="aktifAdmin"', html)
        self.assertIn('id="dcAktifAdminPane"', html)
        self.assertIn('dcAktifAdminVerifyBtn', html)
        self.assertIn('dcAktifGhPullBtn', html)
        self.assertIn('dcUygulamaGuncellemeKontrolBtn', html)
        self.assertIn('Kopya talimatı', html)
        self.assertNotIn('data-view="yonetim"', html)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('loadAktifAdminPane', js)
        self.assertIn('/api/data-center/aktif-admin', js)
        self.assertIn('syncAktifAdminTabVisibility', js)
        self.assertIn('isAktifAdminAllowed', js)
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn('def aktif_admin_snapshot', py)
        self.assertIn('def aktif_admin_allowed', py)
        self.assertIn("/api/data-center/aktif-admin", py)
        self.assertIn("'aktifAdminPanel': True", py)
        ux = (ROOT / 'ux28j.js').read_text(encoding='utf-8')
        self.assertIn("'aktifAdmin'", ux)
        self.assertIn("Yetki / Rapor", ux)

    def test_aktif_admin_snapshot_lists_packages(self):
        import server as srv
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            aktif = base / '9-Uygulama' / 'Aktif'
            release = 'talep-demoadmin01'
            pkg_dir = aktif / 'Paketler' / release
            pkg_dir.mkdir(parents=True)
            zip_path = pkg_dir / 'TalepKontrol.zip'
            payload = b'PK\x03\x04aktif-admin-panel-test-bytes'
            zip_path.write_bytes(payload)
            digest = __import__('hashlib').sha256(payload).hexdigest()
            manifest = {
                'schema': 1,
                'product': 'Talep Kontrol',
                'release_id': release,
                'package': f'Paketler/{release}/TalepKontrol.zip',
                'sha256': digest,
                'size_bytes': len(payload),
                'published_utc': '2026-12-01T00:00:00+00:00',
                'notes': 'test',
            }
            (aktif / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
            app = base / 'install'
            app.mkdir()
            cfg = {
                'product_name': 'Talep Kontrol',
                'release_id': 'talep-local',
                'build': 'test-build',
                'update_share': str(aktif),
                'auto_install_updates': True,
            }
            (app / 'config.json').write_text(json.dumps(cfg), encoding='utf-8')
            userdata = base / 'userdata'
            (userdata / 'Guncelleme').mkdir(parents=True)
            (userdata / 'Guncelleme' / 'son_kurulum.json').write_text(
                json.dumps({'release_id': 'talep-local', 'sha256': 'abc', 'installed_utc': '2026-12-01T01:00:00+00:00'}),
                encoding='utf-8',
            )
            with mock.patch.object(srv, 'APP_DIR', app), \
                 mock.patch.object(srv, 'CONFIG_PATH', app / 'config.json'), \
                 mock.patch.object(srv, 'RELEASE_ID', 'talep-local'), \
                 mock.patch.object(srv, 'APP_BUILD', 'test-build'), \
                 mock.patch.dict('os.environ', {'LOCALAPPDATA': str(base)}, clear=False), \
                 mock.patch.object(srv, 'aktif_admin_allowed', return_value=True):
                # Point userdata via LOCALAPPDATA/TalepKontrol
                (base / 'TalepKontrol' / 'Guncelleme').mkdir(parents=True, exist_ok=True)
                (base / 'TalepKontrol' / 'Guncelleme' / 'son_kurulum.json').write_text(
                    json.dumps({'release_id': 'talep-local', 'sha256': 'abc', 'installed_utc': '2026-12-01T01:00:00+00:00'}),
                    encoding='utf-8',
                )
                snap = srv.aktif_admin_snapshot(verify_zip=True)
            self.assertTrue(snap['allowed'])
            self.assertTrue(snap['reachable'])
            self.assertEqual(snap['manifest']['releaseId'], release)
            self.assertEqual(len(snap['packages']), 1)
            self.assertTrue(snap['packages'][0]['isCurrent'])
            self.assertTrue(snap['verify']['ok'])
            self.assertTrue(any('Paketler' in s for s in snap['copyInstructions']))

    def test_aktif_admin_denied_without_role(self):
        import server as srv
        with mock.patch.object(srv, 'aktif_admin_allowed', return_value=False):
            with self.assertRaises(PermissionError):
                srv.aktif_admin_snapshot(verify_zip=False)


if __name__ == '__main__':
    unittest.main()
