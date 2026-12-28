# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Carga, validación y consulta del catálogo declarativo de ATI."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ati.models import AgentAdapterSpec, ProfileSpec, ToolSpec

DEFAULT_CATALOG_DIR = Path(__file__).resolve().parent.parent / "catalog"


class CatalogError(ValueError):
    """Error de lectura o validación del catálogo ATI."""


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise CatalogError(f"No se encontró el archivo de catálogo: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CatalogError(f"Error al leer {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise CatalogError(f"Estructura inválida en {path}: se esperaba un objeto JSON.")
    return data


@dataclass(frozen=True)
class Catalog:
    """Catálogo completo en memoria: herramientas, adaptadores y perfiles."""

    tools: dict[str, ToolSpec]
    agents: dict[str, AgentAdapterSpec]
    profiles: dict[str, ProfileSpec]
    canonical_project_dir: str
    canonical_global_dir: str
    catalog_dir: Path

    def list_modules(self) -> list[str]:
        return sorted({tool.module for tool in self.tools.values()})

    def tools_by_module(self, module: str) -> list[ToolSpec]:
        key = module.strip().lower()
        return [t for t in self.tools.values() if t.module.lower() == key]

    def resolve_tool_ids(
        self,
        *,
        tool_ids: list[str] | None = None,
        modules: list[str] | None = None,
        profile_id: str | None = None,
    ) -> list[str]:
        """Resuelve una lista deduplicada y ordenada de IDs de herramientas."""
        ordered: list[str] = []
        seen: set[str] = set()

        def add_tool(tid: str) -> None:
            if tid not in self.tools:
                raise CatalogError(f"Herramienta desconocida en catálogo: {tid}")
            if tid not in seen:
                seen.add(tid)
                ordered.append(tid)

        if profile_id:
            if profile_id not in self.profiles:
                raise CatalogError(f"Perfil desconocido en catálogo: {profile_id}")
            for tid in self.profiles[profile_id].tools:
                add_tool(tid)

        if modules:
            available_modules = set(self.list_modules())
            for module in modules:
                key = module.strip().lower()
                if key not in available_modules:
                    raise CatalogError(f"Módulo desconocido en catálogo: {module}")
                for tool in self.tools_by_module(key):
                    add_tool(tool.id)

        if tool_ids:
            for tid in tool_ids:
                add_tool(tid.strip())

        return ordered


def _parse_tools(raw: dict) -> dict[str, ToolSpec]:
    items = raw.get("tools")
    if not isinstance(items, list):
        raise CatalogError("tools.json debe contener una lista 'tools'.")
    tools: dict[str, ToolSpec] = {}
    for entry in items:
        if not isinstance(entry, dict) or "id" not in entry:
            raise CatalogError("Cada entrada de tools.json debe ser un objeto con campo 'id'.")
        tid = str(entry["id"]).strip()
        if tid in tools:
            raise CatalogError(f"ID de herramienta duplicado en catálogo: {tid}")
        verify_cmd = entry.get("verify_command")
        tools[tid] = ToolSpec(
            id=tid,
            name=str(entry.get("name", tid)),
            module=str(entry.get("module", "general")),
            kind=str(entry.get("kind", "skill")),
            priority=str(entry.get("priority", "media")),
            pinned_version=str(entry.get("pinned_version", "0.0.0")),
            description=str(entry.get("description", "")),
            source_url=str(entry.get("source_url", "")),
            offline=bool(entry.get("offline", True)),
            requires_consent=bool(entry.get("requires_consent", False)),
            privacy_warning=entry.get("privacy_warning"),
            maintenance_note=entry.get("maintenance_note"),
            supported_agents=tuple(str(a) for a in entry.get("supported_agents", [])),
            context_impact=str(entry.get("context_impact", "bajo")),
            verify_command=tuple(str(c) for c in verify_cmd) if verify_cmd else None,
            install_commands={
                str(k): str(v) for k, v in dict(entry.get("install_commands", {})).items()
            },
            skill_summary=str(entry.get("skill_summary", entry.get("description", ""))),
            tags=tuple(str(t) for t in entry.get("tags", [])),
            rating=float(entry.get("rating", 0.0)),
            rating_label=str(entry.get("rating_label", "")),
            license=str(entry.get("license", "Desconocida")),
            license_note=str(entry.get("license_note", "")),
            tips=tuple(str(t) for t in entry.get("tips", [])),
            usage_examples=tuple(str(u) for u in entry.get("usage_examples", [])),
            external_deps=tuple(str(d) for d in entry.get("external_deps", [])),
            origin_format=str(entry.get("origin_format", "universal")),
            vibecoding_integration=str(entry.get("vibecoding_integration", "")),
            featured=bool(entry.get("featured", False)),
            tutorial_steps=tuple(
                {
                    "title": str(step.get("title", "")),
                    "command": str(step.get("command", "")),
                    "note": str(step.get("note", "")),
                }
                for step in entry.get("tutorial_steps", [])
                if isinstance(step, dict)
            ),
        )
    return tools


def _parse_agents(raw: dict) -> tuple[dict[str, AgentAdapterSpec], str, str]:
    items = raw.get("agents")
    if not isinstance(items, list):
        raise CatalogError("agents.json debe contener una lista 'agents'.")
    canonical_project = str(raw.get("canonical_project_dir", ".agents/skills"))
    canonical_global = str(raw.get("canonical_global_dir", "~/.agents/skills"))
    agents: dict[str, AgentAdapterSpec] = {}
    for entry in items:
        if not isinstance(entry, dict) or "id" not in entry:
            raise CatalogError("Cada entrada de agents.json debe ser un objeto con campo 'id'.")
        aid = str(entry["id"]).strip()
        if aid in agents:
            raise CatalogError(f"ID de agente duplicado en catálogo: {aid}")
        agents[aid] = AgentAdapterSpec(
            id=aid,
            name=str(entry.get("name", aid)),
            detect_commands=tuple(str(c) for c in entry.get("detect_commands", [])),
            detect_paths=tuple(str(p) for p in entry.get("detect_paths", [])),
            project_skills_dir=str(entry.get("project_skills_dir", canonical_project)),
            global_skills_dir=str(entry.get("global_skills_dir", canonical_global)),
            config_format=str(entry.get("config_format", "markdown-skill")),
            supports_canonical_agents_dir=bool(entry.get("supports_canonical_agents_dir", True)),
            notes=str(entry.get("notes", "")),
        )
    return agents, canonical_project, canonical_global


def _parse_profiles(raw: dict, valid_tool_ids: set[str]) -> dict[str, ProfileSpec]:
    items = raw.get("profiles")
    if not isinstance(items, list):
        raise CatalogError("profiles.json debe contener una lista 'profiles'.")
    profiles: dict[str, ProfileSpec] = {}
    for entry in items:
        if not isinstance(entry, dict) or "id" not in entry:
            raise CatalogError("Cada entrada de profiles.json debe ser un objeto con campo 'id'.")
        pid = str(entry["id"]).strip()
        if pid in profiles:
            raise CatalogError(f"ID de perfil duplicado en catálogo: {pid}")
        tool_tuple = tuple(str(t) for t in entry.get("tools", []))
        unknown = [t for t in tool_tuple if t not in valid_tool_ids]
        if unknown:
            raise CatalogError(f"El perfil '{pid}' referencia herramientas inexistentes: {unknown}")
        profiles[pid] = ProfileSpec(
            id=pid,
            name=str(entry.get("name", pid)),
            description=str(entry.get("description", "")),
            tools=tool_tuple,
            recommended_for=tuple(str(r) for r in entry.get("recommended_for", [])),
        )
    return profiles


def load_catalog(catalog_dir: Path | None = None) -> Catalog:
    """Carga y valida los tres archivos declarativos del catálogo."""
    base = catalog_dir or DEFAULT_CATALOG_DIR
    tools = _parse_tools(_load_json(base / "tools.json"))
    agents, canonical_project, canonical_global = _parse_agents(_load_json(base / "agents.json"))
    profiles = _parse_profiles(_load_json(base / "profiles.json"), set(tools.keys()))
    return Catalog(
        tools=tools,
        agents=agents,
        profiles=profiles,
        canonical_project_dir=canonical_project,
        canonical_global_dir=canonical_global,
        catalog_dir=base,
    )
