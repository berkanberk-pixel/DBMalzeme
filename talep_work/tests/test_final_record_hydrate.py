"""Kesin Kayıt page: hydrate from COMMITTED/MB51 when ZMM048 is gone."""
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


class FinalRecordHydrateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app_dir = Path(self.tmp.name)
        self.index_root = self.app_dir / 'Index'
        self.index_root.mkdir(parents=True)
        self.db = self.index_root / 'talep_index.sqlite'
        con = sqlite3.connect(self.db)
        con.row_factory = sqlite3.Row
        con.executescript('''
            CREATE TABLE zmm048(
              id INTEGER PRIMARY KEY,reservation_no TEXT,material_code TEXT,material_desc TEXT,
              qty REAL,uom TEXT,source_uy TEXT,source_dy TEXT,target_uy TEXT,target_dy TEXT);
            CREATE TABLE mb51(
              id INTEGER PRIMARY KEY,doc TEXT,date TEXT,posting_date TEXT,movement TEXT,
              material_code TEXT,material_desc TEXT,material_group TEXT,material_group_desc TEXT,
              qty REAL,uom TEXT,plant TEXT,dy TEXT,reservation TEXT,amount_upb REAL,pyp TEXT,
              target_dy TEXT,target_plant TEXT,doc_year TEXT,doc_item TEXT,source_plant TEXT,
              source_dy TEXT,route_layout TEXT,uom_layout TEXT,search_text TEXT);
            CREATE TABLE depots(
              uy TEXT,dy TEXT,dy_desc TEXT,depot_type TEXT,work_type TEXT,contract TEXT,company TEXT,active TEXT,
              PRIMARY KEY(uy,dy));
            CREATE TABLE mb52(material_code TEXT,plant TEXT,uom TEXT);
        ''')
        con.execute(
            "INSERT INTO mb51(doc,date,posting_date,movement,material_code,material_desc,qty,uom,plant,dy,"
            "reservation,target_dy,target_plant) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ('D1', '2026-11-01', '2026-11-01', '311', '5100016795', 'Malzeme A', 12, 'AD',
             'Y100', 'K01', '25900977', 'D01', 'Y201'))
        con.execute(
            "INSERT INTO depots(uy,dy,dy_desc,depot_type,work_type,contract,company,active) "
            "VALUES('Y201','D01','Hedef','DEPO','KET','S1','Firma','X')")
        con.commit()
        con.close()
        manifest = self.index_root / 'INDEX_MANIFEST.json'
        manifest.write_text(
            '{"build_id":"B1","digest":"d1","engine_version":"%s","schema_version":%s,'
            '"index_sha256":"%s","parquet":{}}' % (
                ie.ENGINE_VERSION, ie.INDEX_SCHEMA_VERSION, ie.file_sha256(self.db)),
            encoding='utf-8')
        # Legacy ACTIVE resolution path under app cache is not used; point ACTIVE_BUILD.
        (self.index_root / 'ACTIVE_BUILD.json').write_text(
            '{"build_id":"B1","source_digest":"d1","index_db":"talep_index.sqlite",'
            '"manifest":"INDEX_MANIFEST.json","parquet_root":".","manifest_sha256":"%s",'
            '"index_sha256":"%s"}' % (ie.file_sha256(manifest), ie.file_sha256(self.db)),
            encoding='utf-8')

    def tearDown(self):
        self.tmp.cleanup()

    def test_hydrate_from_mb51_when_zmm048_missing(self):
        with mock.patch.object(ie, 'storage_root', return_value=self.index_root), \
             mock.patch.object(srv, 'APP_DIR', self.app_dir), \
             mock.patch.object(srv, 'reservation_control_history',
                               return_value={'reservationNo': '25900977', 'count': 0,
                                             'controlled': False, 'latest': None, 'items': []}):
            out = srv.hydrate_final_record_reservation('25900977')
        self.assertEqual(out['source'], 'MB51')
        self.assertFalse(out['zmm048Present'])
        self.assertEqual(out['sapWrite'], False)
        self.assertEqual(len(out['rows']), 1)
        self.assertEqual(out['rows'][0]['materialCode'], '5100016795')
        self.assertEqual(out['rows'][0]['qty'], 12)
        self.assertEqual(out['rows'][0]['recvDY'], 'D01')

    def test_hydrate_prefers_zmm048_when_present(self):
        con = sqlite3.connect(self.db)
        con.execute(
            'INSERT INTO zmm048(reservation_no,material_code,material_desc,qty,uom,source_uy,source_dy,target_uy,target_dy) '
            'VALUES(?,?,?,?,?,?,?,?,?)',
            ('25900977', '5100016795', 'Malzeme A', 10, 'AD', 'Y100', 'K01', 'Y201', 'D01'))
        con.commit()
        con.close()
        # Refresh ACTIVE hashes after DB change.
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
        with mock.patch.object(ie, 'storage_root', return_value=self.index_root), \
             mock.patch.object(srv, 'APP_DIR', self.app_dir), \
             mock.patch.object(srv, 'reservation_control_history',
                               return_value={'reservationNo': '25900977', 'count': 0,
                                             'controlled': False, 'latest': None, 'items': []}):
            out = srv.hydrate_final_record_reservation('25900977')
        self.assertEqual(out['source'], 'ZMM048')
        self.assertTrue(out['zmm048Present'])
        self.assertEqual(out['rows'][0]['qty'], 10)

    def test_ui_wires_final_record_page(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('data-view="finalRecord"', html)
        self.assertIn('id="finalRecordView"', html)
        self.assertIn('Kesin Kayıt', html)
        self.assertIn('id="finalRecordOpenBtn"', html)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('function hydrateAndOpenFinalRecord', js)
        self.assertIn('/api/final-record/hydrate', js)
        self.assertIn('/api/final-record/candidates', js)
        self.assertIn('allowHydrate', js)
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn('def hydrate_final_record_reservation', py)
        self.assertIn('def final_record_candidates', py)
        self.assertIn('def _mb51_row_transfer_scope', py)
        self.assertIn('def _mb51_infer_reservation_scope', py)
        menu = (ROOT / 'operations-experience.js').read_text(encoding='utf-8')
        self.assertIn("['Kesin Kayıt','finalRecord']", menu)
        ux = (ROOT / 'ux28j.js').read_text(encoding='utf-8')
        self.assertIn("'finalRecord'", ux)

    def test_mb51_hydrate_uses_explicit_source_plant(self):
        """Receiving stock leg + explicit source_* must fill Talep Edilen/Eden cards."""
        con = sqlite3.connect(self.db)
        con.execute('DELETE FROM mb51')
        con.execute(
            "INSERT INTO mb51(doc,date,posting_date,movement,material_code,material_desc,qty,uom,plant,dy,"
            "reservation,target_dy,target_plant,source_plant,source_dy) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ('D2', '2026-11-02', '2026-11-02', '411', '5100099999', 'Malzeme B', 5, 'AD',
             '4520', 'H01', '25929184', 'H01', '4520', 'Y100', 'K01'))
        con.execute(
            "INSERT INTO depots(uy,dy,dy_desc,depot_type,work_type,contract,company,active) "
            "VALUES('Y100','K01','Kaynak Depo','DEPO','KET','','','X')")
        con.execute(
            "INSERT INTO depots(uy,dy,dy_desc,depot_type,work_type,contract,company,active) "
            "VALUES('4520','H01','Hedef Depo','DEPO','KET','','','X')")
        con.commit()
        con.close()
        self._refresh_index_hashes()
        with mock.patch.object(ie, 'storage_root', return_value=self.index_root), \
             mock.patch.object(srv, 'APP_DIR', self.app_dir), \
             mock.patch.object(srv, 'reservation_control_history',
                               return_value={'reservationNo': '25929184', 'count': 0,
                                             'controlled': False, 'latest': None, 'items': []}):
            out = srv.hydrate_final_record_reservation('25929184')
        self.assertEqual(out['source'], 'MB51')
        row = out['rows'][0]
        self.assertEqual(row['sourceUY'], 'Y100')
        self.assertEqual(row['sourceDY'], 'K01')
        self.assertEqual(row['recvUY'], '4520')
        self.assertEqual(row['recvDY'], 'H01')
        self.assertEqual(row['sourceDYDesc'], 'Kaynak Depo')
        self.assertEqual(row['recvUYDesc'], 'Hedef Depo')

    def test_mb51_stock_ledger_two_legs_fills_talep_eden(self):
        """Halit 25909484 pattern: source plant/dy only on legs; no target_* columns."""
        con = sqlite3.connect(self.db)
        con.execute('DELETE FROM mb51')
        # Source leg posts earlier (issuing); receiving leg later — equal qty STOCK_LEDGER.
        rows = (
            ('5100000001', 10, '6520', 'Y200', '2026-11-04'),
            ('5100000002', 8, '6520', 'Y200', '2026-11-04'),
            ('5100000001', 10, '4520', 'H55', '2026-11-05'),
            ('5100000002', 8, '4520', 'H55', '2026-11-05'),
        )
        for mat, qty, plant, dy, posted in rows:
            con.execute(
                "INSERT INTO mb51(doc,date,posting_date,movement,material_code,material_desc,qty,uom,plant,dy,"
                "reservation,route_layout) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                ('D4', posted, posted, '411', mat, mat, qty, 'AD', plant, dy,
                 '25909484', 'STOCK_LEDGER'))
        con.execute(
            "INSERT OR REPLACE INTO depots(uy,dy,dy_desc,depot_type,work_type,contract,company,active) "
            "VALUES('6520','Y200','Kaynak Y200','DEPO','KET','','','X')")
        con.execute(
            "INSERT OR REPLACE INTO depots(uy,dy,dy_desc,depot_type,work_type,contract,company,active) "
            "VALUES('4520','H55','Hedef H55','DEPO','KET','','','X')")
        con.commit()
        con.close()
        self._refresh_index_hashes()
        with mock.patch.object(ie, 'storage_root', return_value=self.index_root), \
             mock.patch.object(srv, 'APP_DIR', self.app_dir), \
             mock.patch.object(srv, 'reservation_control_history',
                               return_value={'reservationNo': '25909484', 'count': 0,
                                             'controlled': False, 'latest': None, 'items': []}):
            out = srv.hydrate_final_record_reservation('25909484')
        self.assertEqual(out['source'], 'MB51')
        self.assertGreaterEqual(len(out['rows']), 2)
        for row in out['rows']:
            self.assertEqual(row['sourceUY'], '6520')
            self.assertEqual(row['sourceDY'], 'Y200')
            self.assertEqual(row['recvUY'], '4520')
            self.assertEqual(row['recvDY'], 'H55')
            self.assertEqual(row['sourceDYDesc'], 'Kaynak Y200')
            self.assertEqual(row['recvUYDesc'], 'Hedef H55')

    def test_mb51_source_only_rows_use_target_column_votes(self):
        """Source stock filled; target_* present on subset → Talep Eden from target votes."""
        con = sqlite3.connect(self.db)
        con.execute('DELETE FROM mb51')
        con.execute(
            "INSERT INTO mb51(doc,date,posting_date,movement,material_code,material_desc,qty,uom,plant,dy,"
            "reservation,target_plant,target_dy) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ('D5', '2026-11-05', '2026-11-05', '301', '5100001111', 'M1', 4, 'AD',
             '6520', 'Y200', '25909484', '4520', 'H77'))
        con.execute(
            "INSERT INTO mb51(doc,date,posting_date,movement,material_code,material_desc,qty,uom,plant,dy,"
            "reservation) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ('D5b', '2026-11-05', '2026-11-05', '301', '5100002222', 'M2', 2, 'AD',
             '6520', 'Y200', '25909484'))
        con.execute(
            "INSERT OR REPLACE INTO depots(uy,dy,dy_desc,depot_type,work_type,contract,company,active) "
            "VALUES('4520','H77','Hedef H77','DEPO','KET','','','X')")
        con.commit()
        con.close()
        self._refresh_index_hashes()
        with mock.patch.object(ie, 'storage_root', return_value=self.index_root), \
             mock.patch.object(srv, 'APP_DIR', self.app_dir), \
             mock.patch.object(srv, 'reservation_control_history',
                               return_value={'reservationNo': '25909484', 'count': 0,
                                             'controlled': False, 'latest': None, 'items': []}):
            out = srv.hydrate_final_record_reservation('25909484')
        by_mat = {r['materialCode']: r for r in out['rows']}
        self.assertEqual(by_mat['5100001111']['recvDY'], 'H77')
        # Second material had no target_* on its own row — reservation inference fills it.
        self.assertEqual(by_mat['5100002222']['sourceDY'], 'Y200')
        self.assertEqual(by_mat['5100002222']['recvUY'], '4520')
        self.assertEqual(by_mat['5100002222']['recvDY'], 'H77')

    def test_committed_header_fills_mb51_incomplete_scope(self):
        con = sqlite3.connect(self.db)
        con.execute('DELETE FROM mb51')
        # Stock-only style row: plant/dy present, no target_* → incomplete alone.
        con.execute(
            "INSERT INTO mb51(doc,date,posting_date,movement,material_code,material_desc,qty,uom,plant,dy,"
            "reservation) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            ('D3', '2026-11-03', '2026-11-03', '311', '5100011111', 'Malzeme C', 3, 'AD',
             'Y100', 'K01', '25930001'))
        con.commit()
        con.close()
        self._refresh_index_hashes()
        header = {
            'KontrolID': 'C-1', 'KaynakUY': 'Y100', 'KaynakDepo': 'K01',
            'HedefUY': '4520', 'HedefDepo': 'H01', 'KaynakDepoTanimi': 'Kaynak',
            'HedefDepoTanimi': 'Hedef', 'IsTuru': 'KET',
        }
        with mock.patch.object(ie, 'storage_root', return_value=self.index_root), \
             mock.patch.object(srv, 'APP_DIR', self.app_dir), \
             mock.patch.object(srv, 'reservation_control_history',
                               return_value={'reservationNo': '25930001', 'count': 1,
                                             'controlled': True, 'latest': header, 'items': [header]}), \
             mock.patch.object(srv, '_hydrate_rows_from_committed',
                               side_effect=[
                                   ([], None, None),  # first preference: no material bundle
                                   ([], 'C-1', header),  # enrichment pass
                               ]):
            out = srv.hydrate_final_record_reservation('25930001')
        self.assertEqual(out['source'], 'MB51')
        row = out['rows'][0]
        self.assertEqual(row['sourceUY'], 'Y100')
        self.assertEqual(row['sourceDY'], 'K01')
        self.assertEqual(row['recvUY'], '4520')
        self.assertEqual(row['recvDY'], 'H01')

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


if __name__ == '__main__':
    unittest.main()
