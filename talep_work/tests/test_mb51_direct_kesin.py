"""Halit: Tesis hariç, ONAYLA geçmişi yokken MB51 → direkt kesin kayıt."""
import unittest
from pathlib import Path
import sys
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import revision_runtime as rr


class Mb51DirectKesinTests(unittest.TestCase):
    def setUp(self):
        rr.reset_auto_final_done()

    def test_direct_writes_when_no_prior_onayla(self):
        import server as srv

        rows = [{
            'materialCode': '5100999001',
            'materialDesc': 'Test Malzeme',
            'qty': 5.0,
            'uom': 'AD',
            'sourceUY': '6520',
            'sourceDY': 'Y200',
            'sourceDYDesc': 'Kaynak',
            'recvUY': '6520',
            'recvDY': 'K010',
            'recvUYDesc': 'Hedef',
            'itemNo': '1',
            'rowNo': 1,
        }]
        rec = {
            'verified': True, 'found': True, 'status': 'MUTABIK',
            'actualQty': 5, 'approvedQty': 5, 'pendingQty': 0, 'excessQty': 0,
            'state': 'MATCH', 'lastDate': '2026-12-01', 'error': '',
        }
        saved = {}

        def fake_save(payload, allow_repeat=False, expected_previous_control_id=None):
            saved['payload'] = payload
            saved['allow_repeat'] = allow_repeat
            saved['expected'] = expected_previous_control_id
            return {'controlId': 'KD-DIRECT-1'}

        class FakeConn:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def execute(self, sql, params=None):
                class R:
                    def fetchall(self_inner):
                        if 'GROUP BY reservation' in sql:
                            return [{'reservation': '9000001'}]
                        return []
                    def fetchone(self_inner):
                        return None
                return R()

        audits = []
        with mock.patch.object(srv, 'load_config', return_value={'auto_final_record': True}), \
             mock.patch.object(srv.central_security, 'final_record_allowed_here', return_value=True), \
             mock.patch.object(srv, 'record_header_rows', return_value=[]), \
             mock.patch.object(srv, '_engine_ready_now', return_value=True), \
             mock.patch.object(srv, '_active_index_db', return_value=':memory:'), \
             mock.patch.object(srv.indexed_engine, 'connect', return_value=FakeConn()), \
             mock.patch.object(srv, '_hydrate_rows_from_mb51', return_value=rows), \
             mock.patch.object(srv, '_depot_work_type', return_value='KET'), \
             mock.patch.object(srv, '_resolve_mb51_row_uom', return_value='AD'), \
             mock.patch.object(srv, '_reservation_latest_onayla', return_value=(None, [], {'controlled': False, 'count': 0})), \
             mock.patch.object(srv, '_mb51_reconcile', return_value=rec), \
             mock.patch.object(srv, 'commitment_context', return_value={'verified': True, 'balanceDigest': 'bd-direct', 'items': []}), \
             mock.patch.object(srv, 'capacity_request_from_control', return_value=None), \
             mock.patch.object(srv, 'save_control_payload', side_effect=fake_save), \
             mock.patch.object(srv, 'user_context', return_value={'login': 'halit.ozdemir'}), \
             mock.patch.object(srv, '_notif_state', return_value={'items': {}}), \
             mock.patch.object(srv, '_notif_upsert'), \
             mock.patch.object(srv, '_save_notif_state'), \
             mock.patch.object(srv.DATA_ARCH_V2, 'audit', side_effect=lambda *a, **k: audits.append((a, k))):
            result = srv.try_auto_final_records(limit=5)

        self.assertTrue(result.get('ok'))
        self.assertEqual(len(result.get('written') or []), 1)
        self.assertFalse(saved['allow_repeat'])
        self.assertIsNone(saved['expected'])
        self.assertEqual(saved['payload']['header']['KayitIslemi'], 'OTOMATIK_KESIN_KAYIT_MB51_DIREKT')
        self.assertEqual(saved['payload']['materials'][0]['KalemKarari'], 'ONAYLA')
        self.assertEqual(saved['payload']['materials'][0]['OnaylananMiktar'], 5)
        self.assertTrue(any(a[0][1] == 'AUTO_FINAL_MB51_DIREKT' for a in audits))

    def test_direct_skips_tesis_target(self):
        import server as srv

        rows = [{
            'materialCode': '5100999002', 'materialDesc': 'T', 'qty': 2.0, 'uom': 'AD',
            'sourceUY': '6520', 'sourceDY': 'Y200', 'recvUY': '6520', 'recvDY': 'T01',
            'itemNo': '1', 'rowNo': 1,
        }]

        class FakeConn:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def execute(self, sql, params=None):
                class R:
                    def fetchall(self_inner):
                        return [{'reservation': '9000002'}]
                return R()

        with mock.patch.object(srv, 'load_config', return_value={'auto_final_record': True}), \
             mock.patch.object(srv.central_security, 'final_record_allowed_here', return_value=True), \
             mock.patch.object(srv, 'record_header_rows', return_value=[]), \
             mock.patch.object(srv, '_engine_ready_now', return_value=True), \
             mock.patch.object(srv, '_active_index_db', return_value=':memory:'), \
             mock.patch.object(srv.indexed_engine, 'connect', return_value=FakeConn()), \
             mock.patch.object(srv, '_hydrate_rows_from_mb51', return_value=rows), \
             mock.patch.object(srv, '_depot_work_type', return_value='TESİS'), \
             mock.patch.object(srv, '_reservation_latest_onayla', return_value=(None, [], {'controlled': False})), \
             mock.patch.object(srv, 'save_control_payload') as save_mock:
            result = srv.try_auto_final_records(limit=5)
        self.assertTrue(result.get('ok'))
        self.assertEqual(result.get('written'), [])
        save_mock.assert_not_called()

    def test_direct_skips_when_onayla_exists(self):
        import server as srv

        class FakeConn:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def execute(self, sql, params=None):
                class R:
                    def fetchall(self_inner):
                        return [{'reservation': '9000003'}]
                return R()

        with mock.patch.object(srv, 'load_config', return_value={'auto_final_record': True}), \
             mock.patch.object(srv.central_security, 'final_record_allowed_here', return_value=True), \
             mock.patch.object(srv, 'record_header_rows', return_value=[]), \
             mock.patch.object(srv, '_engine_ready_now', return_value=True), \
             mock.patch.object(srv, '_active_index_db', return_value=':memory:'), \
             mock.patch.object(srv.indexed_engine, 'connect', return_value=FakeConn()), \
             mock.patch.object(srv, '_reservation_latest_onayla',
                               return_value=('KD-OLD', [{'MalzemeKodu': '1', 'KalemKarari': 'ONAYLA', 'OnaylananMiktar': 1}],
                                             {'controlled': True})), \
             mock.patch.object(srv, 'save_control_payload') as save_mock:
            result = srv.try_auto_final_records(limit=5)
        self.assertEqual(result.get('written'), [])
        save_mock.assert_not_called()

    def test_capacity_ineligible_does_not_write(self):
        import server as srv

        rows = [{
            'materialCode': '5100999004', 'materialDesc': 'X', 'qty': 3.0, 'uom': 'AD',
            'sourceUY': '6520', 'sourceDY': 'Y200', 'recvUY': '6520', 'recvDY': 'K010',
            'itemNo': '1', 'rowNo': 1,
        }]
        rec = {
            'verified': True, 'found': True, 'status': 'MUTABIK',
            'actualQty': 3, 'approvedQty': 3, 'pendingQty': 0, 'excessQty': 0,
            'state': 'MATCH', 'lastDate': '2026-12-01', 'error': '',
        }

        class FakeConn:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def execute(self, sql, params=None):
                class R:
                    def fetchall(self_inner):
                        return [{'reservation': '9000004'}]
                return R()

        with mock.patch.object(srv, 'load_config', return_value={'auto_final_record': True}), \
             mock.patch.object(srv.central_security, 'final_record_allowed_here', return_value=True), \
             mock.patch.object(srv, 'record_header_rows', return_value=[]), \
             mock.patch.object(srv, '_engine_ready_now', return_value=True), \
             mock.patch.object(srv, '_active_index_db', return_value=':memory:'), \
             mock.patch.object(srv.indexed_engine, 'connect', return_value=FakeConn()), \
             mock.patch.object(srv, '_hydrate_rows_from_mb51', return_value=rows), \
             mock.patch.object(srv, '_depot_work_type', return_value='BAKIM'), \
             mock.patch.object(srv, '_resolve_mb51_row_uom', return_value='AD'), \
             mock.patch.object(srv, '_reservation_latest_onayla', return_value=(None, [], {'controlled': False})), \
             mock.patch.object(srv, '_mb51_reconcile', return_value=rec), \
             mock.patch.object(srv, 'commitment_context', return_value={'verified': True, 'balanceDigest': 'bd', 'items': []}), \
             mock.patch.object(srv, 'capacity_request_from_control', return_value={'materials': [{'materialCode': '5100999004'}]}), \
             mock.patch.object(srv, 'capacity_context', return_value={'eligible': False, 'requestDigest': 'r', 'coverageDigest': 'c'}), \
             mock.patch.object(srv, 'save_control_payload') as save_mock, \
             mock.patch.object(srv, 'user_context', return_value={'login': 'x'}), \
             mock.patch.object(srv.DATA_ARCH_V2, 'audit'):
            result = srv.try_auto_final_records(limit=5)
        self.assertEqual(result.get('written'), [])
        self.assertTrue(any(e.get('error') == 'capacity_ineligible' for e in (result.get('errors') or [])))
        save_mock.assert_not_called()


