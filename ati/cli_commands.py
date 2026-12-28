# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Manejadores de subcomandos CLI para iua (InstalaSkill)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ati.auditor import audit_installation, render_report_markdown, write_audit_report
from ati.catalog import Catalog, CatalogError
from ati.detector import detect_agents
from ati.installer import (
    apply_install_plan,
    build_install_plan,
    load_manifest,
    state_dir_for,
    uninstall_tools,
)
from ati.matrix import build_agent_matrix, format_matrix_text
from ati.sync import check_catalog_updates, load_trusted_sources
from ati.updater import (
    apply_self_update,
    check_self_update,
    check_tools_updates,
    run_unattended_updates,
)
from ati.web import serve_web_ui
from ati.wizard import run_wizard


def emit_output(payload: Any, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    if isinstance(payload, str):
        print(payload)
        return
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def _resolve_agents(catalog: Catalog, requested: list[str], target_root: Path) -> list[str]:
    if requested:
        return requested
    detected = detect_agents(catalog, project_root=target_root)
    ids = [d.agent_id for d in detected if d.installed]
    return ids if ids else ["generic"]


def cmd_list(catalog: Catalog, args: argparse.Namespace) -> int:
    if args.what == "tools":
        items = [
            {
                "id": t.id,
                "module": t.module,
                "priority": t.priority,
                "version": t.pinned_version,
                "offline": t.offline,
                "requires_consent": t.requires_consent,
            }
            for t in catalog.tools.values()
        ]
        emit_output(items, as_json=args.json)
    elif args.what == "modules":
        emit_output(catalog.list_modules(), as_json=args.json)
    elif args.what == "profiles":
        emit_output([p.to_dict() for p in catalog.profiles.values()], as_json=args.json)
    else:
        emit_output([a.to_dict() for a in catalog.agents.values()], as_json=args.json)
    return 0


def cmd_detect(catalog: Catalog, args: argparse.Namespace) -> int:
    target = args.target or Path.cwd()
    emit_output(
        [d.to_dict() for d in detect_agents(catalog, project_root=target)], as_json=args.json
    )
    return 0


def cmd_install(catalog: Catalog, args: argparse.Namespace) -> int:
    target = args.target or Path.cwd()
    try:
        tool_ids = catalog.resolve_tool_ids(
            tool_ids=args.tool or None, modules=args.module or None, profile_id=args.profile
        )
    except CatalogError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if not tool_ids:
        print("Debes indicar al menos --profile, --module o --tool.", file=sys.stderr)
        return 2
    try:
        plan = build_install_plan(
            catalog,
            tool_ids=tool_ids,
            agent_ids=_resolve_agents(catalog, args.agent, target),
            scope=args.scope,
            target_root=target,
            allow_network_tools=args.allow_network_tools,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    result = apply_install_plan(
        catalog, plan, dry_run=args.dry_run, install_binaries=args.install_binaries
    )
    emit_output(result, as_json=args.json)
    return 0


def cmd_update(catalog: Catalog, args: argparse.Namespace) -> int:
    target = args.target or Path.cwd()
    manifest_path = state_dir_for(args.scope, target) / "ati-manifest.json"
    if not manifest_path.is_file():
        emit_output(
            {"updated": 0, "message": "No hay manifiesto previo que actualizar."}, as_json=args.json
        )
        return 0
    manifest = load_manifest(manifest_path)
    tool_ids = sorted({str(e["tool_id"]) for e in manifest.get("entries", []) if "tool_id" in e})
    plan = build_install_plan(
        catalog,
        tool_ids=tool_ids,
        agent_ids=_resolve_agents(catalog, args.agent, target),
        scope=args.scope,
        target_root=target,
        allow_network_tools=args.allow_network_tools,
    )
    emit_output(apply_install_plan(catalog, plan, dry_run=args.dry_run), as_json=args.json)
    return 0


def cmd_uninstall(_catalog: Catalog, args: argparse.Namespace) -> int:
    target = args.target or Path.cwd()
    result = uninstall_tools(
        scope=args.scope, target_root=target, tool_ids=args.tool or None, dry_run=args.dry_run
    )
    emit_output(result, as_json=args.json)
    return 0


def cmd_audit(catalog: Catalog, args: argparse.Namespace) -> int:
    target = args.target or Path.cwd()
    report = audit_installation(
        catalog, scope=args.scope, target_root=target, check_binaries=args.check_binaries
    )
    if args.save:
        write_audit_report(report, state_dir_for(args.scope, target) / "reports")
    payload = report.to_dict() if args.json else render_report_markdown(report)
    emit_output(payload, as_json=args.json)
    return 0 if report.status != "failed" else 1


def cmd_wizard(catalog: Catalog, args: argparse.Namespace) -> int:
    summary = run_wizard(catalog, target_root=args.target or Path.cwd())
    if args.json:
        emit_output(summary, as_json=True)
    return 0


def cmd_web(catalog: Catalog, args: argparse.Namespace) -> int:
    return serve_web_ui(
        catalog,
        target_root=args.target or Path.cwd(),
        port=args.port,
        open_browser=not args.no_open,
    )


def cmd_sync(catalog: Catalog, args: argparse.Namespace) -> int:
    report = check_catalog_updates(
        catalog,
        scope=args.scope,
        target_root=args.target or Path.cwd(),
        check_remote=not args.offline,
    )
    emit_output(report, as_json=args.json)
    return 0


def cmd_sources(catalog: Catalog, args: argparse.Namespace) -> int:
    official_repo, sources = load_trusted_sources(catalog.catalog_dir)
    emit_output(
        {"official_repo": official_repo, "sources": [s.to_dict() for s in sources]},
        as_json=args.json,
    )
    return 0


def cmd_status(catalog: Catalog, args: argparse.Namespace) -> int:
    matrix = build_agent_matrix(catalog, target_root=args.target or Path.cwd())
    payload = matrix if args.json else format_matrix_text(catalog, matrix)
    emit_output(payload, as_json=args.json)
    return 0


def cmd_upgrade(catalog: Catalog, args: argparse.Namespace) -> int:
    target = args.target or Path.cwd()
    if args.check_only:
        payload = {
            "self": check_self_update(fetch=not args.offline),
            "tools": check_tools_updates(catalog, scope=args.scope, target_root=target),
        }
        emit_output(payload, as_json=args.json)
        return 0
    result: dict[str, Any] = {}
    if args.self_update or args.all:
        result["self"] = apply_self_update()
    if args.all or not args.self_update:
        agents = _resolve_agents(catalog, args.agent, target)
        result["tools"] = run_unattended_updates(
            catalog,
            scope=args.scope,
            target_root=target,
            agent_ids=agents,
            allow_network_tools=args.allow_network_tools,
        )
    emit_output(result, as_json=args.json)
    return 0


DISPATCH_TABLE = {
    "list": cmd_list,
    "detect": cmd_detect,
    "status": cmd_status,
    "upgrade": cmd_upgrade,
    "install": cmd_install,
    "update": cmd_update,
    "uninstall": cmd_uninstall,
    "audit": cmd_audit,
    "wizard": cmd_wizard,
    "web": cmd_web,
    "sync": cmd_sync,
    "sources": cmd_sources,
}
