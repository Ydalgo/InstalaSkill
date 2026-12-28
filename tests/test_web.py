# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas de contrato e integración para el servidor web local ati.web."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

from ati.catalog import load_catalog
from ati.web import create_server

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _get_text(url: str) -> tuple[int, str]:
    with _OPENER.open(url, timeout=15) as resp:
        return resp.status, resp.read().decode("utf-8")


def _post_json(url: str, payload: dict, nonce: str | None = None) -> tuple[int, dict]:
    headers = {"Content-Type": "application/json"}
    if nonce is not None:
        headers["X-ATI-Token"] = nonce
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with _OPENER.open(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_web_server_serves_ui_state_protects_post_and_installs(tmp_path: Path) -> None:
    catalog = load_catalog()
    server, base_url, nonce = create_server(
        catalog, target_root=tmp_path, port=0, home=tmp_path / "home"
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        status_html, html = _get_text(f"{base_url}/")
        assert status_html == 200
        assert nonce in html
        assert "InstalaSkill (iua)" in html

        status_state, state_text = _get_text(f"{base_url}/api/state")
        state = json.loads(state_text)
        assert status_state == 200
        ids = {t["id"] for t in state["tools"]}
        assert "impeccable" in ids
        assert "snyk-agent-scan" in ids
        snyk = next(t for t in state["tools"] if t["id"] == "snyk-agent-scan")
        assert snyk["source_url"].startswith("https://")
        assert len(snyk["post_install_guide"]) >= 1

        # POST sin token debe devolver 403.
        status_no_tok, _ = _post_json(
            f"{base_url}/api/plan",
            {"tool_ids": ["impeccable"], "agent_ids": ["generic"]},
            nonce=None,
        )
        assert status_no_tok == 403

        # Plan con token válido funciona.
        status_plan, plan_data = _post_json(
            f"{base_url}/api/plan",
            {
                "tool_ids": ["impeccable", "snyk-agent-scan"],
                "agent_ids": ["claude-code"],
                "scope": "project",
                "target": str(tmp_path),
                "allow_network_tools": False,
                "install_binaries": False,
            },
            nonce=nonce,
        )
        assert status_plan == 200
        assert "snyk-agent-scan" in plan_data["plan"]["blocked_tools"]

        # Instalación real de skill declarativa genera manifiesto y auditoría passed.
        status_inst, inst_data = _post_json(
            f"{base_url}/api/install",
            {
                "tool_ids": ["impeccable"],
                "agent_ids": ["claude-code"],
                "scope": "project",
                "target": str(tmp_path),
                "install_binaries": False,
            },
            nonce=nonce,
        )
        assert status_inst == 200
        assert inst_data["audit"]["status"] == "passed"
        assert (tmp_path / ".agents/skills/impeccable/SKILL.md").is_file()
        assert (tmp_path / ".claude/skills/impeccable/SKILL.md").is_file()
        assert Path(inst_data["report_md"]).is_file()
    finally:
        server.shutdown()
        server.server_close()
