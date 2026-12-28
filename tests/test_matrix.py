# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.matrix."""

from __future__ import annotations

from pathlib import Path

from ati.catalog import load_catalog
from ati.matrix import build_agent_matrix, format_matrix_text
from ati.models import DetectedAgent


def test_matrix_detects_partial_installation_across_agents(tmp_path: Path) -> None:
    catalog = load_catalog()
    home = tmp_path / "home"
    # Instala impeccable solo en claude-code (proyecto), dejando opencode pendiente.
    claude_skill = tmp_path / ".claude/skills/impeccable/SKILL.md"
    claude_skill.parent.mkdir(parents=True)
    claude_skill.write_text("# Impeccable\n", encoding="utf-8")

    # Instala norma dentro de la estructura de plugin global de antigravity.
    ag_plugin_skill = home / ".gemini/config/plugins/norma/skills/norma/SKILL.md"
    ag_plugin_skill.parent.mkdir(parents=True)
    ag_plugin_skill.write_text("# NORMA\n", encoding="utf-8")

    detected = [
        DetectedAgent("claude-code", "Claude Code", True, ()),
        DetectedAgent("opencode", "OpenCode", True, ()),
        DetectedAgent("antigravity", "Antigravity", True, ()),
        DetectedAgent("codex", "Codex", False, ()),
    ]
    matrix = build_agent_matrix(catalog, target_root=tmp_path, home=home, detected=detected)

    imp = matrix["by_tool"]["impeccable"]
    assert imp["status"] == "partial"
    assert "claude-code" in imp["installed_in"]
    assert "opencode" in imp["pending_in"]
    assert "antigravity" in imp["pending_in"]
    assert imp["by_agent"]["claude-code"]["scope"] == "project"

    norma = matrix["by_tool"]["ydalgo-norma"]
    assert norma["status"] == "partial"
    assert "antigravity" in norma["installed_in"]
    assert norma["by_agent"]["antigravity"]["scope"] == "global"

    text = format_matrix_text(catalog, matrix)
    assert "parciales" in text
    assert "impeccable" in text
