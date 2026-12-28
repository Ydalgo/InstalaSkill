# AGENTS.md — InstalaSkill (`iua`)

Guía breve para agentes de programación que trabajen en `https://github.com/Ydalgo/InstalaSkill`.

## Principios
- **Sin dependencias externas en runtime**: el núcleo `ati/` usa solo la biblioteca estándar de Python 3.10+.
- **Entradas delgadas**: `ati/cli.py` y `ati/__main__.py` delegan toda la lógica en módulos cohesivos (`catalog`, `detector`, `adapters`, `translator`, `integrity`, `installer`, `executor`, `auditor`, `sync`, `web`, `wizard`).
- **Seguridad local por defecto**: la web se enlaza solo a `127.0.0.1`, protege `POST` con `X-ATI-Token`, valida `Origin` y no usa `shell=True` ni `innerHTML`.
- **Evidencia verificable**: ninguna auditoría se marca `passed` sin evidencias verificables (hashes SHA-256, códigos de salida o versión real).

## Comandos habituales
- `.\scripts\iua.ps1`: abre la web autoalojada local (`http://127.0.0.1:8765`).
- `.\scripts\iua.ps1 sync`: verifica fuentes fiables y hashes SHA-256 de lo instalado.
- `ruff check ati tests` y `pytest` y `node --check ati/web_assets/app.js`.
- `norma preflight` antes de editar y `norma --detalle minimo ejecutar --flujo entrega` antes de entregar.
