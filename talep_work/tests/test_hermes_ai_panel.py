# -*- coding: utf-8 -*-
"""Dilim C: Hermes AI panel — local secret store + connection test wiring."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import hermes_ai as hermes  # noqa: E402


class HermesAiPanelTests(unittest.TestCase):
    def test_ui_and_routes_wired(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('data-dc-tab="hermesAi"', html)
        self.assertIn('id="dcHermesAiPane"', html)
        self.assertIn('dcHermesTestBtn', html)
        self.assertIn('type="password"', html)
        self.assertNotIn('data-view="hermes"', html)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('loadHermesAiPane', js)
        self.assertIn('/api/data-center/hermes', js)
        self.assertIn('/api/data-center/hermes/config', js)
        self.assertIn('/api/data-center/hermes/test', js)
        self.assertIn('hermesAdminAllowed', js)
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn('import hermes_ai', py)
        self.assertIn("/api/data-center/hermes", py)
        self.assertIn("'hermesAiPanel': True", py)
        self.assertIn('hermesAdminAllowed', py)
        req = (Path(__file__).resolve().parents[2] / 'Yonetim' / 'yayin_yonetimi.py').read_text(encoding='utf-8')
        self.assertIn("'hermes_ai.py'", req)

    def test_secret_roundtrip_not_plaintext(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hint = hermes.save_secret('sk-test-hermes-KEY99', root)
            self.assertEqual(hint, 'EY99')
            blob = (root / 'Secrets' / 'hermes_api_key.dpapi').read_bytes()
            self.assertNotIn(b'sk-test-hermes-KEY99', blob)
            self.assertEqual(hermes.read_secret(root), 'sk-test-hermes-KEY99')
            # Hint only appears after profile save (status must not decrypt key for display).
            status = hermes.public_status(root)
            self.assertTrue(status['hasSecret'])
            self.assertEqual(status['secretHint'], '')
            hermes.save_profile({'enabled': False, 'baseUrl': '', 'model': ''}, root=root, api_key='sk-test-hermes-KEY99')
            status2 = hermes.public_status(root)
            self.assertEqual(status2['secretHint'], 'EY99')
            dumped = json.dumps(status2)
            self.assertNotIn('sk-test-hermes-KEY99', dumped)

    def test_save_profile_and_test_connection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out = hermes.save_profile({
                'enabled': True,
                'provider': 'openai_compatible',
                'baseUrl': 'https://example.invalid/v1',
                'model': 'demo-model',
                'timeoutSec': 15,
            }, root=root, api_key='sk-live-DEMO1234')
            self.assertTrue(out['enabled'])
            self.assertTrue(out['hasSecret'])
            self.assertEqual(out['secretHint'], '1234')
            self.assertFalse(out['chatAssistant'])
            profile_raw = (root / 'Hermes' / 'profile.json').read_text(encoding='utf-8')
            self.assertNotIn('sk-live-DEMO1234', profile_raw)

            def fake_transport(url, method='GET', headers=None, body=None, timeout=20.0):
                self.assertIn('Authorization', headers or {})
                self.assertTrue(str(headers['Authorization']).startswith('Bearer '))
                self.assertNotIn('sk-live-DEMO1234', json.dumps({'url': url, 'body': body}))
                if url.endswith('/models'):
                    return {'data': [{'id': 'demo-model'}]}
                raise AssertionError('unexpected url ' + url)

            result = hermes.test_connection(root, transport=fake_transport)
            self.assertTrue(result['ok'])
            self.assertIn('Modeller', result['message'])

    def test_server_hermes_routes_admin_gate(self):
        import server as srv
        with mock.patch.object(srv, 'hermes_admin_allowed', return_value=False):
            with self.assertRaises(PermissionError):
                srv.hermes_require_admin()

    def test_dpapi_binds_crypt32_not_advapi32(self):
        """Regression: CryptProtectData lives in crypt32.dll; advapi32 → 'function not found' on Windows."""
        src = (ROOT / 'hermes_ai.py').read_text(encoding='utf-8')
        self.assertRegex(src, r"WinDLL\(\s*['\"]crypt32['\"]")
        self.assertNotRegex(src, r"WinDLL\(\s*['\"]advapi32['\"]")
        self.assertIn('CryptProtectData', src)
        self.assertIn('CryptUnprotectData', src)
        # Shared path: GitHub PAT uses the same Hermes protect helpers.
        gap_src = (ROOT / 'github_aktif_pull.py').read_text(encoding='utf-8')
        self.assertIn('import hermes_ai as _sec', gap_src)
        self.assertIn('_sec.protect_secret', gap_src)


if __name__ == '__main__':
    unittest.main()
