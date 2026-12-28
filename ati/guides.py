# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Guías accionables de configuración posterior para herramientas del catálogo."""

from __future__ import annotations

from ati.models import ToolSpec

_POST_INSTALL_STEPS: dict[str, dict[str, str]] = {
    "playwright-cli": {
        "title": "Instalar navegadores de Playwright",
        "command": "playwright install chromium",
        "note": "Descarga el navegador Chromium necesario para capturas y pruebas E2E.",
    },
    "snyk-agent-scan": {
        "title": "Configurar token en la sesión (sin guardarlo en repos)",
        "command": (
            "[Environment]::SetEnvironmentVariable("
            "'SNYK_TOKEN', Read-Host -Prompt 'SNYK_TOKEN', 'Process')"
        ),
        "note": "Requerido para autenticar el escaneo; no pegues tokens en archivos ni chats.",
    },
    "semgrep": {
        "title": "Ejecutar primer escaneo estático",
        "command": "semgrep --config auto .",
        "note": "Analiza el proyecto actual y devuelve hallazgos verificables.",
    },
    "gitleaks": {
        "title": "Revisar secretos en el repositorio",
        "command": "gitleaks detect --source . --no-banner",
        "note": "Detecta claves, tokens o contraseñas expuestas en archivos o historial Git.",
    },
    "trivy": {
        "title": "Auditar sistema de archivos",
        "command": "trivy fs .",
        "note": "Revisa vulnerabilidades, configuraciones inseguras y secretos.",
    },
    "osv-scanner": {
        "title": "Escanear dependencias",
        "command": "osv-scanner scan source -r .",
        "note": "Comprueba lockfiles y manifiestos frente a la base pública OSV.",
    },
    "syft": {
        "title": "Generar inventario SBOM",
        "command": "syft . -o spdx-json=sbom.spdx.json",
        "note": "Crea un inventario estándar SPDX de componentes y dependencias.",
    },
    "sonarqube": {
        "title": "Conectar con servidor SonarQube",
        "command": "$env:SONAR_HOST_URL = 'http://localhost:9000'",
        "note": "Define la URL de tu servidor SonarQube antes de lanzar sonar-scanner.",
    },
    "impeccable": {
        "title": "Activar revisión automática de interfaz",
        "command": "npx --yes impeccable@1.0.0",
        "note": "Opcional: habilita hooks locales para revisar cambios de UI automáticamente.",
    },
    "ui-ux-pro-max": {
        "title": "Explorar paletas y tipografías",
        "command": "npx --yes ui-ux-pro-max-skill@2.0.0",
        "note": (
            "Opcional: descarga la base local de estilos y patrones UI si aún no está instalada."
        ),
    },
    "ruff": {
        "title": "Verificar código Python",
        "command": "ruff check .",
        "note": "Ejecuta análisis estático rápido de estilo y errores comunes.",
    },
    "axe-core": {
        "title": "Auditar accesibilidad WCAG",
        "command": "axe http://localhost:3000",
        "note": "Sustituye la URL por la dirección local de tu interfaz web.",
    },
    "stryker": {
        "title": "Inicializar pruebas de mutación",
        "command": "npx stryker init",
        "note": "Crea la configuración inicial de Stryker en proyectos JS/TS.",
    },
    "kube-bench": {
        "title": "Ejecutar comprobación CIS en Kubernetes",
        "command": "kube-bench run",
        "note": "Úsalo únicamente en nodos o entornos con acceso al clúster.",
    },
}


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
    specific = _POST_INSTALL_STEPS.get(tool.id)
    if specific:
        steps.append(dict(specific))
    return steps
