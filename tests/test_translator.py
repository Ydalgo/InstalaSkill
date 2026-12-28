# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.translator."""

from __future__ import annotations

from ati.catalog import load_catalog
from ati.translator import adapt_skill_content


def test_adapt_claude_code_skill_to_antigravity_rewrites_paths_and_instructions() -> None:
    catalog = load_catalog()
    raw = (
        "# Skill de ejemplo\n\n"
        "Lee las reglas en CLAUDE.md y guarda recursos en .claude/skills/demo/.\n"
        "Ruta global: ~/.claude/skills/demo/\n"
    )
    result = adapt_skill_content(
        raw,
        source_format="claude-code",
        target_agent=catalog.agents["antigravity"],
    )
    assert "AGENTS.md" in result.content
    assert ".agents/skills/" in result.content
    assert "~/.gemini/config/skills/" in result.content
    assert "Adaptación automática" in result.content
    assert len(result.changes) >= 2


def test_adapt_universal_skill_keeps_content_untouched() -> None:
    catalog = load_catalog()
    raw = "# Skill universal\nContenido normal.\n"
    result = adapt_skill_content(
        raw,
        source_format="universal",
        target_agent=catalog.agents["antigravity"],
    )
    assert result.content == raw
    assert result.changes == ()
