# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.installer."""

from __future__ import annotations

from pathlib import Path

from ati.catalog import load_catalog
from ati.installer import apply_install_plan, build_install_plan, uninstall_tools


def test_build_plan_blocks_snyk_without_consent(tmp_path: Path) -> None:
    catalog = load_catalog()
    plan = build_install_plan(
        catalog,
        tool_ids=["snyk-agent-scan", "gitleaks"],
        agent_ids=["opencode", "claude-code"],
        scope="project",
        target_root=tmp_path,
        allow_network_tools=False,
    )
    assert "snyk-agent-scan" in plan.blocked_tools
    assert any(a.action_type == "blocked_consent" for a in plan.actions)
    assert any(a.tool_id == "gitleaks" and a.action_type == "write_canonical" for a in plan.actions)


def test_dry_run_does_not_write_files(tmp_path: Path) -> None:
    catalog = load_catalog()
    plan = build_install_plan(
        catalog,
        tool_ids=["impeccable"],
        agent_ids=["claude-code"],
        scope="project",
        target_root=tmp_path,
    )
    result = apply_install_plan(catalog, plan, dry_run=True)
    assert result["dry_run"] is True
    assert not (tmp_path / ".agents").exists()
    assert not (tmp_path / ".claude").exists()


def test_apply_creates_backup_on_overwrite_and_uninstalls_cleanly(tmp_path: Path) -> None:
    catalog = load_catalog()
    plan = build_install_plan(
        catalog,
        tool_ids=["impeccable"],
        agent_ids=["claude-code"],
        scope="project",
        target_root=tmp_path,
    )
    first = apply_install_plan(catalog, plan, dry_run=False)
    assert len(first["written"]) == 2

    canonical = tmp_path / ".agents/skills/impeccable/SKILL.md"
    canonical.write_text("modificacion temporal", encoding="utf-8")

    second = apply_install_plan(catalog, plan, dry_run=False)
    assert len(second["backups"]) == 1

    removed = uninstall_tools(scope="project", target_root=tmp_path, dry_run=False)
    assert len(removed["removed"]) == 2
    assert not canonical.exists()
    assert not (tmp_path / ".claude/skills/impeccable/SKILL.md").exists()


def test_uninstall_preserves_manually_modified_file(tmp_path: Path) -> None:
    catalog = load_catalog()
    plan = build_install_plan(
        catalog,
        tool_ids=["impeccable"],
        agent_ids=["generic"],
        scope="project",
        target_root=tmp_path,
    )
    apply_install_plan(catalog, plan, dry_run=False)
    canonical = tmp_path / ".agents/skills/impeccable/SKILL.md"
    canonical.write_text("cambio manual del usuario", encoding="utf-8")

    res = uninstall_tools(scope="project", target_root=tmp_path, dry_run=False)
    assert len(res["skipped"]) == 1
    assert canonical.exists()
