"""Ejecutor autónomo y seguro de comandos de instalación declarados en el catálogo ATI."""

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
from ati.models import ToolProbeResult, ToolSpec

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
    status: str  # installed | already_installed | dry_run | unavailable_manager | failed | skipped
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
    if len(snippet) > max_chars:
        return snippet[-max_chars:]
    return snippet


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
    if tool.kind != "cli":
        return BinaryInstallResult(
            tool_id=tool.id,
            status="skipped",
            manager=None,
            command=None,
            exit_code=None,
            stdout_tail="",
            stderr_tail="",
            duration_ms=0,
            version_after=None,
            detail="Es una skill declarativa; ATI gestiona su SKILL.md directamente.",
        )

    probe_before = probe_fn(tool)
    if probe_before.available:
        return BinaryInstallResult(
            tool_id=tool.id,
            status="already_installed",
            manager=None,
            command=None,
            exit_code=0,
            stdout_tail="",
            stderr_tail="",
            duration_ms=0,
            version_after=probe_before.version_output,
            detail=f"Ya disponible en el sistema ({probe_before.version_output}).",
        )

    managers = (
        available_managers
        if available_managers is not None
        else detect_package_managers(which_fn=which_fn)
    )
    manager, command = choose_install_command(tool, managers)
    if not manager or not command:
        return BinaryInstallResult(
            tool_id=tool.id,
            status="unavailable_manager",
            manager=None,
            command=next(iter(tool.install_commands.values()), None),
            exit_code=None,
            stdout_tail="",
            stderr_tail="",
            duration_ms=0,
            version_after=None,
            detail="No hay un gestor de paquetes compatible instalado en este equipo.",
        )

    if dry_run:
        return BinaryInstallResult(
            tool_id=tool.id,
            status="dry_run",
            manager=manager,
            command=command,
            exit_code=None,
            stdout_tail="",
            stderr_tail="",
            duration_ms=0,
            version_after=None,
            detail=f"Se ejecutaría con {manager}: {command}",
        )

    try:
        argv = _build_safe_argv(command, which_fn=which_fn)
    except ValueError as exc:
        return BinaryInstallResult(
            tool_id=tool.id,
            status="failed",
            manager=manager,
            command=command,
            exit_code=None,
            stdout_tail="",
            stderr_tail=str(exc),
            duration_ms=0,
            version_after=None,
            detail=f"Error al preparar el comando: {exc}",
        )

    started = time.monotonic()
    try:
        completed = run_fn(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        duration_ms = int((time.monotonic() - started) * 1000)
        return BinaryInstallResult(
            tool_id=tool.id,
            status="failed",
            manager=manager,
            command=command,
            exit_code=None,
            stdout_tail="",
            stderr_tail=_tail_text(str(exc)),
            duration_ms=duration_ms,
            version_after=None,
            detail=f"Fallo al ejecutar {manager}: {exc}",
        )

    duration_ms = int((time.monotonic() - started) * 1000)
    probe_after = probe_fn(tool) if completed.returncode == 0 else None
    if completed.returncode == 0:
        version_text = probe_after.version_output if probe_after and probe_after.available else None
        return BinaryInstallResult(
            tool_id=tool.id,
            status="installed",
            manager=manager,
            command=command,
            exit_code=0,
            stdout_tail=_tail_text(completed.stdout),
            stderr_tail=_tail_text(completed.stderr),
            duration_ms=duration_ms,
            version_after=version_text,
            detail=(
                f"Instalado con {manager} y verificado ({version_text})."
                if version_text
                else (
                    f"Instalado con {manager} (código 0). Reabre tu terminal si no aparece en PATH."
                )
            ),
        )

    return BinaryInstallResult(
        tool_id=tool.id,
        status="failed",
        manager=manager,
        command=command,
        exit_code=completed.returncode,
        stdout_tail=_tail_text(completed.stdout),
        stderr_tail=_tail_text(completed.stderr),
        duration_ms=duration_ms,
        version_after=None,
        detail=f"El instalador ({manager}) terminó con código {completed.returncode}.",
    )


def build_post_install_guide(tool: ToolSpec) -> list[dict[str, str]]:
    """Genera pasos claros de configuración posterior para cada herramienta."""
    steps: list[dict[str, str]] = []
    if tool.verify_command:
        steps.append(
            {
                "title": "Comprobar instalación",
                "command": " ".join(tool.verify_command),
                "note": "Confirma que la herramienta responde con su versión en tu terminal.",
            }
        )
    if tool.id == "playwright-cli":
        steps.append(
            {
                "title": "Instalar navegadores de Playwright",
                "command": "playwright install chromium",
                "note": "Descarga el navegador Chromium necesario para capturas y pruebas E2E.",
            }
        )
    elif tool.id == "snyk-agent-scan":
        steps.append(
            {
                "title": "Configurar token en la sesión (sin guardarlo en repos)",
                "command": (
                    "[Environment]::SetEnvironmentVariable("
                    "'SNYK_TOKEN', Read-Host -Prompt 'SNYK_TOKEN', 'Process')"
                ),
                "note": (
                    "Requerido para autenticar el escaneo; no pegues tokens en archivos ni chats."
                ),
            }
        )
    elif tool.id == "semgrep":
        steps.append(
            {
                "title": "Ejecutar primer escaneo estático",
                "command": "semgrep --config auto .",
                "note": "Analiza el proyecto actual y devuelve hallazgos verificables.",
            }
        )
    elif tool.id == "gitleaks":
        steps.append(
            {
                "title": "Revisar secretos en el repositorio",
                "command": "gitleaks detect --source . --no-banner",
                "note": (
                    "Detecta claves, tokens o contraseñas expuestas en archivos o historial Git."
                ),
            }
        )
    elif tool.id == "trivy":
        steps.append(
            {
                "title": "Auditar sistema de archivos",
                "command": "trivy fs .",
                "note": "Revisa vulnerabilidades, configuraciones inseguras y secretos.",
            }
        )
    elif tool.id == "osv-scanner":
        steps.append(
            {
                "title": "Escanear dependencias",
                "command": "osv-scanner scan source -r .",
                "note": "Comprueba lockfiles y manifiestos frente a la base pública OSV.",
            }
        )
    elif tool.id == "syft":
        steps.append(
            {
                "title": "Generar inventario SBOM",
                "command": "syft . -o spdx-json=sbom.spdx.json",
                "note": "Crea un inventario estándar SPDX de componentes y dependencias.",
            }
        )
    elif tool.id == "sonarqube":
        steps.append(
            {
                "title": "Conectar con servidor SonarQube",
                "command": "$env:SONAR_HOST_URL = 'http://localhost:9000'",
                "note": "Define la URL de tu servidor SonarQube antes de lanzar sonar-scanner.",
            }
        )
    elif tool.id == "impeccable":
        steps.append(
            {
                "title": "Activar revisión automática de interfaz",
                "command": "npx --yes impeccable@1.0.0",
                "note": (
                    "Opcional: habilita hooks locales para revisar cambios de UI automáticamente."
                ),
            }
        )
    elif tool.id == "ui-ux-pro-max":
        steps.append(
            {
                "title": "Explorar paletas y tipografías",
                "command": "npx --yes ui-ux-pro-max-skill@2.0.0",
                "note": (
                    "Opcional: descarga la base local de estilos y patrones UI "
                    "si aún no está instalada."
                ),
            }
        )
    elif tool.id == "ruff":
        steps.append(
            {
                "title": "Verificar código Python",
                "command": "ruff check .",
                "note": "Ejecuta análisis estático rápido de estilo y errores comunes.",
            }
        )
    elif tool.id == "axe-core":
        steps.append(
            {
                "title": "Auditar accesibilidad WCAG",
                "command": "axe http://localhost:3000",
                "note": "Sustituye la URL por la dirección local de tu interfaz web.",
            }
        )
    elif tool.id == "stryker":
        steps.append(
            {
                "title": "Inicializar pruebas de mutación",
                "command": "npx stryker init",
                "note": "Crea la configuración inicial de Stryker en proyectos JS/TS.",
            }
        )
    elif tool.id == "kube-bench":
        steps.append(
            {
                "title": "Ejecutar comprobación CIS en Kubernetes",
                "command": "kube-bench run",
                "note": "Úsalo únicamente en nodos o entornos con acceso al clúster.",
            }
        )
    return steps
