# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Motor de planificación, simulación (--dry-run), instalación, actualización y desinstalación."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from ati.adapters import render_skill_markdown, resolve_agent_skills_dir, resolve_canonical_dir
from ati.catalog import Catalog
from ati.detector import probe_tool_cli
from ati.integrity import backup_file, sha256_bytes, sha256_file, utc_iso_now
from ati.models import InstallPlan, ManifestEntry, PlannedAction
from ati.translator import adapt_skill_content

MANIFEST_FILENAME = "ati-manifest.json"


def state_dir_for(scope: str, target_root: Path, home: Path | None = None) -> Path:
    """Devuelve el directorio donde ATI guarda manifiestos, backups y reportes."""
    if scope == "global":
        root = home if home is not None else Path.home()
        return root / ".ati"
    return target_root / ".ati"


def manifest_path_for(scope: str, target_root: Path, home: Path | None = None) -> Path:
    return state_dir_for(scope, target_root, home=home) / MANIFEST_FILENAME


def load_manifest(path: Path) -> dict[str, Any]:
    """Carga el manifiesto de instalación existente o devuelve uno vacío válido."""
    if not path.is_file():
        return {"schema": "ati-manifest/v1", "entries": [], "updated_at": None}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"schema": "ati-manifest/v1", "entries": [], "updated_at": None}
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        return {"schema": "ati-manifest/v1", "entries": [], "updated_at": None}
    return data


