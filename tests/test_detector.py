# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.detector."""

from __future__ import annotations

import subprocess
from pathlib import Path

from ati.catalog import load_catalog
from ati.detector import detect_agents, expand_candidate_path, probe_tool_cli


def test_expand_candidate_path_handles_home_and_relative(tmp_path: Path) -> None:
    home = tmp_path / "home"
    assert expand_candidate_path("~/.claude", home=home) == home / ".claude"
    assert expand_candidate_path(".agents/skills", base=tmp_path) == tmp_path / ".agents/skills"


def test_detect_agents_uses_cli_and_paths(tmp_path: Path) -> None:
    catalog = load_catalog()
    fake_home = tmp_path / "home"
    (fake_home / ".claude").mkdir(parents=True)

    detected = detect_agents(
        catalog,
        home=fake_home,
        project_root=tmp_path,
        which_fn=lambda cmd: f"/bin/{cmd}" if cmd == "opencode" else None,
    )
    by_id = {d.agent_id: d for d in detected}
    assert by_id["opencode"].installed is True
    assert by_id["claude-code"].installed is True
    assert by_id["antigravity"].installed is False
    assert by_id["codex"].installed is False


def test_probe_tool_cli_reports_real_version_output() -> None:
    catalog = load_catalog()
    ruff = catalog.tools["ruff"]

    def fake_run(cmd, **_kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout="ruff 0.9.9\n", stderr="")

    result = probe_tool_cli(
        ruff,
        which_fn=lambda exe: f"/usr/bin/{exe}",
        run_fn=fake_run,
    )
    assert result.available is True
    assert result.version_output == "ruff 0.9.9"


def test_probe_tool_cli_handles_missing_executable() -> None:
    catalog = load_catalog()
    trivy = catalog.tools["trivy"]
    result = probe_tool_cli(trivy, which_fn=lambda _exe: None)
    assert result.available is False
    assert result.error is not None
