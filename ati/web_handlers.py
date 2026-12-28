# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Manejadores de rutas API para la interfaz web local de iua."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from pathlib import Path
from typing import Any

from ati.auditor import audit_installation, write_audit_report
from ati.catalog import Catalog
from ati.detector import detect_agents, probe_tool_cli
from ati.executor import (
    choose_install_command,
    detect_package_managers,
    execute_binary_install,
)
from ati.guides import build_post_install_guide
from ati.installer import apply_install_plan, build_install_plan, state_dir_for, uninstall_tools
from ati.matrix import build_agent_matrix
from ati.runner import launch_step_in_console
from ati.sync import check_catalog_updates, load_trusted_sources
from ati.updater import (
    apply_self_update,
    check_self_update,
    check_tools_updates,
    run_unattended_updates,
)


def _serialize_tool(
    tool: Any,
    probe: Any,
    managers: dict[str, str],
    coverage: dict[str, Any],
) -> dict[str, Any]:
    selected_mgr, selected_cmd = choose_install_command(tool, managers)
    return {
        "id": tool.id,
        "name": tool.name,
        "module": tool.module,
        "kind": tool.kind,
        "priority": tool.priority,
        "pinned_version": tool.pinned_version,
        "description": tool.description,
        "source_url": tool.source_url,
        "offline": tool.offline,
        "requires_consent": tool.requires_consent,
        "privacy_warning": tool.privacy_warning,
        "maintenance_note": tool.maintenance_note,
        "supported_agents": list(tool.supported_agents),
        "context_impact": tool.context_impact,
        "verify_command": list(tool.verify_command) if tool.verify_command else None,
        "install_commands": dict(tool.install_commands),
        "tags": list(tool.tags),
        "rating": tool.rating,
        "rating_label": tool.rating_label,
        "license": tool.license,
        "license_note": tool.license_note,
        "tips": list(tool.tips),
        "usage_examples": list(tool.usage_examples),
        "external_deps": list(tool.external_deps),
        "origin_format": tool.origin_format,
        "vibecoding_integration": tool.vibecoding_integration,
        "featured": tool.featured,
        "tutorial_steps": [dict(step) for step in tool.tutorial_steps],
        "installed_binary": probe.available,
        "binary_version": probe.version_output,
        "selected_manager": selected_mgr,
        "selected_command": selected_cmd,
        "agent_coverage": coverage,
        "post_install_guide": build_post_install_guide(tool),
    }


def build_state_payload(
    catalog: Catalog, target_root: Path, *, scope: str = "project", home: Path | None = None
) -> dict[str, Any]:
    detected = detect_agents(catalog, home=home, project_root=target_root)
    matrix = build_agent_matrix(catalog, target_root=target_root, home=home, detected=detected)
    managers = detect_package_managers()
    tool_list = list(catalog.tools.values())
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(tool_list)))) as pool:
        probes = list(pool.map(probe_tool_cli, tool_list))
    tools_payload = [
        _serialize_tool(t, p, managers, matrix["by_tool"][t.id])
        for t, p in zip(tool_list, probes, strict=True)
    ]
    agents_payload = [
        {
            **catalog.agents[d.agent_id].to_dict(),
            "installed": d.installed,
            "reasons": list(d.reasons),
        }
        for d in detected
    ] + [
        {
            **catalog.agents["generic"].to_dict(),
            "installed": True,
            "reasons": ["Estándar .agents/skills/"],
        }
    ]
    audit = audit_installation(catalog, scope=scope, target_root=target_root, home=home)
    official_repo, sources = load_trusted_sources(catalog.catalog_dir)
    return {
        "official_repo": official_repo,
        "trusted_sources": [s.to_dict() for s in sources],
        "default_target": str(target_root),
        "scope": scope,
        "modules": catalog.list_modules(),
        "package_managers": sorted(managers.keys()),
        "coverage_summary": matrix["summary"],
        "agents": agents_payload,
        "profiles": [p.to_dict() for p in catalog.profiles.values()],
        "tools": tools_payload,
        "audit": audit.to_dict(),
    }


def handle_plan(
    catalog: Catalog, body: dict[str, Any], scope: str, target: Path, home: Path | None
) -> tuple[int, dict[str, Any]]:
    tool_ids = [str(t) for t in body.get("tool_ids", [])]
    agent_ids = [str(a) for a in body.get("agent_ids", [])] or ["generic"]
    try:
        plan = build_install_plan(
            catalog,
            tool_ids=tool_ids,
            agent_ids=agent_ids,
            scope=scope,
            target_root=target,
            home=home,
            allow_network_tools=bool(body.get("allow_network_tools", False)),
        )
    except ValueError as exc:
        return HTTPStatus.BAD_REQUEST, {"error": str(exc)}
    install_binaries = bool(body.get("install_binaries", True))
    previews = (
        [
            execute_binary_install(catalog.tools[tid], dry_run=True).to_dict()
            for tid in tool_ids
            if tid in catalog.tools and tid not in plan.blocked_tools
        ]
        if install_binaries
        else []
    )
    return HTTPStatus.OK, {"plan": plan.to_dict(), "binary_previews": previews}


