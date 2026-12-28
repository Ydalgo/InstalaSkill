# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.wizard."""

from __future__ import annotations

from pathlib import Path

from ati.catalog import load_catalog
from ati.wizard import run_wizard


def test_wizard_installs_starter_profile_with_defaults(tmp_path: Path) -> None:
    catalog = load_catalog()
    answers = iter(["", "1", "1", "s"])
    output: list[str] = []

    res = run_wizard(
        catalog,
        target_root=tmp_path,
        home=tmp_path / "empty_home",
        input_fn=lambda _prompt: next(answers),
        output_fn=output.append,
    )
    assert res["cancelled"] is False
    assert res["audit_status"] == "passed"
    assert Path(res["report_md"]).is_file()
    assert any("Vista previa" in line for line in output)


def test_wizard_can_cancel_without_modifying_disk(tmp_path: Path) -> None:
    catalog = load_catalog()
    answers = iter(["", "1", "1", "n"])
    res = run_wizard(
        catalog,
        target_root=tmp_path,
        home=tmp_path / "empty_home",
        input_fn=lambda _prompt: next(answers),
        output_fn=lambda _msg: None,
    )
    assert res["cancelled"] is True
    assert not (tmp_path / ".agents").exists()
