"""DIAG-CTRLQ-003 — Tanı canlı loading (micro spinner + okuma/index/yazma progress)."""
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'


class TaniLiveLoadingTests(unittest.TestCase):
    def test_ui_contracts(self):
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        css = (ROOT / 'styles.css').read_text(encoding='utf-8')
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="diagConsole"', html)
        self.assertIn('Tanı · Ctrl+Q', html)
        self.assertIn('function applyEngineProgress', js)
        self.assertIn('function pollDiagEngineProgress', js)
        self.assertIn('function formatDiagProgress', js)
        self.assertIn('diagLiveLog', js)
        self.assertIn('DIAG_MICRO_SPIN', js)
        self.assertIn("live:true", js)
        self.assertIn("'okuma'", js)
        self.assertIn('yazma', js)
        self.assertIn('SQLite yazılıyor', js)
        self.assertIn('.diag-micro-spin', css)
        self.assertIn('@keyframes diagMicroSpin', css)

    def test_build_progress_estimate_and_report(self):
        import sys
        sys.path.insert(0, str(ROOT))
        import indexed_engine as eng
        eng.clear_build_progress()
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'MB52.csv'
            lines = ['Üretim yeri;Depo yeri;Malzeme'] + [f'1000;D0{i%10};M{i}' for i in range(1, 1201)]
            p.write_text('\n'.join(lines), encoding='utf-8')
            info = {'path': str(p), 'name': 'MB52.csv', 'headerRow': 0, 'delimiter': ';'}
            total = eng._estimate_row_total(info)
            self.assertGreaterEqual(total, 1000)
            eng._begin_file_progress('MB52', info, phase='okuma')
            prog = eng.get_build_progress()
            self.assertTrue(prog['active'])
            self.assertEqual(prog['phase'], 'okuma')
            self.assertEqual(prog['source'], 'MB52')
            self.assertEqual(prog['file'], 'MB52.csv')
            # Simulate row progress
            eng._PROGRESS_CTX.source = 'MB52'
            eng._PROGRESS_CTX.file = 'MB52.csv'
            eng._PROGRESS_CTX.path = 'MB52.csv'
            eng._PROGRESS_CTX.phase = 'okuma'
            eng._PROGRESS_CTX.total = total
            eng._PROGRESS_CTX.last_emit = 0
            eng._emit_row_progress(500, force=True)
            prog = eng.get_build_progress()
            self.assertEqual(prog['row'], 500)
            self.assertIn('satır 500/', prog['detail'])
            eng.set_build_progress(phase='yazma', source='INDEX', detail='SQLite yazılıyor', active=True)
            prog = eng.get_build_progress()
            self.assertEqual(prog['phase'], 'yazma')
            self.assertIn('SQLite', prog['detail'])
            eng.clear_build_progress()
            self.assertFalse(eng.get_build_progress()['active'])

    def test_estimate_heartbeat_and_budget(self):
        """DTK-76: tahmin öncesi progress + heartbeat sözleşmesi."""
        import sys
        from unittest import mock
        sys.path.insert(0, str(ROOT))
        import indexed_engine as eng
        eng.clear_build_progress()
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'big.csv'
            lines = ['a;b'] + [f'{i};x' for i in range(500)]
            p.write_text('\n'.join(lines), encoding='utf-8')
            info = {'path': str(p), 'name': 'big.csv', 'headerRow': 0}
            beats = []
            def hb(n, *, partial=False):
                beats.append((n, partial))
            old_hb = eng._ESTIMATE_HEARTBEAT_SEC
            try:
                eng._ESTIMATE_HEARTBEAT_SEC = 0.0  # her chunk'ta
                total = eng._estimate_row_total(info, heartbeat=hb)
                self.assertGreaterEqual(total, 400)
                self.assertTrue(beats)
                # begin: tahmin başlamadan progress yazılır
                seen = []
                real_set = eng.set_build_progress
                def wrap(**kw):
                    seen.append(str(kw.get('detail') or ''))
                    return real_set(**kw)
                with mock.patch.object(eng, 'set_build_progress', side_effect=wrap):
                    eng._begin_file_progress('MB52', info, phase='okuma')
                self.assertTrue(any('satır tahmini' in d for d in seen))
                prog = eng.get_build_progress()
                self.assertTrue(prog['active'])
                self.assertEqual(prog['source'], 'MB52')
                self.assertEqual(prog['phase'], 'okuma')
            finally:
                eng._ESTIMATE_HEARTBEAT_SEC = old_hb
                eng.clear_build_progress()


if __name__ == '__main__':
    unittest.main()
