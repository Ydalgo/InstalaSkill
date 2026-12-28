"""Servidor HTTP local autoalojado para configurar e instalar ATI desde el navegador."""

from __future__ import annotations

import json
import secrets
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from ati.auditor import audit_installation, write_audit_report
from ati.catalog import Catalog
from ati.detector import detect_agents, probe_tool_cli
from ati.executor import (
    build_post_install_guide,
    choose_install_command,
    detect_package_managers,
    execute_binary_install,
)
from ati.installer import apply_install_plan, build_install_plan, state_dir_for, uninstall_tools
from ati.sync import check_catalog_updates, load_trusted_sources

ASSETS_DIR = Path(__file__).resolve().parent / "web_assets"
STATIC_FILES: dict[str, tuple[str, str]] = {
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}
MAX_BODY_BYTES = 256 * 1024


def _build_state_payload(
    catalog: Catalog,
    target_root: Path,
    *,
    scope: str = "project",
    home: Path | None = None,
) -> dict[str, Any]:
    detected = detect_agents(catalog, home=home, project_root=target_root)
    managers = detect_package_managers()
    tool_list = list(catalog.tools.values())
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(tool_list)))) as pool:
        probes = list(pool.map(probe_tool_cli, tool_list))
    tools_payload: list[dict[str, Any]] = []
    for tool, probe in zip(tool_list, probes, strict=True):
        selected_mgr, selected_cmd = choose_install_command(tool, managers)
        tools_payload.append(
            {
                "id": tool.id,
                "name": tool.name,
                "module": tool.module,
                "kind": tool.kind,
                "priority": tool.priority,
                "pinned_version": tool.pinned_version,
                "description": tool.description,
                "source_url": tool.source_url,
                "offline": tool.offline,
                "requires_consent": tool.requires_consent,
                "privacy_warning": tool.privacy_warning,
                "maintenance_note": tool.maintenance_note,
                "supported_agents": list(tool.supported_agents),
                "context_impact": tool.context_impact,
                "verify_command": list(tool.verify_command) if tool.verify_command else None,
                "install_commands": dict(tool.install_commands),
                "tags": list(tool.tags),
                "rating": tool.rating,
                "rating_label": tool.rating_label,
                "license": tool.license,
                "license_note": tool.license_note,
                "tips": list(tool.tips),
                "usage_examples": list(tool.usage_examples),
                "external_deps": list(tool.external_deps),
                "origin_format": tool.origin_format,
                "vibecoding_integration": tool.vibecoding_integration,
                "featured": tool.featured,
                "tutorial_steps": [dict(step) for step in tool.tutorial_steps],
                "installed_binary": probe.available,
                "binary_version": probe.version_output,
                "selected_manager": selected_mgr,
                "selected_command": selected_cmd,
                "post_install_guide": build_post_install_guide(tool),
            }
        )

    audit = audit_installation(catalog, scope=scope, target_root=target_root, home=home)
    official_repo, sources = load_trusted_sources(catalog.catalog_dir)
    return {
        "official_repo": official_repo,
        "trusted_sources": [s.to_dict() for s in sources],
        "default_target": str(target_root),
        "scope": scope,
        "modules": catalog.list_modules(),
        "package_managers": sorted(managers.keys()),
        "agents": [
            {
                **catalog.agents[d.agent_id].to_dict(),
                "installed": d.installed,
                "reasons": list(d.reasons),
            }
            for d in detected
        ]
        + [
            {
                **catalog.agents["generic"].to_dict(),
                "installed": True,
                "reasons": ["Estándar compartido .agents/skills/"],
            }
        ],
        "profiles": [p.to_dict() for p in catalog.profiles.values()],
        "tools": tools_payload,
        "audit": audit.to_dict(),
    }


def _resolve_target_root(raw_target: Any, default_target: Path) -> Path:
    if not raw_target or not str(raw_target).strip():
        return default_target
    candidate = Path(str(raw_target).strip()).expanduser()
    return (
        candidate.resolve() if candidate.is_absolute() else (default_target / candidate).resolve()
    )


