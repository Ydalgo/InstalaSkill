# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.adapters."""

from __future__ import annotations

from pathlib import Path

from ati.adapters import render_skill_markdown, resolve_agent_skills_dir, resolve_canonical_dir
from ati.catalog import load_catalog


def test_resolve_canonical_and_agent_dirs(tmp_path: Path) -> None:
    catalog = load_catalog()
    home = tmp_path / "home"
    assert resolve_canonical_dir(catalog, "project", tmp_path) == tmp_path / ".agents/skills"
    assert resolve_canonical_dir(catalog, "global", tmp_path, home=home) == home / ".agents/skills"

    claude = catalog.agents["claude-code"]
    assert resolve_agent_skills_dir(claude, "project", tmp_path) == tmp_path / ".claude/skills"
    assert (
        resolve_agent_skills_dir(claude, "global", tmp_path, home=home) == home / ".claude/skills"
    )


def test_render_skill_markdown_includes_privacy_warning_for_snyk() -> None:
    catalog = load_catalog()
    md = render_skill_markdown(
        catalog.tools["snyk-agent-scan"],
        canonical_ref=".agents/skills/snyk-agent-scan/SKILL.md",
        agent_id="claude-code",
    )
    assert "iua_offline: false" in md
    assert "Privacidad" in md
    assert "Regla de evidencia" in md
    assert "claude-code" in md
    assert "Licencia:" in md
    assert "Valoración:" in md
