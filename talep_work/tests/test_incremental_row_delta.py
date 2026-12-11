#!/usr/bin/env python3
"""F-002 retarget + F-003 keyed row delta (ZMM098/MB51/ZMM048)."""
from __future__ import annotations

import csv
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import indexed_engine as ie  # noqa: E402
import source_row_diff as srd  # noqa: E402


def _write_z98(path: Path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.writer(fh, delimiter=';')
        w.writerow(['Üretim yeri', 'Depo yeri', 'Güvence Teminat Tutarı'])
        for row in rows:
            w.writerow(row)


def _write_mb51(path: Path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.writer(fh, delimiter=';')
        w.writerow([
            'Malzeme belgesi', 'Malzeme belgesi yılı', 'Malzeme belgesi kalemi',
            'İşlem türü', 'Üretim yeri', 'Depo yeri', 'Malzeme', 'Miktar', 'Belge tarihi',
        ])
        for row in rows:
            w.writerow(row)


def _write_mb52_stub(path: Path):
    with path.open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.writer(fh, delimiter=';')
        w.writerow(['Üretim yeri', 'Depo yeri', 'Malzeme', 'Parti', 'Tahditsiz klnb.'])
        w.writerow(['1000', 'D1', 'M1', '', '1'])


def _write_z048(path: Path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.writer(fh, delimiter=';')
        w.writerow([
            'Rezervasyon', 'Malzeme', 'Kalem', 'Rezervasyon Miktarı',
            'TESLİM EDEN ÜY', 'TESLİM EDEN DY', 'TESLİM ALAN ÜY', 'Teslim alan DY',
        ])
        for row in rows:
            w.writerow(row)


class IncrementalRowDeltaTests(unittest.TestCase):
    def test_zmm098_row_delta_does_not_reload_unchanged(self):
        with tempfile.TemporaryDirectory() as td:
            app = Path(td) / 'app'
            app.mkdir()
            (app / 'CURRENT_RULES.json').write_text('{"version":"test"}', encoding='utf-8')
            data = Path(td) / 'data'
            data.mkdir()
            first = data / 'z98_a.csv'
            second = data / 'z98_b.csv'
            _write_z98(first, [['1000', 'D1', '100'], ['1000', 'D2', '50']])
            _write_z98(second, [['1000', 'D1', '120'], ['1000', 'D2', '50']])

            def info(path):
                return {
                    'ZMM098': {
                        'files': [{
                            'path': str(path), 'name': path.name, 'role': '',
                            'delimiter': ';', 'encoding': 'utf-8-sig', 'headerRow': 0,
                        }],
                        'size': path.stat().st_size, 'lastModified': 1, 'origin': 'test',
                    },
                    'MB52': {
                        'files': [{
                            'path': str(path), 'name': path.name + '.mb52', 'role': '',
                            'delimiter': ';', 'encoding': 'utf-8-sig', 'headerRow': 0,
                        }],
                        'size': 1, 'lastModified': 1, 'origin': 'test',
                    },
                }

            # MB52 placeholder file so changed < all_sources (incremental gate).
            mb52_stub = data / 'mb52_stub.csv'
            _write_mb52_stub(mb52_stub)

            os.environ['TALEP_INDEX_ROOT'] = str(Path(td) / 'index')
            try:
                sources1 = {
                    'ZMM098': info(first)['ZMM098'],
                    'MB52': {
                        'files': [{
                            'path': str(mb52_stub), 'name': mb52_stub.name, 'role': '',
                            'delimiter': ';', 'encoding': 'utf-8-sig', 'headerRow': 0,
                        }],
                        'size': mb52_stub.stat().st_size, 'lastModified': 1, 'origin': 'test',
                    },
                }
                first_build = ie.build_engine(app, sources1, build_parquet=False)
                self.assertTrue(first_build.get('build_id'))

                old_info = sources1['ZMM098']
                new_z98 = {
                    'files': [{
                        'path': str(second), 'name': second.name, 'role': '',
                        'delimiter': ';', 'encoding': 'utf-8-sig', 'headerRow': 0,
                    }],
                    'size': second.stat().st_size, 'lastModified': 2, 'origin': 'test',
                }
                sources2 = {**sources1, 'ZMM098': new_z98}
                diff = srd.diff_source_infos(old_info, new_z98, 'ZMM098')
                self.assertTrue(diff.get('supportsRowDelta'), diff)

                second_build = ie.build_engine(
                    app, sources2, build_parquet=False,
                    changed_sources={'ZMM098'},
                    row_diffs={'ZMM098': diff},
                )
                self.assertTrue(second_build.get('incremental'))
                self.assertTrue(second_build.get('rowDelta'), second_build)
                delta_stat = second_build['sources'].get('_delta_ZMM098') or {}
                self.assertEqual(int(delta_stat.get('rows_indexed') or 0), 1, delta_stat)
                db = Path(second_build['index_db'])
                with ie.connect(db) as c:
                    rows = { (r[0], r[1]): r[2] for r in c.execute('SELECT uy,dy,main FROM zmm098') }
                self.assertEqual(rows[('1000', 'D1')], 120.0)
                self.assertEqual(rows[('1000', 'D2')], 50.0)
            finally:
                os.environ.pop('TALEP_INDEX_ROOT', None)

    def test_mb51_row_delta_updates_changed_keeps_history(self):
        """MB51: değişen satır delta; özetten düşen belge geçmişte kalır."""
        with tempfile.TemporaryDirectory() as td:
            app = Path(td) / 'app'
            app.mkdir()
            (app / 'CURRENT_RULES.json').write_text('{"version":"test"}', encoding='utf-8')
            data = Path(td) / 'data'
            data.mkdir()
            first = data / 'mb51_a.csv'
            second = data / 'mb51_b.csv'
            # A qty 5, B qty 2 — second dump: A→7, B düşer (tarih filtresi), C eklenir
            _write_mb51(first, [
                ['A', '2024', '1', '311', '1000', 'D1', 'M1', '5', '01.01.2024'],
                ['B', '2024', '1', '311', '1000', 'D1', 'M2', '2', '02.01.2024'],
            ])
            _write_mb51(second, [
                ['A', '2024', '1', '311', '1000', 'D1', 'M1', '7', '01.01.2024'],
                ['C', '2024', '1', '311', '1000', 'D1', 'M3', '3', '03.01.2024'],
            ])
            mb52_stub = data / 'mb52_stub.csv'
            _write_mb52_stub(mb52_stub)

            def mb51_info(path: Path):
                return {
                    'files': [{
                        'path': str(path), 'name': path.name, 'role': '',
                        'delimiter': ';', 'encoding': 'utf-8-sig', 'headerRow': 0,
                    }],
                    'size': path.stat().st_size, 'lastModified': path.stat().st_mtime, 'origin': 'test',
                }

            mb52_info = {
                'files': [{
                    'path': str(mb52_stub), 'name': mb52_stub.name, 'role': '',
                    'delimiter': ';', 'encoding': 'utf-8-sig', 'headerRow': 0,
                }],
                'size': mb52_stub.stat().st_size, 'lastModified': 1, 'origin': 'test',
            }

            os.environ['TALEP_INDEX_ROOT'] = str(Path(td) / 'index')
            try:
                sources1 = {'MB51': mb51_info(first), 'MB52': mb52_info}
                first_build = ie.build_engine(app, sources1, build_parquet=False)
                self.assertTrue(first_build.get('build_id'))

                sources2 = {'MB51': mb51_info(second), 'MB52': mb52_info}
                diff = srd.diff_source_infos(sources1['MB51'], sources2['MB51'], 'MB51')
                self.assertTrue(diff.get('supportsRowDelta'), diff)
                self.assertEqual(diff.get('changed'), 1, diff)
                self.assertEqual(diff.get('added'), 1, diff)
                self.assertEqual(diff.get('removed'), 1, diff)

                second_build = ie.build_engine(
                    app, sources2, build_parquet=False,
                    changed_sources={'MB51'},
                    row_diffs={'MB51': diff},
                )
                self.assertTrue(second_build.get('incremental'))
                self.assertTrue(second_build.get('rowDelta'), second_build)
                self.assertEqual(int(second_build.get('retainedMb51') or 0), 1, second_build)
                delta_stat = second_build['sources'].get('_delta_MB51') or {}
                self.assertEqual(int(delta_stat.get('rows_indexed') or 0), 2, delta_stat)
                self.assertEqual(int(delta_stat.get('rows_deleted') or 0), 1, delta_stat)

                db = Path(second_build['index_db'])
                with ie.connect(db) as c:
                    rows = {
                        r[0]: (r[1], r[2])
                        for r in c.execute('SELECT doc, qty, material_code FROM mb51 ORDER BY doc')
                    }
                self.assertEqual(rows['A'], (7.0, 'M1'))
                self.assertEqual(rows['B'], (2.0, 'M2'), 'history retained when dropped from dump')
                self.assertEqual(rows['C'], (3.0, 'M3'))
                self.assertEqual(len(rows), 3)
            finally:
                os.environ.pop('TALEP_INDEX_ROOT', None)

    def test_zmm048_row_delta_updates_one_kalem(self):
        """F-003: tek kalem qty değişimi → rowDelta; kardeş kalem dokunulmaz; silinen düşer."""
        with tempfile.TemporaryDirectory() as td:
            app = Path(td) / 'app'
            app.mkdir()
            (app / 'CURRENT_RULES.json').write_text('{"version":"test"}', encoding='utf-8')
            data = Path(td) / 'data'
            data.mkdir()
            first = data / 'z048_a.csv'
            second = data / 'z048_b.csv'
            # kalem 10: 2→9; kalem 20 sabit 3; kalem 30 ikinci dump'ta düşer
            _write_z048(first, [
                ['R1', 'M1', '10', '2', '1000', 'D1', '2000', 'D2'],
                ['R1', 'M1', '20', '3', '1000', 'D1', '2000', 'D2'],
                ['R1', 'M1', '30', '1', '1000', 'D1', '2000', 'D2'],
            ])
            _write_z048(second, [
                ['R1', 'M1', '10', '9', '1000', 'D1', '2000', 'D2'],
                ['R1', 'M1', '20', '3', '1000', 'D1', '2000', 'D2'],
            ])
            mb52_stub = data / 'mb52_stub.csv'
            _write_mb52_stub(mb52_stub)

            def z048_info(path: Path):
                return {
                    'files': [{
                        'path': str(path), 'name': path.name, 'role': '',
                        'delimiter': ';', 'encoding': 'utf-8-sig', 'headerRow': 0,
                    }],
                    'size': path.stat().st_size, 'lastModified': path.stat().st_mtime, 'origin': 'test',
                }

            mb52_info = {
                'files': [{
                    'path': str(mb52_stub), 'name': mb52_stub.name, 'role': '',
                    'delimiter': ';', 'encoding': 'utf-8-sig', 'headerRow': 0,
                }],
                'size': mb52_stub.stat().st_size, 'lastModified': 1, 'origin': 'test',
            }

            os.environ['TALEP_INDEX_ROOT'] = str(Path(td) / 'index')
            try:
                sources1 = {'ZMM048': z048_info(first), 'MB52': mb52_info}
                first_build = ie.build_engine(app, sources1, build_parquet=False)
                self.assertTrue(first_build.get('build_id'))
                self.assertEqual(int(first_build.get('schema_version') or 0), ie.INDEX_SCHEMA_VERSION)

                sources2 = {'ZMM048': z048_info(second), 'MB52': mb52_info}
                diff = srd.diff_source_infos(sources1['ZMM048'], sources2['ZMM048'], 'ZMM048')
                self.assertTrue(diff.get('supportsRowDelta'), diff)
                self.assertEqual(diff.get('changed'), 1, diff)
                self.assertEqual(diff.get('removed'), 1, diff)
                self.assertEqual(diff.get('unchanged'), 1, diff)

                second_build = ie.build_engine(
                    app, sources2, build_parquet=False,
                    changed_sources={'ZMM048'},
                    row_diffs={'ZMM048': diff},
                )
                self.assertTrue(second_build.get('incremental'))
                self.assertTrue(second_build.get('rowDelta'), second_build)
                delta_stat = second_build['sources'].get('_delta_ZMM048') or {}
                self.assertEqual(int(delta_stat.get('rows_indexed') or 0), 1, delta_stat)
                self.assertGreaterEqual(int(delta_stat.get('rows_deleted') or 0), 2, delta_stat)

                db = Path(second_build['index_db'])
                with ie.connect(db) as c:
                    rows = {
                        str(r[0]): float(r[1])
                        for r in c.execute('SELECT res_item, qty FROM zmm048 ORDER BY res_item')
                    }
                    cols = {r[1] for r in c.execute('PRAGMA table_info(zmm048)')}
                self.assertIn('res_item', cols)
                self.assertEqual(rows.get('10'), 9.0)
                self.assertEqual(rows.get('20'), 3.0)
                self.assertNotIn('30', rows)
                self.assertEqual(len(rows), 2)
            finally:
                os.environ.pop('TALEP_INDEX_ROOT', None)

    def test_retarget_keeps_ready_after_no_row_change(self):
        """F-002: boş satır / aynı içerik → retarget → sourceIndexMatch True."""
        with tempfile.TemporaryDirectory() as td:
            app = Path(td) / 'app'
            app.mkdir()
            (app / 'CURRENT_RULES.json').write_text('{"version":"test"}', encoding='utf-8')
            data = Path(td) / 'data'
            data.mkdir()
            a = data / 'a.csv'
            b = data / 'b.csv'
            body = 'Üretim yeri;Depo yeri;Güvence Teminat Tutarı\n1000;D1;100\n'
            a.write_text(body, encoding='utf-8-sig')
            # Aynı satırlar + trailing blank line → fiziksel farklı, semantik aynı.
            b.write_text(body + '\n', encoding='utf-8-sig')

            def info(path):
                return {
                    'ZMM098': {
                        'files': [{
                            'path': str(path), 'name': path.name, 'role': '',
                            'delimiter': ';', 'encoding': 'utf-8-sig', 'headerRow': 0,
                        }],
                        'size': path.stat().st_size, 'lastModified': path.stat().st_mtime,
                        'origin': 'test',
                    }
                }

            os.environ['TALEP_INDEX_ROOT'] = str(Path(td) / 'index')
            try:
                built = ie.build_engine(app, info(a), build_parquet=False)
                self.assertTrue(built.get('build_id'))
                state_before = ie.active_build_state(app, info(b))
                # Fiziksel imza değişti → STALE olurdu
                self.assertFalse(state_before.get('sourceIndexMatch'), state_before)
                self.assertEqual(state_before.get('status'), 'STALE')

                ret = ie.retarget_active_signature(app, info(b))
                self.assertTrue(ret.get('retargeted'), ret)
                state_after = ie.active_build_state(app, info(b))
                self.assertTrue(state_after.get('sourceIndexMatch'), state_after)
                self.assertEqual(state_after.get('status'), 'READY')
                self.assertTrue(state_after.get('ready'))
            finally:
                os.environ.pop('TALEP_INDEX_ROOT', None)


if __name__ == '__main__':
    unittest.main()
