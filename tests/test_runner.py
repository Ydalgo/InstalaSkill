# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.runner."""

from __future__ import annotations

from pathlib import Path

from ati.catalog import load_catalog
from ati.runner import command_requires_admin, launch_step_in_console


def test_runner_blocks_arbitrary_command(tmp_path: Path) -> None:
    catalog = load_catalog()
    status, data = launch_step_in_console(
        catalog,
        tool_id="ruff",
        command="whoami && calc.exe",
        target_root=tmp_path,
        is_windows=True,
    )
    assert status == 403
    assert data["status"] == "blocked"


def test_runner_requests_elevation_for_admin_commands(tmp_path: Path) -> None:
    catalog = load_catalog()
    cmd = "winget install --id Gitleaks.Gitleaks -e"
    assert command_requires_admin(cmd) is True
    status, data = launch_step_in_console(
        catalog,
        tool_id="gitleaks",
        command=cmd,
        target_root=tmp_path,
        elevated=False,
        is_windows=True,
    )
    assert status == 200
    assert data["status"] == "needs_elevation"
    assert data["requires_admin"] is True


def test_runner_launches_console_for_allowlisted_command(tmp_path: Path) -> None:
    catalog = load_catalog()
    captured: list[list[str]] = []

    def fake_popen(argv):
        captured.append(argv)

    status, data = launch_step_in_console(
        catalog,
        tool_id="playwright-cli",
        command="playwright install chromium",
        target_root=tmp_path,
        elevated=False,
        is_windows=True,
        which_fn=lambda exe: f"C:/bin/{exe}.exe" if exe == "pwsh" else None,
        popen_fn=fake_popen,
    )
    assert status == 200
    assert data["status"] == "launched"
    assert len(captured) == 1
    assert "-EncodedCommand" in captured[0][3]
