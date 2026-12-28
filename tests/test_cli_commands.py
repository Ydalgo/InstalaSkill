# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas de contrato para ati.cli_commands."""

from __future__ import annotations

import argparse
import json

from ati.catalog import load_catalog
from ati.cli_commands import DISPATCH_TABLE, cmd_sources


def test_dispatch_table_contains_core_commands() -> None:
    for name in (
        "list",
        "detect",
        "install",
        "update",
        "uninstall",
        "audit",
        "wizard",
        "web",
        "sync",
        "sources",
    ):
        assert name in DISPATCH_TABLE


def test_cmd_sources_outputs_official_repo(capsys) -> None:
    catalog = load_catalog()
    args = argparse.Namespace(json=True)
    assert cmd_sources(catalog, args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["official_repo"] == "https://github.com/Ydalgo/InstalaSkill"
