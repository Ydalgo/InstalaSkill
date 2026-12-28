# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Lanzador seguro de consola interactiva (con elevación UAC opcional) para el catálogo."""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ati.catalog import Catalog
from ati.guides import build_post_install_guide
from ati.models import ToolSpec

_ADMIN_PREFIXES = (
    "choco ",
    "winget ",
    "npm install -g ",
)


def allowed_commands_for_tool(tool: ToolSpec) -> set[str]:
    """Devuelve el conjunto exacto de comandos permitidos declarados para una herramienta."""
    allowed: set[str] = set()
    if tool.verify_command:
        allowed.add(" ".join(tool.verify_command))
    for cmd in tool.install_commands.values():
        if cmd:
            allowed.add(cmd)
    for step in build_post_install_guide(tool):
        cmd = step.get("command", "").strip()
        if cmd:
            allowed.add(cmd)
    for step in tool.tutorial_steps:
        cmd = step.get("command", "").strip()
        if cmd:
            allowed.add(cmd)
    return allowed


def command_requires_admin(command: str) -> bool:
    """Determina si un comando suele requerir privilegios elevados (administrador) en Windows."""
    lower = command.strip().lower()
    return any(lower.startswith(prefix) for prefix in _ADMIN_PREFIXES)


def _encode_pwsh_command(command: str, cwd: Path) -> str:
    safe_cwd = str(cwd).replace("'", "''")
    script = f"Set-Location -LiteralPath '{safe_cwd}'; {command}"
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def _build_launch_argv(
    command: str,
    cwd: Path,
    *,
    elevated: bool,
    which_fn: Callable[[str], str | None],
) -> list[str]:
    shell = which_fn("pwsh") or which_fn("powershell")
    if not shell:
        raise OSError("No se encontró PowerShell (pwsh o powershell) en PATH.")
    encoded = _encode_pwsh_command(command, cwd)
    safe_shell = shell.replace("'", "''")
    verb_clause = " -Verb RunAs" if elevated else ""
    launcher = (
        f"Start-Process -FilePath '{safe_shell}' "
        f"-ArgumentList '-NoExit','-NoProfile','-EncodedCommand','{encoded}'"
        f"{verb_clause}"
    )
    return [shell, "-NoProfile", "-Command", launcher]


def launch_step_in_console(
    catalog: Catalog,
    *,
    tool_id: str,
    command: str,
    target_root: Path | None = None,
    elevated: bool = False,
    is_windows: bool | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
    popen_fn: Callable[..., Any] = subprocess.Popen,
) -> tuple[int, dict[str, Any]]:
    """Valida contra allowlist y abre una consola interactiva para ejecutar el comando."""
    tool = catalog.tools.get(tool_id)
    if tool is None:
        return 404, {"status": "not_found", "detail": f"Herramienta desconocida: {tool_id}"}
    cmd = command.strip()
    if cmd not in allowed_commands_for_tool(tool):
        return 403, {
            "status": "blocked",
            "detail": "Comando no autorizado: solo se permiten comandos declarados en el catálogo.",
        }
    needs_admin = command_requires_admin(cmd)
    if needs_admin and not elevated:
        return 200, {
            "status": "needs_elevation",
            "requires_admin": True,
            "tool_id": tool_id,
            "command": cmd,
            "detail": (
                "Este comando puede requerir permisos de administrador. "
                "Confirma para abrir la consola con privilegios elevados (UAC)."
            ),
        }
    cwd = (target_root or Path.cwd()).resolve()
    windows = (os.name == "nt") if is_windows is None else is_windows
    if not windows:
        return 200, {
            "status": "unsupported_os", "requires_admin": needs_admin,
            "tool_id": tool_id, "command": cmd,
            "detail": "El lanzamiento automático de consola con UAC está preparado para Windows.",
        }
    try:
        popen_fn(_build_launch_argv(cmd, cwd, elevated=elevated, which_fn=which_fn))
    except OSError as exc:
        return 500, {
            "status": "failed", "tool_id": tool_id, "command": cmd,
            "detail": f"No se pudo abrir la consola: {exc}",
        }
    mode_label = "como administrador (UAC)" if elevated else "normal"
    return 200, {
        "status": "launched", "tool_id": tool_id, "command": cmd,
        "elevated": elevated, "requires_admin": needs_admin,
        "detail": f"Consola abierta ({mode_label}) ejecutando: {cmd}",
    }
