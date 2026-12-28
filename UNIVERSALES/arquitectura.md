# Arquitectura — InstalaSkill (`iua`)

## Capas y módulos
- `catalog/`: fuente declarativa en JSON (`tools.json`, `agents.json`, `profiles.json`, `sources.json`).
- `ati/models.py`: modelos tipados inmutables/dataclasses.
- `ati/catalog.py`: carga, validación y resolución de capacidades.
- `ati/detector.py`: detección de agentes y sondeo de binarios CLI.
- `ati/adapters.py` y `ati/translator.py`: fuente única `.agents/skills/` y adaptación cruzada entre agentes.
- `ati/integrity.py`, `ati/installer.py` y `ati/executor.py`: SHA-256, backups, manifiesto, simulación `--dry-run` e instalación autónoma segura.
- `ati/sync.py` y `ati/auditor.py`: verificación de fuentes fiables, hashes e informes JSON/Markdown.
- `ati/web.py`, `ati/web_assets/`, `ati/wizard.py`, `ati/cli.py`: interfaces delgadas para usuarios noveles y vibecoding.
- `scripts/iua.ps1`, `scripts/iua.cmd`, `scripts/iua.sh`: lanzadores multiplataforma.
