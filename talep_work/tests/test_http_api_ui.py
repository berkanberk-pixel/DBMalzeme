# -*- coding: utf-8 -*-
"""Veri Merkezi HTTP API UI + config save endpoint wiring."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'


class HttpApiUiTests(unittest.TestCase):
    def test_ui_has_http_api_tab(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('data-dc-tab="httpApi"', html)
        self.assertIn('id="dcHttpApiPane"', html)
        self.assertIn('id="dcHttpApiSyncBtn"', html)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('function loadHttpApiPane', js)
        self.assertIn('/api/http-sources/config', js)
        self.assertIn('/api/http-sources/sync', js)
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn('def save_http_sources_config', py)
        self.assertIn("/api/http-sources/config", py)

    def test_save_http_sources_config_roundtrip(self):
        import server as srv
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            cfg = {
                'product_name': 'Talep Kontrol',
                'http_sources_enabled': False,
                'http_sources': [],
                'http_sources_on_refresh': True,
                'http_sources_timeout_sec': 30,
            }
            path = app / 'config.json'
            path.write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf-8')
            with mock.patch.object(srv, 'APP_DIR', app), mock.patch.object(srv, 'CONFIG_PATH', path):
                out = srv.save_http_sources_config({
                    'enabled': True,
                    'onRefresh': True,
                    'timeoutSec': 45,
                    'entries': [{
                        'logical': 'MB51',
                        'url': 'https://example.invalid/api/mb51',
                        'format': 'json',
                        'json_path': 'data.rows',
                        'enabled': True,
                    }],
                })
            disk = json.loads(path.read_text(encoding='utf-8'))
            self.assertTrue(disk['http_sources_enabled'])
            self.assertEqual(disk['http_sources_timeout_sec'], 45)
            self.assertEqual(disk['http_sources'][0]['logical'], 'MB51')
            self.assertTrue(out['enabled'])
            self.assertEqual(out['entries'][0]['url'], 'https://example.invalid/api/mb51')


if __name__ == '__main__':
    unittest.main()
