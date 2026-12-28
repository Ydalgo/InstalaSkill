# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas de contrato para la CLI ati.cli."""

from __future__ import annotations

import json
from pathlib import Path

from ati.cli import main


def test_cli_list_tools_json(capsys) -> None:
    code = main(["--json", "list", "tools"])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    ids = {item["id"] for item in data}
    assert "impeccable" in ids
    assert "snyk-agent-scan" in ids


def test_cli_install_dry_run_and_audit_flow(tmp_path: Path, capsys) -> None:
    code = main(
        [
            "--json",
            "install",
            "--profile",
            "gui-web",
            "--agent",
            "claude-code",
            "--target",
            str(tmp_path),
            "--dry-run",
        ]
    )
    assert code == 0
    dry_out = json.loads(capsys.readouterr().out)
    assert dry_out["dry_run"] is True
    assert not (tmp_path / ".agents").exists()

    code = main(
        [
            "--json",
            "install",
            "--profile",
            "gui-web",
            "--agent",
            "claude-code",
            "--target",
            str(tmp_path),
        ]
    )
    assert code == 0
    capsys.readouterr()

    code = main(["--json", "audit", "--target", str(tmp_path), "--save"])
    assert code == 0
    audit_out = json.loads(capsys.readouterr().out)
    assert audit_out["status"] == "passed"
    assert (tmp_path / ".ati/reports/ati-audit-report.md").is_file()
