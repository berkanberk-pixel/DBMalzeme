# -*- coding: utf-8 -*-
"""DTK-39: STOCK_LEDGER + boş ZMM048 birimi / düşmüş rezervasyon → keşif fiili."""
from __future__ import annotations

import sqlite3
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import capacity_source_facts as facts  # noqa: E402
import mb51_reconciliation as mb51  # noqa: E402


class DepoBirimDogrulamaTests(unittest.TestCase):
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
            CREATE TABLE zmm048(
              reservation_no TEXT, material_code TEXT, material_desc TEXT, qty REAL, uom TEXT,
              source_uy TEXT, source_dy TEXT, target_uy TEXT, target_dy TEXT);
            CREATE TABLE mb51(
              id INTEGER PRIMARY KEY, doc TEXT, date TEXT, posting_date TEXT, movement TEXT,
              material_code TEXT, material_desc TEXT, material_group TEXT, material_group_desc TEXT,
              qty REAL, uom TEXT, plant TEXT, dy TEXT, reservation TEXT, amount_upb REAL, pyp TEXT,
              target_dy TEXT, target_plant TEXT, doc_year TEXT, doc_item TEXT,
              source_plant TEXT, source_dy TEXT, route_layout TEXT, uom_layout TEXT, search_text TEXT);
        ''')
        return c

    def _stock_ledger_pair(self, c, reservation, material, src, tgt, qty=5000.0):
        """İki stok bacağı (kaynak + hedef), STOCK_LEDGER / MASTER_BASE_REQUIRED."""
        c.execute(
            """INSERT INTO mb51(doc,date,posting_date,movement,material_code,qty,uom,plant,dy,
               reservation,target_dy,target_plant,doc_year,doc_item,source_plant,source_dy,
               route_layout,uom_layout) VALUES
               ('D1','2026-01-01','2026-01-01','311',?,?, '',?,?,?,'','','2026','1','','','STOCK_LEDGER','MASTER_BASE_REQUIRED')""",
            (material, -qty, src[0], src[1], reservation))
        c.execute(
            """INSERT INTO mb51(doc,date,posting_date,movement,material_code,qty,uom,plant,dy,
               reservation,target_dy,target_plant,doc_year,doc_item,source_plant,source_dy,
               route_layout,uom_layout) VALUES
               ('D1','2026-01-01','2026-01-02','311',?,?, '',?,?,?,'','','2026','1','','','STOCK_LEDGER','MASTER_BASE_REQUIRED')""",
            (material, qty, tgt[0], tgt[1], reservation))

    def test_empty_zmm048_uom_collapses_with_mb52(self):
        c = self._connection()
        c.execute("INSERT INTO mb52 VALUES ('5100142615','6510','ADT','YENI',10,100)")
        c.execute("INSERT INTO mb52 VALUES ('5100142615','6520','ADT','YENI',5,50)")
        # Aynı kaynak/hedef; bir kalemde birim boş, diğerinde AD → eskiden 2 kapsam.
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-OLD','5100142615','Kablo',100,'','6510','Y200','6520','Y206')""")
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-OLD','5100142615','Kabło',50,'AD','6510','Y200','6520','Y206')""")
        scope = mb51.scope_from_reservation(c, 'R-OLD', '5100142615')
        self.assertEqual(scope['uom'], 'AD')
        self.assertEqual(scope['source_dy'], 'Y200')
        self.assertEqual(scope['target_dy'], 'Y206')

    def test_stock_ledger_without_zmm048_counts_discovery(self):
        """Halit toast: ZMM048 düşmüş STOCK_LEDGER fiili keşiften düşülür (fail-open değil)."""
        c = self._connection()
        c.execute("INSERT INTO depots VALUES ('6520','Y206','K')")
        c.execute("INSERT INTO zmm098 VALUES ('6520','Y206',1000)")
        c.execute("INSERT INTO mb52 VALUES ('5100142615','6510','M','YENI',10,100)")
        c.execute("INSERT INTO mb52 VALUES ('5100142615','6520','M','YENI',5,50)")
        c.execute("""INSERT INTO kesif VALUES
            ('Y206','5100142615','K','M','',12000,12000,0,0,'KET_Verileri',1)""")
        self._stock_ledger_pair(c, 'R-DONE', '5100142615', ('6510', 'Y200'), ('6520', 'Y206'), 5000)
        # ZMM048 yok — eski kod scope_from_reservation ile tüm keşifi kırıyordu.
        out = facts.read_facts(
            c,
            {'targetUY': '6520', 'targetDY': 'Y206', 'sourceUY': '6510',
             'materials': [{'materialCode': '5100142615'}]},
            [],
            {},
        )
        mat = out['materials']['5100142615']
        self.assertEqual(mat['discoveryGiven'], 5000.0)
        self.assertEqual(mat['discoveryRemaining'], 7000.0)
        self.assertEqual(mat['uom'], 'M')

    def test_ambiguous_stock_legs_still_fail_closed(self):
        c = self._connection()
        c.execute("INSERT INTO depots VALUES ('6520','Y206','K')")
        c.execute("INSERT INTO zmm098 VALUES ('6520','Y206',1000)")
        c.execute("INSERT INTO mb52 VALUES ('5100142615','6520','M','YENI',5,50)")
        c.execute("""INSERT INTO kesif VALUES
            ('Y206','5100142615','K','M','',12000,12000,0,0,'KET_Verileri',1)""")
        # Üç stok bacağı → kaynak tekil değil.
        for plant, dy, qty in (('6510', 'Y200', -1000), ('6510', 'Y201', -1000), ('6520', 'Y206', 2000)):
            c.execute(
                """INSERT INTO mb51(doc,date,posting_date,movement,material_code,qty,uom,plant,dy,
                   reservation,route_layout,uom_layout,doc_year,doc_item) VALUES
                   ('D2','2026-01-01','2026-01-01','311',?,?, '',?,?,?,'STOCK_LEDGER','MASTER_BASE_REQUIRED','2026','1')""",
                ('5100142615', qty, plant, dy, 'R-AMB'))
        with self.assertRaises(Exception) as ctx:
            facts.read_facts(
                c,
                {'targetUY': '6520', 'targetDY': 'Y206', 'sourceUY': '6510',
                 'materials': [{'materialCode': '5100142615'}]},
                [],
                {},
            )
        self.assertIn('kaynak-hedef depo ve birim', str(ctx.exception))

    def test_conflicting_zmm048_depots_still_fail(self):
        c = self._connection()
        c.execute("INSERT INTO mb52 VALUES ('5100142615','6510','AD','YENI',10,100)")
        c.execute("""INSERT INTO zmm048 VALUES
            ('R1','5100142615','X',10,'AD','6510','Y200','6520','Y206')""")
        c.execute("""INSERT INTO zmm048 VALUES
            ('R1','5100142615','X',10,'AD','6510','Y201','6520','Y206')""")
        with self.assertRaises(ValueError) as ctx:
            mb51.scope_from_reservation(c, 'R1', '5100142615')
        self.assertIn('kaynak-hedef depo ve birim', str(ctx.exception))

    def test_sibling_uom_collapse_without_mb52_plants(self):
        """5100141078: ZMM048 '' vs AD; MB52 yalnız başka ÜY'de → kardeş birim birleşir."""
        c = self._connection()
        # Plant-scoped master_unit fails; material-wide fallback still AD.
        c.execute("INSERT INTO mb52 VALUES ('5100141078','6599','ADT','YENI',1,10)")
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-1078','5100141078','X',100,'','6510','Y200','6520','Y206')""")
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-1078','5100141078','X',50,'AD','6510','Y200','6520','Y206')""")
        scope = mb51.scope_from_reservation(c, 'R-1078', '5100141078')
        self.assertEqual(scope['uom'], 'AD')
        self.assertEqual(scope['source_dy'], 'Y200')

    def test_ambiguous_zmm048_uom_recovers_via_unique_stock_legs(self):
        """ZMM048 birim çelişkisi + 2 stok bacağı: keşif fiili düşmez (reconcile yeniden kırmaz)."""
        c = self._connection()
        c.execute("INSERT INTO depots VALUES ('6520','Y206','K')")
        c.execute("INSERT INTO zmm098 VALUES ('6520','Y206',1000)")
        c.execute("INSERT INTO mb52 VALUES ('5100141078','6520','M','YENI',5,50)")
        c.execute("INSERT INTO mb52 VALUES ('5100141078','6510','M','YENI',5,50)")
        c.execute("""INSERT INTO kesif VALUES
            ('Y206','5100141078','K','M','',9000,9000,0,0,'KET_Verileri',1)""")
        # Boş satır MB52 ile M olur; ST kardeş birim → master M ile çözülür
        # (eski yol: scope fail + stock_legs UNIQUE_STOCK_LEGS).
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-1078B','5100141078','X',100,'','6510','Y200','6520','Y206')""")
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-1078B','5100141078','X',50,'ST','6510','Y200','6520','Y206')""")
        self._stock_ledger_pair(c, 'R-1078B', '5100141078', ('6510', 'Y200'), ('6520', 'Y206'), 3000)
        scope = mb51.scope_from_reservation(c, 'R-1078B', '5100141078')
        self.assertEqual(scope['uom'], 'M')
        out = facts.read_facts(
            c,
            {'targetUY': '6520', 'targetDY': 'Y206', 'sourceUY': '6510',
             'materials': [{'materialCode': '5100141078'}]},
            [],
            {},
        )
        mat = out['materials']['5100141078']
        self.assertEqual(mat['discoveryGiven'], 3000.0)
        self.assertEqual(mat['discoveryRemaining'], 6000.0)

    def test_multi_target_zmm048_filters_discovery_target(self):
        """5100135843: aynı rezervasyonda başka hedef satırları Y206 keşfini düşürmez."""
        c = self._connection()
        mat = '5100135843'
        c.execute("INSERT INTO depots VALUES ('6520','Y206','K')")
        c.execute("INSERT INTO zmm098 VALUES ('6520','Y206',1000)")
        c.execute("INSERT INTO mb52 VALUES (?,'6510','M','YENI',10,100)", (mat,))
        c.execute("INSERT INTO mb52 VALUES (?,'6520','M','YENI',5,50)", (mat,))
        c.execute("INSERT INTO mb52 VALUES (?,'6530','M','YENI',5,50)", (mat,))
        c.execute("""INSERT INTO kesif VALUES
            ('Y206',?,'K','M','',8000,8000,0,0,'KET_Verileri',1)""", (mat,))
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-MULTI',?,'X',100,'M','6510','Y200','6520','Y206')""", (mat,))
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-MULTI',?,'X',50,'M','6510','Y200','6530','Y207')""", (mat,))
        self._stock_ledger_pair(c, 'R-MULTI', mat, ('6510', 'Y200'), ('6520', 'Y206'), 3000)
        self._stock_ledger_pair(c, 'R-MULTI', mat, ('6510', 'Y200'), ('6530', 'Y207'), 1000)
        # Doc ids collide in helper — patch second pair docs.
        c.execute("UPDATE mb51 SET doc='D2' WHERE plant='6530' OR dy='Y207'")
        with self.assertRaises(ValueError):
            mb51.scope_from_reservation(c, 'R-MULTI', mat)
        scope = mb51.scope_from_reservation(
            c, 'R-MULTI', mat, target_uy='6520', target_dy='Y206', preferred_uom='M')
        self.assertEqual(scope['target_dy'], 'Y206')
        self.assertEqual(scope['source_dy'], 'Y200')
        out = facts.read_facts(
            c,
            {'targetUY': '6520', 'targetDY': 'Y206', 'sourceUY': '6510',
             'materials': [{'materialCode': mat}]},
            [],
            {},
        )
        row = out['materials'][mat]
        self.assertEqual(row['discoveryGiven'], 3000.0)
        self.assertEqual(row['discoveryRemaining'], 5000.0)

    def test_conflicting_uom_resolved_via_master_with_noise_leg(self):
        """5100135843: AD vs M + 401 gürültü bacağı; MB52/keşif M ile tekil rota."""
        c = self._connection()
        mat = '5100135843'
        c.execute("INSERT INTO depots VALUES ('6520','Y206','K')")
        c.execute("INSERT INTO zmm098 VALUES ('6520','Y206',1000)")
        c.execute("INSERT INTO mb52 VALUES (?,'6510','M','YENI',10,100)", (mat,))
        c.execute("INSERT INTO mb52 VALUES (?,'6520','M','YENI',5,50)", (mat,))
        c.execute("""INSERT INTO kesif VALUES
            ('Y206',?,'K','M','',8000,8000,0,0,'KET_Verileri',1)""", (mat,))
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-UOM',?,'X',100,'AD','6510','Y200','6520','Y206')""", (mat,))
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-UOM',?,'X',50,'M','6510','Y200','6520','Y206')""", (mat,))
        self._stock_ledger_pair(c, 'R-UOM', mat, ('6510', 'Y200'), ('6520', 'Y206'), 2500)
        c.execute(
            """INSERT INTO mb51(doc,date,posting_date,movement,material_code,qty,uom,plant,dy,
               reservation,route_layout,uom_layout,doc_year,doc_item) VALUES
               ('D3','2026-01-01','2026-01-01','401',?,?, '',?,?,?,'STOCK_LEDGER','MASTER_BASE_REQUIRED','2026','1')""",
            (mat, 10, '6599', 'Y999', 'R-UOM'))
        # Master MB52 = M → AD/M çelişkisini preferred olmasa da çözer.
        scope = mb51.scope_from_reservation(c, 'R-UOM', mat)
        self.assertEqual(scope['uom'], 'M')
        out = facts.read_facts(
            c,
            {'targetUY': '6520', 'targetDY': 'Y206', 'sourceUY': '6510',
             'materials': [{'materialCode': mat}]},
            [],
            {},
        )
        row = out['materials'][mat]
        self.assertEqual(row['discoveryGiven'], 2500.0)
        self.assertEqual(row['discoveryRemaining'], 5500.0)

    def test_conflicting_uoms_without_master_match_still_fail(self):
        c = self._connection()
        mat = '5100135843'
        c.execute("INSERT INTO mb52 VALUES (?,'6510','KG','YENI',10,100)", (mat,))
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-BAD',?,'X',100,'AD','6510','Y200','6520','Y206')""", (mat,))
        c.execute("""INSERT INTO zmm048 VALUES
            ('R-BAD',?,'X',50,'M','6510','Y200','6520','Y206')""", (mat,))
        with self.assertRaises(ValueError):
            mb51.scope_from_reservation(c, 'R-BAD', mat, preferred_uom='KG')

    def _stock_ledger_single_target(self, c, reservation, material, tgt, qty=4000.0):
        """Tek stok bacağı = hedef (311 inbound) — ZMM048/kaynak yok."""
        c.execute(
            """INSERT INTO mb51(doc,date,posting_date,movement,material_code,qty,uom,plant,dy,
               reservation,target_dy,target_plant,doc_year,doc_item,source_plant,source_dy,
               route_layout,uom_layout) VALUES
               ('D1','2026-01-01','2026-01-02','311',?,?, '',?,?,?,'','','2026','1','','','STOCK_LEDGER','MASTER_BASE_REQUIRED')""",
            (material, qty, tgt[0], tgt[1], reservation))

    def test_single_leg_311_without_zmm048_counts_discovery(self):
        """DTK-67: ZMM048 yok + tek bacak 311 hedef → discoveryGiven artar (toast yok)."""
        c = self._connection()
        mat = '5100141033'
        c.execute("INSERT INTO depots VALUES ('6510','Y227','K')")
        c.execute("INSERT INTO zmm098 VALUES ('6510','Y227',1000)")
        c.execute("INSERT INTO mb52 VALUES (?,'6510','ADT','YENI',10,100)", (mat,))
        c.execute("""INSERT INTO kesif VALUES
            ('Y227',?,'K','AD','',10000,10000,0,0,'KET_Verileri',1)""", (mat,))
        self._stock_ledger_single_target(c, 'R-311', mat, ('6510', 'Y227'), 3500)
        out = facts.read_facts(
            c,
            {'targetUY': '6510', 'targetDY': 'Y227', 'sourceUY': '6510',
             'materials': [{'materialCode': mat}]},
            [],
            {},
        )
        row = out['materials'][mat]
        self.assertEqual(row['discoveryGiven'], 3500.0)
        self.assertEqual(row['discoveryRemaining'], 6500.0)
        self.assertEqual(row['uom'], 'AD')

    def test_single_leg_with_source_hint_reconciles(self):
        """Kapasite sourceUY/DY hint + tek bacak hedef → kaynak uydurulmadan kapsam."""
        c = self._connection()
        mat = '5100141033'
        c.execute("INSERT INTO depots VALUES ('6520','Y206','K')")
        c.execute("INSERT INTO zmm098 VALUES ('6520','Y206',1000)")
        c.execute("INSERT INTO mb52 VALUES (?,'6510','M','YENI',10,100)", (mat,))
        c.execute("INSERT INTO mb52 VALUES (?,'6520','M','YENI',5,50)", (mat,))
        c.execute("""INSERT INTO kesif VALUES
            ('Y206',?,'K','M','',9000,9000,0,0,'KET_Verileri',1)""", (mat,))
        self._stock_ledger_single_target(c, 'R-HINT', mat, ('6520', 'Y206'), 2000)
        out = facts.read_facts(
            c,
            {'targetUY': '6520', 'targetDY': 'Y206', 'sourceUY': '6510', 'sourceDY': 'Y200',
             'materials': [{'materialCode': mat}]},
            [],
            {},
        )
        row = out['materials'][mat]
        self.assertEqual(row['discoveryGiven'], 2000.0)
        self.assertEqual(row['discoveryRemaining'], 7000.0)

    def test_single_leg_committed_scope_counts(self):
        """COMMITTED Kaynak/Hedef merdiveni (ZMM048 yok, tek bacak)."""
        c = self._connection()
        mat = '5100141033'
        self._stock_ledger_single_target(c, 'R-COM', mat, ('6520', 'Y206'), 1500)
        c.execute("INSERT INTO mb52 VALUES (?,'6510','M','YENI',10,100)", (mat,))
        c.execute("INSERT INTO mb52 VALUES (?,'6520','M','YENI',5,50)", (mat,))
        committed = {
            'source_uy': '6510', 'source_dy': 'Y200',
            'target_uy': '6520', 'target_dy': 'Y206', 'uom': 'M',
            'historicalControlId': 'CTL-TEST-1',
        }
        result = mb51.depot_actual(
            c, mat, '6520', 'Y206', 'M', committed_scope=committed)
        self.assertTrue(result.get('verified'))
        self.assertEqual(result.get('actualQty'), 1500.0)

    def test_single_leg_uom_conflict_fail_closed(self):
        """Tek bacakta keşif birimi ≠ MB52 → fail-closed (toast)."""
        c = self._connection()
        mat = '5100141033'
        c.execute("INSERT INTO depots VALUES ('6510','Y227','K')")
        c.execute("INSERT INTO zmm098 VALUES ('6510','Y227',1000)")
        c.execute("INSERT INTO mb52 VALUES (?,'6510','ADT','YENI',10,100)", (mat,))
        # Keşif M, MB52 AD → read_facts birim guard önce patlar; depot_actual ayrı.
        self._stock_ledger_single_target(c, 'R-UOM1', mat, ('6510', 'Y227'), 100)
        result = mb51.depot_actual(c, mat, '6510', 'Y227', 'M')
        self.assertFalse(result.get('verified'))
        self.assertIn('kaynak-hedef depo ve birim', result.get('error') or '')


if __name__ == '__main__':
    unittest.main()