class LegacyAutoFinalStillWorks(unittest.TestCase):
    def setUp(self):
        rr.reset_auto_final_done()

    def test_prior_onayla_path_unchanged(self):
        import server as srv

        header = {
            'KontrolID': 'KD-PREV-1', 'RezervasyonNo': '1000001', 'IsTuru': 'KET',
            'HedefUY': 'Y201', 'HedefDepo': 'D01', 'KaynakUY': 'Y100', 'KaynakDepo': 'K01',
            'KayitIslemi': 'MANUEL',
        }
        materials = [{
            'MalzemeKodu': '5100100001', 'KalemKarari': 'ONAYLA',
            'OnaylananMiktar': 10, 'Miktar': 10, 'Birim': 'AD',
        }]
        rec = {
            'verified': True, 'found': True, 'status': 'FIILI_MIKTAR_FARKI',
            'actualQty': 7, 'approvedQty': 10, 'pendingQty': 0, 'excessQty': 0,
            'state': 'PARTIAL', 'lastDate': '2026-11-28', 'error': '',
        }
        saved = {}

        def fake_save(payload, allow_repeat=False, expected_previous_control_id=None):
            saved['payload'] = payload
            return {'controlId': 'KD-NEW-1'}

        with mock.patch.object(srv, 'load_config', return_value={'auto_final_record': True}), \
             mock.patch.object(srv.central_security, 'final_record_allowed_here', return_value=True), \
             mock.patch.object(srv, 'record_header_rows', return_value=[header]), \
             mock.patch.object(srv, '_control_bundle_csvs', return_value=(header, materials, [])), \
             mock.patch.object(srv, '_mb51_reconcile', return_value=rec), \
             mock.patch.object(srv, 'commitment_context', return_value={'verified': True, 'balanceDigest': 'bd1', 'items': []}), \
             mock.patch.object(srv, 'capacity_request_from_control', return_value=None), \
             mock.patch.object(srv, 'save_control_payload', side_effect=fake_save), \
             mock.patch.object(srv, 'user_context', return_value={'login': 'halit'}), \
             mock.patch.object(srv, '_notif_state', return_value={'items': {}}), \
             mock.patch.object(srv, '_notif_upsert'), \
             mock.patch.object(srv, '_save_notif_state'), \
             mock.patch.object(srv, '_try_auto_final_mb51_direct', return_value=([], [])), \
             mock.patch.object(srv.DATA_ARCH_V2, 'audit'):
            result = srv.try_auto_final_records(limit=5)
        self.assertEqual(len(result.get('written') or []), 1)
        self.assertEqual(saved['payload']['header']['KayitIslemi'], 'OTOMATIK_KESIN_KAYIT_MB51_MUTLAK')


