# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Detección real de qué herramientas están instaladas y en qué agentes (matriz y pendientes)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ati.catalog import Catalog
from ati.detector import detect_agents, expand_candidate_path
from ati.integrity import sha256_file
from ati.models import AgentAdapterSpec, DetectedAgent, ToolSpec

_SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    "ydalgo-norma": ("ydalgo-norma", "norma"),
    "ydalgo-guarda-tokens": ("ydalgo-guarda-tokens", "guarda-tokens"),
    "ydalgo-github-token-manager": ("ydalgo-github-token-manager", "github-token-manager"),
}


def _candidate_names(tool: ToolSpec) -> tuple[str, ...]:
    return _SKILL_ALIASES.get(tool.id, (tool.id,))


def _find_skill_file(base_dir: Path, names: tuple[str, ...]) -> Path | None:
    try:
        if base_dir.is_dir():
            for name in names:
                direct = base_dir / name / "SKILL.md"
                if direct.is_file():
                    return direct
        plugins_dir = base_dir.parent / "plugins"
        if plugins_dir.is_dir():
            for plugin in plugins_dir.iterdir():
                if not plugin.is_dir():
                    continue
                for name in names:
                    nested = plugin / "skills" / name / "SKILL.md"
                    if nested.is_file():
                        return nested
    except OSError:
        return None
    return None


def _probe_agent_for_tool(
    agent: AgentAdapterSpec,
    tool: ToolSpec,
    *,
    target_root: Path,
    home: Path | None,
) -> dict[str, Any]:
    names = _candidate_names(tool)
    proj_dir = target_root / agent.project_skills_dir
    glob_dir = expand_candidate_path(agent.global_skills_dir, home=home)
    proj_hit = _find_skill_file(proj_dir, names)
    glob_hit = _find_skill_file(glob_dir, names)
    installed = bool(proj_hit or glob_hit)
    chosen = proj_hit or glob_hit
    if proj_hit and glob_hit:
        hit_scope = "both"
    elif proj_hit:
        hit_scope = "project"
    elif glob_hit:
        hit_scope = "global"
    else:
        hit_scope = "none"
    digest: str | None = None
    if chosen:
        try:
            digest = sha256_file(chosen)
        except OSError:
            digest = None
    return {
        "installed": installed,
        "scope": hit_scope,
        "project": bool(proj_hit),
        "global": bool(glob_hit),
        "path": str(chosen) if chosen else None,
        "sha256": digest,
    }


def _evaluate_tool_coverage(
    tool: ToolSpec,
    agents: list[AgentAdapterSpec],
    detected_ids: set[str],
    *,
    target_root: Path,
    home: Path | None,
) -> dict[str, Any]:
    by_agent: dict[str, dict[str, Any]] = {}
    installed_in: list[str] = []
    pending_in: list[str] = []
    for agent in agents:
        cell = _probe_agent_for_tool(agent, tool, target_root=target_root, home=home)
        by_agent[agent.id] = cell
        if cell["installed"]:
            installed_in.append(agent.id)
        elif agent.id in detected_ids:
            pending_in.append(agent.id)
    if detected_ids and not pending_in and installed_in:
        status = "all_installed"
    elif installed_in and pending_in:
        status = "partial"
    elif installed_in:
        status = "installed"
    else:
        status = "not_installed"
    return {
        "tool_id": tool.id,
        "status": status,
        "installed_in": installed_in,
        "pending_in": pending_in,
        "by_agent": by_agent,
    }


def build_agent_matrix(
    catalog: Catalog,
    *,
    target_root: Path | None = None,
    home: Path | None = None,
    detected: list[DetectedAgent] | None = None,
) -> dict[str, Any]:
    """Construye la matriz real herramienta × agente indicando instaladas y pendientes."""
    root = (target_root or Path.cwd()).resolve()
    det = detected if detected is not None else detect_agents(catalog, home=home, project_root=root)
    detected_ids = {d.agent_id for d in det if d.installed}
    agents = [a for a in catalog.agents.values() if a.id != "generic"]
    by_tool = {
        tid: _evaluate_tool_coverage(tool, agents, detected_ids, target_root=root, home=home)
        for tid, tool in catalog.tools.items()
    }
    summary = {
        "total_tools": len(by_tool),
        "detected_agents": sorted(detected_ids),
        "all_installed": sum(
            1 for v in by_tool.values() if v["status"] in {"all_installed", "installed"}
        ),
        "partial": sum(1 for v in by_tool.values() if v["status"] == "partial"),
        "not_installed": sum(1 for v in by_tool.values() if v["status"] == "not_installed"),
    }
    return {"by_tool": by_tool, "summary": summary}


def format_matrix_text(catalog: Catalog, matrix: dict[str, Any]) -> str:
    """Formatea la matriz herramienta × agente en texto legible para terminal."""
    detected = matrix["summary"]["detected_agents"]
    lines = [
        f"Agentes detectados: {', '.join(detected) if detected else 'ninguno'}",
        (
            f"Resumen: {matrix['summary']['all_installed']} completas, "
            f"{matrix['summary']['partial']} parciales, "
            f"{matrix['summary']['not_installed']} pendientes"
        ),
        "",
    ]
    for tid, row in sorted(matrix["by_tool"].items()):
        name = catalog.tools[tid].name
        inst = ", ".join(row["installed_in"]) or "ninguno"
        pend = ", ".join(row["pending_in"]) or "ninguno"
        lines.append(
            f"- {name} ({tid}) [{row['status']}] | instaladas: {inst} | pendientes: {pend}"
        )
    return "\n".join(lines)
