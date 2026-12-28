# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.auditor."""

from __future__ import annotations

from pathlib import Path

from ati.auditor import (
    audit_installation,
    evaluate_audit_status,
    render_report_markdown,
    write_audit_report,
)
from ati.catalog import load_catalog
from ati.installer import apply_install_plan, build_install_plan


def test_audit_never_passes_without_evidence() -> None:
    assert evaluate_audit_status([], []) == "unverified"


def test_audit_without_manifest_is_unverified(tmp_path: Path) -> None:
    catalog = load_catalog()
    report = audit_installation(catalog, scope="project", target_root=tmp_path)
    assert report.status == "unverified"


def test_audit_passes_with_verified_hashes_and_fails_when_tampered(tmp_path: Path) -> None:
    catalog = load_catalog()
    plan = build_install_plan(
        catalog,
        tool_ids=["impeccable", "gitleaks"],
        agent_ids=["claude-code"],
        scope="project",
        target_root=tmp_path,
    )
    apply_install_plan(catalog, plan, dry_run=False)

    ok_report = audit_installation(catalog, scope="project", target_root=tmp_path)
    assert ok_report.status == "passed"
    assert ok_report.summary["ok"] > 0

    json_path, md_path = write_audit_report(ok_report, tmp_path / ".ati/reports")
    assert json_path.is_file()
    assert md_path.is_file()
    assert "`passed`" in render_report_markdown(ok_report)

    target = tmp_path / ".agents/skills/gitleaks/SKILL.md"
    target.write_text("tampered", encoding="utf-8")

    bad_report = audit_installation(catalog, scope="project", target_root=tmp_path)
    assert bad_report.status == "failed"
    assert any(f.code == "HASH_MISMATCH" for f in bad_report.findings)
