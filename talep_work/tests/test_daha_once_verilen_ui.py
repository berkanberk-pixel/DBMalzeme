# -*- coding: utf-8 -*-
"""DTK-45: Kontrol/Getir ekranında Daha önce verilen MB51 (F-010) ile dolmalı."""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'Talep Kontrol'


class DahaOnceVerilenUiWiringTests(unittest.TestCase):
    def test_getir_calls_mb51_discovery_projection(self):
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('async function ensureMb51DiscoveryProjection', js)
        self.assertIn('ensureMb51DiscoveryProjection(ctx,{soft:true})', js)
        # Soft Getir yolu: commitment + capacity (aynı F-010 discoveryGiven).
        helper = js.split('async function ensureMb51DiscoveryProjection', 1)[1].split(
            'function commitmentDecisionReady', 1
        )[0]
        self.assertIn('ensureCommitmentContext', helper)
        self.assertIn('refreshCapacityProjection', helper)
        self.assertIn('soft', helper)
        # Rezervasyon Getir + manuel workspace açılışında çağrılır; Tesis auto-write yok.
        render_res = js.split('async function renderReservation', 1)[1].split(
            'async function renderManualWorkspace', 1
        )[0]
        self.assertIn('ensureMb51DiscoveryProjection', render_res)
        render_manual = js.split('async function renderManualWorkspace', 1)[1].split(
            'function updateWorkspaceLabels', 1
        )[0]
        self.assertIn('ensureMb51DiscoveryProjection', render_manual)
        self.assertNotIn('tesis auto', helper.lower())
        self.assertNotIn('autoWrite', helper)

    def test_build_context_still_maps_discovery_given(self):
        js = (ROOT / 'app.js').read_text(encoding='utf-8')
        self.assertIn('if(pm.discoveryGiven!=null)next.given=num(pm.discoveryGiven)', js)
        self.assertIn("'/api/capacity-projection'", js)


if __name__ == '__main__':
    unittest.main()
