# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.guides."""

from __future__ import annotations

from ati.catalog import load_catalog
from ati.guides import build_post_install_guide


def test_build_post_install_guide_returns_verify_and_specific_steps() -> None:
    catalog = load_catalog()
    steps = build_post_install_guide(catalog.tools["playwright-cli"])
    assert len(steps) == 2
    assert "playwright --version" in steps[0]["command"]
    assert "playwright install chromium" in steps[1]["command"]
