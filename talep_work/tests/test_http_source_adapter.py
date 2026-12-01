"""Client-side HTTP API source adapter → inbox/override → ACTIVE pipeline."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))


MB51_CSV = (
    'Malzeme belgesi;Malzeme belgesi yılı;Malzeme belgesi kalemi;İşlem türü;'
    'Üretim yeri;Depo yeri;Malzeme;Miktar\n'
    'A;2024;1;311;1000;D1;M1;5\n'
)
MB52_CSV = 'Üretim yeri;Depo yeri;Malzeme;Tahditsiz klnb.;Temel ölçü birimi\n6510;Y206;5100144001;10;ADT\n'


class _FakeResp:
    def __init__(self, body: bytes, content_type: str = 'text/csv'):
        self._body = body
        self.headers = {'Content-Type': content_type}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class HttpSourceAdapterUnitTests(unittest.TestCase):
    def test_enabled_and_entries(self):
        import http_source_adapter as hsa

        self.assertFalse(hsa.enabled({}))
        self.assertFalse(hsa.enabled({'http_sources_enabled': True, 'http_sources': []}))
        cfg = {
            'http_sources_enabled': True,
            'http_sources': [
                {'logical': 'MB51', 'url': 'https://example.test/mb51', 'enabled': True},
                {'logical': 'MB52', 'url': 'https://example.test/mb52', 'enabled': False},
                {'logical': 'NOPE', 'url': 'https://example.test/x'},
            ],
        }
        self.assertTrue(hsa.enabled(cfg))
        entries = hsa.configured_entries(cfg)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]['logical'], 'MB51')

    def test_json_rows_to_csv_with_field_map(self):
        import http_source_adapter as hsa

        text = hsa.json_rows_to_csv_text(
            [{'materialCode': 'M1', 'qty': 5, 'movement': '311'}],
            field_map={'materialCode': 'Malzeme', 'qty': 'Miktar', 'movement': 'İşlem türü'},
            delimiter=';',
        )
        self.assertIn('Malzeme;Miktar;İşlem türü', text.splitlines()[0])
        self.assertIn('M1;5;311', text)

    def test_materialize_json_path(self):
        import http_source_adapter as hsa

        body = json.dumps({'data': {'rows': [{'Malzeme': 'M1', 'Miktar': 2, 'İşlem türü': '311'}]}}).encode()
        csv_text = hsa.materialize_payload(
            body,
            entry={'format': 'json', 'json_path': 'data.rows', 'delimiter': ';'},
            content_type='application/json',
        )
        self.assertTrue(csv_text.startswith('Malzeme;'))
        self.assertIn('M1;2;311', csv_text)

    def test_stage_csv_writes_override(self):
        import http_source_adapter as hsa

        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            staged = hsa.stage_csv(app, 'MB51', MB51_CSV, url='https://example.test/mb51')
            target = Path(staged['staged'])
            self.assertTrue(target.is_file())
            ov = json.loads((app / 'data_v2' / '07_AUDIT' / 'pending_source_overrides.json').read_text(encoding='utf-8'))
            self.assertEqual(ov['MB51']['path'], str(target))
            self.assertTrue(ov['MB51']['httpApi'])
            self.assertEqual(ov['MB51']['sourceOrigin'], 'http-api')

    def test_sync_sources_uses_opener_and_stages(self):
        import http_source_adapter as hsa

        def opener(req, timeout=30):
            return _FakeResp(MB52_CSV.encode('utf-8'), 'text/csv')

        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            cfg = {
                'http_sources_enabled': True,
                'http_sources': [{
                    'logical': 'MB52',
                    'url': 'https://example.test/mb52.csv',
                    'format': 'csv',
                }],
            }
            result = hsa.sync_sources(app, cfg, opener=opener)
            self.assertTrue(result['ok'])
            self.assertEqual(result['staged'], 1)
            self.assertFalse(result['writableSharedSqlite'])
            self.assertFalse(result['appServer'])
            staged_path = Path(result['results'][0]['staged'])
            self.assertTrue(staged_path.is_file())
            self.assertIn('Tahditsiz', staged_path.read_text(encoding='utf-8'))

    def test_rejects_non_http_url(self):
        import http_source_adapter as hsa

        with self.assertRaises(ValueError):
            hsa.fetch_url('file:///etc/passwd')


class HttpSourcePipelineTests(unittest.TestCase):
    def test_override_enters_candidate_snapshot(self):
        import server as srv
        import http_source_adapter as hsa

        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            # Point server audit paths into temp (override + active state).
            ov = app / 'data_v2' / '07_AUDIT' / 'pending_source_overrides.json'
            staged = hsa.stage_csv(app, 'MB52', MB52_CSV, url='https://example.test/mb52', override_path=ov)
            self.assertTrue(Path(staged['staged']).is_file())

            real_ov = srv.SOURCE_PENDING_OVERRIDE_PATH
            real_snap = srv.source_snapshot
            try:
                srv.SOURCE_PENDING_OVERRIDE_PATH = ov

                def fake_snapshot():
                    cfg = dict(srv.DEFAULT_CONFIG)
                    cfg['csv_detection_min_confidence'] = 0.5
                    return cfg, {}, []

                srv.source_snapshot = fake_snapshot
                cfg, candidates, missing = srv._candidate_with_overrides()
                info = candidates.get('MB52')
                self.assertIsNotNone(info)
                self.assertEqual(Path(info['files'][0]['path']), Path(staged['staged']))
            finally:
                srv.SOURCE_PENDING_OVERRIDE_PATH = real_ov
                srv.source_snapshot = real_snap

    def test_accept_writes_central_kaynak_verileri(self):
        """HTTP-staged CSV → accept → 0-Database/KAYNAK_VERILERI (no shared SQLite)."""
        import server as srv
        import http_source_adapter as hsa

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / 'app'
            central = root / '0-Database' / 'KAYNAK_VERILERI'
            ov = app / 'data_v2' / '07_AUDIT' / 'pending_source_overrides.json'
            staged = hsa.stage_csv(app, 'MB52', MB52_CSV, url='https://example.test/mb52', override_path=ov)
            csv_path = Path(staged['staged'])

            info = {
                'name': csv_path.name,
                'path': str(csv_path),
                'size': csv_path.stat().st_size,
                'lastModified': int(csv_path.stat().st_mtime * 1000),
                'modifiedIso': '',
                'origin': 'http-api',
                'confidence': 100,
                'detection': {},
                'files': [{
                    'path': str(csv_path),
                    'name': csv_path.name,
                    'role': '',
                    'sheet': '',
                    'delimiter': ';',
                    'encoding': 'utf-8',
                    'headerRow': 0,
                    'format': 'csv',
                }],
            }
            cached = srv._cache_central_source(central, 'MB52', info)
            srv._publish_central_source(central, 'MB52', cached)
            active = central / 'MB52' / 'active.json'
            self.assertTrue(active.is_file())
            loaded = srv._central_source_info(central, 'MB52')
            self.assertIsNotNone(loaded)
            self.assertTrue(Path(loaded['files'][0]['path']).is_file())
            # Still file blobs under shared folder — not a writable shared SQLite.
            self.assertFalse(any(central.rglob('*.sqlite')))

    def test_server_sync_helper_disabled_by_default(self):
        import server as srv

        cfg = srv.load_config()
        self.assertFalse(cfg.get('http_sources_enabled'))
        status = srv.http_sources_status()
        self.assertFalse(status['enabled'])
        self.assertFalse(status['writableSharedSqlite'])
        self.assertFalse(status['appServer'])

    def test_refresh_worker_mentions_http_adapter(self):
        py = (Path(__file__).resolve().parents[1] / 'Talep Kontrol' / 'server.py').read_text(encoding='utf-8')
        self.assertIn('import http_source_adapter', py)
        self.assertIn('http_source_adapter.on_refresh_enabled', py)
        self.assertIn('http_source_adapter.sync_sources', py)
        self.assertIn("'/api/http-sources/sync'", py)
        self.assertIn("'/api/http-sources'", py)
        self.assertIn('http_sources_enabled', py)


if __name__ == '__main__':
    unittest.main()
