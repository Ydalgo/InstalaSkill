# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""CLI delgada de iua (InstalaSkill)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ati import __version__
from ati.catalog import CatalogError, load_catalog
from ati.cli_commands import DISPATCH_TABLE


def _add_install_subparser(sub: argparse._SubParsersAction) -> None:
    p = sub.add_parser("install", help="Instala capacidades por perfil, módulo o herramienta.")
    p.add_argument(
        "--profile", default=None, help="ID de perfil (ej: starter, gui-web, ydalgo-suite)."
    )
    p.add_argument("--module", action="append", default=[], help="Módulo a instalar (repetible).")
    p.add_argument("--tool", action="append", default=[], help="ID de herramienta (repetible).")
    p.add_argument("--agent", action="append", default=[], help="Agente destino.")
    p.add_argument("--scope", choices=["project", "global"], default="project")
    p.add_argument("--target", type=Path, default=None, help="Raíz del proyecto destino.")
    p.add_argument("--dry-run", action="store_true", help="Simula cambios sin escribir archivos.")
    p.add_argument(
        "--allow-network-tools", action="store_true", help="Autoriza herramientas no offline."
    )
    p.add_argument("--install-binaries", action="store_true", help="Comprueba binarios CLI.")


def _add_maintenance_subparsers(sub: argparse._SubParsersAction) -> None:
    p_upd = sub.add_parser("update", help="Reconcilia las capacidades instaladas.")
    p_upd.add_argument("--scope", choices=["project", "global"], default="project")
    p_upd.add_argument("--target", type=Path, default=None)
    p_upd.add_argument("--agent", action="append", default=[])
    p_upd.add_argument("--dry-run", action="store_true")
    p_upd.add_argument("--allow-network-tools", action="store_true")

    p_un = sub.add_parser("uninstall", help="Desinstala archivos verificados por manifiesto.")
    p_un.add_argument("--tool", action="append", default=[])
    p_un.add_argument("--scope", choices=["project", "global"], default="project")
    p_un.add_argument("--target", type=Path, default=None)
    p_un.add_argument("--dry-run", action="store_true")

    p_aud = sub.add_parser("audit", help="Audita integridad, duplicados y evidencias.")
    p_aud.add_argument("--scope", choices=["project", "global"], default="project")
    p_aud.add_argument("--target", type=Path, default=None)
    p_aud.add_argument("--check-binaries", action="store_true")
    p_aud.add_argument("--save", action="store_true")


def _add_ui_and_sync_subparsers(sub: argparse._SubParsersAction) -> None:
    p_wiz = sub.add_parser("wizard", help="Asistente interactivo para usuarios noveles.")
    p_wiz.add_argument("--target", type=Path, default=None)

    p_web = sub.add_parser("web", help="Abre la interfaz web autoalojada local (127.0.0.1).")
    p_web.add_argument("--target", type=Path, default=None)
    p_web.add_argument("--port", type=int, default=8765)
    p_web.add_argument("--no-open", action="store_true")

    p_sync = sub.add_parser("sync", help="Verifica fuentes fiables y hashes SHA-256.")
    p_sync.add_argument("--scope", choices=["project", "global"], default="project")
    p_sync.add_argument("--target", type=Path, default=None)
    p_sync.add_argument("--offline", action="store_true")

    sub.add_parser("sources", help="Lista las fuentes fiables configuradas.")
    p_st = sub.add_parser(
        "status", help="Muestra qué herramientas están instaladas y pendientes por agente."
    )
    p_st.add_argument("--target", type=Path, default=None)

    p_upg = sub.add_parser("upgrade", help="Autoactualiza iua (git) y/o herramientas instaladas.")
    p_upg.add_argument("--self", dest="self_update", action="store_true", help="Actualiza iua.")
    p_upg.add_argument("--all", action="store_true", help="Actualiza iua y todas las herramientas.")
    p_upg.add_argument("--check-only", action="store_true", help="Solo comprobar versiones.")
    p_upg.add_argument("--offline", action="store_true", help="Omitir git fetch remoto.")
    p_upg.add_argument("--scope", choices=["project", "global"], default="project")
    p_upg.add_argument("--target", type=Path, default=None)
    p_upg.add_argument("--agent", action="append", default=[])
    p_upg.add_argument("--allow-network-tools", action="store_true")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="iua",
        description="iua (InstalaSkill) — Instalador modular y verificable para agentes.",
    )
    parser.add_argument("--version", action="version", version=f"iua {__version__}")
    parser.add_argument("--json", action="store_true", help="Salida estructurada en JSON.")
    parser.add_argument("--catalog-dir", type=Path, default=None)
    sub = parser.add_subparsers(dest="command")
    p_list = sub.add_parser("list", help="Lista herramientas, módulos o perfiles.")
    p_list.add_argument(
        "what", choices=["tools", "modules", "profiles", "agents"], default="tools", nargs="?"
    )
    p_det = sub.add_parser("detect", help="Detecta automáticamente los agentes instalados.")
    p_det.add_argument("--target", type=Path, default=None)
    _add_install_subparser(sub)
    _add_maintenance_subparsers(sub)
    _add_ui_and_sync_subparsers(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        catalog = load_catalog(args.catalog_dir)
    except CatalogError as exc:
        print(f"Error de catálogo: {exc}", file=sys.stderr)
        return 2
    handler = DISPATCH_TABLE.get(args.command or "web")
    if handler is None:
        parser.print_help()
        return 1
    return handler(catalog, args)


if __name__ == "__main__":
    raise SystemExit(main())
