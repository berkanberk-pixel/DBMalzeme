# -*- coding: utf-8 -*-
"""F-010: Keşif kalanı = Keşif − MB51 fiili (− bekleyen onay evaluate'de)."""
from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import capacity_projection as cp  # noqa: E402
import capacity_source_facts as facts  # noqa: E402
import commitment_balances as balances  # noqa: E402
import mb51_reconciliation as mb51  # noqa: E402


class DepotDiscoveryIssuedTests(unittest.TestCase):
    def test_empty_marker_becomes_verified_zero(self):
        with mock.patch.object(mb51, 'depot_actual', return_value=mb51.unknown(
                'Bu depo/malzeme için MB51 nakil kanıtı bulunamadı.')):
            out = mb51.depot_discovery_issued(None, 'M1', '6510', 'Y206', 'M')
        self.assertTrue(out['verified'])
        self.assertEqual(out['actualQty'], 0.0)
        self.assertTrue(out.get('empty'))

    def test_ambiguous_stays_unverified(self):
        with mock.patch.object(mb51, 'depot_actual', return_value=mb51.unknown(
                'MB51 naklinin teslim eden/alan üretim yeri-depo kapsamı eksik.')):
            out = mb51.depot_discovery_issued(None, 'M1', '6510', 'Y206', 'M')
        self.assertFalse(out['verified'])


class KesifMb51RemainingFactsTests(unittest.TestCase):
    def _connection(self):
        c = sqlite3.connect(':memory:')
        c.row_factory = sqlite3.Row
        c.executescript('''
            CREATE TABLE depots(uy TEXT, dy TEXT, work_type TEXT);
            CREATE TABLE zmm098(uy TEXT, dy TEXT, available REAL);
            CREATE TABLE projects(uy TEXT, dy TEXT, project_id TEXT, project_name TEXT, active TEXT);
            CREATE TABLE mb52(material_code TEXT, plant TEXT, uom TEXT, valuation_type TEXT,
                              qty REAL, unrestricted_value REAL);
            CREATE TABLE kesif(dy TEXT, material_code TEXT, work_code TEXT, uom TEXT,
                               project TEXT, planned REAL, remaining REAL, issue INTEGER, mismatch INTEGER,
                               sheet TEXT, row_no INTEGER);
            CREATE TABLE mb51(
              doc TEXT, date TEXT, posting_date TEXT, movement TEXT, material_code TEXT,
              material_desc TEXT, material_group TEXT, material_group_desc TEXT, qty REAL, uom TEXT,
              plant TEXT, dy TEXT, reservation TEXT, amount_upb REAL, pyp TEXT, target_dy TEXT,
              target_plant TEXT, doc_year TEXT, doc_item TEXT, source_plant TEXT, source_dy TEXT,
              route_layout TEXT, uom_layout TEXT, search_text TEXT);
        ''')
        return c

    def test_no_mb51_keeps_full_planned_remaining(self):
        c = self._connection()
        c.execute("INSERT INTO depots VALUES ('6510','Y206','K')")
        c.execute("INSERT INTO zmm098 VALUES ('6510','Y206',1000)")
        c.execute("INSERT INTO mb52 VALUES ('5100144001','6510','M','YENI',10,100)")
        c.execute("""INSERT INTO kesif VALUES
            ('Y206','5100144001','K','M','',12000,12000,0,0,'KET_Verileri',1)""")
        out = facts.read_facts(
            c,
            {'targetUY': '6510', 'targetDY': 'Y206', 'sourceUY': '6510',
             'materials': [{'materialCode': '5100144001'}]},
            [],
            {},
        )
        mat = out['materials']['5100144001']
        self.assertEqual(mat['discoveryPlanned'], 12000.0)
        self.assertEqual(mat['discoveryGiven'], 0.0)
        self.assertEqual(mat['discoveryRemaining'], 12000.0)

    def test_mb51_issued_reduces_discovery_remaining(self):
        c = self._connection()
        c.execute("INSERT INTO depots VALUES ('6510','Y206','K')")
        c.execute("INSERT INTO zmm098 VALUES ('6510','Y206',1000)")
        c.execute("INSERT INTO mb52 VALUES ('5100144001','6510','M','YENI',10,100)")
        c.execute("""INSERT INTO kesif VALUES
            ('Y206','5100144001','K','M','',12000,12000,0,0,'KET_Verileri',1)""")
        issued = {'verified': True, 'found': True, 'actualQty': 5000.0, 'error': ''}
        with mock.patch.object(mb51, 'depot_discovery_issued', return_value=issued) as mocked:
            out = facts.read_facts(
                c,
                {'targetUY': '6510', 'targetDY': 'Y206', 'sourceUY': '6510',
                 'materials': [{'materialCode': '5100144001'}]},
                [],
                {},
            )
        mocked.assert_called_once()
        mat = out['materials']['5100144001']
        self.assertEqual(mat['discoveryPlanned'], 12000.0)
        self.assertEqual(mat['discoveryGiven'], 5000.0)
        self.assertEqual(mat['discoveryRemaining'], 7000.0)

    def test_unverified_mb51_fail_closed(self):
        c = self._connection()
        c.execute("INSERT INTO depots VALUES ('6510','Y206','K')")
        c.execute("INSERT INTO zmm098 VALUES ('6510','Y206',1000)")
        c.execute("INSERT INTO mb52 VALUES ('5100144001','6510','M','YENI',10,100)")
        c.execute("""INSERT INTO kesif VALUES
            ('Y206','5100144001','K','M','',12000,12000,0,0,'KET_Verileri',1)""")
        with mock.patch.object(mb51, 'depot_discovery_issued', return_value=mb51.unknown('kapsam eksik')):
            with self.assertRaises(balances.BalanceError) as ctx:
                facts.read_facts(
                    c,
                    {'targetUY': '6510', 'targetDY': 'Y206', 'sourceUY': '6510',
                     'materials': [{'materialCode': '5100144001'}]},
                    [],
                    {},
                )
        self.assertIn('kapsam eksik', str(ctx.exception))


