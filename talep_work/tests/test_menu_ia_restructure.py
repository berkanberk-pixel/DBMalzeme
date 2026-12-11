#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Menu IA 2026-12-11 — FIX28Q tree + nav gates (static + save_user_responsibilities)."""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'
sys.path.insert(0, str(ROOT))


def _load_server(tmpdir: Path):
    spec = importlib.util.spec_from_file_location('tk_server_menu_ia', ROOT / 'server.py')
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    with mock.patch.dict('os.environ', {'TALEP_GUI_SESSION': 'menu-ia-test'}, clear=False):
        spec.loader.exec_module(mod)
    mod.USER_RESP_PATH = tmpdir / 'user_responsibilities.json'
    return mod


class MenuIaRestructureTests(unittest.TestCase):
    def test_fix28q_menu_tree_literals(self):
        menu = (ROOT / 'operations-experience.js').read_text(encoding='utf-8')
        self.assertIn("['Kesin Kayıt','finalRecord']", menu)
        self.assertIn("name:'Rezervasyon kontrol'", menu)
        self.assertIn("name:'Ket'", menu)
        self.assertIn("name:'Bakım'", menu)
        self.assertIn("name:'Tesis'", menu)
        self.assertIn("name:'Led'", menu)
        self.assertIn("name:'SAP Verileri'", menu)
        self.assertIn("['Tesis Kontrol Geçmişi','tesisHistory']", menu)
        self.assertIn("['Yönetim Raporları',null,'reports']", menu)
        self.assertIn("gate:'dataCenter'", menu)
        self.assertIn("gate:'management'", menu)
        self.assertIn("name:'Ayarlar'", menu)
        self.assertIn("name:'Yardım'", menu)
        self.assertNotIn("name:'Operasyonlar'", menu)
        self.assertNotIn("name:'Raporlar'", menu)
        self.assertNotIn("name:'Stok ve Teminat'", menu)
        self.assertNotIn("name:'Karar Destek'", menu)
        # No Fark Listesi in ops submenu set
        self.assertNotIn("['Fark Listesi'", menu)
        self.assertIn("OPS_TAB_LABELS", menu)
        self.assertNotIn("'diff'", menu.split('OPS_TAB_LABELS')[1].split('];')[0])

    def test_ops_submenu_preserves_original_nav_for_load(self):
        """Ket/Bakım/Tesis/Led tab virtuals must not replace app-bound ops nav handlers."""
        menu = (ROOT / 'operations-experience.js').read_text(encoding='utf-8')
        self.assertIn('q28-nav-stash', menu)
        self.assertIn('q28-menu-original', menu)
        self.assertIn(':not(.q28-virtual)', menu)
        self.assertIn('function navNode(key)', menu)
        self.assertIn("OPS_VIEWS", menu)
        # openOpsReportTab still routes through navTo (original), then report tab
        self.assertIn('function openOpsReportTab(view,tab)', menu)
        self.assertIn("navTo(view)", menu.split('function openOpsReportTab')[1].split('function ')[0])
        self.assertIn("['Kesin Kayıt','finalRecord']", menu)

    def test_ux28j_defers_nav_keeps_finalrecord_token(self):
        ux = (ROOT / 'ux28j.js').read_text(encoding='utf-8')
        self.assertIn("'finalRecord'", ux)
        self.assertIn('FIX28J_NAV_DEFER_TO_Q28', ux)
        self.assertNotIn("group('Karar Destek'", ux)
        self.assertNotIn("group('Operasyon İzleme'", ux)

    def test_html_nav_gates_mvp_checkboxes(self):
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        self.assertIn('id="dcUserNavDataCenter"', html)
        self.assertIn('id="dcUserNavManagement"', html)
        self.assertIn('Rezervasyon kontrol', html)
        self.assertIn('data-view="finalRecord"', html)

    def test_ops_report_tabs_hidden_sidebar_owns_page(self):
        """S1: horizontal report tabs hidden; buttons remain for openOpsReportTab."""
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        css = (ROOT / 'styles.css').read_text(encoding='utf-8')
        hidden = html.count(
            'class="history26-tabs work-report26-tabs" '
            'aria-label="Rapor sayfaları (sol menüden seçilir)" hidden>'
        )
        self.assertEqual(hidden, 4)
        for code in ('B', 'K', 'L', 'T'):
            self.assertIn(f'data-report-code="{code}"', html)
        self.assertIn('data-report-tab="money"', html)
        self.assertIn('data-report-tab="material"', html)
        self.assertIn('data-report-tab="given"', html)
        self.assertIn('data-report-tab="consumption"', html)
        self.assertIn('data-report-tab="discovery"', html)
        self.assertNotIn('Rapor sekmesini seçiniz.', html)
        self.assertIn('Sol menüden rapor sayfasını seçiniz.', html)
        self.assertIn('.work-report26 .work-report26-tabs[hidden]', css)
        self.assertIn('.work-report26:has(.work-report26-tabs[hidden])', css)
        menu = (ROOT / 'operations-experience.js').read_text(encoding='utf-8')
        self.assertIn('function openOpsReportTab(view,tab)', menu)
        self.assertIn('[data-report-tab="${tab}"]', menu)

    def test_save_user_responsibilities_nav_flags(self):
        with tempfile.TemporaryDirectory() as td:
            srv = _load_server(Path(td))
            out = srv.save_user_responsibilities({
                'users': {
                    'DOMAIN\\alice': {
                        'login': 'DOMAIN\\alice',
                        'role': 'NORMAL_USER',
                        'navDataCenter': True,
                        'navManagement': False,
                        'primaryProvinces': ['İzmir'],
                    },
                    'DOMAIN\\bob': {
                        'login': 'DOMAIN\\bob',
                        'role': 'ADMIN',
                    },
                }
            }, actor='TEST')
            alice = out['users']['domain\\alice']
            bob = out['users']['domain\\bob']
            self.assertTrue(alice['navDataCenter'])
            self.assertFalse(alice['navManagement'])
            self.assertTrue(bob['navDataCenter'])
            self.assertTrue(bob['navManagement'])


if __name__ == '__main__':
    unittest.main()