class NoNeedlessTekrarTests(unittest.TestCase):
    def setUp(self):
        rr.reset_auto_final_done()

    def test_mutabik_settled_skips_rewrite(self):
        """25900977 tipi: MUTABIK kesin sonrası poll tekrar COMMITTED yazmamalı."""
        import server as srv

        header = {
            'KontrolID': 'KD-R1', 'RezervasyonNo': '25900977', 'IsTuru': 'KET',
            'HedefUY': 'Y201', 'HedefDepo': 'D01', 'KaynakUY': 'Y100', 'KaynakDepo': 'K01',
            'KayitIslemi': 'OTOMATIK_KESIN_KAYIT_MB51_DIREKT',
            'MB51MutabakatOzeti': '5100100001:MUTABIK',
        }
        materials = [{
            'MalzemeKodu': '5100100001', 'KalemKarari': 'ONAYLA',
            'OnaylananMiktar': 5, 'Miktar': 5, 'Birim': 'AD',
        }]
        rec = {
            'verified': True, 'found': True, 'status': 'MUTABIK',
            'actualQty': 5, 'approvedQty': 5, 'pendingQty': 0, 'excessQty': 0,
            'state': 'MATCHED', 'lastDate': '2026-12-01', 'error': '',
        }
        with mock.patch.object(srv, 'load_config', return_value={'auto_final_record': True}), \
             mock.patch.object(srv.central_security, 'final_record_allowed_here', return_value=True), \
             mock.patch.object(srv, 'record_header_rows', return_value=[header]), \
             mock.patch.object(srv, '_control_bundle_csvs', return_value=(header, materials, [])), \
             mock.patch.object(srv, '_mb51_reconcile', return_value=rec), \
             mock.patch.object(srv, '_try_auto_final_mb51_direct', return_value=([], [])), \
             mock.patch.object(srv, 'save_control_payload') as save_mock:
            # Belleği temizle — process restart simülasyonu
            rr.reset_auto_final_done()
            result = srv.try_auto_final_records(limit=5)
            rr.reset_auto_final_done()
            result2 = srv.try_auto_final_records(limit=5)
        self.assertEqual(result.get('written'), [])
        self.assertEqual(result2.get('written'), [])
        save_mock.assert_not_called()

    def test_fiili_fark_still_rewrites_once(self):
        import server as srv

        header = {
            'KontrolID': 'KD-OLD', 'RezervasyonNo': '25900977', 'IsTuru': 'BAKIM',
            'HedefUY': 'Y201', 'HedefDepo': 'D01', 'KaynakUY': 'Y100', 'KaynakDepo': 'K01',
            'KayitIslemi': 'KALEM_BAZLI_KARAR_KAYDEDILDI',
        }
        materials = [{
            'MalzemeKodu': '5100100001', 'KalemKarari': 'ONAYLA',
            'OnaylananMiktar': 10, 'Miktar': 10, 'Birim': 'AD',
        }]
        rec = {
            'verified': True, 'found': True, 'status': 'FIILI_MIKTAR_FARKI',
            'actualQty': 8, 'approvedQty': 10, 'pendingQty': 0, 'excessQty': 0,
            'state': 'PARTIAL', 'lastDate': '2026-12-01', 'error': '',
        }
        with mock.patch.object(srv, 'load_config', return_value={'auto_final_record': True}), \
             mock.patch.object(srv.central_security, 'final_record_allowed_here', return_value=True), \
             mock.patch.object(srv, 'record_header_rows', return_value=[header]), \
             mock.patch.object(srv, '_control_bundle_csvs', return_value=(header, materials, [])), \
             mock.patch.object(srv, '_mb51_reconcile', return_value=rec), \
             mock.patch.object(srv, 'commitment_context', return_value={'verified': True, 'balanceDigest': 'bd', 'items': []}), \
             mock.patch.object(srv, 'capacity_request_from_control', return_value=None), \
             mock.patch.object(srv, 'save_control_payload', return_value={'controlId': 'KD-NEW'}) as save_mock, \
             mock.patch.object(srv, 'user_context', return_value={'login': 'x'}), \
             mock.patch.object(srv, '_notif_state', return_value={'items': {}}), \
             mock.patch.object(srv, '_notif_upsert'), \
             mock.patch.object(srv, '_save_notif_state'), \
             mock.patch.object(srv, '_try_auto_final_mb51_direct', return_value=([], [])), \
             mock.patch.object(srv.DATA_ARCH_V2, 'audit'):
            result = srv.try_auto_final_records(limit=5)
        self.assertEqual(len(result.get('written') or []), 1)
        save_mock.assert_called_once()

    def test_settled_helper(self):
        import server as srv
        row = {'MalzemeKodu': '1', 'OnaylananMiktar': 3, 'Miktar': 3}
        rec_ok = {'status': 'MUTABIK', 'verified': True, 'found': True, 'actualQty': 3}
        rec_diff = {'status': 'FIILI_MIKTAR_FARKI', 'verified': True, 'found': True, 'actualQty': 2}
        self.assertTrue(srv._auto_final_already_settled([(row, rec_ok)]))
        self.assertFalse(srv._auto_final_already_settled([(row, rec_diff)]))


if __name__ == '__main__':
    unittest.main()
