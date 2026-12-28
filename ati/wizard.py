"""Asistente guiado para facilitar la configuración inicial a usuarios noveles."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from ati.auditor import audit_installation, write_audit_report
from ati.catalog import Catalog
from ati.detector import detect_agents
from ati.installer import apply_install_plan, build_install_plan, state_dir_for


def _ask_yes_no(
    prompt: str,
    *,
    default: bool,
    input_fn: Callable[[str], str],
) -> bool:
    suffix = "[S/n]" if default else "[s/N]"
    raw = input_fn(f"{prompt} {suffix}: ").strip().lower()
    if not raw:
        return default
    return raw in {"s", "si", "sí", "y", "yes"}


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
    output_fn("")
    output_fn("=== Agent Toolkit Installer (ATI) — Configuración inicial guiada ===")
    output_fn(
        "Te ayudaré a configurar herramientas profesionales sin llenar el contexto de tus agentes."
    )
    output_fn("")

    # Paso 1: Detección automática de agentes
    detected = detect_agents(catalog, home=home, project_root=root)
    installed_ids = [d.agent_id for d in detected if d.installed]
    output_fn("Paso 1/4 — Agentes detectados en tu equipo:")
    for item in detected:
        estado = "detectado" if item.installed else "no detectado"
        output_fn(f"  - {item.name} ({item.agent_id}): {estado}")
    default_agents = installed_ids if installed_ids else ["generic"]
    output_fn(f"  Por defecto se configurará: {', '.join(default_agents)}")
    custom_agents = input_fn(
        "  Pulsa Enter para aceptar o escribe IDs separados por coma (ej: opencode,antigravity): "
    ).strip()
    if custom_agents:
        selected_agents = [
            a.strip() for a in custom_agents.split(",") if a.strip() in catalog.agents
        ]
        if not selected_agents:
            output_fn("  No se reconocieron los IDs indicados; usando los valores por defecto.")
            selected_agents = default_agents
    else:
        selected_agents = default_agents

    # Paso 2: Ámbito de instalación
    output_fn("")
    output_fn("Paso 2/4 — ¿Dónde quieres instalar las capacidades?")
    output_fn("  1) Solo en este proyecto (recomendado para empezar)")
    output_fn("  2) Global (disponible en todos tus proyectos)")
    scope_choice = input_fn("  Elige 1 o 2 [1]: ").strip()
    scope = "global" if scope_choice == "2" else "project"

    # Paso 3: Perfil de capacidades
    output_fn("")
    output_fn("Paso 3/4 — Elige un perfil según el tipo de proyecto:")
    profiles_list = list(catalog.profiles.values())
    for idx, profile in enumerate(profiles_list, start=1):
        output_fn(f"  {idx}) {profile.id} — {profile.name}")
        output_fn(f"     {profile.description}")
    profile_choice = input_fn("  Elige un número [1 = starter]: ").strip()
    try:
        profile_index = int(profile_choice) - 1 if profile_choice else 0
        if not (0 <= profile_index < len(profiles_list)):
            profile_index = 0
    except ValueError:
        profile_index = 0
    chosen_profile = profiles_list[profile_index]
    tool_ids = list(chosen_profile.tools)

    # Consentimiento explícito de privacidad si aplica
    needs_consent = [tid for tid in tool_ids if catalog.tools[tid].requires_consent]
    allow_network = False
    if needs_consent:
        output_fn("")
        output_fn("AVISO DE PRIVACIDAD:")
        for tid in needs_consent:
            tool = catalog.tools[tid]
            output_fn(f"  - {tool.name}: {tool.privacy_warning}")
        allow_network = _ask_yes_no(
            "  ¿Autorizas incluir estas herramientas que transmiten metadatos?",
            default=False,
            input_fn=input_fn,
        )

    # Paso 4: Simulación previa (--dry-run)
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
    output_fn("")
    output_fn("Paso 4/4 — Vista previa (simulación, todavía no se ha cambiado nada):")
    output_fn(f"  Perfil: {chosen_profile.name}")
    output_fn(f"  Ámbito: {scope} ({root})")
    output_fn(f"  Agentes: {', '.join(plan.agents)}")
    output_fn(f"  Archivos a crear/actualizar: {len(writable)}")
    if plan.blocked_tools:
        output_fn(f"  Omitidas por privacidad: {', '.join(plan.blocked_tools)}")

    confirmed = _ask_yes_no("  ¿Aplicar esta configuración ahora?", default=True, input_fn=input_fn)
    if not confirmed:
        output_fn("Instalación cancelada por el usuario. No se realizó ningún cambio.")
        return {"cancelled": True, "plan": plan.to_dict()}

    result = apply_install_plan(catalog, plan, dry_run=False, home=home)
    report = audit_installation(catalog, scope=scope, target_root=root, home=home)
    state_dir = state_dir_for(scope, root, home=home)
    json_path, md_path = write_audit_report(report, state_dir / "reports")

    output_fn("")
    output_fn(f"¡Listo! Se configuraron {len(result['written'])} archivo(s).")
    output_fn(f"Estado de auditoría verificable: {report.status}")
    output_fn(f"Informe JSON: {json_path}")
    output_fn(f"Informe Markdown: {md_path}")
    output_fn("")

    return {
        "cancelled": False,
        "result": result,
        "audit_status": report.status,
        "report_json": str(json_path),
        "report_md": str(md_path),
    }
