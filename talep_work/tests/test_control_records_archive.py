"""Kaydedilmiş Kontroller: COMMITTED badge/filter + safe delete."""
from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import sys

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import server as srv


def _write_csv(path: Path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=fields, delimiter=';', lineterminator='\n')
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, '') for k in fields})


def _publish_minimal(root: Path, control_id: str, reservation_no: str, *, kayit='KALEM_BAZLI_KARAR_KAYDEDILDI', prev=''):
    header = {
        'KontrolID': control_id,
        'KontrolZamani': '2026-12-02 10:00:00',
        'KontrolTuru': 'REZERVASYON',
        'RezervasyonNo': reservation_no,
        'RezervasyonKontrolSira': '1',
        'TekrarKontrol': 'HAYIR' if not prev else 'EVET',
        'OncekiKontrolID': prev,
        'KaynakUY': 'Y100', 'KaynakDepo': 'K01', 'HedefUY': 'Y201', 'HedefDepo': 'D01',
        'IsTuru': 'KET', 'Firma': 'Firma A', 'Sozlesme': 'S1',
        'GenelSonuc': 'KARAR VERILEBILIR', 'TeminatSonucu': 'UYGUN', 'KesifSonucu': 'UYGUN',
        'ProjeDagilimSonucu': 'GEREKMEZ', 'KayitIslemi': kayit, 'KayitDurumu': 'AKTIF',
        'SAPOnayiDegildir': 'EVET',
    }
    materials = [{
        'KontrolID': control_id, 'KontrolZamani': header['KontrolZamani'], 'KontrolTuru': 'REZERVASYON',
        'RezervasyonNo': reservation_no, 'KaynakUY': 'Y100', 'KaynakDepo': 'K01',
        'HedefUY': 'Y201', 'HedefDepo': 'D01', 'IsTuru': 'KET', 'Firma': 'Firma A', 'Sozlesme': 'S1',
        'SiraNo': '1', 'RezervasyonKalemNo': '10', 'KaynakSatirNo': '1',
        'MalzemeKodu': '5100016795', 'MalzemeTanimi': 'Malzeme A', 'Miktar': '5',
        'OnaylananMiktar': '5', 'Birim': 'AD', 'KalemKarari': 'ONAYLA',
    }]
    targets = [
        ('header', srv.HEADER_FIELDS, [header]),
        ('materials', srv.MATERIAL_FIELDS, materials),
    ]
    srv.publish_control_bundle(root, control_id, targets, 'TEST')


class ControlRecordsArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / 'records'
        self.root.mkdir(parents=True)
        self.env = mock.patch.dict('os.environ', {
            'TALEP_RECORD_ROOT': str(self.root),
            'TALEP_TEST_MODE': '1',
        })
        self.env.start()
        srv._RECORD_HEADERS_CACHE['signature'] = None

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_snapshot_marks_committed_and_filters(self):
        _publish_minimal(self.root, 'KD-20261202-100000-AAAAAA', '25900111')
        # Legacy flat CSV (complete pair) without COMMITTED package.
        legacy_id = 'KD-20261202-090000-BBBBBB'
        _write_csv(self.root / 'KONTROL_BASLIK' / f'{legacy_id}.csv', srv.HEADER_FIELDS, [{
            'KontrolID': legacy_id, 'KontrolZamani': '2026-12-02 09:00:00', 'KontrolTuru': 'REZERVASYON',
            'RezervasyonNo': '25900222', 'Firma': 'Eski', 'HedefDepo': 'D02', 'IsTuru': 'KET',
            'GenelSonuc': 'KISMI ONAY', 'KayitIslemi': 'ESKI_CSV', 'KayitDurumu': 'AKTIF',
        }])
        _write_csv(self.root / 'KONTROL_MALZEME' / f'{legacy_id}.csv', srv.MATERIAL_FIELDS, [{
            'KontrolID': legacy_id, 'KontrolZamani': '2026-12-02 09:00:00', 'KontrolTuru': 'REZERVASYON',
            'RezervasyonNo': '25900222', 'SiraNo': '1', 'MalzemeKodu': 'X', 'Miktar': '1',
            'OnaylananMiktar': '1', 'KalemKarari': 'ONAYLA',
        }])

        all_snap = srv.control_records_snapshot()
        self.assertGreaterEqual(all_snap['total'], 2)
        by_id = {x['controlId']: x for x in all_snap['items']}
        self.assertTrue(by_id['KD-20261202-100000-AAAAAA']['finalCommitted'])
        self.assertEqual(by_id['KD-20261202-100000-AAAAAA']['recordKind'], 'committed')
        self.assertFalse(by_id[legacy_id]['finalCommitted'])
        self.assertEqual(by_id[legacy_id]['recordKind'], 'legacy')

        kesin = srv.control_records_snapshot(final='COMMITTED')
        self.assertTrue(all(x['finalCommitted'] for x in kesin['items']))
        self.assertIn('KD-20261202-100000-AAAAAA', [x['controlId'] for x in kesin['items']])

        legacy = srv.control_records_snapshot(final='LEGACY')
        self.assertTrue(all(not x['finalCommitted'] for x in legacy['items']))
        self.assertIn(legacy_id, [x['controlId'] for x in legacy['items']])

        detail = srv.control_record_detail('KD-20261202-100000-AAAAAA')
        self.assertTrue(detail['finalCommitted'])
        self.assertTrue(detail['isLatest'])

    def test_delete_moves_committed_to_deleted_with_confirm(self):
        cid = 'KD-20261202-110000-CCCCCC'
        _publish_minimal(self.root, cid, '25900333')
        with mock.patch.object(srv.central_security, 'final_record_allowed_here', return_value=True), \
             mock.patch.object(srv, 'user_context', return_value={'login': 'TEST\\user'}):
            with self.assertRaises(ValueError):
                srv.delete_control_record(cid, confirm_id='WRONG')
            out = srv.delete_control_record(cid, confirm_id=cid)
        self.assertEqual(out['controlId'], cid)
        self.assertFalse((self.root / 'KAYIT' / 'COMMITTED' / cid).exists())
        self.assertTrue((self.root / 'KAYIT' / 'DELETED' / cid).is_dir())
        snap = srv.control_records_snapshot()
        self.assertNotIn(cid, [x['controlId'] for x in snap['items']])

    def test_delete_rejects_non_latest_revision(self):
        first = 'KD-20261202-120000-DDDDDD'
        second = 'KD-20261202-130000-EEEEEE'
        _publish_minimal(self.root, first, '25900444')
        # Second revision linked to first.
        header2_time = '2026-12-02 13:00:00'
        header = {
            'KontrolID': second, 'KontrolZamani': header2_time, 'KontrolTuru': 'REZERVASYON',
            'RezervasyonNo': '25900444', 'RezervasyonKontrolSira': '2', 'TekrarKontrol': 'EVET',
            'OncekiKontrolID': first, 'KaynakUY': 'Y100', 'KaynakDepo': 'K01',
            'HedefUY': 'Y201', 'HedefDepo': 'D01', 'IsTuru': 'KET', 'Firma': 'Firma A',
            'Sozlesme': 'S1', 'GenelSonuc': 'KARAR VERILEBILIR', 'KayitIslemi': 'TEKRAR',
            'KayitDurumu': 'AKTIF', 'SAPOnayiDegildir': 'EVET',
        }
        materials = [{
            'KontrolID': second, 'KontrolZamani': header2_time, 'KontrolTuru': 'REZERVASYON',
            'RezervasyonNo': '25900444', 'KaynakUY': 'Y100', 'KaynakDepo': 'K01',
            'HedefUY': 'Y201', 'HedefDepo': 'D01', 'IsTuru': 'KET', 'Firma': 'Firma A', 'Sozlesme': 'S1',
            'SiraNo': '1', 'RezervasyonKalemNo': '10', 'KaynakSatirNo': '1',
            'MalzemeKodu': '5100016795', 'MalzemeTanimi': 'Malzeme A', 'Miktar': '5',
            'OnaylananMiktar': '5', 'Birim': 'AD', 'KalemKarari': 'ONAYLA',
        }]
        srv.publish_control_bundle(self.root, second, [
            ('header', srv.HEADER_FIELDS, [header]),
            ('materials', srv.MATERIAL_FIELDS, materials),
        ], 'TEST')
        with mock.patch.object(srv.central_security, 'final_record_allowed_here', return_value=True):
            with self.assertRaisesRegex(ValueError, 'son revizyon'):
                srv.delete_control_record(first, confirm_id=first)


if __name__ == '__main__':
    unittest.main()
