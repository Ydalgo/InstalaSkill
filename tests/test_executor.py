# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.executor."""

from __future__ import annotations

import subprocess

from ati.catalog import load_catalog
from ati.executor import (
    build_post_install_guide,
    choose_install_command,
    execute_binary_install,
)
from ati.models import ToolProbeResult


def test_choose_install_command_respects_windows_priority() -> None:
    catalog = load_catalog()
    trivy = catalog.tools["trivy"]
    mgr, cmd = choose_install_command(
        trivy,
        {"choco": "C:/choco", "winget": "C:/winget"},
        is_windows=True,
    )
    assert mgr == "winget"
    assert cmd is not None and "AquaSecurity.Trivy" in cmd


def test_execute_binary_install_skips_skill_only_tools() -> None:
    catalog = load_catalog()
    res = execute_binary_install(catalog.tools["impeccable"])
    assert res.status == "skipped"


def test_execute_binary_install_reports_already_installed() -> None:
    catalog = load_catalog()
    ruff = catalog.tools["ruff"]
    res = execute_binary_install(
        ruff,
        probe_fn=lambda _t: ToolProbeResult("ruff", True, "ruff 0.9.9", "/bin/ruff"),
    )
    assert res.status == "already_installed"
    assert res.version_after == "ruff 0.9.9"


def test_execute_binary_install_dry_run_and_real_success() -> None:
    catalog = load_catalog()
    ruff = catalog.tools["ruff"]
    dry = execute_binary_install(
        ruff,
        available_managers={"pip": "/bin/python"},
        dry_run=True,
        probe_fn=lambda _t: ToolProbeResult("ruff", False, None, None, "missing"),
    )
    assert dry.status == "dry_run"
    assert dry.manager == "pip"

    calls = {"probe": 0}

    def fake_probe(_t):
        calls["probe"] += 1
        if calls["probe"] == 1:
            return ToolProbeResult("ruff", False, None, None, "missing")
        return ToolProbeResult("ruff", True, "ruff 0.9.9", "/bin/ruff")

    def fake_run(argv, **_kwargs):
        return subprocess.CompletedProcess(
            argv, 0, stdout="Successfully installed ruff\n", stderr=""
        )

    res = execute_binary_install(
        ruff,
        available_managers={"pip": "/bin/python"},
        dry_run=False,
        probe_fn=fake_probe,
        run_fn=fake_run,
    )
    assert res.status == "installed"
    assert res.exit_code == 0
    assert res.version_after == "ruff 0.9.9"


def test_post_install_guide_contains_actionable_steps() -> None:
    catalog = load_catalog()
    pw_steps = build_post_install_guide(catalog.tools["playwright-cli"])
    assert any("playwright install chromium" in step["command"] for step in pw_steps)
    snyk_steps = build_post_install_guide(catalog.tools["snyk-agent-scan"])
    assert any("SNYK_TOKEN" in step["command"] for step in snyk_steps)
