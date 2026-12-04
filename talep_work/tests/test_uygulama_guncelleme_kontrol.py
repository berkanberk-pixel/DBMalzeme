# -*- coding: utf-8 -*-
"""Explicit Veri Merkezi «Uygulama güncellemeleri kontrol et» (UNC + GitHub)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import github_aktif_pull as gap  # noqa: E402


class UygulamaGuncellemeKontrolTests(unittest.TestCase):
    def test_ui_and_route_wired(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="dcUygulamaGuncellemeKontrolBtn"', html)
        self.assertIn('Uygulama güncellemeleri kontrol et', html)
        self.assertIn('id="dcUygulamaGuncellemeApplyBtn"', html)
        # Existing GitHub pull preserved next to the new control.
        self.assertIn('id="dcAktifGhPullBtn"', html)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('runUygulamaGuncellemeKontrol', js)
        self.assertIn('/api/data-center/aktif-admin/uygulama-guncelleme-kontrol', js)
        self.assertIn('applyGithubIfNewer', js)
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn('def uygulama_guncelleme_kontrol', py)
        self.assertIn("/api/data-center/aktif-admin/uygulama-guncelleme-kontrol", py)
        self.assertIn("'uygulamaGuncellemeKontrol': True", py)

    def test_dns_helper_detects_11001(self):
        self.assertTrue(gap.is_dns_or_name_resolution_error('getaddrinfo failed [Errno 11001]'))
        self.assertTrue(gap.is_dns_or_name_resolution_error('DNS/ad çözümleme başarısız (11001): x'))
        self.assertTrue(gap.is_dns_or_name_resolution_error('No such host is known'))
        self.assertFalse(gap.is_dns_or_name_resolution_error('HTTP 403: bad credentials'))

    def _aktif_tree(self, base: Path, release: str, published: str, payload: bytes):
        aktif = base / 'Aktif'
        pkg = aktif / 'Paketler' / release
        pkg.mkdir(parents=True)
        zip_path = pkg / 'TalepKontrol.zip'
        zip_path.write_bytes(payload)
        digest = __import__('hashlib').sha256(payload).hexdigest()
        manifest = {
            'schema': 1,
            'product': 'Talep Kontrol',
            'release_id': release,
            'package': f'Paketler/{release}/TalepKontrol.zip',
            'sha256': digest,
            'size_bytes': len(payload),
            'published_utc': published,
            'notes': 'test',
        }
        (aktif / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        return aktif, digest

    def test_dns_fail_still_reports_unc_newer(self):
        import server as srv
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            aktif, digest = self._aktif_tree(
                base, 'talep-uncnew99', '2026-12-03T12:00:00+00:00',
                b'PK\x03\x04unc-newer-zip-bytes-xx',
            )
            app = base / 'install'
            app.mkdir()
            (app / 'config.json').write_text(json.dumps({
                'product_name': 'Talep Kontrol',
                'release_id': 'talep-localold',
                'build': 't',
                'update_share': str(aktif),
                'auto_install_updates': True,
            }), encoding='utf-8')
            userdata = base / 'TalepKontrol'
            (userdata / 'Guncelleme').mkdir(parents=True)
            (userdata / 'Guncelleme' / 'son_kurulum.json').write_text(
                json.dumps({'release_id': 'talep-localold', 'sha256': 'aa' * 32}),
                encoding='utf-8',
            )
            gap.save_profile({'repo': 'berkanberk-pixel/DBMalzeme'}, root=userdata, token='ghp_demoDNS1')

            dns_candidate = gap._candidate(
                source='github',
                error='DNS/ad çözümleme başarısız (11001): getaddrinfo failed',
                reachable=False,
            )

            with mock.patch.object(srv, 'APP_DIR', app), \
                 mock.patch.object(srv, 'CONFIG_PATH', app / 'config.json'), \
                 mock.patch.object(srv, 'RELEASE_ID', 'talep-localold'), \
                 mock.patch.object(srv, 'APP_BUILD', 't'), \
                 mock.patch.dict('os.environ', {'LOCALAPPDATA': str(base)}, clear=False), \
                 mock.patch.object(srv, 'aktif_admin_allowed', return_value=True), \
                 mock.patch.object(gap, 'userdata_root', return_value=userdata), \
                 mock.patch.object(gap, 'fetch_latest_aktif_release', return_value=dns_candidate):
                out = srv.uygulama_guncelleme_kontrol(apply_github_if_newer=True)

            self.assertTrue(out['githubDnsFailed'])
            self.assertEqual(out['status'], 'github_dns_unc_yeni')
            self.assertIn('DNS', out['statusTr'])
            self.assertIn('talep-uncnew99', out['statusTr'])
            self.assertTrue(out['canApply'])
            self.assertEqual(out['packageUpdate']['reason'], 'guncelleme_hazir')
            self.assertEqual(out['uncReleaseId'], 'talep-uncnew99')
            self.assertFalse(out['synced'])

    def test_github_newer_pulls_then_local_ready(self):
        import server as srv
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            aktif, _old = self._aktif_tree(
                base, 'talep-uncold01', '2026-12-01T00:00:00+00:00',
                b'PK\x03\x04unc-old-zip-bytesxxxxxx',
            )
            app = base / 'install'
            app.mkdir()
            (app / 'config.json').write_text(json.dumps({
                'product_name': 'Talep Kontrol',
                'release_id': 'talep-uncold01',
                'build': 't',
                'update_share': str(aktif),
                'auto_install_updates': True,
            }), encoding='utf-8')
            userdata = base / 'TalepKontrol'
            (userdata / 'Guncelleme').mkdir(parents=True)
            (userdata / 'Guncelleme' / 'son_kurulum.json').write_text(
                json.dumps({'release_id': 'talep-uncold01', 'sha256': 'bb' * 32}),
                encoding='utf-8',
            )
            gap.save_profile({'repo': 'berkanberk-pixel/DBMalzeme'}, root=userdata, token='ghp_demoNEW2')

            new_payload = b'PK\x03\x04github-newer-zip-bytes-yy'
            new_sha = __import__('hashlib').sha256(new_payload).hexdigest()
            new_manifest = {
                'schema': 1, 'product': 'Talep Kontrol', 'release_id': 'talep-ghnew01',
                'package': 'Paketler/talep-ghnew01/TalepKontrol.zip',
                'sha256': new_sha, 'size_bytes': len(new_payload),
                'published_utc': '2026-12-04T08:00:00+00:00',
            }
            gh_meta = gap._candidate(
                source='github',
                release_id='talep-ghnew01',
                sha256=new_sha,
                published_at='2026-12-04T08:00:00+00:00',
                size_bytes=len(new_payload),
                package='Paketler/talep-ghnew01/TalepKontrol.zip',
                tag='aktif-talep-ghnew01',
                reachable=True,
                extra={
                    'manifestAssetUrl': 'https://example.test/manifest',
                    'zipAssetUrl': 'https://example.test/zip',
                },
            )

            def fake_download(url, dest, token='', timeout=300.0):
                dest.parent.mkdir(parents=True, exist_ok=True)
                if 'manifest' in url:
                    dest.write_text(json.dumps(new_manifest), encoding='utf-8')
                else:
                    dest.write_bytes(new_payload)

            with mock.patch.object(srv, 'APP_DIR', app), \
                 mock.patch.object(srv, 'CONFIG_PATH', app / 'config.json'), \
                 mock.patch.object(srv, 'RELEASE_ID', 'talep-uncold01'), \
                 mock.patch.object(srv, 'APP_BUILD', 't'), \
                 mock.patch.dict('os.environ', {'LOCALAPPDATA': str(base)}, clear=False), \
                 mock.patch.object(srv, 'aktif_admin_allowed', return_value=True), \
                 mock.patch.object(gap, 'userdata_root', return_value=userdata), \
                 mock.patch.object(gap, 'fetch_latest_aktif_release', return_value=gh_meta), \
                 mock.patch.object(gap, '_download_asset', side_effect=fake_download):
                out = srv.uygulama_guncelleme_kontrol(apply_github_if_newer=True)

            self.assertTrue(out['synced'])
            self.assertIn(out['status'], ('github_yeni_cekildi', 'yeni_paket'))
            self.assertTrue(out['canApply'])
            self.assertEqual(out['uncReleaseId'], 'talep-ghnew01')
            remote = json.loads((aktif / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(remote['release_id'], 'talep-ghnew01')
            # Prefer newer GitHub — must not leave old UNC-only as the applied source.
            self.assertNotEqual(out['preferred'], 'unc')

    def test_unc_newer_than_local_applies_unc_to_local_not_github_write(self):
        """Screenshot case: yerel adee… < ağ a5a…; GH cbc… eski → UNC→yerel, GitHub yazma yok."""
        import server as srv
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            aktif, _digest = self._aktif_tree(
                base, 'talep-a5a259aabbccdd01', '2026-12-04T10:00:00+00:00',
                b'PK\x03\x04unc-a5a-zip-bytes-for-local',
            )
            app = base / 'install'
            app.mkdir()
            (app / 'config.json').write_text(json.dumps({
                'product_name': 'Talep Kontrol',
                'release_id': 'talep-adee35d0oldlocal',
                'build': 't',
                'update_share': str(aktif),
                'auto_install_updates': True,
            }), encoding='utf-8')
            userdata = base / 'TalepKontrol'
            (userdata / 'Guncelleme').mkdir(parents=True)
            (userdata / 'Guncelleme' / 'son_kurulum.json').write_text(
                json.dumps({
                    'release_id': 'talep-adee35d0oldlocal',
                    'sha256': 'cc' * 32,
                }),
                encoding='utf-8',
            )
            gap.save_profile(
                {
                    'repo': 'berkanberk-pixel/DBMalzeme',
                    'lastSyncedReleaseId': 'talep-cbc75bb0stale01',
                    'lastPreferred': 'unc',
                },
                root=userdata,
                token='ghp_demoUNC3',
            )
            older_gh = gap._candidate(
                source='github',
                release_id='talep-cbc75bb0stale01',
                sha256='dd' * 32,
                published_at='2026-12-01T00:00:00+00:00',
                tag='aktif-talep-cbc75bb0stale01',
                reachable=True,
                extra={
                    'manifestAssetUrl': 'https://example.test/manifest',
                    'zipAssetUrl': 'https://example.test/zip',
                },
            )
            with mock.patch.object(srv, 'APP_DIR', app), \
                 mock.patch.object(srv, 'CONFIG_PATH', app / 'config.json'), \
                 mock.patch.object(srv, 'RELEASE_ID', 'talep-adee35d0oldlocal'), \
                 mock.patch.object(srv, 'APP_BUILD', 't'), \
                 mock.patch.dict('os.environ', {'LOCALAPPDATA': str(base)}, clear=False), \
                 mock.patch.object(srv, 'aktif_admin_allowed', return_value=True), \
                 mock.patch.object(gap, 'userdata_root', return_value=userdata), \
                 mock.patch.object(gap, 'fetch_latest_aktif_release', return_value=older_gh), \
                 mock.patch.object(gap, 'check_and_sync') as sync_mock:
                out = srv.uygulama_guncelleme_kontrol(apply_github_if_newer=True)

            sync_mock.assert_not_called()
            self.assertFalse(out['synced'])
            self.assertEqual(out['preferred'], 'unc')
            self.assertEqual(out['status'], 'unc_yerel_yeni')
            self.assertTrue(out['canApply'])
            self.assertIn('UNC→yerel', out['statusTr'])
            self.assertIn('talep-a5a259aabbccdd01', out['uncReleaseId'])
            self.assertEqual(out['packageUpdate']['reason'], 'guncelleme_hazir')
            # Live GH from compare, not stale lastSynced alone as the only truth.
            self.assertEqual(out['githubReleaseId'], 'talep-cbc75bb0stale01')
            remote = json.loads((aktif / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(remote['release_id'], 'talep-a5a259aabbccdd01')

    def test_denied_without_admin(self):
        import server as srv
        with mock.patch.object(srv, 'aktif_admin_allowed', return_value=False):
            with self.assertRaises(PermissionError):
                srv.uygulama_guncelleme_kontrol()


if __name__ == '__main__':
    unittest.main()
