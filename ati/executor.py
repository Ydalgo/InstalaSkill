# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Ejecutor autónomo y seguro de comandos de instalación declarados en el catálogo."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

from ati.detector import probe_tool_cli
from ati.guides import build_post_install_guide
from ati.models import ToolProbeResult, ToolSpec

__all__ = [
    "BinaryInstallResult",
    "build_post_install_guide",
    "choose_install_command",
    "detect_package_managers",
    "execute_binary_install",
]

_MANAGER_BINARIES: dict[str, str] = {
    "winget": "winget",
    "scoop": "scoop",
    "choco": "choco",
    "pip": "python",
    "npm": "npm",
    "uv": "uvx",
    "go": "go",
    "git": "git",
    "generic": "npx",
}
_WINDOWS_PRIORITY = ("winget", "scoop", "choco", "pip", "npm", "uv", "go", "git", "generic")
_POSIX_PRIORITY = ("pip", "npm", "uv", "go", "git", "generic")


@dataclass(frozen=True)
class BinaryInstallResult:
    """Resultado verificable de instalar (o simular) un binario/paquete externo."""

    tool_id: str
    status: str  # installed|already_installed|dry_run|unavailable_manager|failed|skipped
    manager: str | None
    command: str | None
    exit_code: int | None
    stdout_tail: str
    stderr_tail: str
    duration_ms: int
    version_after: str | None
    detail: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def detect_package_managers(
    *,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> dict[str, str]:
    """Detecta los gestores de paquetes disponibles en PATH."""
    available: dict[str, str] = {}
    for manager, binary in _MANAGER_BINARIES.items():
        if manager == "pip":
            available[manager] = sys.executable
            continue
        found = which_fn(binary)
        if found:
            available[manager] = found
    return available


def choose_install_command(
    tool: ToolSpec,
    available_managers: dict[str, str],
    *,
    is_windows: bool | None = None,
) -> tuple[str | None, str | None]:
    """Elige el mejor comando declarado en el catálogo según los gestores disponibles."""
    if not tool.install_commands:
        return None, None
    windows = (os.name == "nt") if is_windows is None else is_windows
    priority = _WINDOWS_PRIORITY if windows else _POSIX_PRIORITY
    for manager in priority:
        if manager in tool.install_commands and manager in available_managers:
            return manager, tool.install_commands[manager]
    for manager, cmd in tool.install_commands.items():
        if manager in available_managers:
            return manager, cmd
    return None, None


def _build_safe_argv(
    command: str,
    *,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> list[str]:
    """Convierte un comando del catálogo en argv sin shell ni expansión peligrosa."""
    tokens = shlex.split(command, posix=os.name != "nt")
    cleaned = [tok.strip('"') if os.name == "nt" else tok for tok in tokens]
    if not cleaned:
        raise ValueError("Comando de instalación vacío.")
    head = cleaned[0]
    if head in {"python", "python3"}:
        cleaned[0] = sys.executable
        return cleaned
    resolved = which_fn(head)
    if resolved:
        cleaned[0] = resolved
    return cleaned


def _tail_text(text: str | None, max_lines: int = 8, max_chars: int = 600) -> str:
    if not text:
        return ""
    lines = [line.rstrip() for line in text.strip().splitlines()]
    snippet = "\n".join(lines[-max_lines:])
    return snippet[-max_chars:] if len(snippet) > max_chars else snippet


def _simple_result(tool_id: str, status: str, detail: str, **extra: Any) -> BinaryInstallResult:
    return BinaryInstallResult(
        tool_id=tool_id,
        status=status,
        manager=extra.get("manager"),
        command=extra.get("command"),
        exit_code=extra.get("exit_code"),
        stdout_tail=extra.get("stdout_tail", ""),
        stderr_tail=extra.get("stderr_tail", ""),
        duration_ms=extra.get("duration_ms", 0),
        version_after=extra.get("version_after"),
        detail=detail,
    )


def _run_and_finalize(
    tool: ToolSpec,
    manager: str,
    command: str,
    argv: list[str],
    *,
    timeout_seconds: int,
    run_fn: Callable[..., subprocess.CompletedProcess[str]],
    probe_fn: Callable[[ToolSpec], ToolProbeResult],
) -> BinaryInstallResult:
    started = time.monotonic()
    try:
        completed = run_fn(
            argv, capture_output=True, text=True, timeout=timeout_seconds, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        elapsed = int((time.monotonic() - started) * 1000)
        return _simple_result(
            tool.id,
            "failed",
            f"Fallo al ejecutar {manager}: {exc}",
            manager=manager,
            command=command,
            stderr_tail=_tail_text(str(exc)),
            duration_ms=elapsed,
        )
    elapsed = int((time.monotonic() - started) * 1000)
    if completed.returncode != 0:
        return _simple_result(
            tool.id,
            "failed",
            f"El instalador ({manager}) terminó con código {completed.returncode}.",
            manager=manager,
            command=command,
            exit_code=completed.returncode,
            stdout_tail=_tail_text(completed.stdout),
            stderr_tail=_tail_text(completed.stderr),
            duration_ms=elapsed,
        )
    probe_after = probe_fn(tool)
    version_text = probe_after.version_output if probe_after.available else None
    detail = (
        f"Instalado con {manager} y verificado ({version_text})."
        if version_text
        else f"Instalado con {manager} (código 0). Reabre tu terminal si no aparece en PATH."
    )
    return _simple_result(
        tool.id,
        "installed",
        detail,
        manager=manager,
        command=command,
        exit_code=0,
        stdout_tail=_tail_text(completed.stdout),
        stderr_tail=_tail_text(completed.stderr),
        duration_ms=elapsed,
        version_after=version_text,
    )


def _preflight_binary(
    tool: ToolSpec,
    available_managers: dict[str, str] | None,
    which_fn: Callable[[str], str | None],
    probe_fn: Callable[[ToolSpec], ToolProbeResult],
) -> tuple[BinaryInstallResult | None, str | None, str | None]:
    if tool.kind != "cli":
        return (
            _simple_result(tool.id, "skipped", "Skill declarativa gestionada por iua."),
            None,
            None,
        )
    probe_before = probe_fn(tool)
    if probe_before.available:
        msg = f"Ya disponible en el sistema ({probe_before.version_output})."
        return (
            _simple_result(
                tool.id,
                "already_installed",
                msg,
                exit_code=0,
                version_after=probe_before.version_output,
            ),
            None,
            None,
        )
    managers = (
        available_managers
        if available_managers is not None
        else detect_package_managers(which_fn=which_fn)
    )
    manager, command = choose_install_command(tool, managers)
    if not manager or not command:
        fallback = next(iter(tool.install_commands.values()), None)
        return (
            _simple_result(
                tool.id, "unavailable_manager", "Sin gestor compatible en PATH.", command=fallback
            ),
            None,
            None,
        )
    return None, manager, command


def execute_binary_install(
    tool: ToolSpec,
    *,
    available_managers: dict[str, str] | None = None,
    dry_run: bool = False,
    timeout_seconds: int = 180,
    which_fn: Callable[[str], str | None] = shutil.which,
    run_fn: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    probe_fn: Callable[[ToolSpec], ToolProbeResult] = probe_tool_cli,
) -> BinaryInstallResult:
    """Ejecuta de forma segura el instalador declarado para una herramienta CLI."""
    early, manager, command = _preflight_binary(tool, available_managers, which_fn, probe_fn)
    if early is not None or not manager or not command:
        return early  # type: ignore[return-value]
    if dry_run:
        return _simple_result(
            tool.id,
            "dry_run",
            f"Se ejecutaría con {manager}: {command}",
            manager=manager,
            command=command,
        )
    try:
        argv = _build_safe_argv(command, which_fn=which_fn)
    except ValueError as exc:
        return _simple_result(
            tool.id,
            "failed",
            f"Error al preparar el comando: {exc}",
            manager=manager,
            command=command,
            stderr_tail=str(exc),
        )
    return _run_and_finalize(
        tool,
        manager,
        command,
        argv,
        timeout_seconds=timeout_seconds,
        run_fn=run_fn,
        probe_fn=probe_fn,
    )
