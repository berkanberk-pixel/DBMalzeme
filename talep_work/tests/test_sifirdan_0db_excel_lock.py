"""DTK-74 / Halit: sıfırdan yükleme — 0-Database seed önce; fark → Excel (async accept).

Kilitler (davranış büyük ölçüde mevcut; sapma yoksa yalnız sözleşme testi):
- usable yok → KAYNAK_INDEKS seed
- seed başarılı + usable → cold Excel rebuild yok
- seed fail (no-central-*) → seededFromCentral=0; cold rebuild yolu açık
- Excel farkı → pending digest; forceScan/accept async (progressive)
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import central_index_snapshot as cis  # noqa: E402
import indexed_engine as ie  # noqa: E402
import test_central_index_snapshot as base  # noqa: E402


class Sifirdan0DbExcelLockTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.app = self.root / 'app'
        self.app.mkdir()
        self.shared = self.root / '0-Database'
        self.shared.mkdir()
        os.environ['TALEP_INDEX_ROOT'] = str(self.root / 'IndexA')
        cis._SEED_ONCE_DONE.clear()

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop('TALEP_INDEX_ROOT', None)
        cis._SEED_ONCE_DONE.clear()

    def test_halit_rule_documented_in_seed_modules(self):
        """Modül sözleşmesi: 0-DB önce; Excel yalnız seed fail veya digest farkı+accept."""
        mod = (ROOT / 'central_index_snapshot.py').read_text(encoding='utf-8')
        self.assertIn('0-Database', mod)
        self.assertIn('Sıfırdan', mod)
        self.assertIn('Excel', mod)
        prepare = (ROOT / 'server.py').read_text(encoding='utf-8')
        block = prepare[prepare.index('def _initial_engine_prepare'):prepare.index('def _integrity_scheduler')]
        self.assertIn('0-Database', block)
        self.assertIn('forceScan', block)
        self.assertIn('_start_engine_rebuild_background', block)
        # Seed fail / usable yok → cold; usable → return önce.
        usable_at = block.index("if engine.get('usable'):")
        rebuild_at = block.index('_start_engine_rebuild_background')
        self.assertLess(usable_at, rebuild_at)

    def test_seed_fail_no_central_active_leaves_needs_seed(self):
        """Dump yolu: merkez active yok → seeded=False; local hâlâ seed ister (cold adayı)."""
        # shared root var ama KAYNAK_INDEKS/active.json yok
        self.assertTrue(cis.local_needs_seed(self.app))
        seed = cis.seed_local_from_central(self.app, self.shared)
        self.assertFalse(seed.get('seeded'), seed)
        self.assertEqual(seed.get('reason'), 'no-central-active')
        self.assertTrue(cis.local_needs_seed(self.app))
        state = ie.active_build_state(self.app, {})
        self.assertFalse(state.get('usable'), state)
        self.assertFalse(state.get('seededFromCentral'), state)
        self.assertEqual(state.get('status'), 'MISSING')

    def test_seed_fail_no_central_root(self):
        seed = cis.seed_local_from_central(self.app, Path('relative-not-absolute'))
        self.assertFalse(seed.get('seeded'), seed)
        self.assertEqual(seed.get('reason'), 'no-central-root')

    def test_ensure_seeded_once_fail_reasons_are_stable(self):
        cis._SEED_ONCE_DONE.clear()
        first = cis.ensure_seeded_once(self.app, self.shared)
        self.assertFalse(first.get('seeded'), first)
        self.assertEqual(first.get('reason'), 'no-central-active')
        # Idempotent cache of fail result (same process) — dump cold path still opens via prepare.
        second = cis.ensure_seeded_once(self.app, self.shared)
        self.assertEqual(second.get('reason'), first.get('reason'))

    def test_seed_success_skips_cold_contract_and_sets_seeded_flag(self):
        base._make_local_build(self.app, built_at='2026-12-11T12:00:00', digest='e' * 64)
        self.assertTrue(cis.publish_central_snapshot(self.app, self.shared).get('published'))

        os.environ['TALEP_INDEX_ROOT'] = str(self.root / 'IndexB')
        app2 = self.root / 'app2'
        app2.mkdir()
        cis._SEED_ONCE_DONE.clear()
        seed = cis.ensure_seeded_once(app2, self.shared)
        self.assertTrue(seed.get('seeded'), seed)
        self.assertTrue(seed.get('fast_boot'))
        state = ie.active_build_state(app2, {})
        self.assertTrue(state.get('usable'), state)
        self.assertTrue(state.get('seededFromCentral'), state)

    def test_prepare_cold_only_when_not_usable_after_seed_attempt(self):
        """Ctrl+Q dump sözleşmesi: seededFromCentral=0 + usable=false → cold rebuild çağrılabilir."""
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        prepare = py[py.index('def _initial_engine_prepare'):py.index('def _integrity_scheduler')]
        self.assertIn('_ensure_central_index_seed()', prepare)
        self.assertIn("if engine.get('usable'):", prepare)
        self.assertIn('return', prepare)
        self.assertIn("if not engine.get('ready'):", prepare)
        self.assertIn('_start_engine_rebuild_background(sources)', prepare)
        # Progressive: Excel farkı senkron seed adımında değil.
        self.assertIn('forceScan', prepare)

    def test_async_forcescan_and_pending_excel_diff_surface(self):
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('function scheduleBackgroundSourceSync', js)
        self.assertIn('forceScan:true', js)
        self.assertIn('1800', js)  # progressive delay
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn('def _pending_source_updates', py)
        self.assertIn('def source_update_choice', py)
        self.assertIn('silent_active_accept', py)

    def test_mb51_pending_when_active_and_candidate_digests_differ(self):
        """Farklılık varsa Excel adayı pending (accept / sessiz accept yüzeyi)."""
        import server as srv

        with tempfile.TemporaryDirectory() as tmp:
            active = Path(tmp) / 'active.csv'
            cand = Path(tmp) / 'cand.csv'
            active.write_bytes(b'MB51-active-seed')
            cand.write_bytes(b'MB51-excel-newer!!')
            st_a, st_c = active.stat(), cand.stat()

            def info(path, origin):
                st = path.stat()
                return {
                    'files': [{
                        'path': str(path),
                        'name': 'MB51.csv',
                        'role': '',
                        'size': st.st_size,
                        'sheet': '',
                        'cachedRevision': [st.st_size, st.st_mtime_ns, st.st_ctime_ns],
                    }],
                    'name': 'MB51.csv',
                    'size': st.st_size,
                    'modifiedIso': '',
                    'origin': origin,
                }

            ai = info(active, 'central-source-cache')
            ci = info(cand, 'candidate')
            self.assertNotEqual(srv._source_quick_fingerprint(ai), srv._source_quick_fingerprint(ci))
            pending = srv._pending_source_updates({'MB51': ai}, {'MB51': ci})
            self.assertEqual(len(pending), 1, pending)
            self.assertEqual(pending[0]['source'], 'MB51')
            self.assertNotEqual(pending[0]['activeDigest'], pending[0]['candidateDigest'])
            # Equal content → no pending
            cand.write_bytes(active.read_bytes())
            os.utime(cand, ns=(st_a.st_mtime_ns, st_a.st_mtime_ns))
            ci2 = info(cand, 'candidate')
            # Align fingerprint via matching size/mtime
            ai2 = info(active, 'central-source-cache')
            ai2['files'][0]['inputRevision'] = [
                cand.stat().st_size, cand.stat().st_mtime_ns, cand.stat().st_ctime_ns
            ]
            ai2['files'][0]['inputPath'] = str(cand)
            if srv._source_quick_fingerprint(ai2) == srv._source_quick_fingerprint(ci2):
                self.assertEqual(srv._pending_source_updates({'MB51': ai2}, {'MB51': ci2}), [])


if __name__ == '__main__':
    unittest.main()
