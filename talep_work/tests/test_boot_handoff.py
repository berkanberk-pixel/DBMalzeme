"""GUI boot: progressive [1] + native splash navigationReady (Halit)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'


class BootHandoffTests(unittest.TestCase):
    def test_app_signals_ready_before_source_load(self):
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('function signalUiShellReady', js)
        boot = js[js.index('(async function boot()'):js.index('})();', js.index('(async function boot()'))]
        ready_at = boot.index('signalUiShellReady()')
        load_at = boot.index('loadSources({initial:true')
        self.assertLess(ready_at, load_at, 'talep-ui-ready must precede loadSources')

    def test_boot_hydrates_session_user_scope_without_chip_click(self):
        """Header «Sorumlu iller» must load on startup (İlk-18), not only via user chip → DC users."""
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        boot = js[js.index('(async function boot()'):js.index('})();', js.index('(async function boot()'))]
        self.assertIn('loadUserContext(true)', boot)
        ready_at = boot.index('signalUiShellReady()')
        ctx_at = boot.index('loadUserContext(true)')
        load_at = boot.index('loadSources({initial:true')
        self.assertLess(ready_at, ctx_at, 'session hydrate after shell ready')
        self.assertLess(ctx_at, load_at, 'session hydrate must not wait for source load / chip click')
        self.assertIn("function renderSessionUser()", js)
        self.assertIn("sessionUserScope", js)
        self.assertIn("/api/user-context", js)

    def test_boot_is_progressive_not_literal_full_load(self):
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        boot = js[js.index('(async function boot()'):js.index('})();', js.index('(async function boot()'))]
        self.assertIn('forceScan:false', boot)
        self.assertNotIn('forceScan:true', boot)
        self.assertIn('Progressive', boot)
        self.assertIn('scheduleBackgroundSourceSync', js)
        self.assertIn("qs.push('light=1')", js)
        self.assertIn('BOOT_PRIORITY_SOURCES', js)
        self.assertIn('LAZY_BOOK_SOURCES', js)
        self.assertIn('INDEX_DECISION_SOURCES', js)
        self.assertIn('hydrateDecisionFromIndex', js)
        self.assertIn("LAZY_BOOK_SOURCES=new Set(['MB51','KESIFLER','ZMM048','MB52','ZMM098'])", js)

    def test_show_loading_issue_not_fatal_after_handoff(self):
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        fn = js[js.index('function showLoadingIssue'):js.index('function hideLoading')]
        self.assertIn('if(!uiShellReadyPosted)', fn)
        self.assertIn('talep-ui-boot-error', fn)

    def test_launcher_timeout_at_least_15_minutes(self):
        ps1 = (ROOT / 'START_GUI.ps1').read_text(encoding='utf-8')
        m = re.search(r'TotalMinutes\s*-gt\s*(\d+)', ps1)
        self.assertIsNotNone(m)
        self.assertGreaterEqual(int(m.group(1)), 15)

    def test_workspace_opens_on_navigation_without_boot_page_ready(self):
        """Native splash must not wait for talep-ui-ready / source sync."""
        ps1 = (ROOT / 'START_GUI.ps1').read_text(encoding='utf-8')
        open_fn = ps1[ps1.index('function Open-TalepWorkspace'):ps1.index('$window.Add_Shown({$window.Width')]
        self.assertIn('!$script:navigationReady', open_fn)
        self.assertNotIn('!$script:bootPageReady', open_fn)
        self.assertIn('NavigationCompleted', ps1)

    def test_native_splash_logo_rock_motion(self):
        """Halit A: keyed splash + soft single-piece Y-axis yaw ±3.5° / 4.0s."""
        ps1 = (ROOT / 'START_GUI.ps1').read_text(encoding='utf-8')
        rock = ps1[ps1.index('function Update-SplashBrandRock'):ps1.index('if($script:brandMaster)')]
        self.assertIn('function Update-SplashBrandRock', ps1)
        self.assertIn('brandMaster', ps1)
        # Soft single-piece Y-yaw: 4.0s pure sin, ±3.5°, gentler perspective.
        self.assertIn('$period=4.0', rock)
        self.assertIn('$wave=[Math]::Sin($phase)', rock)
        self.assertIn('$yawDeg=3.5*$wave', rock)
        self.assertIn('$focal=$hw*3.2', rock)
        self.assertIn('$destPts=[Drawing.PointF[]]@($ul,$ur,$ll)', rock)
        self.assertIn('$g.DrawImage($src,$destPts)', rock)
        self.assertIn('TranslateTransform(($w/2.0),($h/2.0))', rock)
        self.assertIn('$brand.Left=[int]$script:brandLayout.Left', rock)
        # Not mid-split / opposing pulses / Z-tilt / prior aggressive amp.
        self.assertNotIn('$pulseL=', rock)
        self.assertNotIn('$pulseR=', rock)
        self.assertNotIn('$midSrc=', rock)
        self.assertNotIn('$yawDeg=5.5*$wave', rock)
        self.assertNotIn('$period=3.0', rock)
        self.assertNotIn('RotateTransform', rock)
        self.assertNotIn('$swayX=', rock)
        self.assertNotIn('$period=3.4', rock)
        self.assertNotIn('Sin(3.0*$phase)', rock)
        # Keyed splash; no HTML İletim Direkleri stage / 20-style catalog.
        self.assertIn('$splash.BackColor=$script:splashKey', ps1)
        self.assertNotIn('function Update-SplashIletimDirekleri', ps1)
        self.assertNotIn('iletim-direkleri', ps1)
        self.assertNotIn('X=168.0', ps1)
        self.assertNotIn('$script:splashOpeningStyles', ps1)
        self.assertNotIn('Get-SplashProjectedPoint', ps1)
        self.assertNotIn('$yaw=', rock)
        self.assertNotIn('$strips=14', rock)
        # Bitmap ctor must get a real PixelFormat enum (parenthesized New-Object).
        self.assertIn(
            'New-Object Drawing.Bitmap($loaded.Width,$loaded.Height,[System.Drawing.Imaging.PixelFormat]::Format32bppArgb)',
            ps1,
        )
        self.assertIn(
            'New-Object Drawing.Bitmap($w,$h,[System.Drawing.Imaging.PixelFormat]::Format32bppArgb)',
            ps1,
        )
        self.assertNotIn(
            'New-Object Drawing.Bitmap $loaded.Width,$loaded.Height,[Drawing.Imaging.PixelFormat]::Format32bppArgb',
            ps1,
        )
        self.assertNotIn(
            'New-Object Drawing.Bitmap $w,$h,[Drawing.Imaging.PixelFormat]::Format32bppArgb',
            ps1,
        )
        brand = ROOT / 'assets' / 'brand'
        self.assertTrue((brand / 'talep-kontrol-banner.png').is_file())
        self.assertTrue((brand / 'talep-kontrol-acilis.gif').is_file())
        self.assertIn("$brandFile=$LogoFile", ps1)
        self.assertIn('Update-SplashBrandRock', ps1[ps1.index('$timer.Add_Tick'):])
        self.assertNotIn('Update-SplashIletimDirekleri', ps1[ps1.index('$timer.Add_Tick'):])

    def test_native_splash_loader_dots_compact(self):
        """Halit / DTK-51: three cyan loader dots smaller/less prominent; rock stays."""
        ps1 = (ROOT / 'START_GUI.ps1').read_text(encoding='utf-8')
        self.assertIn("$script:dotBox=26", ps1)
        self.assertIn("$script:dotsGap=28", ps1)
        # Compact font pulse (~11–15pt), not the enlarged 22–34pt set.
        self.assertIn("Font('Segoe UI',11,", ps1)
        self.assertIn("Font('Segoe UI',13,", ps1)
        self.assertIn("Font('Segoe UI',15,", ps1)
        self.assertNotIn("Font('Segoe UI',22,", ps1)
        self.assertNotIn("Font('Segoe UI',34,", ps1)
        self.assertIn('-3.0*$ease', ps1)
        self.assertNotIn('-7.0*$ease', ps1)
        # Logo rock must remain on the same splash timer.
        self.assertIn('function Update-SplashBrandRock', ps1)
        self.assertIn('Update-SplashBrandRock', ps1[ps1.index('$timer.Add_Tick'):])

    def test_api_files_supports_light(self):
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        files_block = py[py.index("if route == '/api/files'"):py.index("if route == '/api/file'")]
        self.assertIn("light=str((q.get('light')", files_block)
        self.assertIn('source_versions={} if (light or async_refresh) else', files_block)
        self.assertIn('_active_only_light_snapshot', py)
        self.assertIn('_async_force_snapshot_response', py)
        # force → async; non-force light/meta uses cached light path (UNC yok).
        self.assertIn('source_snapshot_cached(force=False, light=light)', files_block)
        self.assertIn('if force:', files_block)
        self.assertIn('_async_force_snapshot_response()', files_block)

    def test_central_snapshot_seed_on_fast_boot(self):
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn('_ensure_central_index_seed', py)
        self.assertIn('ensure_seeded_once', py)
        prepare = py[py.index('def _initial_engine_prepare'):py.index('def _integrity_scheduler')]
        self.assertIn('_ensure_central_index_seed()', prepare)
        # Usable seeded Index skips cold rebuild on first prepare.
        self.assertIn("if engine.get('usable'):", prepare)
        self.assertIn('return', prepare)
        engine_snap = py[py.index('def _engine_snapshot'):py.index('def _rebuild_engine')]
        self.assertIn('_ensure_central_index_seed()', engine_snap)
        self.assertIn('seededFromCentral', (ROOT / 'indexed_engine.py').read_text(encoding='utf-8'))
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('seededFromCentral=', js)

    def test_boot_snapshot_has_timeout_and_fallback(self):
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('function emptyBootSnapshot', js)
        self.assertIn('light?45000', js)
        self.assertIn('BOOT_TIMEOUT', js)
        self.assertIn("missing:[]", js)
        self.assertIn('Boot snapshot fallback', js)
        self.assertIn("status:'pending'", js)
        self.assertIn('background:true', js)
        self.assertIn('600000', js)
        # Regression: duplicate const diag crashed the whole script (0% hang).
        self.assertIn("const diagEl=$('#diagnostics')", js)
        start = js.index('function renderCommon()')
        end = js.index('\nfunction ', start + 10)
        render = js[start:end]
        self.assertEqual(render.count('const diag='), 1)
        self.assertIn('const diagEl=', render)

    def test_light_snapshot_skips_unc_scan(self):
        import server as srv
        cfg, sources, missing = srv._active_only_light_snapshot()
        self.assertTrue(cfg.get('_light_snapshot'))
        self.assertIsInstance(sources, dict)
        self.assertEqual(cfg.get('_candidate_sources'), {})
        self.assertTrue(cfg.get('_candidate_scan_pending'))

    def test_light_snapshot_preserves_prior_candidates(self):
        import server as srv
        prior = {'ZMM048': {'files': [1]}, 'MB51': {'files': [1]}}
        cfg, sources, missing = srv._active_only_light_snapshot(previous_candidates=prior)
        self.assertTrue(cfg.get('_light_snapshot'))
        self.assertEqual(cfg.get('_candidate_sources'), prior)
        self.assertFalse(cfg.get('_candidate_scan_pending'))


if __name__ == '__main__':
    unittest.main()