def save_manifest(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data["updated_at"] = utc_iso_now()
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _plan_agent_adapters(
    catalog: Catalog,
    plan: InstallPlan,
    tid: str,
    canonical_file: Path,
    *,
    scope: str,
    root: Path,
    home: Path | None,
) -> None:
    tool = catalog.tools[tid]
    for aid in plan.agents:
        if tool.supported_agents and aid not in tool.supported_agents:
            plan.actions.append(
                PlannedAction("skip", tid, tool.pinned_version, "", aid, f"Sin soporte '{aid}'.")
            )
            continue
        agent = catalog.agents[aid]
        agent_file = resolve_agent_skills_dir(agent, scope, root, home=home) / tid / "SKILL.md"
        if agent_file != canonical_file:
            plan.actions.append(
                PlannedAction(
                    "write_adapter",
                    tid,
                    tool.pinned_version,
                    str(agent_file),
                    aid,
                    f"Adaptador para {agent.name}.",
                )
            )


def _plan_tool_actions(
    catalog: Catalog,
    plan: InstallPlan,
    tid: str,
    *,
    scope: str,
    root: Path,
    canonical_dir: Path,
    home: Path | None,
    allow_network_tools: bool,
) -> None:
    if tid not in catalog.tools:
        raise ValueError(f"Herramienta desconocida en catálogo: {tid}")
    tool = catalog.tools[tid]
    canonical_file = canonical_dir / tid / "SKILL.md"
    if tool.requires_consent and not allow_network_tools:
        plan.blocked_tools.append(tid)
        plan.warnings.append(
            f"'{tool.name}' requiere consentimiento explícito (--allow-network-tools). "
            f"{tool.privacy_warning or ''}".strip()
        )
        plan.actions.append(
            PlannedAction(
                "blocked_consent",
                tid,
                tool.pinned_version,
                str(canonical_file),
                None,
                "Bloqueada por falta de consentimiento.",
            )
        )
        return
    if tool.privacy_warning:
        plan.warnings.append(f"[{tool.name}] {tool.privacy_warning}")
    plan.actions.append(
        PlannedAction(
            "write_canonical",
            tid,
            tool.pinned_version,
            str(canonical_file),
            None,
            "Fuente única en directorio canónico.",
        )
    )
    if tool.kind == "cli" and tool.install_commands:
        first_mgr = next(iter(tool.install_commands))
        plan.actions.append(
            PlannedAction(
                "binary_hint",
                tid,
                tool.pinned_version,
                tool.install_commands[first_mgr],
                None,
                f"Comando sugerido ({first_mgr}).",
            )
        )
    _plan_agent_adapters(catalog, plan, tid, canonical_file, scope=scope, root=root, home=home)


def build_install_plan(
    catalog: Catalog,
    *,
    tool_ids: list[str],
    agent_ids: list[str],
    scope: str = "project",
    target_root: Path | None = None,
    home: Path | None = None,
    allow_network_tools: bool = False,
) -> InstallPlan:
    """Construye un plan determinista de instalación sin modificar el disco."""
    if scope not in {"project", "global"}:
        raise ValueError(f"Ámbito inválido '{scope}'. Debe ser 'project' o 'global'.")
    root = target_root if target_root is not None else Path.cwd()
    canonical_dir = resolve_canonical_dir(catalog, scope, root, home=home)
    valid_agents: list[str] = []
    for aid in agent_ids:
        if aid not in catalog.agents:
            raise ValueError(f"Agente desconocido en catálogo: {aid}")
        if aid not in valid_agents:
            valid_agents.append(aid)
    plan = InstallPlan(scope, str(root), str(canonical_dir), valid_agents, list(tool_ids))
    for tid in tool_ids:
        _plan_tool_actions(
            catalog,
            plan,
            tid,
            scope=scope,
            root=root,
            canonical_dir=canonical_dir,
            home=home,
            allow_network_tools=allow_network_tools,
        )
    return plan


def _write_planned_file(
    catalog: Catalog, plan: InstallPlan, action: PlannedAction, backup_root: Path
) -> tuple[dict[str, Any], str | None]:
    tool = catalog.tools[action.tool_id]
    target = Path(action.target_path)
    canonical_ref = str(Path(plan.canonical_dir) / action.tool_id / "SKILL.md")
    content = render_skill_markdown(
        tool,
        canonical_ref=canonical_ref if action.action_type == "write_adapter" else None,
        agent_id=action.agent_id,
    )
    if action.action_type == "write_adapter" and action.agent_id in catalog.agents:
        content = adapt_skill_content(
            content, source_format=tool.origin_format, target_agent=catalog.agents[action.agent_id]
        ).content
    encoded = content.encode("utf-8")
    new_hash = sha256_bytes(encoded)
    backup_path: str | None = None
    if target.is_file() and sha256_file(target) != new_hash:
        bk = backup_file(target, backup_root)
        backup_path = str(bk) if bk else None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(encoded)
    entry = ManifestEntry(
        action.tool_id,
        action.version,
        str(target),
        new_hash,
        action.agent_id,
        "canonical" if action.action_type == "write_canonical" else "adapter",
        utc_iso_now(),
    )
    return entry.to_dict(), backup_path


def _check_binary_statuses(catalog: Catalog, plan: InstallPlan) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for tid in plan.tools:
        if tid in plan.blocked_tools:
            continue
        tool = catalog.tools[tid]
        if tool.kind != "cli" or not tool.install_commands:
            continue
        probe = probe_tool_cli(tool)
        if probe.available:
            results.append(
                {"tool_id": tid, "status": "already_installed", "version": probe.version_output}
            )
        else:
            results.append(
                {
                    "tool_id": tid,
                    "status": "manual_command_required",
                    "commands": dict(tool.install_commands),
                    "reason": "No se ejecutan instaladores sin confirmación directa.",
                }
            )
    return results


def apply_install_plan(
    catalog: Catalog,
    plan: InstallPlan,
    *,
    dry_run: bool = False,
    home: Path | None = None,
    install_binaries: bool = False,
) -> dict[str, Any]:
    """Aplica el plan creando backups, verificando hashes y actualizando el manifiesto."""
    if dry_run:
        return {
            "dry_run": True,
            "plan": plan.to_dict(),
            "written": [],
            "backups": [],
            "binary_results": [],
        }
    state_dir = state_dir_for(plan.scope, Path(plan.target_root), home=home)
    backup_root = state_dir / "backups"
    manifest_file = state_dir / MANIFEST_FILENAME
    manifest = load_manifest(manifest_file)
    entries_by_path = {
        str(e["path"]): e
        for e in manifest.get("entries", [])
        if isinstance(e, dict) and "path" in e
    }
    written: list[dict[str, Any]] = []
    backups: list[str] = []
    for action in plan.actions:
        if action.action_type not in {"write_canonical", "write_adapter"}:
            continue
        entry_dict, bk = _write_planned_file(catalog, plan, action, backup_root)
        entries_by_path[entry_dict["path"]] = entry_dict
        written.append(entry_dict)
        if bk:
            backups.append(bk)
    binary_results = _check_binary_statuses(catalog, plan) if install_binaries else []
    manifest["entries"] = list(entries_by_path.values())
    save_manifest(manifest_file, manifest)
    return {
        "dry_run": False,
        "manifest_path": str(manifest_file),
        "plan": plan.to_dict(),
        "written": written,
        "backups": backups,
        "binary_results": binary_results,
    }


def _process_uninstall_entry(
    entry: dict[str, Any], backup_root: Path, dry_run: bool
) -> tuple[str, str | None, dict[str, str] | None]:
    path = Path(entry.get("path", ""))
    if not path.is_file():
        return "removed", str(path), None
    if sha256_file(path) != entry.get("sha256"):
        return (
            "skipped",
            None,
            {"path": str(path), "reason": "Hash modificado manualmente; preservado por seguridad."},
        )
    if not dry_run:
        backup_file(path, backup_root)
        path.unlink()
        if path.parent.is_dir() and not any(path.parent.iterdir()):
            path.parent.rmdir()
    return "removed", str(path), None


def uninstall_tools(
    *,
    scope: str = "project",
    target_root: Path | None = None,
    home: Path | None = None,
    tool_ids: list[str] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Desinstala de forma limpia únicamente las entradas registradas en el manifiesto ATI."""
    state_dir = state_dir_for(scope, target_root or Path.cwd(), home=home)
    manifest_file = state_dir / MANIFEST_FILENAME
    manifest = load_manifest(manifest_file)
    filter_set = set(tool_ids) if tool_ids else None
    removed: list[str] = []
    skipped: list[dict[str, str]] = []
    remaining: list[dict[str, Any]] = []
    for entry in manifest.get("entries", []):
        if filter_set is not None and entry.get("tool_id", "") not in filter_set:
            remaining.append(entry)
            continue
        status, rem_path, skip_info = _process_uninstall_entry(
            entry, state_dir / "backups", dry_run
        )
        if status == "removed" and rem_path:
            removed.append(rem_path)
        elif skip_info:
            skipped.append(skip_info)
            remaining.append(entry)
    if not dry_run:
        manifest["entries"] = remaining
        save_manifest(manifest_file, manifest)
    return {
        "dry_run": dry_run,
        "manifest_path": str(manifest_file),
        "removed": removed,
        "skipped": skipped,
        "remaining_count": len(remaining),
    }


def run_tool_binary_check(
    command: list[str], timeout_seconds: int = 10
) -> subprocess.CompletedProcess[str]:
    """Ejecuta un comando de verificación sin shell."""
    return subprocess.run(
        command, capture_output=True, text=True, timeout=timeout_seconds, check=False
    )
