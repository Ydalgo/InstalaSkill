# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.web_handlers."""

from __future__ import annotations

from pathlib import Path

from ati.catalog import load_catalog
from ati.web_handlers import POST_ROUTES, handle_plan, handle_sync


def test_handle_plan_and_sync_contracts(tmp_path: Path) -> None:
    catalog = load_catalog()
    assert "/api/install" in POST_ROUTES
    status, payload = handle_plan(
        catalog,
        {"tool_ids": ["impeccable"], "agent_ids": ["generic"], "install_binaries": False},
        "project",
        tmp_path,
        None,
    )
    assert status == 200
    assert payload["plan"]["tools"] == ["impeccable"]

    sync_status, sync_payload = handle_sync(
        catalog, {"check_remote": False}, "project", tmp_path, None
    )
    assert sync_status == 200
    assert sync_payload["remote_status"] == "skipped"
