# CHANGELOG

## [0.2.0] - 2026-12-28
### Añadido
- Lanzadores `iua` (`scripts/iua.ps1`, `scripts/iua.cmd`, `scripts/iua.sh`) y script `iua` en `pyproject.toml`.
- Interfaz web autoalojada local (`ati/web.py`, `ati/web_assets/`) con `127.0.0.1`, token de sesión y CSP estricta.
- Ejecutor autónomo seguro de binarios CLI (`ati/executor.py`) sin `shell=True`.
- Catálogo enriquecido (`catalog/tools.json`) con valoraciones, licencias, dependencias externas, consejos y ejemplos de uso.
- Escaparate destacado **★ Suite Ydalgo** con las 9 aplicaciones reales de `https://github.com/Ydalgo/` y sus tutoriales paso a paso.
- Registro de fuentes fiables (`catalog/sources.json`), sincronización al arranque y verificación de hashes SHA-256 (`ati/sync.py`).
- Adaptador cruzado de skills entre agentes (`ati/translator.py`).
- Adopción del estándar NORMA (`.norma/`, SPDX/REUSE, SBOM y documentación obligatoria).

## [0.1.0] - 2026-12-28
### Añadido
- Núcleo inicial modular (`ati/`) para OpenCode, Antigravity, Claude Code, Codex y adaptador genérico `.agents/skills/`.
- Asistente interactivo para usuarios noveles (`ati/wizard.py`).
- Auditoría basada en evidencias e informes JSON/Markdown (`ati/auditor.py`).
