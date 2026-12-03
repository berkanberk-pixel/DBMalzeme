"""DTK-50 — Yardım Teknik Referanslar: uygulama içi görüntüleyici + UNC handbook proxy."""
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
            self.assertEqual(st['sartnameEmbedUrl'], st['sartnameUrl'])
            self.assertEqual(st['handbookEmbedUrl'], '/api/tech-refs/handbook/index.html')
            self.assertEqual(st['viewerMode'], 'in-app')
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

    def test_open_sartname_in_app_does_not_launch_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            external = Path(tmp) / '8-Talep Kontrol'
            external.mkdir()
            with mock.patch.object(srv, 'load_config', return_value={
                'external_root': str(external),
                'reference_root': '',
                'reference_handbook_root': '',
            }), mock.patch.object(srv, '_open_local_path_or_url') as opener:
                result = srv.open_tech_ref('sartname')
            opener.assert_not_called()
            self.assertEqual(result['mode'], 'in-app')
            self.assertEqual(result['embedUrl'], srv.TEDAS_SARTNAME_URL)

    def test_open_handbook_index_in_app_returns_proxy_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            external = Path(tmp) / '8-Talep Kontrol'
            book = external / '10-Referans' / 'Elektrik-Dagitim-Teknik-El-Kitabi'
            book.mkdir(parents=True)
            (book / 'index.html').write_text('<html><body>book</body></html>', encoding='utf-8')
            with mock.patch.object(srv, 'load_config', return_value={
                'external_root': str(external),
                'reference_root': '',
                'reference_handbook_root': '',
            }), mock.patch.object(srv, '_open_local_path_or_url') as opener:
                result = srv.open_tech_ref('handbook-index')
            opener.assert_not_called()
            self.assertEqual(result['mode'], 'in-app')
            self.assertEqual(result['embedUrl'], '/api/tech-refs/handbook/index.html')

    def test_resolve_handbook_asset_and_block_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            external = Path(tmp) / '8-Talep Kontrol'
            book = external / '10-Referans' / 'Elektrik-Dagitim-Teknik-El-Kitabi'
            book.mkdir(parents=True)
            (book / 'index.html').write_text('<html>ok</html>', encoding='utf-8')
            (book / 'app.js').write_text('console.log(1)', encoding='utf-8')
            outside = Path(tmp) / 'secret.txt'
            outside.write_text('nope', encoding='utf-8')
            cfg = {
                'external_root': str(external),
                'reference_root': '',
                'reference_handbook_root': '',
            }
            with mock.patch.object(srv, 'load_config', return_value=cfg):
                resolved = srv.resolve_handbook_asset('index.html', cfg)
                self.assertTrue(resolved.is_file())
                self.assertEqual(resolved.name, 'index.html')
                nested = srv.resolve_handbook_asset('app.js', cfg)
                self.assertEqual(nested.name, 'app.js')
                with self.assertRaises((ValueError, PermissionError)):
                    srv.resolve_handbook_asset('../secret.txt', cfg)
                with self.assertRaises((ValueError, PermissionError)):
                    srv.resolve_handbook_asset('..\\secret.txt', cfg)


class TechRefsUiContractTests(unittest.TestCase):
    def test_nav_and_view_wired(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('data-view="techRefs"', html)
        self.assertIn('id="techRefsView"', html)
        self.assertIn('id="techRefsViewer"', html)
        self.assertIn('id="techRefsViewerFrame"', html)
        self.assertIn('techRefsOpenSartnameBtn', html)
        self.assertIn('techRefsOpenHandbookBtn', html)
        self.assertIn('Uygulamada Aç', html)
        self.assertNotIn('Harici tarayıcıda', html)
        self.assertNotIn('Tarayıcıda Aç', html)
        self.assertIn('Klasörü Aç', html)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('function loadTechRefsView', js)
        self.assertIn('function openTechRefsViewer', js)
        self.assertIn('function closeTechRefsViewer', js)
        self.assertIn("b.dataset.view==='techRefs'", js)
        self.assertIn('/api/tech-refs', js)
        self.assertIn('embedUrl', js)
        ops = (ROOT / 'operations-experience.js').read_text(encoding='utf-8')
        self.assertIn("['Teknik Referanslar','techRefs']", ops)
        helpj = json.loads((ROOT / 'help-content.json').read_text(encoding='utf-8'))
        ids = {t['id'] for t in helpj['topics']}
        self.assertIn('teknik-referanslar', ids)
        topic = next(t for t in helpj['topics'] if t['id'] == 'teknik-referanslar')
        steps = ' '.join(topic['steps'])
        self.assertIn('Uygulamada Aç', steps)
        self.assertNotIn('tarayıcıda açın', steps.lower())
        self.assertIn('techRefs', helpj['tips'])
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn("route == '/api/tech-refs'", py)
        self.assertIn("'/api/tech-refs/open'", py)
        self.assertIn('HANDBOOK_HTTP_PREFIX', py)
        self.assertIn('resolve_handbook_asset', py)
        self.assertNotIn('Elektrik Dağıtım Teknik El Kitabı.7z', py)
        gui = (ROOT / 'START_GUI.ps1').read_text(encoding='utf-8')
        self.assertIn('AdditionalAllowedFrameAncestors', gui)
        self.assertIn('FrameNavigationStarting', gui)
        self.assertIn('tedas.gov.tr', gui)
        css = (ROOT / 'help-ui.css').read_text(encoding='utf-8')
        self.assertIn('.tk-tech-refs-viewer', css)
        self.assertIn('.tk-tech-refs-viewer-chrome', css)


if __name__ == '__main__':
    unittest.main()
