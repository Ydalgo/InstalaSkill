# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Detección automática de agentes instalados y sondas de herramientas CLI externas."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from ati.catalog import Catalog
from ati.models import DetectedAgent, ToolProbeResult, ToolSpec


def expand_candidate_path(
    raw_path: str, *, home: Path | None = None, base: Path | None = None
) -> Path:
    """Expande `~` o rutas relativas de forma controlada (útil para tests aislados)."""
    if raw_path.startswith("~"):
        root = home if home is not None else Path.home()
        rel = raw_path[1:].lstrip("/\\")
        return root / rel if rel else root
    candidate = Path(raw_path)
    if not candidate.is_absolute() and base is not None:
        return base / candidate
    return candidate


def detect_agents(
    catalog: Catalog,
    *,
    home: Path | None = None,
    project_root: Path | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> list[DetectedAgent]:
    """Detecta qué agentes están instalados en el sistema o presentes en el proyecto."""
    results: list[DetectedAgent] = []
    for agent in catalog.agents.values():
        if agent.id == "generic":
            continue
        reasons: list[str] = []
        for cmd in agent.detect_commands:
            found = which_fn(cmd)
            if found:
                reasons.append(f"CLI en PATH: {found}")
        for raw_path in agent.detect_paths:
            path = expand_candidate_path(raw_path, home=home, base=project_root)
            try:
                if path.exists():
                    reasons.append(f"Ruta detectada: {path}")
            except OSError:
                continue
        results.append(
            DetectedAgent(
                agent_id=agent.id,
                name=agent.name,
                installed=bool(reasons),
                reasons=tuple(reasons),
            )
        )
    return results


def probe_tool_cli(
    tool: ToolSpec,
    *,
    which_fn: Callable[[str], str | None] = shutil.which,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    timeout_seconds: int = 5,
) -> ToolProbeResult:
    """Verifica si el binario CLI de una herramienta está disponible y devuelve versión real."""
    if not tool.verify_command:
        return ToolProbeResult(
            tool_id=tool.id,
            available=False,
            version_output=None,
            executable_path=None,
            error="Herramienta de tipo skill declarativa (sin binario CLI obligatorio).",
        )
    exe = tool.verify_command[0]
    exe_path = which_fn(exe)
    if not exe_path:
        return ToolProbeResult(
            tool_id=tool.id,
            available=False,
            version_output=None,
            executable_path=None,
            error=f"Ejecutable '{exe}' no encontrado en PATH.",
        )
    try:
        completed = run_fn(
            list(tool.verify_command),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return ToolProbeResult(
            tool_id=tool.id,
            available=False,
            version_output=None,
            executable_path=exe_path,
            error=f"No se pudo ejecutar '{' '.join(tool.verify_command)}': {exc}",
        )
    output = (completed.stdout or completed.stderr or "").strip().splitlines()
    first_line = output[0].strip() if output else ""
    if completed.returncode != 0:
        return ToolProbeResult(
            tool_id=tool.id,
            available=False,
            version_output=first_line or None,
            executable_path=exe_path,
            error=f"Código de salida inesperado: {completed.returncode}",
        )
    return ToolProbeResult(
        tool_id=tool.id,
        available=True,
        version_output=first_line or "ok",
        executable_path=exe_path,
        error=None,
    )
