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


def render_skill_markdown(
    tool: ToolSpec, *, canonical_ref: str | None = None, agent_id: str | None = None
) -> str:
    """Genera un archivo SKILL.md compacto para no inflar el contexto del modelo."""
    privacy_block = ""
    if not tool.offline or tool.privacy_warning:
        note = tool.privacy_warning or "Esta herramienta puede requerir conectividad externa."
        privacy_block = f"\n## Privacidad\n\n> {note}\n"

    maintenance_block = ""
    if tool.maintenance_note:
        maintenance_block = f"\n## Notas operativas\n\n{tool.maintenance_note}\n"

    verify_line = (
        " ".join(tool.verify_command) if tool.verify_command else "Verificación por manifiesto iua."
    )
    origin_line = (
        f"- Adaptador para `{agent_id}` generado desde la fuente única `{canonical_ref}`.\n"
        if canonical_ref and agent_id
        else "- Fuente única gestionada por iua (InstalaSkill).\n"
    )
    install_lines = "\n".join(
        f"- `{manager}`: `{cmd}`" for manager, cmd in tool.install_commands.items()
    )
    install_section = (
        f"\n## Instalación de binario (opcional)\n\n{install_lines}\n" if install_lines else ""
    )
    deps_section = (
        "\n## Dependencias externas\n\n"
        + "\n".join(f"- {dep}" for dep in tool.external_deps)
        + "\n"
        if tool.external_deps
        else ""
    )
    tips_section = (
        "\n## Consejos de uso\n\n" + "\n".join(f"- {tip}" for tip in tool.tips) + "\n"
        if tool.tips
        else ""
    )
    usage_section = (
        "\n## Ejemplos de utilización\n\n"
        + "\n".join(f"- {ex}" for ex in tool.usage_examples)
        + "\n"
        if tool.usage_examples
        else ""
    )
    tutorial_section = ""
    if tool.tutorial_steps:
        lines = ["\n## Tutorial paso a paso\n"]
        for idx, step in enumerate(tool.tutorial_steps, start=1):
            lines.append(f"{idx}. **{step.get('title', 'Paso')}**: {step.get('note', '')}")
            if step.get("command"):
                lines.append(f"   ```powershell\n   {step['command']}\n   ```")
        tutorial_section = "\n".join(lines) + "\n"
    rating_line = (
        f"- Valoración: `{tool.rating:.1f}/5` ({tool.rating_label})\n" if tool.rating else ""
    )
    license_line = f"- Licencia: `{tool.license}`" + (
        f" — {tool.license_note}\n" if tool.license_note else "\n"
    )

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
        f"# {tool.name}\n\n"
        f"{tool.description}\n\n"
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
        f"{privacy_block}"
        f"{maintenance_block}"
        f"{deps_section}"
        f"{tutorial_section}"
        f"{tips_section}"
        f"{usage_section}"
        f"{install_section}\n"
        "## Regla de evidencia\n\n"
        "Ningún agente puede declarar una auditoría o verificación superada usando esta capacidad "
        "sin adjuntar evidencias verificables (comando ejecutado, código de salida o SHA-256).\n"
    )
