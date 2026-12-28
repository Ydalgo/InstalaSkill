# Seguridad — InstalaSkill (`iua`)

## Controles aplicados
- **Servidor local restringido**: escucha únicamente en `127.0.0.1`.
- **Protección CSRF/Origin**: todos los `POST` exigen `X-ATI-Token` por sesión (comparación constante `secrets.compare_digest`) y `Origin` local.
- **Sin ejecución arbitraria**: `ati/executor.py` solo ejecuta comandos declarados en `catalog/tools.json`, con lista `argv` y sin `shell=True`.
- **CSP e higiene DOM**: `Content-Security-Policy` estricta; `app.js` construye el DOM exclusivamente con `createElement`/`textContent` (sin `innerHTML`).
- **Privacidad explícita**: herramientas no offline que transmiten metadatos (`snyk-agent-scan`) requieren consentimiento explícito del usuario.
- **Cadena de suministro**: inventario `sbom.spdx.json` generado y auditado con NORMA.
