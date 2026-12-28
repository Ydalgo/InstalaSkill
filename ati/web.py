# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Servidor HTTP local autoalojado para configurar e instalar iua desde el navegador."""

from __future__ import annotations

import json
import secrets
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from ati.catalog import Catalog
from ati.web_handlers import POST_ROUTES, build_state_payload

ASSETS_DIR = Path(__file__).resolve().parent / "web_assets"
STATIC_FILES: dict[str, tuple[str, str]] = {
    "/base.css": ("base.css", "text/css; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/dom.js": ("dom.js", "application/javascript; charset=utf-8"),
    "/render.js": ("render.js", "application/javascript; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}
MAX_BODY_BYTES = 256 * 1024
_CSP = (
    "default-src 'self'; style-src 'self'; script-src 'self'; "
    "img-src 'self' data:; connect-src 'self'"
)


def _resolve_target_root(raw_target: Any, default_target: Path) -> Path:
    if not raw_target or not str(raw_target).strip():
        return default_target
    candidate = Path(str(raw_target).strip()).expanduser()
    return (
        candidate.resolve() if candidate.is_absolute() else (default_target / candidate).resolve()
    )


class IuaHTTPServer(ThreadingHTTPServer):
    """Servidor HTTP local con contexto inyectado de forma tipada."""

    def __init__(
        self,
        addr: tuple[str, int],
        catalog: Catalog,
        default_target: Path,
        session_nonce: str,
        home: Path | None,
    ) -> None:
        self.catalog = catalog
        self.default_target = default_target
        self.session_nonce = session_nonce
        self.home = home
        super().__init__(addr, IuaRequestHandler)


class IuaRequestHandler(BaseHTTPRequestHandler):
    """Manejador HTTP mínimo que delega rutas API en ati.web_handlers."""

    server: IuaHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send_bytes(self, status: int, content_type: str, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", _CSP)
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body)

    def _authorized_post(self) -> bool:
        origin = self.headers.get("Origin")
        port = self.server.server_address[1]
        if origin and origin not in {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Origen no permitido."})
            return False
        if not secrets.compare_digest(
            self.headers.get("X-ATI-Token", ""), self.server.session_nonce
        ):
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Token de sesión inválido."})
            return False
        return True

    def _read_json_body(self) -> dict[str, Any] | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Content-Length inválido."})
            return None
        if length < 0 or length > MAX_BODY_BYTES:
            self._send_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Cuerpo demasiado grande."}
            )
            return None
        try:
            data = json.loads((self.rfile.read(length) if length else b"{}").decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "JSON inválido."})
            return None
        if not isinstance(data, dict):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Se esperaba un objeto JSON."})
            return None
        return data

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
            return
        if path in {"/", "/index.html"}:
            html = (ASSETS_DIR / "index.html").read_text(encoding="utf-8")
            html = html.replace("__ATI_TOKEN__", self.server.session_nonce)
            self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html.encode("utf-8"))
            return
        if path in STATIC_FILES:
            filename, content_type = STATIC_FILES[path]
            self._send_bytes(HTTPStatus.OK, content_type, (ASSETS_DIR / filename).read_bytes())
            return
        if path == "/api/state":
            payload = build_state_payload(
                self.server.catalog, self.server.default_target, home=self.server.home
            )
            self._send_json(HTTPStatus.OK, payload)
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Ruta no encontrada."})

    def do_POST(self) -> None:  # noqa: N802
        if not self._authorized_post():
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if 0 < length <= MAX_BODY_BYTES:
                    self.rfile.read(length)
            except (ValueError, OSError):
                pass
            return
        body = self._read_json_body()
        if body is None:
            return
        route = POST_ROUTES.get(self.path.split("?", 1)[0])
        if route is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint no encontrado."})
            return
        scope = str(body.get("scope", "project"))
        if scope not in {"project", "global"}:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Ámbito inválido."})
            return
        target = _resolve_target_root(body.get("target"), self.server.default_target)
        status, payload = route(self.server.catalog, body, scope, target, self.server.home)
        self._send_json(status, payload)


def create_server(
    catalog: Catalog,
    *,
    target_root: Path | None = None,
    port: int = 8765,
    home: Path | None = None,
) -> tuple[IuaHTTPServer, str, str]:
    """Crea el servidor HTTP local en 127.0.0.1 y devuelve (server, url, nonce)."""
    root = (target_root or Path.cwd()).resolve()
    session_nonce = secrets.token_urlsafe(24)
    server = IuaHTTPServer(("127.0.0.1", port), catalog, root, session_nonce, home)
    return server, f"http://127.0.0.1:{server.server_address[1]}", session_nonce


def serve_web_ui(
    catalog: Catalog,
    *,
    target_root: Path | None = None,
    port: int = 8765,
    open_browser: bool = True,
) -> int:
    """Inicia la interfaz web autoalojada local hasta que el usuario pulse Ctrl+C."""
    server, url, _nonce = create_server(catalog, target_root=target_root, port=port)
    print(f"iua Web UI disponible en: {url}")
    print("Solo accesible desde este equipo (127.0.0.1). Pulsa Ctrl+C para detener.")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor iua detenido.")
    finally:
        server.server_close()
    return 0
