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

    plan = InstallPlan(
        scope=scope,
        target_root=str(root),
        canonical_dir=str(canonical_dir),
        agents=valid_agents,
        tools=list(tool_ids),
    )

    for tid in tool_ids:
        if tid not in catalog.tools:
            raise ValueError(f"Herramienta desconocida en catálogo: {tid}")
        tool = catalog.tools[tid]
        if tool.requires_consent and not allow_network_tools:
            plan.blocked_tools.append(tid)
            plan.warnings.append(
                f"'{tool.name}' requiere consentimiento explícito (--allow-network-tools). "
                f"{tool.privacy_warning or ''}".strip()
            )
            plan.actions.append(
                PlannedAction(
                    action_type="blocked_consent",
                    tool_id=tid,
                    version=tool.pinned_version,
                    target_path=str(canonical_dir / tid / "SKILL.md"),
                    agent_id=None,
                    reason="Bloqueada por falta de consentimiento explícito de privacidad.",
                )
            )
            continue

        if tool.privacy_warning:
            plan.warnings.append(f"[{tool.name}] {tool.privacy_warning}")

        canonical_file = canonical_dir / tid / "SKILL.md"
        plan.actions.append(
            PlannedAction(
                action_type="write_canonical",
                tool_id=tid,
                version=tool.pinned_version,
                target_path=str(canonical_file),
                agent_id=None,
                reason="Fuente única de verdad en directorio canónico.",
            )
        )

        if tool.kind == "cli" and tool.install_commands:
            first_mgr = next(iter(tool.install_commands))
            plan.actions.append(
                PlannedAction(
                    action_type="binary_hint",
                    tool_id=tid,
                    version=tool.pinned_version,
                    target_path=tool.install_commands[first_mgr],
                    agent_id=None,
                    reason=(
                        f"Comando sugerido para binario ({first_mgr}); "
                        "no se ejecuta sin --install-binaries."
                    ),
                )
            )

        for aid in valid_agents:
            if tool.supported_agents and aid not in tool.supported_agents:
                plan.actions.append(
                    PlannedAction(
                        action_type="skip",
                        tool_id=tid,
                        version=tool.pinned_version,
                        target_path="",
                        agent_id=aid,
                        reason=f"'{tool.name}' no declara soporte para '{aid}'.",
                    )
                )
                continue
            agent = catalog.agents[aid]
            agent_dir = resolve_agent_skills_dir(agent, scope, root, home=home)
            agent_file = agent_dir / tid / "SKILL.md"
            if agent_file == canonical_file:
                continue
            plan.actions.append(
                PlannedAction(
                    action_type="write_adapter",
                    tool_id=tid,
                    version=tool.pinned_version,
                    target_path=str(agent_file),
                    agent_id=aid,
                    reason=f"Adaptador específico para {agent.name}.",
                )
            )

    return plan


def apply_install_plan(
    catalog: Catalog,
    plan: InstallPlan,
    *,
    dry_run: bool = False,
    home: Path | None = None,
    install_binaries: bool = False,
) -> dict[str, Any]:
    """Aplica el plan creando backups, verificando hashes y actualizando el manifiesto."""
    root = Path(plan.target_root)
    state_dir = state_dir_for(plan.scope, root, home=home)
    backup_root = state_dir / "backups"
    manifest_file = state_dir / MANIFEST_FILENAME

    written: list[dict[str, Any]] = []
    backups: list[str] = []
    binary_results: list[dict[str, Any]] = []

    if dry_run:
        return {
            "dry_run": True,
            "plan": plan.to_dict(),
            "written": written,
            "backups": backups,
            "binary_results": binary_results,
        }

    manifest = load_manifest(manifest_file)
    entries_by_path: dict[str, dict[str, Any]] = {
        str(entry["path"]): entry
        for entry in manifest.get("entries", [])
        if isinstance(entry, dict) and "path" in entry
    }

    for action in plan.actions:
        if action.action_type not in {"write_canonical", "write_adapter"}:
            continue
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
                content,
                source_format=tool.origin_format,
                target_agent=catalog.agents[action.agent_id],
            ).content
        encoded = content.encode("utf-8")
        new_hash = sha256_bytes(encoded)

        if target.is_file():
            old_hash = sha256_file(target)
            if old_hash != new_hash:
                bk = backup_file(target, backup_root)
                if bk:
                    backups.append(str(bk))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(encoded)

        entry = ManifestEntry(
            tool_id=action.tool_id,
            version=action.version,
            path=str(target),
            sha256=new_hash,
            agent_id=action.agent_id,
            role="canonical" if action.action_type == "write_canonical" else "adapter",
            installed_at=utc_iso_now(),
        )
        entries_by_path[entry.path] = entry.to_dict()
        written.append(entry.to_dict())

    if install_binaries:
        for tid in plan.tools:
            if tid in plan.blocked_tools:
                continue
            tool = catalog.tools[tid]
            if tool.kind != "cli" or not tool.install_commands:
                continue
            probe = probe_tool_cli(tool)
            if probe.available:
                binary_results.append(
                    {"tool_id": tid, "status": "already_installed", "version": probe.version_output}
                )
                continue
            binary_results.append(
                {
                    "tool_id": tid,
                    "status": "manual_command_required",
                    "commands": dict(tool.install_commands),
                    "reason": (
                        "Por seguridad, ATI no ejecuta instaladores de sistema "
                        "automáticamente sin confirmación directa."
                    ),
                }
            )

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


def uninstall_tools(
    *,
    scope: str = "project",
    target_root: Path | None = None,
    home: Path | None = None,
    tool_ids: list[str] | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Desinstala de forma limpia únicamente las entradas registradas en el manifiesto ATI."""
    root = target_root if target_root is not None else Path.cwd()
    state_dir = state_dir_for(scope, root, home=home)
    manifest_file = state_dir / MANIFEST_FILENAME
    backup_root = state_dir / "backups"
    manifest = load_manifest(manifest_file)
    entries = manifest.get("entries", [])

    filter_set = set(tool_ids) if tool_ids else None
    removed: list[str] = []
    skipped: list[dict[str, str]] = []
    remaining: list[dict[str, Any]] = []

    for entry in entries:
        tid = entry.get("tool_id", "")
        path = Path(entry.get("path", ""))
        if filter_set is not None and tid not in filter_set:
            remaining.append(entry)
            continue
        if not path.is_file():
            removed.append(str(path))
            continue
        current_hash = sha256_file(path)
        if current_hash != entry.get("sha256"):
            skipped.append(
                {
                    "path": str(path),
                    "reason": (
                        "El archivo fue modificado manualmente (hash distinto al manifiesto). "
                        "No se elimina por seguridad."
                    ),
                }
            )
            remaining.append(entry)
            continue
        if not dry_run:
            backup_file(path, backup_root)
            path.unlink()
            parent = path.parent
            if parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
        removed.append(str(path))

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
