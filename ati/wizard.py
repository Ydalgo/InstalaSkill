# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Asistente guiado para facilitar la configuración inicial a usuarios noveles."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ati.auditor import audit_installation, write_audit_report
from ati.catalog import Catalog
from ati.detector import detect_agents
from ati.installer import apply_install_plan, build_install_plan, state_dir_for


def _ask_yes_no(prompt: str, *, default: bool, input_fn: Callable[[str], str]) -> bool:
    suffix = "[S/n]" if default else "[s/N]"
    raw = input_fn(f"{prompt} {suffix}: ").strip().lower()
    if not raw:
        return default
    return raw in {"s", "si", "sí", "y", "yes"}


def _select_agents(
    catalog: Catalog,
    root: Path,
    home: Path | None,
    input_fn: Callable[[str], str],
    output_fn: Callable[[str], None],
) -> list[str]:
    detected = detect_agents(catalog, home=home, project_root=root)
    installed_ids = [d.agent_id for d in detected if d.installed]
    output_fn("Paso 1/4 — Agentes detectados en tu equipo:")
    for item in detected:
        estado = "detectado" if item.installed else "no detectado"
        output_fn(f"  - {item.name} ({item.agent_id}): {estado}")
    defaults = installed_ids if installed_ids else ["generic"]
    output_fn(f"  Por defecto se configurará: {', '.join(defaults)}")
    raw = input_fn(
        "  Enter para aceptar o IDs separados por coma (ej: opencode,antigravity): "
    ).strip()
    if not raw:
        return defaults
    chosen = [a.strip() for a in raw.split(",") if a.strip() in catalog.agents]
    if not chosen:
        output_fn("  No se reconocieron los IDs indicados; usando valores por defecto.")
        return defaults
    return chosen


def _select_profile(
    catalog: Catalog, input_fn: Callable[[str], str], output_fn: Callable[[str], None]
) -> tuple[str, list[str], bool]:
    output_fn("\nPaso 3/4 — Elige un perfil según el tipo de proyecto:")
    profiles = list(catalog.profiles.values())
    for idx, profile in enumerate(profiles, start=1):
        output_fn(f"  {idx}) {profile.id} — {profile.name}")
        output_fn(f"     {profile.description}")
    raw = input_fn("  Elige un número [1]: ").strip()
    try:
        index = int(raw) - 1 if raw else 0
        if not (0 <= index < len(profiles)):
            index = 0
    except ValueError:
        index = 0
    chosen = profiles[index]
    tool_ids = list(chosen.tools)
    needs_consent = [tid for tid in tool_ids if catalog.tools[tid].requires_consent]
    allow_network = False
    if needs_consent:
        output_fn("\nAVISO DE PRIVACIDAD:")
        for tid in needs_consent:
            output_fn(f"  - {catalog.tools[tid].name}: {catalog.tools[tid].privacy_warning}")
        allow_network = _ask_yes_no(
            "  ¿Autorizas incluir estas herramientas que transmiten metadatos?",
            default=False,
            input_fn=input_fn,
        )
    return chosen.name, tool_ids, allow_network


def run_wizard(
    catalog: Catalog,
    *,
    target_root: Path | None = None,
    home: Path | None = None,
    input_fn: Callable[[str], str] = input,
    output_fn: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Ejecuta el asistente interactivo paso a paso con simulación previa obligatoria."""
    root = target_root if target_root is not None else Path.cwd()
    output_fn("\n=== iua (InstalaSkill) — Configuración inicial guiada ===")
    selected_agents = _select_agents(catalog, root, home, input_fn, output_fn)
    output_fn("\nPaso 2/4 — ¿Dónde instalar? 1) Solo este proyecto  2) Global")
    scope = "global" if input_fn("  Elige 1 o 2 [1]: ").strip() == "2" else "project"
    profile_name, tool_ids, allow_network = _select_profile(catalog, input_fn, output_fn)
    plan = build_install_plan(
        catalog,
        tool_ids=tool_ids,
        agent_ids=selected_agents,
        scope=scope,
        target_root=root,
        home=home,
        allow_network_tools=allow_network,
    )
    writable = [a for a in plan.actions if a.action_type in {"write_canonical", "write_adapter"}]
    output_fn(f"\nPaso 4/4 — Vista previa ({profile_name}): {len(writable)} archivo(s) en {scope}.")
    if plan.blocked_tools:
        output_fn(f"  Omitidas por privacidad: {', '.join(plan.blocked_tools)}")
    if not _ask_yes_no("  ¿Aplicar esta configuración ahora?", default=True, input_fn=input_fn):
        output_fn("Instalación cancelada. No se realizó ningún cambio.")
        return {"cancelled": True, "plan": plan.to_dict()}
    result = apply_install_plan(catalog, plan, dry_run=False, home=home)
    report = audit_installation(catalog, scope=scope, target_root=root, home=home)
    json_path, md_path = write_audit_report(
        report, state_dir_for(scope, root, home=home) / "reports"
    )
    output_fn(f"\n¡Listo! {len(result['written'])} archivo(s). Auditoría: {report.status}")
    return {
        "cancelled": False,
        "result": result,
        "audit_status": report.status,
        "report_json": str(json_path),
        "report_md": str(md_path),
    }
