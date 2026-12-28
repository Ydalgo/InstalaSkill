# Criptografía e Integridad — InstalaSkill (`iua`)

- **Hashing**: se utiliza `SHA-256` (`hashlib.sha256`) para verificar integridad de archivos gestionados en `ati-manifest.json`, detectar modificaciones manuales antes de desinstalar y comprobar el estado en `iua sync`.
- **Aleatoriedad**: los tokens de sesión de la interfaz web local se generan con `secrets.token_urlsafe(24)` (CSPRNG del sistema operativo) y se comparan con `secrets.compare_digest`.
- **Secretos**: el proyecto no almacena claves privadas, contraseñas ni tokens en el repositorio.
