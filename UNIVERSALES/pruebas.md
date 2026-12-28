# Pruebas y Verificación — InstalaSkill (`iua`)

## Estrategia
Cada módulo de `ati/` cuenta con pruebas unitarias o de contrato en `tests/`:
- `test_catalog.py`, `test_detector.py`, `test_adapters.py`, `test_translator.py`
- `test_integrity.py`, `test_installer.py`, `test_executor.py`
- `test_auditor.py`, `test_sync.py`, `test_wizard.py`, `test_cli.py`, `test_web.py`

## Comandos oficiales
- `ruff check ati tests`
- `pytest`
- `node --check ati/web_assets/app.js`
- `norma --detalle minimo auditar seguridad`
