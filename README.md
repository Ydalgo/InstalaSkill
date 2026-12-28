# iua — InstalaSkill

Repositorio oficial: https://github.com/Ydalgo/InstalaSkill

Instalador universal, modular y verificable de capacidades para agentes de programación compatible con **OpenCode**, **Antigravity**, **Claude Code**, **Codex** y futuros agentes mediante adaptadores declarativos.

Filosofía: herramientas profesionales, verificables, modulares y sin llenar innecesariamente el contexto de los modelos. **Ningún agente puede declarar una auditoría superada sin evidencias verificables.**

## Inicio rápido (`iua`)

Sin parámetros, `iua` abre la **interfaz web autoalojada local** en `http://127.0.0.1:8765`:

```powershell
# Windows (PowerShell)
.\scripts\iua.ps1

# Windows (CMD)
.\scripts\iua.cmd

# Linux / macOS
./scripts/iua.sh
```

Con parámetros, `iua` funciona como CLI para **vibecoding**:

```powershell
# Verificar actualizaciones de fuentes fiables y hashes SHA-256 ya instalados
.\scripts\iua.ps1 sync

# Ver fuentes fiables configuradas para ampliar el catálogo
.\scripts\iua.ps1 sources

# Listar herramientas, módulos, perfiles o agentes
.\scripts\iua.ps1 list tools
.\scripts\iua.ps1 list profiles

# Detectar agentes instalados
.\scripts\iua.ps1 detect

# Simular instalación sin tocar el disco
.\scripts\iua.ps1 install --profile starter --dry-run

# Instalar un perfil o módulos concretos en un proyecto
.\scripts\iua.ps1 install --profile gui-web --agent antigravity --target .

# Auditar integridad, duplicados y generar informe JSON/Markdown
.\scripts\iua.ps1 audit --check-binaries --save

# Asistente interactivo en terminal (alternativa a la web)
.\scripts\iua.ps1 wizard
```

## Qué incluye la web autoalojada

- **Sincronización al arranque**: comprueba fuentes fiables (`catalog/sources.json`) sin bloquear el uso offline y verifica si el **hash SHA-256** de cada herramienta ya instalada sigue intacto o cambió.
- **Catálogo valorado para noveles**: puntuación (`★ /5`), **licencia** con explicación sencilla, **URL oficial**, **dependencias externas necesarias**, **consejos de uso** y **ejemplos listos para copiar** una vez instalada la skill.
- **Adaptación automática entre agentes**: si instalas una skill pensada originalmente para `claude-code` (por ejemplo rutas `.claude/skills/` o `CLAUDE.md`) en `antigravity`, `opencode` o `codex`, `iua` adapta automáticamente las rutas y referencias de instrucciones.
- **Instalación autónoma y segura**: solo ejecuta comandos declarados en `catalog/tools.json`, sin `shell=True`, escucha únicamente en `127.0.0.1`, protege los `POST` con token de sesión y exige consentimiento explícito para herramientas que transmiten metadatos (`snyk-agent-scan`).

## Catálogo inicial y privacidad

| Módulo | Herramientas | Valoración | Licencia | Notas |
| --- | --- | --- | --- | --- |
| `design` | Impeccable, UI UX Pro Max, axe-core | 4.7–4.9 | MIT / MPL-2.0 | Sistemas visuales, hooks UI y accesibilidad WCAG |
| `security` | Trail of Bits Skills, Semgrep, Trivy, Gitleaks, kube-bench | 4.4–4.9 | CC-BY-SA / LGPL / Apache / MIT | Trail of Bits auto-adaptada desde `claude-code`; `gitleaks` en mantenimiento |
| `browser` | Playwright CLI | 4.9 | Apache-2.0 | CLI compacta orientada a agentes (evita MCP pesados) |
| `agents` | Snyk Agent Scan | 4.4 | Apache-2.0 | **No offline**: transmite metadatos a Snyk; bloqueada sin consentimiento explícito |
| `dependencies` | OSV-Scanner, Syft | 4.6–4.7 | Apache-2.0 | Vulnerabilidades en dependencias y SBOM |
| `quality` | Ruff, SonarQube Scanner | 4.3–4.9 | MIT / LGPL-3.0 | Calidad Python y deuda técnica |
| `testing` | Stryker Mutator | 4.5 | Apache-2.0 | Pruebas de mutación |

## Pruebas

```powershell
ruff check ati tests
pytest
node --check ati/web_assets/app.js
```
