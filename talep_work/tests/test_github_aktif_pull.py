# -*- coding: utf-8 -*-
"""In-app GitHub ↔ UNC Aktif dual-source pull (admin)."""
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


class GithubAktifPullTests(unittest.TestCase):
    def test_ui_and_routes_wired(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="dcAktifGhPullBtn"', html)
        self.assertIn('GitHub’dan çek', html)
        self.assertIn('dcAktifGhToken', html)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('pullAktifFromGithub', js)
        self.assertIn('/api/data-center/aktif-admin/github-pull', js)
        self.assertIn('/api/data-center/aktif-admin/github-config', js)
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn('import github_aktif_pull', py)
        self.assertIn('def aktif_github_pull_and_prepare', py)
        self.assertIn("/api/data-center/aktif-admin/github-pull", py)
        self.assertIn("'aktifGithubPull': True", py)
        req = (Path(__file__).resolve().parents[2] / 'Yonetim' / 'yayin_yonetimi.py').read_text(encoding='utf-8')
        self.assertIn("'github_aktif_pull.py'", req)
        updater = (ROOT / 'otomatik_guncelleyici.py').read_text(encoding='utf-8')
        self.assertIn('"github_aktif_pull.py"', updater)

    def test_pick_newer_by_published_and_sha(self):
        unc = gap._candidate(
            source='unc', release_id='talep-aaa', sha256='a' * 64,
            published_at='2026-12-01T10:00:00+00:00', reachable=True,
        )
        older_gh = gap._candidate(
            source='github', release_id='talep-bbb', sha256='b' * 64,
            published_at='2026-11-30T10:00:00+00:00', reachable=True, tag='aktif-talep-bbb',
        )
        newer_gh = gap._candidate(
            source='github', release_id='talep-ccc', sha256='c' * 64,
            published_at='2026-12-02T10:00:00+00:00', reachable=True, tag='aktif-talep-ccc',
        )
        self.assertEqual(gap.pick_newer(unc, older_gh)['preferred'], 'unc')
        self.assertEqual(gap.pick_newer(unc, newer_gh)['preferred'], 'github')
        same = gap._candidate(
            source='github', release_id='talep-aaa', sha256='a' * 64,
            published_at='2026-12-01T10:00:00+00:00', reachable=True, tag='aktif-talep-aaa',
        )
        self.assertEqual(gap.pick_newer(unc, same)['preferred'], 'equal')

    def test_secret_roundtrip_not_plaintext(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hint = gap.save_secret('ghp_test_TOKEN99', root)
            self.assertEqual(hint, 'EN99')
            blob = (root / 'Secrets' / 'github_aktif_pat.dpapi').read_bytes()
            self.assertNotIn(b'ghp_test_TOKEN99', blob)
            self.assertEqual(gap.read_secret(root), 'ghp_test_TOKEN99')
            status = gap.save_profile({'repo': 'berkanberk-pixel/DBMalzeme'}, root=root, token='ghp_test_TOKEN99')
            self.assertTrue(status['hasSecret'])
            self.assertEqual(status['secretHint'], 'EN99')
            dumped = json.dumps(status)
            self.assertNotIn('ghp_test_TOKEN99', dumped)
            profile_raw = (root / 'GitHubAktif' / 'profile.json').read_text(encoding='utf-8')
            self.assertNotIn('ghp_test_TOKEN99', profile_raw)

    def test_sync_stage_to_unc_zip_then_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            stage = base / 'stage' / 'Aktif'
            release = 'talep-demopull01'
            payload = b'PK\x03\x04github-aktif-pull-test-bytes-xx'
            digest = __import__('hashlib').sha256(payload).hexdigest()
            pkg = stage / 'Paketler' / release
            pkg.mkdir(parents=True)
            (pkg / 'TalepKontrol.zip').write_bytes(payload)
            manifest = {
                'schema': 1,
                'product': 'Talep Kontrol',
                'release_id': release,
                'package': f'Paketler/{release}/TalepKontrol.zip',
                'sha256': digest,
                'size_bytes': len(payload),
                'published_utc': '2026-12-02T08:00:00+00:00',
            }
            (stage / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
            dest = base / 'unc' / 'Aktif'
            dest.mkdir(parents=True)
            # old package to prune
            old = dest / 'Paketler' / 'talep-old'
            old.mkdir(parents=True)
            (old / 'TalepKontrol.zip').write_bytes(b'old')
            (dest / 'manifest.json').write_text(json.dumps({
                'schema': 1, 'product': 'Talep Kontrol', 'release_id': 'talep-old',
                'package': 'Paketler/talep-old/TalepKontrol.zip',
                'sha256': '0' * 64, 'size_bytes': 3,
                'published_utc': '2026-01-01T00:00:00+00:00',
            }), encoding='utf-8')
            info = gap.sync_stage_to_unc(stage, dest, prune_old_packages=True)
            self.assertEqual(info['releaseId'], release)
            self.assertEqual((dest / 'manifest.json').read_text(encoding='utf-8'),
                             (stage / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual((dest / 'Paketler' / release / 'TalepKontrol.zip').read_bytes(), payload)
            self.assertFalse(old.exists())
            self.assertIn('talep-old', info['pruned'])

    def test_check_and_sync_prefers_newer_github(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            userdata = base / 'ud'
            aktif = base / 'Aktif'
            aktif.mkdir(parents=True)
            old_payload = b'PK\x03\x04old-unc-package'
            old_sha = __import__('hashlib').sha256(old_payload).hexdigest()
            (aktif / 'Paketler' / 'talep-uncold').mkdir(parents=True)
            (aktif / 'Paketler' / 'talep-uncold' / 'TalepKontrol.zip').write_bytes(old_payload)
            (aktif / 'manifest.json').write_text(json.dumps({
                'schema': 1, 'product': 'Talep Kontrol', 'release_id': 'talep-uncold',
                'package': 'Paketler/talep-uncold/TalepKontrol.zip',
                'sha256': old_sha, 'size_bytes': len(old_payload),
                'published_utc': '2026-12-01T00:00:00+00:00',
            }), encoding='utf-8')

            new_payload = b'PK\x03\x04new-github-package-bytes'
            new_sha = __import__('hashlib').sha256(new_payload).hexdigest()
            new_manifest = {
                'schema': 1, 'product': 'Talep Kontrol', 'release_id': 'talep-ghnew01',
                'package': 'Paketler/talep-ghnew01/TalepKontrol.zip',
                'sha256': new_sha, 'size_bytes': len(new_payload),
                'published_utc': '2026-12-02T12:00:00+00:00',
            }

            gap.save_profile({'repo': 'berkanberk-pixel/DBMalzeme'}, root=userdata, token='ghp_demo_KEY1')

            release_json = [{
                'tag_name': 'aktif-talep-ghnew01',
                'draft': False,
                'prerelease': False,
                'published_at': '2026-12-02T12:00:00Z',
                'html_url': 'https://example.test/release',
                'name': 'Aktif talep-ghnew01',
                'assets': [
                    {'name': 'manifest.json', 'url': 'https://example.test/manifest'},
                    {'name': 'TalepKontrol.zip', 'url': 'https://example.test/zip'},
                ],
            }]

            def fake_transport(url, headers=None, timeout=45.0):
                self.assertIn('Authorization', headers or {})
                return release_json

            def fake_download(url, dest, token='', timeout=300.0):
                dest.parent.mkdir(parents=True, exist_ok=True)
                if url.endswith('/manifest') or 'manifest' in url:
                    dest.write_text(json.dumps(new_manifest), encoding='utf-8')
                else:
                    dest.write_bytes(new_payload)

            with mock.patch.object(gap, '_download_asset', side_effect=fake_download):
                result = gap.check_and_sync(
                    aktif_root=aktif,
                    root=userdata,
                    transport=fake_transport,
                )
            self.assertTrue(result['synced'])
            self.assertEqual(result['decision']['preferred'], 'github')
            remote = json.loads((aktif / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(remote['release_id'], 'talep-ghnew01')
            self.assertEqual(remote['sha256'], new_sha)
            public = gap.public_compare(result)
            self.assertNotIn('ghp_demo_KEY1', json.dumps(public))
            self.assertNotIn('manifestAssetUrl', json.dumps(public.get('github') or {}))

    def test_check_and_sync_keeps_newer_unc(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            userdata = base / 'ud'
            aktif = base / 'Aktif'
            aktif.mkdir(parents=True)
            unc_payload = b'PK\x03\x04newer-unc'
            unc_sha = __import__('hashlib').sha256(unc_payload).hexdigest()
            (aktif / 'Paketler' / 'talep-uncnew').mkdir(parents=True)
            (aktif / 'Paketler' / 'talep-uncnew' / 'TalepKontrol.zip').write_bytes(unc_payload)
            (aktif / 'manifest.json').write_text(json.dumps({
                'schema': 1, 'product': 'Talep Kontrol', 'release_id': 'talep-uncnew',
                'package': 'Paketler/talep-uncnew/TalepKontrol.zip',
                'sha256': unc_sha, 'size_bytes': len(unc_payload),
                'published_utc': '2026-12-03T00:00:00+00:00',
            }), encoding='utf-8')

            old_payload = b'PK\x03\x04older-gh'
            old_sha = __import__('hashlib').sha256(old_payload).hexdigest()
            old_manifest = {
                'schema': 1, 'product': 'Talep Kontrol', 'release_id': 'talep-ghold',
                'package': 'Paketler/talep-ghold/TalepKontrol.zip',
                'sha256': old_sha, 'size_bytes': len(old_payload),
                'published_utc': '2026-12-01T00:00:00+00:00',
            }
            gap.save_profile({'repo': 'berkanberk-pixel/DBMalzeme'}, root=userdata, token='ghp_demo_KEY2')
            release_json = [{
                'tag_name': 'aktif-talep-ghold',
                'draft': False,
                'published_at': '2026-12-01T00:00:00Z',
                'assets': [
                    {'name': 'manifest.json', 'url': 'https://example.test/manifest'},
                    {'name': 'TalepKontrol.zip', 'url': 'https://example.test/zip'},
                ],
            }]

            def fake_transport(url, headers=None, timeout=45.0):
                return release_json

            def fake_download(url, dest, token='', timeout=300.0):
                dest.parent.mkdir(parents=True, exist_ok=True)
                if 'manifest' in url:
                    dest.write_text(json.dumps(old_manifest), encoding='utf-8')
                else:
                    dest.write_bytes(old_payload)

            with mock.patch.object(gap, '_download_asset', side_effect=fake_download):
                result = gap.check_and_sync(aktif_root=aktif, root=userdata, transport=fake_transport)
            self.assertFalse(result['synced'])
            self.assertEqual(result['decision']['preferred'], 'unc')
            remote = json.loads((aktif / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(remote['release_id'], 'talep-uncnew')

    def test_server_admin_gate(self):
        import server as srv
        with mock.patch.object(srv, 'aktif_admin_allowed', return_value=False):
            with self.assertRaises(PermissionError):
                srv.aktif_github_require_admin()


if __name__ == '__main__':
    unittest.main()
