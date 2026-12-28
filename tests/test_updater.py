# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.updater."""

from __future__ import annotations

import subprocess
from pathlib import Path

from ati.catalog import load_catalog
from ati.installer import apply_install_plan, build_install_plan
from ati.models import ToolProbeResult
from ati.updater import (
    apply_self_update,
    check_self_update,
    check_tools_updates,
    run_unattended_updates,
)


def _fake_git(responses: dict[tuple[str, ...], tuple[int, str, str]]):
    def _runner(argv, **_kwargs):
        key = tuple(argv[1:])
        code, out, err = responses.get(key, (0, "", ""))
        return subprocess.CompletedProcess(argv, code, stdout=out, stderr=err)

    return _runner


def test_check_and_apply_self_update_fast_forward(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    responses = {
        ("rev-parse", "--short", "HEAD"): (0, "aaa1111\n", ""),
        ("status", "--porcelain"): (0, "", ""),
        ("fetch", "--quiet", "origin", "main"): (0, "", ""),
        ("rev-parse", "--short", "origin/main"): (0, "bbb2222\n", ""),
        ("rev-list", "--count", "HEAD..origin/main"): (0, "2\n", ""),
        ("pull", "--ff-only", "origin", "main"): (0, "Updating aaa1111..bbb2222\n", ""),
    }
    check = check_self_update(repo_root=tmp_path, run_fn=_fake_git(responses))
    assert check["status"] == "update_available"
    assert check["commits_behind"] == 2

    applied = apply_self_update(repo_root=tmp_path, run_fn=_fake_git(responses))
    assert applied["updated"] is True
    assert applied["status"] == "updated"


def test_apply_self_update_blocks_on_dirty_tree(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    responses = {
        ("rev-parse", "--short", "HEAD"): (0, "aaa1111\n", ""),
        ("status", "--porcelain"): (0, " M README.md\n", ""),
        ("fetch", "--quiet", "origin", "main"): (0, "", ""),
        ("rev-parse", "--short", "origin/main"): (0, "bbb2222\n", ""),
        ("rev-list", "--count", "HEAD..origin/main"): (0, "1\n", ""),
    }
    applied = apply_self_update(repo_root=tmp_path, run_fn=_fake_git(responses))
    assert applied["updated"] is False
    assert applied["status"] == "dirty_working_tree"


def test_check_tools_updates_detects_older_binary_version(tmp_path: Path) -> None:
    catalog = load_catalog()

    def fake_probe(tool):
        if tool.id == "ruff":
            return ToolProbeResult("ruff", True, "ruff 0.5.0", "/bin/ruff")
        return ToolProbeResult(tool.id, False, None, None, "missing")

    res = check_tools_updates(catalog, scope="project", target_root=tmp_path, probe_fn=fake_probe)
    assert "ruff" in res["outdated_ids"]
    ruff_item = next(i for i in res["items"] if i["tool_id"] == "ruff")
    assert ruff_item["status"] == "update_available"


def test_run_unattended_updates_reconciles_outdated_skill(tmp_path: Path) -> None:
    catalog = load_catalog()
    plan = build_install_plan(
        catalog,
        tool_ids=["impeccable"],
        agent_ids=["generic"],
        scope="project",
        target_root=tmp_path,
    )
    apply_install_plan(catalog, plan, dry_run=False)
    manifest_path = tmp_path / ".ati/ati-manifest.json"
    text = manifest_path.read_text(encoding="utf-8").replace(
        '"version": "1.0.0"', '"version": "0.9.0"'
    )
    manifest_path.write_text(text, encoding="utf-8")

    res = run_unattended_updates(
        catalog,
        scope="project",
        target_root=tmp_path,
        agent_ids=["generic"],
        probe_fn=lambda t: ToolProbeResult(t.id, False, None, None, "missing"),
    )
    assert res["updated_count"] == 1
    assert "impeccable" in res["outdated_ids"]
    assert res["audit"]["status"] == "passed"
