# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Autoactualizador git propio de iua y detección/actualización desatendida de herramientas."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from ati.auditor import audit_installation, write_audit_report
from ati.catalog import Catalog
from ati.detector import probe_tool_cli
from ati.executor import detect_package_managers, execute_binary_install
from ati.installer import (
    apply_install_plan,
    build_install_plan,
    load_manifest,
    manifest_path_for,
    state_dir_for,
)
from ati.models import ToolProbeResult, ToolSpec

APP_REPO_ROOT = Path(__file__).resolve().parent.parent
_SEMVER_RE = re.compile(r"(\d+\.\d+(?:\.\d+)?)")


def _run_git(
    args: list[str],
    repo_root: Path,
    *,
    timeout: int = 10,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> subprocess.CompletedProcess[str]:
    return run_fn(
        ["git", *args],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _parse_version(text: str | None) -> tuple[int, ...] | None:
    if not text:
        return None
    match = _SEMVER_RE.search(text)
    return tuple(int(part) for part in match.group(1).split(".")) if match else None


def _base_payload(root: Path, status: str, detail: str, **extra: Any) -> dict[str, Any]:
    return {
        "status": status,
        "repo_root": str(root),
        "local_sha": extra.get("local_sha"),
        "remote_sha": extra.get("remote_sha"),
        "commits_behind": extra.get("commits_behind", 0),
        "dirty": extra.get("dirty", False),
        "detail": detail,
    }


def _git_fetch(
    root: Path,
    remote: str,
    branch: str,
    run_fn: Callable[..., subprocess.CompletedProcess[str]],
) -> tuple[bool, str]:
    try:
        res = _run_git(["fetch", "--quiet", remote, branch], root, timeout=15, run_fn=run_fn)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"No se pudo conectar con {remote}/{branch}: {exc}"
    if res.returncode != 0:
        return False, (res.stderr or "Sin conexión con el remoto Git.").strip()[:200]
    return True, ""


def check_self_update(
    *,
    repo_root: Path | None = None,
    remote: str = "origin",
    branch: str = "main",
    fetch: bool = True,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> dict[str, Any]:
    """Comprueba mediante git si hay una versión nueva de iua en el remoto."""
    root = repo_root or APP_REPO_ROOT
    if not (root / ".git").exists():
        return _base_payload(root, "not_git_repo", "La carpeta no es un repositorio Git.")
    try:
        local = _run_git(["rev-parse", "--short", "HEAD"], root, run_fn=run_fn).stdout.strip()
        dirty = bool(_run_git(["status", "--porcelain"], root, run_fn=run_fn).stdout.strip())
    except (OSError, subprocess.SubprocessError) as exc:
        return _base_payload(root, "error", f"No se pudo consultar git local: {exc}")
    if fetch:
        ok, err_msg = _git_fetch(root, remote, branch, run_fn)
        if not ok:
            return _base_payload(root, "offline", err_msg, local_sha=local or None, dirty=dirty)
    try:
        rem = _run_git(
            ["rev-parse", "--short", f"{remote}/{branch}"], root, run_fn=run_fn
        ).stdout.strip()
        cnt = _run_git(
            ["rev-list", "--count", f"HEAD..{remote}/{branch}"], root, run_fn=run_fn
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError) as exc:
        return _base_payload(root, "error", f"Error remoto: {exc}", local_sha=local or None)
    behind = int(cnt) if cnt.isdigit() else 0
    status = "update_available" if behind > 0 else "up_to_date"
    detail = (
        f"Hay {behind} commit(s) nuevo(s) en {remote}/{branch}."
        if behind > 0
        else f"iua está actualizado ({local or 'HEAD'})."
    )
    return _base_payload(
        root,
        status,
        detail,
        local_sha=local or None,
        remote_sha=rem or None,
        commits_behind=behind,
        dirty=dirty,
    )


def apply_self_update(
    *,
    repo_root: Path | None = None,
    remote: str = "origin",
    branch: str = "main",
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> dict[str, Any]:
    """Autoactualiza iua usando exclusivamente fast-forward seguro (git pull --ff-only)."""
    root = repo_root or APP_REPO_ROOT
    check = check_self_update(
        repo_root=root, remote=remote, branch=branch, fetch=True, run_fn=run_fn
    )
    if check["status"] != "update_available":
        return {**check, "updated": False}
    if check["dirty"]:
        return {
            **check,
            "status": "dirty_working_tree",
            "updated": False,
            "detail": "Hay cambios locales sin guardar; confirma cambios antes de autoactualizar.",
        }
    try:
        pull_res = _run_git(["pull", "--ff-only", remote, branch], root, timeout=30, run_fn=run_fn)
    except (OSError, subprocess.SubprocessError) as exc:
        return {**check, "status": "failed", "updated": False, "detail": f"Fallo: {exc}"}
    if pull_res.returncode != 0:
        msg = (pull_res.stderr or pull_res.stdout or "Error en pull --ff-only.").strip()[:240]
        return {**check, "status": "failed", "updated": False, "detail": msg}
    after = _run_git(["rev-parse", "--short", "HEAD"], root, run_fn=run_fn).stdout.strip() or None
    return {
        "status": "updated",
        "updated": True,
        "repo_root": str(root),
        "before_sha": check["local_sha"],
        "after_sha": after,
        "local_sha": after,
        "remote_sha": check["remote_sha"],
        "commits_behind": 0,
        "dirty": False,
        "detail": f"iua actualizado ({check['local_sha']} -> {after}). Reinicia la web.",
    }


def _evaluate_tool_update(
    tool: ToolSpec, probe: ToolProbeResult, manifest_versions: dict[str, str]
) -> dict[str, Any]:
    target_v = tool.pinned_version
    manifest_v = manifest_versions.get(tool.id)
    skill_outdated = bool(manifest_v and manifest_v != target_v)
    if not probe.available:
        status = "skill_outdated" if skill_outdated else "not_installed"
        return {
            "tool_id": tool.id,
            "name": tool.name,
            "kind": tool.kind,
            "status": status,
            "current_version": manifest_v,
            "target_version": target_v,
            "needs_update": skill_outdated,
        }
    cur_t, tgt_t = _parse_version(probe.version_output), _parse_version(target_v)
    if cur_t and tgt_t and cur_t < tgt_t:
        status, needs = "update_available", True
    elif skill_outdated:
        status, needs = "skill_outdated", True
    elif cur_t and tgt_t:
        status, needs = "up_to_date", False
    else:
        status, needs = "unknown_version", False
    return {
        "tool_id": tool.id,
        "name": tool.name,
        "kind": tool.kind,
        "status": status,
        "current_version": probe.version_output,
        "target_version": target_v,
        "needs_update": needs,
    }


def check_tools_updates(
    catalog: Catalog,
    *,
    scope: str = "project",
    target_root: Path | None = None,
    home: Path | None = None,
    probe_fn: Callable[[ToolSpec], ToolProbeResult] = probe_tool_cli,
) -> dict[str, Any]:
    """Compara versiones reales de binarios y manifiestos frente al catálogo fijado."""
    root = (target_root or Path.cwd()).resolve()
    manifest = load_manifest(manifest_path_for(scope, root, home=home))
    manifest_versions = {
        str(e["tool_id"]): str(e.get("version", ""))
        for e in manifest.get("entries", [])
        if isinstance(e, dict) and "tool_id" in e
    }
    tools = list(catalog.tools.values())
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(tools)))) as pool:
        probes = list(pool.map(probe_fn, tools))
    items = [
        _evaluate_tool_update(t, p, manifest_versions) for t, p in zip(tools, probes, strict=True)
    ]
    outdated = [item for item in items if item["needs_update"]]
    return {
        "items": items,
        "outdated_ids": [item["tool_id"] for item in outdated],
        "summary": {
            "total": len(items),
            "needs_update": len(outdated),
            "up_to_date": sum(1 for i in items if i["status"] == "up_to_date"),
        },
    }


def _update_outdated_binaries(
    catalog: Catalog,
    outdated_ids: list[str],
    blocked: list[str],
    run_fn: Callable[..., subprocess.CompletedProcess[str]],
    probe_fn: Callable[[ToolSpec], ToolProbeResult],
) -> list[dict[str, Any]]:
    managers = detect_package_managers()
    return [
        execute_binary_install(
            catalog.tools[tid],
            available_managers=managers,
            dry_run=False,
            run_fn=run_fn,
            probe_fn=probe_fn,
        ).to_dict()
        for tid in outdated_ids
        if tid in catalog.tools and tid not in blocked
    ]


def run_unattended_updates(
    catalog: Catalog,
    *,
    scope: str = "project",
    target_root: Path | None = None,
    agent_ids: list[str] | None = None,
    home: Path | None = None,
    allow_network_tools: bool = False,
    probe_fn: Callable[[ToolSpec], ToolProbeResult] = probe_tool_cli,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
) -> dict[str, Any]:
    """Actualiza de forma desatendida todas las skills/herramientas con versión pendiente."""
    root = (target_root or Path.cwd()).resolve()
    outdated_ids = check_tools_updates(
        catalog, scope=scope, target_root=root, home=home, probe_fn=probe_fn
    )["outdated_ids"]
    if not outdated_ids:
        return {
            "updated_count": 0,
            "outdated_ids": [],
            "binary_results": [],
            "audit": None,
            "detail": "No hay herramientas o skills con actualización pendiente.",
        }
    plan = build_install_plan(
        catalog,
        tool_ids=outdated_ids,
        agent_ids=agent_ids or ["generic"],
        scope=scope,
        target_root=root,
        home=home,
        allow_network_tools=allow_network_tools,
    )
    apply_res = apply_install_plan(catalog, plan, dry_run=False, home=home)
    bin_results = _update_outdated_binaries(
        catalog, outdated_ids, plan.blocked_tools, run_fn, probe_fn
    )
    audit = audit_installation(
        catalog, scope=scope, target_root=root, home=home, check_binaries=True
    )
    jpath, mpath = write_audit_report(audit, state_dir_for(scope, root, home=home) / "reports")
    return {
        "updated_count": len(outdated_ids),
        "outdated_ids": outdated_ids,
        "apply": apply_res,
        "binary_results": bin_results,
        "audit": audit.to_dict(),
        "report_json": str(jpath),
        "report_md": str(mpath),
        "detail": f"Actualización desatendida completada ({len(outdated_ids)} elemento(s)).",
    }
