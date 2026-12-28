"""CLI delgada de Agent Toolkit Installer (ATI)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ati import __version__
from ati.auditor import audit_installation, render_report_markdown, write_audit_report
from ati.catalog import CatalogError, load_catalog
from ati.detector import detect_agents
from ati.installer import apply_install_plan, build_install_plan, state_dir_for, uninstall_tools
from ati.sync import check_catalog_updates, load_trusted_sources
from ati.web import serve_web_ui
from ati.wizard import run_wizard


def _emit(payload: Any, *, as_json: bool) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return
    if isinstance(payload, str):
        print(payload)
        return
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="iua",
        description=(
            "iua (InstalaSkill) — Instalador universal, modular y verificable "
            "de capacidades para agentes."
        ),
    )
    parser.add_argument("--version", action="version", version=f"iua {__version__}")
    parser.add_argument("--json", action="store_true", help="Salida estructurada en JSON.")
    parser.add_argument(
        "--catalog-dir", type=Path, default=None, help="Ruta alternativa de catálogos JSON."
    )

    sub = parser.add_subparsers(dest="command")

    # list
    p_list = sub.add_parser("list", help="Lista herramientas, módulos o perfiles del catálogo.")
    p_list.add_argument(
        "what", choices=["tools", "modules", "profiles", "agents"], default="tools", nargs="?"
    )

    # detect
    p_detect = sub.add_parser("detect", help="Detecta automáticamente los agentes instalados.")
    p_detect.add_argument("--target", type=Path, default=None, help="Directorio del proyecto.")

    # install
    p_install = sub.add_parser(
        "install", help="Instala capacidades por perfil, módulo o herramienta."
    )
    p_install.add_argument(
        "--profile", default=None, help="ID de perfil (ej: starter, gui-web, guarida, norma)."
    )
    p_install.add_argument(
        "--module", action="append", default=[], help="Módulo a instalar (repetible)."
    )
    p_install.add_argument(
        "--tool", action="append", default=[], help="ID de herramienta a instalar (repetible)."
    )
    p_install.add_argument(
        "--agent", action="append", default=[], help="Agente destino (por defecto: detectados)."
    )
    p_install.add_argument("--scope", choices=["project", "global"], default="project")
    p_install.add_argument("--target", type=Path, default=None, help="Raíz del proyecto destino.")
    p_install.add_argument(
        "--dry-run", action="store_true", help="Simula cambios sin escribir archivos."
    )
    p_install.add_argument(
        "--allow-network-tools",
        action="store_true",
        help="Autoriza explícitamente herramientas con envío de metadatos (ej: snyk-agent-scan).",
    )
    p_install.add_argument(
        "--install-binaries",
        action="store_true",
        help="Comprueba disponibilidad de binarios CLI y muestra comandos recomendados.",
    )

    # update
    p_update = sub.add_parser(
        "update", help="Reconcilia las capacidades instaladas con versiones fijadas."
    )
    p_update.add_argument("--scope", choices=["project", "global"], default="project")
    p_update.add_argument("--target", type=Path, default=None)
    p_update.add_argument("--agent", action="append", default=[])
    p_update.add_argument("--dry-run", action="store_true")
    p_update.add_argument("--allow-network-tools", action="store_true")

    # uninstall
    p_uninstall = sub.add_parser(
        "uninstall", help="Desinstala limpiamente archivos verificados por manifiesto."
    )
    p_uninstall.add_argument(
        "--tool", action="append", default=[], help="IDs específicos a desinstalar."
    )
    p_uninstall.add_argument("--scope", choices=["project", "global"], default="project")
    p_uninstall.add_argument("--target", type=Path, default=None)
    p_uninstall.add_argument("--dry-run", action="store_true")

    # audit / report
    p_audit = sub.add_parser(
        "audit", help="Audita integridad, duplicados y evidencias verificables."
    )
    p_audit.add_argument("--scope", choices=["project", "global"], default="project")
    p_audit.add_argument("--target", type=Path, default=None)
    p_audit.add_argument(
        "--check-binaries", action="store_true", help="Sondea versiones reales de binarios CLI."
    )
    p_audit.add_argument(
        "--save", action="store_true", help="Guarda el informe en JSON y Markdown."
    )

    # wizard
    p_wizard = sub.add_parser("wizard", help="Asistente interactivo pensado para usuarios noveles.")
    p_wizard.add_argument("--target", type=Path, default=None)

    # web
    p_web = sub.add_parser(
        "web",
        help="Abre la interfaz web autoalojada local (127.0.0.1) para elegir e instalar.",
    )
    p_web.add_argument("--target", type=Path, default=None, help="Proyecto destino por defecto.")
    p_web.add_argument("--port", type=int, default=8765, help="Puerto local (por defecto: 8765).")
    p_web.add_argument(
        "--no-open", action="store_true", help="No abrir el navegador automáticamente."
    )

    # sync
    p_sync = sub.add_parser(
        "sync",
        help="Verifica fuentes fiables y comprueba hashes SHA-256 de herramientas instaladas.",
    )
    p_sync.add_argument("--scope", choices=["project", "global"], default="project")
    p_sync.add_argument("--target", type=Path, default=None)
    p_sync.add_argument("--offline", action="store_true", help="Omitir comprobación remota.")

    # sources
    sub.add_parser("sources", help="Lista las fuentes fiables configuradas para el catálogo.")

    return parser


def _resolve_agents(catalog, requested: list[str], target_root: Path) -> list[str]:
    if requested:
        return requested
    detected = detect_agents(catalog, project_root=target_root)
    ids = [d.agent_id for d in detected if d.installed]
    return ids if ids else ["generic"]


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        catalog = load_catalog(args.catalog_dir)
    except CatalogError as exc:
        print(f"Error de catálogo: {exc}", file=sys.stderr)
        return 2

    cmd = args.command or "web"

    if cmd == "list":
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
            _emit(items, as_json=args.json)
        elif args.what == "modules":
            _emit(catalog.list_modules(), as_json=args.json)
        elif args.what == "profiles":
            _emit([p.to_dict() for p in catalog.profiles.values()], as_json=args.json)
        else:
            _emit([a.to_dict() for a in catalog.agents.values()], as_json=args.json)
        return 0

    if cmd == "detect":
        target = args.target or Path.cwd()
        detected = [d.to_dict() for d in detect_agents(catalog, project_root=target)]
        _emit(detected, as_json=args.json)
        return 0

    if cmd == "install":
        target = args.target or Path.cwd()
        try:
            tool_ids = catalog.resolve_tool_ids(
                tool_ids=args.tool or None,
                modules=args.module or None,
                profile_id=args.profile,
            )
        except CatalogError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        if not tool_ids:
            print("Debes indicar al menos --profile, --module o --tool.", file=sys.stderr)
            return 2
        agents = _resolve_agents(catalog, args.agent, target)
        try:
            plan = build_install_plan(
                catalog,
                tool_ids=tool_ids,
                agent_ids=agents,
                scope=args.scope,
                target_root=target,
                allow_network_tools=args.allow_network_tools,
            )
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        result = apply_install_plan(
            catalog,
            plan,
            dry_run=args.dry_run,
            install_binaries=args.install_binaries,
        )
        _emit(result, as_json=args.json)
        return 0

    if cmd == "update":
        target = args.target or Path.cwd()
        state_dir = state_dir_for(args.scope, target)
        manifest_path = state_dir / "ati-manifest.json"
        if not manifest_path.is_file():
            _emit(
                {"updated": 0, "message": "No hay manifiesto previo que actualizar."},
                as_json=args.json,
            )
            return 0
        from ati.installer import load_manifest

        manifest = load_manifest(manifest_path)
        tool_ids = sorted(
            {str(e["tool_id"]) for e in manifest.get("entries", []) if "tool_id" in e}
        )
        agents = _resolve_agents(catalog, args.agent, target)
        plan = build_install_plan(
            catalog,
            tool_ids=tool_ids,
            agent_ids=agents,
            scope=args.scope,
            target_root=target,
            allow_network_tools=args.allow_network_tools,
        )
        result = apply_install_plan(catalog, plan, dry_run=args.dry_run)
        _emit(result, as_json=args.json)
        return 0

    if cmd == "uninstall":
        target = args.target or Path.cwd()
        result = uninstall_tools(
            scope=args.scope,
            target_root=target,
            tool_ids=args.tool or None,
            dry_run=args.dry_run,
        )
        _emit(result, as_json=args.json)
        return 0

    if cmd == "audit":
        target = args.target or Path.cwd()
        report = audit_installation(
            catalog,
            scope=args.scope,
            target_root=target,
            check_binaries=args.check_binaries,
        )
        if args.save:
            write_audit_report(report, state_dir_for(args.scope, target) / "reports")
        if args.json:
            _emit(report.to_dict(), as_json=True)
        else:
            _emit(render_report_markdown(report), as_json=False)
        return 0 if report.status != "failed" else 1

    if cmd == "wizard":
        target = args.target or Path.cwd()
        summary = run_wizard(catalog, target_root=target)
        if args.json:
            _emit(summary, as_json=True)
        return 0

    if cmd == "web":
        target = args.target or Path.cwd()
        return serve_web_ui(
            catalog,
            target_root=target,
            port=args.port,
            open_browser=not args.no_open,
        )

    if cmd == "sync":
        target = args.target or Path.cwd()
        report = check_catalog_updates(
            catalog,
            scope=args.scope,
            target_root=target,
            check_remote=not args.offline,
        )
        _emit(report, as_json=args.json)
        return 0

    if cmd == "sources":
        official_repo, sources = load_trusted_sources(catalog.catalog_dir)
        _emit(
            {
                "official_repo": official_repo,
                "sources": [s.to_dict() for s in sources],
            },
            as_json=args.json,
        )
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
