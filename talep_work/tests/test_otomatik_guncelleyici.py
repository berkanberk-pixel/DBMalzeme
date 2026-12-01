# -*- coding: utf-8 -*-
"""Network Aktif → local auto-update client."""
from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import importlib.util

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
SPEC = importlib.util.spec_from_file_location('otomatik_guncelleyici', ROOT / 'otomatik_guncelleyici.py')
ug = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ug)


def _write_minimal_zip(path: Path, release_id: str = 'talep-demo') -> str:
    """Build a zip that passes validate_zip REQUIRED + unpack config gates as much as tests need."""
    # For verify_package_file / size tests we only need bytes; for apply tests use mock unpack.
    path.write_bytes(b'PK\x03\x04fake-zip-payload-for-sha-' + release_id.encode('ascii'))
    return ug.sha256(path)


class OtomatikGuncelleyiciTests(unittest.TestCase):
    def test_resolve_share_root_accepts_aktif_or_parent(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            aktif = base / 'Aktif'
            aktif.mkdir()
            (aktif / 'manifest.json').write_text('{"schema":1}', encoding='utf-8')
            self.assertEqual(ug.resolve_share_root(base), base)
            self.assertEqual(ug.resolve_share_root(aktif), base)

    def test_local_is_current_prefers_installed_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'install'
            target.mkdir()
            (target / 'config.json').write_text(
                json.dumps({'release_id': 'talep-new', 'product_name': 'Talep Kontrol'}),
                encoding='utf-8')
            manifest = {'sha256': 'abc', 'release_id': 'talep-new'}
            # Stale receipt SHA must not force a reinstall when bits already match.
            self.assertTrue(ug.local_is_current(
                {'sha256': 'old', 'release_id': 'talep-old'}, manifest, target))
            manifest2 = {'sha256': 'abc', 'release_id': 'talep-newer'}
            self.assertFalse(ug.local_is_current(
                {'sha256': 'abc', 'release_id': 'talep-newer'}, manifest2, target))

    def test_local_is_current_receipt_fallback_without_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'install'
            target.mkdir()
            manifest = {'sha256': 'abc', 'release_id': 'talep-1'}
            self.assertTrue(ug.local_is_current(
                {'sha256': 'abc', 'release_id': 'talep-1'}, manifest, target))
            self.assertFalse(ug.local_is_current(
                {'sha256': 'zzz', 'release_id': 'talep-1'}, manifest, target))

    def test_run_check_only_reports_ready(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            share = root / 'share'
            aktif = share / 'Aktif' / 'Paketler' / 'talep-demo'
            aktif.mkdir(parents=True)
            pkg = aktif / 'TalepKontrol.zip'
            digest = _write_minimal_zip(pkg)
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

    def test_run_check_only_reports_paket_bozuk_on_size_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            share = root / 'share'
            aktif = share / 'Aktif' / 'Paketler' / 'talep-demo'
            aktif.mkdir(parents=True)
            pkg = aktif / 'TalepKontrol.zip'
            digest = _write_minimal_zip(pkg)
            manifest = {
                'schema': 1,
                'product': 'Talep Kontrol',
                'release_id': 'talep-demo',
                'package': 'Paketler/talep-demo/TalepKontrol.zip',
                'sha256': digest,
                'size_bytes': pkg.stat().st_size + 99,
            }
            (share / 'Aktif' / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
            target = root / 'install'
            target.mkdir()
            userdata = root / 'userdata'
            result = ug.run(share, target, userdata, check_only=True)
            self.assertEqual(result, 'paket_bozuk')
            marker = userdata / 'Guncelleme' / 'paket_kontrolu.json'
            self.assertTrue(marker.is_file())
            data = json.loads(marker.read_text(encoding='utf-8'))
            self.assertEqual(data['result'], 'paket_bozuk')
            self.assertIn('boyutu', data['error'])

    def test_run_heals_receipt_when_installed_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            share = root / 'share'
            aktif = share / 'Aktif' / 'Paketler' / 'talep-demo'
            aktif.mkdir(parents=True)
            pkg = aktif / 'TalepKontrol.zip'
            digest = _write_minimal_zip(pkg)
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
            (target / 'config.json').write_text(
                json.dumps({'release_id': 'talep-demo', 'product_name': 'Talep Kontrol'}),
                encoding='utf-8')
            userdata = root / 'userdata'
            gdir = userdata / 'Guncelleme'
            gdir.mkdir(parents=True)
            (gdir / 'son_kurulum.json').write_text(
                json.dumps({'sha256': 'stale', 'release_id': 'old'}), encoding='utf-8')
            (gdir / 'paket_kontrolu.json').write_text(
                json.dumps({'result': 'guncelleme_hazir'}), encoding='utf-8')
            result = ug.run(share, target, userdata, check_only=False)
            self.assertEqual(result, 'guncel')
            receipt = json.loads((gdir / 'son_kurulum.json').read_text(encoding='utf-8'))
            self.assertEqual(receipt['sha256'], digest)
            self.assertEqual(receipt['release_id'], 'talep-demo')
            self.assertFalse((gdir / 'paket_kontrolu.json').exists())

    def test_stop_stale_calls_shutdown(self):
        calls = []

        def fake_json(url, method='GET', timeout=0.7):
            calls.append((url, method))
            if url.endswith('/api/health'):
                return {'app': 'Talep Kontrol', 'ok': True}
            return {}

        with mock.patch.object(ug, '_http_json', side_effect=fake_json), \
             mock.patch.object(ug, 'other_service_running', return_value=False), \
             mock.patch.object(ug.time, 'sleep'):
            n = ug.stop_stale_local_services(rounds=1)
        self.assertGreaterEqual(n, 1)
        self.assertTrue(any('/api/shutdown' in u and m == 'POST' for u, m in calls))

    def test_auto_baslat_applies_on_launch(self):
        text = (ROOT / 'AUTO_BASLAT.ps1').read_text(encoding='utf-8')
        self.assertIn('Merkezi Aktif paketi kontrol edilip gerekiyorsa kuruluyor', text)
        self.assertNotIn("seen.result -eq 'guncelleme_hazir'", text)
        self.assertIn('servis_acik', text)
        self.assertIn('paket_bozuk', text)

    def test_server_package_update_status_wired(self):
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn('def package_update_status', py)
        self.assertIn('paket_bozuk', py)
        self.assertIn("/api/package-update/status", py)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('startPackageUpdateWatch', js)
        self.assertIn('paket_bozuk', js)
        self.assertIn('/api/package-update/status', js)

    def test_banner_apply_relaunch_layer_a_wired(self):
        """Dilim A: tıklanabilir banner → Durum / Güncelle&restart / Sonra."""
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn('def package_update_schedule_apply', py)
        self.assertIn("/api/package-update/apply", py)
        self.assertIn("'packageUpdateApply': True", py)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('applyPackageUpdateAndRelaunch', js)
        self.assertIn('talep-package-apply', js)
        self.assertIn('/api/package-update/apply', js)
        self.assertIn('package-update-actionable', js)
        self.assertIn('openPackageUpdatePanel', js)
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('packageUpdateModal', html)
        self.assertIn('Güncelle &amp; yeniden başlat', html)
        self.assertIn('packageUpdateLater', html)
        self.assertIn('packageUpdateRefresh', html)
        gui = (ROOT / 'START_GUI.ps1').read_text(encoding='utf-8')
        self.assertIn("talep-package-apply", gui)
        self.assertIn('Banner apply', gui)
        self.assertIn('AUTO_BASLAT', gui)

    def test_close_warn_overlay_layer_a2_wired(self):
        """Dilim A2: kapanış uyarısı + in-flight overlay + iptal."""
        gui = (ROOT / 'START_GUI.ps1').read_text(encoding='utf-8')
        self.assertIn('talep-close-request', gui)
        self.assertIn('talep-close-allow', gui)
        self.assertIn('talep-close-cancel', gui)
        self.assertIn('allowClose', gui)
        self.assertIn('$e.Cancel = $true', gui)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('wireAppCloseGuard', js)
        self.assertIn('openAppCloseConfirm', js)
        self.assertIn('beginAppCloseWait', js)
        self.assertIn('listAppCloseBusyOps', js)
        self.assertIn('talep-close-allow', js)
        self.assertIn('talep-close-cancel', js)
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('appCloseConfirmModal', html)
        self.assertIn('appCloseOverlay', html)
        self.assertIn('Uygulama kapanacak', html)
        self.assertIn('appCloseWaitCancel', html)
        self.assertIn('Yine de kapat', html)
        css = (ROOT / 'styles.css').read_text(encoding='utf-8')
        self.assertIn('app-close-overlay', css)


if __name__ == '__main__':
    unittest.main()
