# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Adaptadores desde la fuente única (.agents/skills/) hacia cada plataforma de agente."""

from __future__ import annotations

from pathlib import Path

from ati.catalog import Catalog
from ati.detector import expand_candidate_path
from ati.models import AgentAdapterSpec, ToolSpec


def resolve_canonical_dir(
    catalog: Catalog, scope: str, target_root: Path, home: Path | None = None
) -> Path:
    """Devuelve el directorio canónico donde ATI mantiene la fuente única de verdad."""
    if scope == "global":
        return expand_candidate_path(catalog.canonical_global_dir, home=home)
    return target_root / catalog.canonical_project_dir


def resolve_agent_skills_dir(
    agent: AgentAdapterSpec,
    scope: str,
    target_root: Path,
    home: Path | None = None,
) -> Path:
    """Devuelve la carpeta de skills específica para el agente y el ámbito indicados."""
    if scope == "global":
        return expand_candidate_path(agent.global_skills_dir, home=home)
    return target_root / agent.project_skills_dir


def _build_frontmatter(tool: ToolSpec) -> str:
    return (
        "---\n"
        f"name: {tool.id}\n"
        f"description: {tool.skill_summary}\n"
        f"iua_version: {tool.pinned_version}\n"
        f"iua_module: {tool.module}\n"
        f"iua_offline: {'true' if tool.offline else 'false'}\n"
        f"iua_license: {tool.license}\n"
        f"iua_origin: {tool.origin_format}\n"
        "---\n\n"
    )


def _format_bullets(title: str, items: tuple[str, ...]) -> str:
    if not items:
        return ""
    return f"\n## {title}\n\n" + "\n".join(f"- {item}" for item in items) + "\n"


def _build_tutorial_section(tool: ToolSpec) -> str:
    if not tool.tutorial_steps:
        return ""
    lines = ["\n## Tutorial paso a paso\n"]
    for idx, step in enumerate(tool.tutorial_steps, start=1):
        lines.append(f"{idx}. **{step.get('title', 'Paso')}**: {step.get('note', '')}")
        if step.get("command"):
            lines.append(f"   ```powershell\n   {step['command']}\n   ```")
    return "\n".join(lines) + "\n"


def _build_metadata_section(tool: ToolSpec, canonical_ref: str | None, agent_id: str | None) -> str:
    verify_line = (
        " ".join(tool.verify_command) if tool.verify_command else "Verificación por manifiesto iua."
    )
    origin_line = (
        f"- Adaptador para `{agent_id}` generado desde la fuente única `{canonical_ref}`.\n"
        if canonical_ref and agent_id
        else "- Fuente única gestionada por iua (InstalaSkill).\n"
    )
    rating_line = (
        f"- Valoración: `{tool.rating:.1f}/5` ({tool.rating_label})\n" if tool.rating else ""
    )
    license_line = f"- Licencia: `{tool.license}`" + (
        f" — {tool.license_note}\n" if tool.license_note else "\n"
    )
    return (
        "## Metadatos verificables\n\n"
        f"- Módulo: `{tool.module}`\n"
        f"- Prioridad: `{tool.priority}`\n"
        f"{rating_line}"
        f"{license_line}"
        f"- Versión fijada: `{tool.pinned_version}`\n"
        f"- Impacto en contexto: `{tool.context_impact}`\n"
        f"- Fuente oficial: {tool.source_url}\n"
        f"- Comprobación: `{verify_line}`\n"
        f"{origin_line}"
    )


def render_skill_markdown(
    tool: ToolSpec, *, canonical_ref: str | None = None, agent_id: str | None = None
) -> str:
    """Genera un archivo SKILL.md compacto para no inflar el contexto del modelo."""
    privacy_block = ""
    if not tool.offline or tool.privacy_warning:
        note = tool.privacy_warning or "Esta herramienta puede requerir conectividad externa."
        privacy_block = f"\n## Privacidad\n\n> {note}\n"
    maintenance_block = (
        f"\n## Notas operativas\n\n{tool.maintenance_note}\n" if tool.maintenance_note else ""
    )
    install_items = tuple(f"`{mgr}`: `{cmd}`" for mgr, cmd in tool.install_commands.items())
    return (
        _build_frontmatter(tool)
        + f"# {tool.name}\n\n{tool.description}\n\n"
        + _build_metadata_section(tool, canonical_ref, agent_id)
        + privacy_block
        + maintenance_block
        + _format_bullets("Dependencias externas", tool.external_deps)
        + _build_tutorial_section(tool)
        + _format_bullets("Consejos de uso", tool.tips)
        + _format_bullets("Ejemplos de utilización", tool.usage_examples)
        + _format_bullets("Instalación de binario (opcional)", install_items)
        + "\n## Regla de evidencia\n\n"
        "Ningún agente puede declarar una auditoría o verificación superada usando esta capacidad "
        "sin adjuntar evidencias verificables (comando ejecutado, código de salida o SHA-256).\n"
    )
