"""Halit UX: kesin kayıt CTA, health panel scope, ops terminal, disconnect lock, theme help."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'


class HalitUxOpsTests(unittest.TestCase):
    def test_unapproved_mb51_opens_reservation_for_final_record(self):
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn("'action':'OPEN_RESERVATION'", py)
        self.assertIn('Onaysız kalemde MB51', py)
        self.assertIn('Kesin kayıt:', py)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('function openReservationForFinalRecord', js)
        self.assertIn("OPEN_RESERVATION", js)
        self.assertIn('Kesin Kayıt (CSV)', js)
        self.assertIn('allowHydrate:true', js)
        self.assertIn('function hydrateAndOpenFinalRecord', js)

    def test_source_health_global_strip_removed(self):
        """İlk-15 / Halit: «Kaynak sağlığı · teşhis · güncellik» global chrome kalksın; sağlık DC sekmelerinde."""
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('id="dataHealthDetails"', html)
        self.assertNotIn('Kaynak sağlığı · teşhis · güncellik', html)
        self.assertIn('id="dcHealthBody"', html)
        self.assertIn('id="dcFreshnessBody"', html)
        self.assertIn('id="sourceAccessBanner"', html)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertNotIn('function syncSourceHealthPanelVisibility', js)
        self.assertNotIn('dataHealthDetails', js)
        self.assertIn("banner.innerHTML=diagBlock", js)
        self.assertIn('Salt okunur görünüm', js)
        css = (ROOT / 'styles.css').read_text(encoding='utf-8')
        self.assertNotIn('.source-health-details{', css)
        self.assertNotIn('.source-health-inline{', css)

    def test_diag_console_ctrl_q_replaces_bottom_ops_terminal(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('id="sourceOpsTerminal"', html)
        self.assertIn('id="diagConsole"', html)
        self.assertIn('id="diagTaskList"', html)
        self.assertIn('id="diagLog"', html)
        self.assertIn('id="diagCancelBtn"', html)
        self.assertIn('id="diagRetryBtn"', html)
        self.assertIn('id="diagLogRefreshBtn"', html)
        self.assertIn('İptal', html)
        self.assertIn('Tekrar dene', html)
        self.assertIn('Log yenile', html)
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('function logSourceOp', js)
        self.assertIn('function initDiagConsole', js)
        self.assertIn('function toggleDiagConsole', js)
        self.assertIn("toLowerCase()==='q'", js)
        self.assertIn('function buildDiagExportText', js)
        self.assertIn('function cancelDiagOps', js)
        self.assertIn('function retryDiagOps', js)
        self.assertIn('function refreshDiagLogView', js)
        self.assertIn('diagAbortCtl', js)
        self.assertIn('diagCancelRequested', js)
        self.assertIn('İşlem kullanıcı tarafından iptal edildi.', js)
        self.assertIn('function applyEngineProgress', js)
        self.assertIn('function pollDiagEngineProgress', js)
        self.assertIn('diag-micro-spin', js)
        self.assertIn("action:isLazy?'index':'okuma'", js)
        self.assertIn('/api/engine-status', js)
        self.assertNotIn('initSourceOpsTerminal', js)
        css = (ROOT / 'styles.css').read_text(encoding='utf-8')
        self.assertIn('.diag-console', css)
        self.assertIn('.diag-micro-spin', css)
        self.assertIn('@keyframes diagMicroSpin', css)
        self.assertIn('.diag-task-live', css)
        self.assertNotIn('.source-ops-terminal{', css)

    def test_engine_build_progress_hooks(self):
        eng = (ROOT / 'indexed_engine.py').read_text(encoding='utf-8')
        self.assertIn('def get_build_progress', eng)
        self.assertIn('def set_build_progress', eng)
        self.assertIn('def clear_build_progress', eng)
        self.assertIn("_begin_file_progress(source_u, f, phase='okuma')", eng)
        self.assertIn("phase='yazma'", eng)
        self.assertIn('SQLite yazılıyor', eng)
        py = (ROOT / 'server.py').read_text(encoding='utf-8')
        self.assertIn("state['progress']=prog", py)
        self.assertIn('indexed_engine.get_build_progress', py)
        self.assertIn("route == '/api/engine-status'", py)

    def test_service_disconnect_does_not_force_source_readonly(self):
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertNotIn("reason:'Yerel servis bağlantısı kesildi.'", js)
        desk = (ROOT / 'desktop-status.js').read_text(encoding='utf-8')
        self.assertIn('FAIL_LOCK', desk)
        self.assertIn('failCount < FAIL_LOCK', desk)
        self.assertIn('SOFT_BANNER_AFTER', desk)

    def test_theme_help_explains_visual_only(self):
        helpj = (ROOT / 'help-content.json').read_text(encoding='utf-8')
        self.assertIn('"theme"', helpj)
        self.assertIn('Şebeke Atlası', helpj)
        self.assertIn('arayuz-temasi', helpj)
        gl = (ROOT / 'webgl-themes28l.js').read_text(encoding='utf-8')
        self.assertIn('data-help-key="theme"', gl)
        self.assertIn('Yalnızca görsel görünüm', gl)


if __name__ == '__main__':
    unittest.main()
