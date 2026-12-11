"""Halit: false MONITOR timeout + KET/BAKIM/TESIS/LED roles into ops/grid."""
from __future__ import annotations

import csv
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
import sys

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import indexed_engine as ie  # noqa: E402
import revision_runtime as rr  # noqa: E402
import server as srv  # noqa: E402

CANON = ['Depo Kodu', 'Grup No', 'Grup Tanımı', 'Yüklenici', 'Proje', 'Malzeme Kodu', 'Keşif']


class MonitorStampNoFalseChangeTests(unittest.TestCase):
    def setUp(self):
        rr.reset_monitor_stamp_cache()

    def test_poll_interval_same_stamp_unchanged(self):
        sources = {
            'KESIFLER': {
                'size': 100,
                'lastModified': 1,
                'files': [
                    {'name': 'Tesis_Verileri.csv', 'size': 40, 'lastModified': 1, 'role': 'T'},
                    {'name': 'KET_Verileri.csv', 'size': 30, 'lastModified': 1, 'role': 'K'},
                ],
            }
        }
        self.assertFalse(rr.monitor_stamp_unchanged(sources, ttl_sec=55)[0])
        # Simulate client poll ~60s later with identical ACTIVE meta.
        rr._MONITOR_STAMP_CACHE['at'] = time.time() - 60
        unchanged, _ = rr.monitor_stamp_unchanged(sources, ttl_sec=55)
        self.assertTrue(unchanged)


class MonitorHandlerNoUncTests(unittest.TestCase):
    def test_monitor_uses_cache_or_light_not_managed_sync(self):
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        start = py.index("if route == '/api/files':")
        chunk = py[start:start + 4500]
        self.assertIn('cached0 = _SNAPSHOT_CACHE.get', chunk)
        self.assertIn('source_snapshot_cached(force=False, light=True)', chunk)
        # Old bug: monitor called source_snapshot_cached(force=False) without light.
        self.assertNotIn('source_snapshot_cached(force=False)\n', chunk.split('if monitor:')[1].split('force=True')[0])


class ClientMonitorSoftTests(unittest.TestCase):
    def test_app_logs_soft_when_engine_usable(self):
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        poll = js[js.index('async function pollSourceUpdateStatus'):js.index('async function sourceUpdateChoice')]
        # DTK-76: soft = usable OR building (cold INDEX usable=0 iken timeout yok).
        self.assertIn("logSourceOp('MONITOR',soft?'soft'", poll)
        self.assertIn('const soft=usable||building', poll)
        self.assertIn('/api/files?monitor=1&ts=', poll)
        self.assertIn('45000', poll)
        self.assertIn('engine usable — poll gecikti', poll)
        self.assertIn('engine building — poll gecikti', poll)

    def test_monitor_stamp_uses_light_engine(self):
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        start = py.index("if route == '/api/files':")
        chunk = py[start:start + 5500]
        self.assertIn('_engine_snapshot(sources0, light=True)', chunk)


class KesifRoleOpsGridTests(unittest.TestCase):
    def test_kesif_file_role_from_name_when_meta_kesif_data(self):
        self.assertEqual(ie.kesif_file_role({'role': 'KESIF_DATA', 'name': 'BAKIM_Verileri.csv'}), 'B')
        self.assertEqual(ie.kesif_file_role({'role': 'KESIF_DATA', 'sheet': 'KET_Verileri'}), 'K')
        self.assertEqual(ie.kesif_file_role({'role': 'UNKNOWN', 'path': r'C:\\x\\Tesis_Verileri.csv'}), 'T')
        self.assertEqual(ie.kesif_file_role({'role': 'L', 'name': 'x.csv'}), 'L')

    def test_insert_kesif_with_kesif_data_role_uses_filename(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'KET_Verileri.csv'
            with path.open('w', encoding='utf-8-sig', newline='') as fh:
                w = csv.writer(fh, delimiter=';')
                w.writerow(CANON)
                w.writerow(['Y100', 'G1', 'Grup', 'Firma', 'Proje', 'M1', '5'])
            c = sqlite3.connect(':memory:')
            ie._create_schema(c)
            n = ie._insert_kesif(c, {
                'path': str(path), 'role': 'KESIF_DATA', 'sheet': 'KESIFLER',
                'delimiter': ';', 'encoding': 'utf-8-sig', 'headerRow': 0,
            })
            self.assertEqual(n, 1)
            row = c.execute('SELECT work_code, sheet FROM kesif').fetchone()
            self.assertEqual(row[0], 'K')
            self.assertEqual(row[1], 'KET_Verileri')

    def test_normalize_sources_exposes_tkbl_roles(self):
        sources = {
            'KESIFLER': {
                'files': [
                    {'name': 'Tesis_Verileri.csv', 'path': 'Tesis_Verileri.csv', 'role': 'KESIF_DATA'},
                    {'name': 'BAKIM_Verileri.csv', 'path': 'BAKIM_Verileri.csv', 'role': 'KESIF_DATA'},
                    {'name': 'LED_Verileri.csv', 'path': 'LED_Verileri.csv', 'role': 'UNKNOWN'},
                ]
            }
        }
        out = srv._normalize_kesif_roles_in_sources(sources)
        roles = {f['role'] for f in out['KESIFLER']['files']}
        self.assertEqual(roles, {'T', 'B', 'L'})
        # Health expects TESIS/KET/BAKIM/LED present via role codes on KESIFLER files.
        keşif_roles = {str(f.get('role') or '').upper() for f in out['KESIFLER']['files']}
        self.assertIn('T', keşif_roles)
        self.assertIn('B', keşif_roles)
        self.assertIn('L', keşif_roles)

    def test_grid_kesif_fallback_filters_by_inferred_role(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'BAKIM_Verileri.csv'
            with path.open('w', encoding='utf-8-sig', newline='') as fh:
                w = csv.writer(fh, delimiter=';')
                w.writerow(CANON)
                w.writerow(['B01', 'G1', 'Bakim grubu', 'Firma', '—', 'M9', '3'])
            info = {
                'files': [{
                    'path': str(path), 'name': path.name, 'role': 'KESIF_DATA',
                    'sheet': 'KESIFLER', 'delimiter': ';', 'encoding': 'utf-8-sig', 'headerRow': 0,
                }]
            }
            with mock.patch.object(srv, '_engine_ready_now', return_value=False), \
                 mock.patch.object(srv, '_source_info', return_value=info), \
                 mock.patch.object(srv, '_source_fingerprint', return_value='fp1'):
                srv._FAST_CACHE.clear()
                snap = srv._grid_snapshot('kesif', {'type': 'B', 'page': '1', 'pageSize': '50'})
            self.assertEqual(snap['total'], 1)
            self.assertEqual(snap['rows'][0]['workCode'], 'B')
            self.assertEqual(snap['rows'][0]['materialCode'], 'M9')


if __name__ == '__main__':
    unittest.main()
