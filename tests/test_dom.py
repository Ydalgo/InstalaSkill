# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Prueba de contrato para ati/web_assets/dom.js."""

from __future__ import annotations

from pathlib import Path


def test_dom_js_avoids_inner_html_and_exports_helpers() -> None:
    content = Path("ati/web_assets/dom.js").read_text(encoding="utf-8")
    assert "innerHTML" not in content
    assert "window.IuaDom" in content
    assert "X-ATI-Token" in content