def _create_handler_class(
    catalog: Catalog,
    default_target: Path,
    session_token: str,
    home: Path | None,
) -> type[BaseHTTPRequestHandler]:
    class ATIRequestHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Silenciar logs de acceso ruidosos en consola para usuarios noveles.
            return

        def _send_security_headers(self) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self'; script-src 'self'; "
                "img-src 'self' data:; connect-src 'self'",
            )

        def _send_bytes(self, status: int, content_type: str, data: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self._send_security_headers()
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
            self._send_bytes(status, "application/json; charset=utf-8", body)

        def _origin_is_local(self) -> bool:
            origin = self.headers.get("Origin")
            if not origin:
                return True
            port = self.server.server_address[1]
            return origin in {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

        def _authorized_post(self) -> bool:
            if not self._origin_is_local():
                self._send_json(HTTPStatus.FORBIDDEN, {"error": "Origen no permitido."})
                return False
            provided = self.headers.get("X-ATI-Token", "")
            if not secrets.compare_digest(provided, session_token):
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
            raw = self.rfile.read(length) if length else b"{}"
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "JSON inválido."})
                return None
            if not isinstance(data, dict):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Se esperaba un objeto JSON."})
                return None
            return data

        def do_GET(self) -> None:  # noqa: N802
            path = self.path.split("?", 1)[0]
            if path in {"/", "/index.html"}:
                html_path = ASSETS_DIR / "index.html"
                html = html_path.read_text(encoding="utf-8").replace("__ATI_TOKEN__", session_token)
                self._send_bytes(HTTPStatus.OK, "text/html; charset=utf-8", html.encode("utf-8"))
                return
            if path in STATIC_FILES:
                filename, content_type = STATIC_FILES[path]
                asset_path = ASSETS_DIR / filename
                self._send_bytes(HTTPStatus.OK, content_type, asset_path.read_bytes())
                return
            if path == "/api/state":
                payload = _build_state_payload(catalog, default_target, home=home)
                self._send_json(HTTPStatus.OK, payload)
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Ruta no encontrada."})

        def do_POST(self) -> None:  # noqa: N802
            if not self._authorized_post():
                return
            path = self.path.split("?", 1)[0]
            body = self._read_json_body()
            if body is None:
                return

            scope = str(body.get("scope", "project"))
            if scope not in {"project", "global"}:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Ámbito inválido."})
                return
            target = _resolve_target_root(body.get("target"), default_target)

            if path == "/api/plan":
                tool_ids = [str(t) for t in body.get("tool_ids", [])]
                agent_ids = [str(a) for a in body.get("agent_ids", [])] or ["generic"]
                allow_network = bool(body.get("allow_network_tools", False))
                install_binaries = bool(body.get("install_binaries", True))
                try:
                    plan = build_install_plan(
                        catalog,
                        tool_ids=tool_ids,
                        agent_ids=agent_ids,
                        scope=scope,
                        target_root=target,
                        home=home,
                        allow_network_tools=allow_network,
                    )
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return
                binary_previews = (
                    [
                        execute_binary_install(catalog.tools[tid], dry_run=True).to_dict()
                        for tid in tool_ids
                        if tid in catalog.tools and tid not in plan.blocked_tools
                    ]
                    if install_binaries
                    else []
                )
                self._send_json(
                    HTTPStatus.OK,
                    {"plan": plan.to_dict(), "binary_previews": binary_previews},
                )
                return

            if path == "/api/install":
                tool_ids = [str(t) for t in body.get("tool_ids", [])]
                agent_ids = [str(a) for a in body.get("agent_ids", [])] or ["generic"]
                allow_network = bool(body.get("allow_network_tools", False))
                install_binaries = bool(body.get("install_binaries", True))
                if not tool_ids:
                    self._send_json(
                        HTTPStatus.BAD_REQUEST,
                        {"error": "Selecciona al menos una herramienta antes de instalar."},
                    )
                    return
                try:
                    plan = build_install_plan(
                        catalog,
                        tool_ids=tool_ids,
                        agent_ids=agent_ids,
                        scope=scope,
                        target_root=target,
                        home=home,
                        allow_network_tools=allow_network,
                    )
                except ValueError as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                    return

                apply_result = apply_install_plan(catalog, plan, dry_run=False, home=home)
                managers = detect_package_managers()
                binary_results = (
                    [
                        execute_binary_install(
                            catalog.tools[tid],
                            available_managers=managers,
                            dry_run=False,
                        ).to_dict()
                        for tid in tool_ids
                        if tid in catalog.tools and tid not in plan.blocked_tools
                    ]
                    if install_binaries
                    else []
                )
                audit = audit_installation(
                    catalog,
                    scope=scope,
                    target_root=target,
                    home=home,
                    check_binaries=install_binaries,
                )
                state_dir = state_dir_for(scope, target, home=home)
                json_path, md_path = write_audit_report(audit, state_dir / "reports")
                guides = {
                    tid: build_post_install_guide(catalog.tools[tid])
                    for tid in tool_ids
                    if tid in catalog.tools and tid not in plan.blocked_tools
                }
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "apply": apply_result,
                        "binary_results": binary_results,
                        "audit": audit.to_dict(),
                        "report_json": str(json_path),
                        "report_md": str(md_path),
                        "post_install_guides": guides,
                    },
                )
                return

            if path == "/api/audit":
                check_bins = bool(body.get("check_binaries", True))
                audit = audit_installation(
                    catalog,
                    scope=scope,
                    target_root=target,
                    home=home,
                    check_binaries=check_bins,
                )
                state_dir = state_dir_for(scope, target, home=home)
                json_path, md_path = write_audit_report(audit, state_dir / "reports")
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "audit": audit.to_dict(),
                        "report_json": str(json_path),
                        "report_md": str(md_path),
                    },
                )
                return

            if path == "/api/sync":
                check_remote = bool(body.get("check_remote", True))
                sync_report = check_catalog_updates(
                    catalog,
                    scope=scope,
                    target_root=target,
                    home=home,
                    check_remote=check_remote,
                )
                self._send_json(HTTPStatus.OK, sync_report)
                return

            if path == "/api/uninstall":
                tool_ids = [str(t) for t in body.get("tool_ids", [])] or None
                result = uninstall_tools(
                    scope=scope,
                    target_root=target,
                    home=home,
                    tool_ids=tool_ids,
                    dry_run=bool(body.get("dry_run", False)),
                )
                self._send_json(HTTPStatus.OK, result)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint no encontrado."})

    return ATIRequestHandler


def create_server(
    catalog: Catalog,
    *,
    target_root: Path | None = None,
    port: int = 8765,
    home: Path | None = None,
) -> tuple[ThreadingHTTPServer, str, str]:
    """Crea el servidor HTTP local en 127.0.0.1 y devuelve (server, url, token)."""
    root = (target_root or Path.cwd()).resolve()
    session_nonce = secrets.token_urlsafe(24)
    handler = _create_handler_class(catalog, root, session_nonce, home)
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}"
    return server, url, session_nonce


def serve_web_ui(
    catalog: Catalog,
    *,
    target_root: Path | None = None,
    port: int = 8765,
    open_browser: bool = True,
) -> int:
    """Inicia la interfaz web autoalojada local hasta que el usuario pulse Ctrl+C."""
    server, url, _nonce = create_server(catalog, target_root=target_root, port=port)
    print(f"ATI Web UI disponible en: {url}")
    print("Solo accesible desde este equipo (127.0.0.1). Pulsa Ctrl+C para detener.")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor ATI detenido.")
    finally:
        server.server_close()
    return 0
