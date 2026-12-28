# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.sync."""

from __future__ import annotations

from pathlib import Path

from ati.catalog import load_catalog
from ati.installer import apply_install_plan, build_install_plan
from ati.sync import check_catalog_updates, load_trusted_sources, verify_installed_hashes


def test_load_trusted_sources_contains_official_instalaskill_repo() -> None:
    official_repo, sources = load_trusted_sources()
    assert official_repo == "https://github.com/Ydalgo/InstalaSkill"
    assert any(s.url == "https://github.com/Ydalgo/InstalaSkill" for s in sources)
    assert any(s.id == "trailofbits-skills" for s in sources)


def test_verify_installed_hashes_detects_match_and_change(tmp_path: Path) -> None:
    catalog = load_catalog()
    plan = build_install_plan(
        catalog,
        tool_ids=["impeccable"],
        agent_ids=["generic"],
        scope="project",
        target_root=tmp_path,
    )
    apply_install_plan(catalog, plan, dry_run=False)

    ok_checks = verify_installed_hashes(catalog, scope="project", target_root=tmp_path)
    assert len(ok_checks) == 1
    assert ok_checks[0]["hash_status"] == "match"

    skill_file = tmp_path / ".agents/skills/impeccable/SKILL.md"
    skill_file.write_text("modificado localmente", encoding="utf-8")
    changed_checks = verify_installed_hashes(catalog, scope="project", target_root=tmp_path)
    assert changed_checks[0]["hash_status"] == "hash_changed"


def test_check_catalog_updates_detects_remote_updates_and_offline_fallback(tmp_path: Path) -> None:
    catalog = load_catalog()

    def fake_fetch(_url: str):
        return {
            "version": "1.2.0",
            "tools": [
                {"id": "impeccable", "pinned_version": "1.1.0"},
                {"id": "nueva-skill-vibecoding", "pinned_version": "1.0.0"},
            ],
        }

    report = check_catalog_updates(
        catalog,
        scope="project",
        target_root=tmp_path,
        fetch_fn=fake_fetch,
        check_remote=True,
    )
    assert report["remote_status"] == "updates_available"
    assert "nueva-skill-vibecoding" in report["remote_new_tools"]
    assert "impeccable" in report["remote_updated_tools"]

    def failing_fetch(_url: str):
        raise OSError("sin red")

    offline_report = check_catalog_updates(
        catalog,
        scope="project",
        target_root=tmp_path,
        fetch_fn=failing_fetch,
        check_remote=True,
    )
    assert offline_report["remote_status"] == "offline"
    assert len(offline_report["remote_errors"]) >= 1
