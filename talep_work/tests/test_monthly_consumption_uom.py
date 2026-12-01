"""Aylık Tüketim: empty MB51 uom must resolve from MB52/master, not «Birim Belirsiz»."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import sys

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import indexed_engine as ie
import server as srv


class MonthlyConsumptionUomTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app_dir = Path(self.tmp.name)
        self.index_root = self.app_dir / 'Index'
        self.index_root.mkdir(parents=True)
        self.csv_root = self.app_dir / 'csv'
        self.csv_root.mkdir(parents=True)
        self.db = self.index_root / 'talep_index.sqlite'
        con = sqlite3.connect(self.db)
        con.row_factory = sqlite3.Row
        con.executescript('''
            CREATE TABLE mb51(
              id INTEGER PRIMARY KEY,doc TEXT,date TEXT,posting_date TEXT,movement TEXT,
              material_code TEXT,material_desc TEXT,qty REAL,uom TEXT,plant TEXT,dy TEXT,
              reservation TEXT,uom_layout TEXT);
            CREATE TABLE mb52(
              id INTEGER PRIMARY KEY,material_code TEXT,plant TEXT,uom TEXT,qty REAL);
            CREATE TABLE kesif(
              id INTEGER PRIMARY KEY,work_code TEXT,dy TEXT,material_code TEXT,uom TEXT,
              planned REAL,given REAL,remaining REAL);
            CREATE TABLE depots(
              uy TEXT,dy TEXT,dy_desc TEXT,depot_type TEXT,work_type TEXT,contract TEXT,company TEXT,active TEXT,
              PRIMARY KEY(uy,dy));
        ''')
        # Empty uom + MASTER_BASE_REQUIRED pattern (Halit Aylık Tüketim).
        for mat, qty, month_day, move in (
            ('5100001001', 12, '2026-03-05', '221'),
            ('5100001001', 8, '2026-04-10', '221'),
            ('5100001001', 2, '2026-04-12', '222'),
            ('5100002002', 5, '2026-05-01', 'Z22'),
            ('5100001001', 3, '2026-11-02', '221'),
        ):
            con.execute(
                "INSERT INTO mb51(doc,date,posting_date,movement,material_code,material_desc,qty,uom,plant,dy,"
                "reservation,uom_layout) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                ('D1', month_day, month_day, move, mat, mat, qty, '', '6520', 'Y200',
                 'R1', 'MASTER_BASE_REQUIRED'))
        con.execute(
            "INSERT INTO mb52(material_code,plant,uom,qty) VALUES('5100001001','6520','AD',100)")
        con.execute(
            "INSERT INTO mb52(material_code,plant,uom,qty) VALUES('5100002002','6520','M',50)")
        con.execute(
            "INSERT INTO kesif(work_code,dy,material_code,uom,planned,given,remaining) "
            "VALUES('K','Y200','5100001001','AD',100,0,100)")
        con.execute(
            "INSERT INTO kesif(work_code,dy,material_code,uom,planned,given,remaining) "
            "VALUES('K','Y200','5100002002','M',100,0,100)")
        con.commit()
        con.close()
        self._refresh_index_hashes()

    def tearDown(self):
        self.tmp.cleanup()

    def _refresh_index_hashes(self):
        manifest = self.index_root / 'INDEX_MANIFEST.json'
        idx_sha = ie.file_sha256(self.db)
        manifest.write_text(
            '{"build_id":"B1","digest":"d1","engine_version":"%s","schema_version":%s,'
            '"index_sha256":"%s","parquet":{}}' % (ie.ENGINE_VERSION, ie.INDEX_SCHEMA_VERSION, idx_sha),
            encoding='utf-8')
        (self.index_root / 'ACTIVE_BUILD.json').write_text(
            '{"build_id":"B1","source_digest":"d1","index_db":"talep_index.sqlite",'
            '"manifest":"INDEX_MANIFEST.json","parquet_root":".","manifest_sha256":"%s",'
            '"index_sha256":"%s"}' % (ie.file_sha256(manifest), idx_sha),
            encoding='utf-8')

    def test_empty_mb51_uom_resolves_from_mb52(self):
        with mock.patch.object(ie, 'storage_root', return_value=self.index_root), \
             mock.patch.object(srv, 'APP_DIR', self.app_dir), \
             mock.patch.object(srv, 'BUNDLED_ROOT', self.csv_root):
            out = srv.worktype_monthly_consumption('K', '2026')
        units_seen = {r['unit'] for r in out['rows']}
        self.assertNotIn('Birim Belirsiz', units_seen)
        self.assertIn('AD', units_seen)
        self.assertIn('M', units_seen)
        mar = out['months']['2026-03']
        self.assertIn('AD', mar['units'])
        self.assertNotIn('Birim Belirsiz', mar['units'])
        self.assertAlmostEqual(mar['units']['AD'], 12.0)
        apr = out['months']['2026-04']
        # 8 - 2 reversal
        self.assertAlmostEqual(apr['units']['AD'], 6.0)
        may = out['months']['2026-05']
        self.assertAlmostEqual(may['units']['M'], 5.0)

    def test_explicit_mb51_uom_preferred(self):
        con = sqlite3.connect(self.db)
        con.execute("UPDATE mb51 SET uom='KG' WHERE material_code='5100001001'")
        con.commit()
        con.close()
        self._refresh_index_hashes()
        with mock.patch.object(ie, 'storage_root', return_value=self.index_root), \
             mock.patch.object(srv, 'APP_DIR', self.app_dir), \
             mock.patch.object(srv, 'BUNDLED_ROOT', self.csv_root):
            out = srv.worktype_monthly_consumption('K', '2026')
        ad_rows = [r for r in out['rows'] if r['materialCode'] == '5100001001']
        self.assertTrue(ad_rows)
        self.assertTrue(all(r['unit'] == 'KG' for r in ad_rows))

    def test_alias_matches_olcu_birimi_header(self):
        self.assertGreaterEqual(ie.idx(['Ölçü Birimi'], 'uom'), 0)
        self.assertGreaterEqual(ie.idx(['Temel ölçü birimi'], 'uom'), 0)


if __name__ == '__main__':
    unittest.main()
