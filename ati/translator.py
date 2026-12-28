# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Traductor de skills entre distintos agentes de vibecoding (rutas y convenciones)."""

from __future__ import annotations

from dataclasses import dataclass

from ati.models import AgentAdapterSpec

_INSTRUCTION_FILE_MAP: dict[str, str] = {
    "claude-code": "CLAUDE.md",
    "antigravity": "AGENTS.md",
    "opencode": "AGENTS.md",
    "codex": "AGENTS.md",
    "generic": "AGENTS.md",
}


@dataclass(frozen=True)
class AdaptationResult:
    """Resultado de adaptar una skill al agente destino."""

    content: str
    changes: tuple[str, ...]


def adapt_skill_content(
    content: str,
    *,
    source_format: str,
    target_agent: AgentAdapterSpec,
) -> AdaptationResult:
    """Adapta rutas y archivos de instrucciones cuando una skill proviene de otro agente."""
    changes: list[str] = []
    updated = content

    if source_format == target_agent.id or source_format in {"universal", "cli"}:
        return AdaptationResult(content=updated, changes=())

    # Adaptar carpeta local de skills según agente destino.
    target_project_dir = target_agent.project_skills_dir.rstrip("/") + "/"
    if source_format == "claude-code" and target_agent.id != "claude-code":
        for old_path in ("~/.claude/skills/", ".claude/skills/"):
            new_path = (
                target_project_dir
                if not old_path.startswith("~")
                else target_agent.global_skills_dir.rstrip("/") + "/"
            )
            if old_path in updated:
                updated = updated.replace(old_path, new_path)
                changes.append(f"{old_path} -> {new_path}")

    # Adaptar referencias a CLAUDE.md <-> AGENTS.md.
    src_instruction = _INSTRUCTION_FILE_MAP.get(source_format, "AGENTS.md")
    dst_instruction = _INSTRUCTION_FILE_MAP.get(target_agent.id, "AGENTS.md")
    if src_instruction != dst_instruction and src_instruction in updated:
        updated = updated.replace(src_instruction, dst_instruction)
        changes.append(f"{src_instruction} -> {dst_instruction}")

    if changes:
        note = (
            f"\n> **Adaptación automática (`iua`)**: skill de origen `{source_format}` "
            f"adaptada para `{target_agent.name}` ({', '.join(changes)}).\n"
        )
        updated = updated.rstrip() + "\n" + note

    return AdaptationResult(content=updated, changes=tuple(changes))
