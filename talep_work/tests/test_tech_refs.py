"""DTK-48 — Yardım Teknik Referanslar: TEDAŞ link + UNC el kitabı; kaynak taraması dışı."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))

import revision_runtime as rr
import server as srv


class TechRefsScanExclusionTests(unittest.TestCase):
    def test_ten_referans_not_in_source_folder_maps(self):
        self.assertNotIn('10-Referans', srv.APP_SOURCE_FOLDERS)
        self.assertIn('10-Referans', srv.NON_SOURCE_APP_FOLDERS)
        self.assertTrue(srv.REFERENCE_FOLDER_NAME not in srv.APP_SOURCE_FOLDERS)

    def test_iter_candidates_skips_10_referans(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            keep = root / '1-ZMM048'
            keep.mkdir()
            (keep / 'ok.csv').write_text('a;b\n1;2\n', encoding='utf-8')
            blocked = root / '10-Referans' / 'Elektrik-Dagitim-Teknik-El-Kitabi'
            blocked.mkdir(parents=True)
            (blocked / 'leak.csv').write_text('a;b\n9;9\n', encoding='utf-8')
            found = {p.name for p in rr.iter_candidates_limited(root, True, 2)}
            self.assertIn('ok.csv', found)
            self.assertNotIn('leak.csv', found)


class TechRefsStatusTests(unittest.TestCase):
    def test_status_reports_missing_handbook_and_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            external = Path(tmp) / '8-Talep Kontrol'
            external.mkdir()
            with mock.patch.object(srv, 'load_config', return_value={
                'external_root': str(external),
                'reference_root': '',
                'reference_handbook_root': '',
            }):
                st = srv.tech_refs_status()
            self.assertTrue(st['sartnameUrl'].startswith('https://www.tedas.gov.tr/'))
            self.assertTrue(st['excludedFromSourceScan'])
            self.assertTrue(st['sourceScanSafe'])
            self.assertFalse(st['handbookAvailable'])
            self.assertTrue(st['referenceRoot'].endswith('10-Referans'))
            self.assertIn('Elektrik-Dagitim-Teknik-El-Kitabi', st['handbookPath'])

    def test_status_detects_index_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            external = Path(tmp) / '8-Talep Kontrol'
            book = external / '10-Referans' / 'Elektrik-Dagitim-Teknik-El-Kitabi'
            book.mkdir(parents=True)
            (book / 'index.html').write_text('<html></html>', encoding='utf-8')
            (external / '10-Referans' / 'SURUM.txt').write_text('v1', encoding='utf-8')
            with mock.patch.object(srv, 'load_config', return_value={
                'external_root': str(external),
                'reference_root': '',
                'reference_handbook_root': '',
            }):
                st = srv.tech_refs_status()
            self.assertTrue(st['handbookAvailable'])
            self.assertTrue(st['surumAvailable'])
            self.assertTrue(st['referenceRootExists'])

    def test_open_rejects_unknown_kind(self):
        with self.assertRaises(ValueError):
            srv.open_tech_ref('not-a-target')


class TechRefsUiContractTests(unittest.TestCase):
    def test_nav_and_view_wired(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('data-view="techRefs"', html)
        self.assertIn('id="techRefsView"', html)
        self.assertIn('techRefsOpenSartnameBtn', html)
        self.assertIn('techRefsOpenHandbookBtn', html)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('function loadTechRefsView', js)
        self.assertIn("b.dataset.view==='techRefs'", js)
        self.assertIn('/api/tech-refs', js)
        ops = (ROOT / 'operations-experience.js').read_text(encoding='utf-8')
        self.assertIn("['Teknik Referanslar','techRefs']", ops)
        helpj = json.loads((ROOT / 'help-content.json').read_text(encoding='utf-8'))
        ids = {t['id'] for t in helpj['topics']}
        self.assertIn('teknik-referanslar', ids)
        self.assertIn('techRefs', helpj['tips'])
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn("route == '/api/tech-refs'", py)
        self.assertIn("'/api/tech-refs/open'", py)
        self.assertNotIn('Elektrik Dağıtım Teknik El Kitabı.7z', py)


if __name__ == '__main__':
    unittest.main()