def handle_install(
    catalog: Catalog, body: dict[str, Any], scope: str, target: Path, home: Path | None
) -> tuple[int, dict[str, Any]]:
    tool_ids = [str(t) for t in body.get("tool_ids", [])]
    if not tool_ids:
        return HTTPStatus.BAD_REQUEST, {
            "error": "Selecciona al menos una herramienta antes de instalar."
        }
    agent_ids = [str(a) for a in body.get("agent_ids", [])] or ["generic"]
    try:
        plan = build_install_plan(
            catalog,
            tool_ids=tool_ids,
            agent_ids=agent_ids,
            scope=scope,
            target_root=target,
            home=home,
            allow_network_tools=bool(body.get("allow_network_tools", False)),
        )
    except ValueError as exc:
        return HTTPStatus.BAD_REQUEST, {"error": str(exc)}
    apply_result = apply_install_plan(catalog, plan, dry_run=False, home=home)
    install_binaries = bool(body.get("install_binaries", True))
    managers = detect_package_managers()
    binary_results = (
        [
            execute_binary_install(
                catalog.tools[tid], available_managers=managers, dry_run=False
            ).to_dict()
            for tid in tool_ids
            if tid in catalog.tools and tid not in plan.blocked_tools
        ]
        if install_binaries
        else []
    )
    audit = audit_installation(
        catalog, scope=scope, target_root=target, home=home, check_binaries=install_binaries
    )
    json_path, md_path = write_audit_report(
        audit, state_dir_for(scope, target, home=home) / "reports"
    )
    guides = {
        tid: build_post_install_guide(catalog.tools[tid])
        for tid in tool_ids
        if tid in catalog.tools and tid not in plan.blocked_tools
    }
    return HTTPStatus.OK, {
        "apply": apply_result,
        "binary_results": binary_results,
        "audit": audit.to_dict(),
        "report_json": str(json_path),
        "report_md": str(md_path),
        "post_install_guides": guides,
    }


def handle_audit(
    catalog: Catalog, body: dict[str, Any], scope: str, target: Path, home: Path | None
) -> tuple[int, dict[str, Any]]:
    audit = audit_installation(
        catalog,
        scope=scope,
        target_root=target,
        home=home,
        check_binaries=bool(body.get("check_binaries", True)),
    )
    json_path, md_path = write_audit_report(
        audit, state_dir_for(scope, target, home=home) / "reports"
    )
    return HTTPStatus.OK, {
        "audit": audit.to_dict(),
        "report_json": str(json_path),
        "report_md": str(md_path),
    }


def handle_sync(
    catalog: Catalog, body: dict[str, Any], scope: str, target: Path, home: Path | None
) -> tuple[int, dict[str, Any]]:
    report = check_catalog_updates(
        catalog,
        scope=scope,
        target_root=target,
        home=home,
        check_remote=bool(body.get("check_remote", True)),
    )
    return HTTPStatus.OK, report


def handle_uninstall(
    _catalog: Catalog, body: dict[str, Any], scope: str, target: Path, home: Path | None
) -> tuple[int, dict[str, Any]]:
    tool_ids = [str(t) for t in body.get("tool_ids", [])] or None
    result = uninstall_tools(
        scope=scope,
        target_root=target,
        home=home,
        tool_ids=tool_ids,
        dry_run=bool(body.get("dry_run", False)),
    )
    return HTTPStatus.OK, result


def handle_updates_check(
    catalog: Catalog, body: dict[str, Any], scope: str, target: Path, home: Path | None
) -> tuple[int, dict[str, Any]]:
    self_info = check_self_update(fetch=bool(body.get("fetch", True)))
    tools_info = check_tools_updates(catalog, scope=scope, target_root=target, home=home)
    return HTTPStatus.OK, {"self": self_info, "tools": tools_info}


def handle_updates_self(
    _catalog: Catalog, _body: dict[str, Any], _scope: str, _target: Path, _home: Path | None
) -> tuple[int, dict[str, Any]]:
    return HTTPStatus.OK, apply_self_update()


def handle_updates_all(
    catalog: Catalog, body: dict[str, Any], scope: str, target: Path, home: Path | None
) -> tuple[int, dict[str, Any]]:
    agent_ids = [str(a) for a in body.get("agent_ids", [])] or ["generic"]
    result = run_unattended_updates(
        catalog,
        scope=scope,
        target_root=target,
        agent_ids=agent_ids,
        home=home,
        allow_network_tools=bool(body.get("allow_network_tools", False)),
    )
    return HTTPStatus.OK, result


def handle_run_step(
    catalog: Catalog, body: dict[str, Any], _scope: str, target: Path, _home: Path | None
) -> tuple[int, dict[str, Any]]:
    return launch_step_in_console(
        catalog,
        tool_id=str(body.get("tool_id", "")).strip(),
        command=str(body.get("command", "")),
        target_root=target,
        elevated=bool(body.get("elevated", False)),
    )


POST_ROUTES = {
    "/api/plan": handle_plan,
    "/api/install": handle_install,
    "/api/audit": handle_audit,
    "/api/sync": handle_sync,
    "/api/uninstall": handle_uninstall,
    "/api/run-step": handle_run_step,
    "/api/updates/check": handle_updates_check,
    "/api/updates/self": handle_updates_self,
    "/api/updates/all": handle_updates_all,
}
