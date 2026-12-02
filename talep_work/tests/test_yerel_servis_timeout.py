"""Halit: soft health/MONITOR timeouts while engine READY / sourceAccess OK."""
from __future__ import annotations

import hashlib
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
import sys

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import indexed_engine as ie  # noqa: E402
import server as srv  # noqa: E402


class IntegrityHashStampCacheTests(unittest.TestCase):
    def test_same_stamp_does_not_rehash(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'big.bin'
            path.write_bytes(b'x' * 4096)
            expected = hashlib.sha256(path.read_bytes()).hexdigest()
            ie._INTEGRITY_HASH_CACHE.clear()
            calls = {'n': 0}
            real = ie.file_sha256

            def counted(p):
                calls['n'] += 1
                return real(p)

            with mock.patch.object(ie, 'file_sha256', side_effect=counted):
                ie._verified_hash(path, expected)
                ie._verified_hash(path, expected)
                # Age the cache entry; stamp unchanged ⇒ still no rehash (old 30s TTL bug).
                key = str(path.resolve())
                stamp, actual, _ = ie._INTEGRITY_HASH_CACHE[key]
                ie._INTEGRITY_HASH_CACHE[key] = (stamp, actual, time.monotonic() - 120)
                ie._verified_hash(path, expected)
            self.assertEqual(calls['n'], 1)


class LightEngineSnapshotTests(unittest.TestCase):
    def test_active_build_state_light_skips_verify_and_signature(self):
        with mock.patch.object(ie, 'current_signature') as sig, \
             mock.patch.object(ie, 'verify_build_integrity') as ver, \
             mock.patch.object(ie, 'resolve_active_build', return_value={}), \
             mock.patch.object(ie, 'load_manifest', return_value={}):
            out = ie.active_build_state(Path('.'), {}, verify_integrity=False, signature=False)
        sig.assert_not_called()
        ver.assert_not_called()
        self.assertEqual(out.get('status'), 'MISSING')

    def test_engine_snapshot_light_flag_passed(self):
        with mock.patch.object(ie, 'active_build_state', return_value={
            'ready': True, 'usable': True, 'status': 'READY', 'sourceIndexMatch': True,
            'indexDb': '', 'manifestPath': '', 'quality': {'level': 'NORMAL'},
        }) as abs_, \
             mock.patch.object(srv, 'source_snapshot_cached', return_value=({}, {}, [])), \
             mock.patch.object(srv, '_engine_build_state', return_value={'building': False}):
            out = srv._engine_snapshot({}, light=True)
        abs_.assert_called()
        kwargs = abs_.call_args.kwargs
        self.assertFalse(kwargs.get('verify_integrity'))
        self.assertFalse(kwargs.get('signature'))
        self.assertTrue(out.get('usable'))
        self.assertEqual(out.get('quality', {}).get('level'), 'NORMAL')


class DesktopStatusSoftTests(unittest.TestCase):
    def test_soft_banner_deferred_and_no_toast_on_lag(self):
        desk = (ROOT / 'desktop-status.js').read_text(encoding='utf-8')
        self.assertIn('SOFT_BANNER_AFTER', desk)
        self.assertIn('HEALTH_TIMEOUT_MS', desk)
        self.assertIn('25000', desk)
        # Soft lag path must not call notify/toast.
        soft = desk[desk.index('failCount < FAIL_LOCK'):desk.index('Bağlantı kesildi')]
        self.assertNotIn('notify(', soft)
        self.assertIn('console.warn', soft)

    def test_record_security_cached(self):
        srv._RECORD_SECURITY_CACHE['at'] = 0.0
        srv._RECORD_SECURITY_CACHE['value'] = None
        calls = {'n': 0}

        def fake_allowed(cfg):
            calls['n'] += 1
            return True

        with mock.patch.object(srv, 'load_config', return_value={
            'shared_write_mode': 'WINDOWS_ACL_FINAL_RECORD',
            'enforce_shared_record_root': True,
            'shared_record_root': r'\\cedas.com\paylasim\GM_Planlama_Tesis_Direktorlugu\MALZEME YÖNETİMİ MÜDÜRLÜĞÜ\3 - Müdürlük Ortak Alan\1-Ortak Döküman Alanı\8-Talep Kontrol\0-Database',
        }), mock.patch.object(srv.central_security, 'final_record_allowed_here', side_effect=fake_allowed):
            a = srv.record_security_status()
            b = srv.record_security_status()
        self.assertEqual(calls['n'], 1)
        self.assertTrue(a['sharedWritesEnabled'])
        self.assertTrue(b['sharedWritesEnabled'])


if __name__ == '__main__':
    unittest.main()