class CapacityEvaluateMb51RemainingTests(unittest.TestCase):
    def test_available_before_request_uses_remaining_minus_pending(self):
        request = {
            'reservationNo': 'R-NEW', 'sourceUY': '6510', 'sourceDY': 'A01',
            'targetUY': '6510', 'targetDY': 'Y206',
            'materials': [{'materialCode': '5100144001', 'qty': 1030, 'uom': 'M'}],
            'allocations': {},
        }
        ledger = {
            'verified': True, 'balanceDigest': 'bal1', 'errors': [],
            'items': [{
                'reservationNo': 'R-OLD', 'controlId': 'C1', 'materialCode': '5100144001',
                'scope': {'source_uy': '6510', 'source_dy': 'A01', 'target_uy': '6510',
                          'target_dy': 'Y206', 'uom': 'M'},
                'recordState': 'AKTIF', 'approvedQty': 200, 'actualQty': 0, 'pendingQty': 200,
                'projectionVerified': True, 'quantityVerified': True, 'error': '',
                'discoveryExempt': False, 'guaranteeExempt': True, 'projectPending': {},
                'pendingValue': None, 'unitPrice': None,
            }],
        }
        source = {
            'fingerprints': {'KESIFLER': 'k', 'MB51': 'm'},
            'guaranteeAvailable': 999999.0,
            'materials': {
                '5100144001': {
                    'uom': 'M', 'unitPrice': 1.0, 'isTesis': False,
                    'discoveryPlanned': 12000.0, 'discoveryGiven': 5000.0,
                    'discoveryRemaining': 7000.0,  # already Keşif − MB51
                    'projects': {}, 'projectIds': [],
                    'discoveryExempt': False, 'guaranteeExempt': True,
                }
            },
        }
        coverage = {
            'verified': True, 'autoVerified': True,
            'sourceFingerprints': source['fingerprints'], 'balanceDigest': 'bal1',
            'target': ['6510', 'Y206'], 'discoveryBasis': 'ACTUAL_INCLUDED_PENDING_EXCLUDED',
            'evidenceReference': 'AUTO_MB51_KESIF', 'reservations': {},
        }

        def reconcile(_res, _mat, _approved, _scope):
            return {'verified': True, 'found': True, 'actualQty': 0.0, 'error': '', 'status': 'MB51_BEKLENIYOR'}

        result = cp.evaluate(request, ledger, source, coverage, reconcile)
        item = result['materials']['5100144001']
        self.assertEqual(item['discoveryGiven'], 5000.0)
        self.assertEqual(item['discoveryPlanned'], 12000.0)
        # 7000 − 200 pending other = 6800 available before current talep
        self.assertEqual(item['available'], 6800.0)
        self.assertEqual(item['pendingDeduction'], 200.0)
        self.assertEqual(item['requestPendingQty'], 1030.0)
        self.assertEqual(item['afterRequest'], 5770.0)
        self.assertTrue(result['eligible'])


if __name__ == '__main__':
    unittest.main()
