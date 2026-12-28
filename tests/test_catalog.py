# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.catalog."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from ati.catalog import CatalogError, load_catalog


def test_load_default_catalog_contains_expected_tools_agents_and_profiles() -> None:
    catalog = load_catalog()
    assert "impeccable" in catalog.tools
    assert "ui-ux-pro-max" in catalog.tools
    assert "trail-of-bits-skills" in catalog.tools
    assert "playwright-cli" in catalog.tools
    assert "semgrep" in catalog.tools
    assert "trivy" in catalog.tools
    assert "osv-scanner" in catalog.tools
    assert "snyk-agent-scan" in catalog.tools
    assert "gitleaks" in catalog.tools
    assert "axe-core" in catalog.tools
    assert "syft" in catalog.tools
    assert "stryker" in catalog.tools
    assert "ruff" in catalog.tools
    assert "sonarqube" in catalog.tools
    assert "kube-bench" in catalog.tools

    for agent_id in ("opencode", "antigravity", "claude-code", "codex", "generic"):
        assert agent_id in catalog.agents

    for profile_id in (
        "starter",
        "gui-web",
        "guarida",
        "norma",
        "github-token-manager",
        "guarda-tokens",
        "full-core",
    ):
        assert profile_id in catalog.profiles

    snyk = catalog.tools["snyk-agent-scan"]
    assert snyk.offline is False
    assert snyk.requires_consent is True
    assert snyk.privacy_warning


def test_resolve_tool_ids_deduplicates_across_profile_module_and_tool() -> None:
    catalog = load_catalog()
    resolved = catalog.resolve_tool_ids(
        profile_id="gui-web",
        modules=["design"],
        tool_ids=["axe-core", "gitleaks"],
    )
    assert len(resolved) == len(set(resolved))
    assert "impeccable" in resolved
    assert "gitleaks" in resolved


def test_resolve_unknown_profile_raises_catalog_error() -> None:
    catalog = load_catalog()
    with pytest.raises(CatalogError, match="Perfil desconocido"):
        catalog.resolve_tool_ids(profile_id="no-existe")


def test_profile_with_unknown_tool_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "tools.json").write_text(json.dumps({"tools": [{"id": "a"}]}), encoding="utf-8")
    (tmp_path / "agents.json").write_text(
        json.dumps({"agents": [{"id": "generic"}]}), encoding="utf-8"
    )
    (tmp_path / "profiles.json").write_text(
        json.dumps({"profiles": [{"id": "bad", "tools": ["missing-tool"]}]}),
        encoding="utf-8",
    )
    with pytest.raises(CatalogError, match="herramientas inexistentes"):
        load_catalog(tmp_path)


def test_ydalgo_suite_apps_are_featured_with_tutorials() -> None:
    catalog = load_catalog()
    expected = {
        "ydalgo-antifugas",
        "ydalgo-guarda-tokens",
        "ydalgo-norma",
        "ydalgo-github-token-manager",
        "ydalgo-guarida",
        "ydalgo-open-ocreader",
        "ydalgo-optimizerso",
        "ydalgo-ncl",
        "ydalgo-koboldcpp-ide",
    }
    assert "ydalgo-suite" in catalog.profiles
    assert expected.issubset(set(catalog.profiles["ydalgo-suite"].tools))
    for tid in expected:
        tool = catalog.tools[tid]
        assert tool.featured is True
        assert tool.module == "ydalgo"
        assert tool.source_url.startswith("https://github.com/Ydalgo/")
        assert len(tool.tutorial_steps) >= 2
