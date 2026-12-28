# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Sincronización al arranque del catálogo desde fuentes fiables y verificación de hashes."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ati.catalog import DEFAULT_CATALOG_DIR, Catalog
from ati.installer import load_manifest, manifest_path_for
from ati.integrity import sha256_file, utc_iso_now

SOURCES_FILENAME = "sources.json"


@dataclass(frozen=True)
class TrustedSource:
    """Fuente fiable de skills o catálogos de vibecoding."""

    id: str
    name: str
    url: str
    catalog_url: str | None
    trust_level: str
    focus: str
    enabled: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_trusted_sources(catalog_dir: Path | None = None) -> tuple[str, list[TrustedSource]]:
    """Carga el registro de fuentes fiables desde catalog/sources.json."""
    path = (catalog_dir or DEFAULT_CATALOG_DIR) / SOURCES_FILENAME
    if not path.is_file():
        return "https://github.com/Ydalgo/InstalaSkill", []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "https://github.com/Ydalgo/InstalaSkill", []
    official_repo = str(raw.get("official_repo", "https://github.com/Ydalgo/InstalaSkill"))
    sources = [
        TrustedSource(
            id=str(entry["id"]),
            name=str(entry.get("name", entry["id"])),
            url=str(entry["url"]),
            catalog_url=entry.get("catalog_url"),
            trust_level=str(entry.get("trust_level", "alta")),
            focus=str(entry.get("focus", "")),
            enabled=bool(entry.get("enabled", True)),
        )
        for entry in raw.get("sources", [])
        if isinstance(entry, dict) and "id" in entry and "url" in entry
    ]
    return official_repo, sources


def _default_fetch_json(url: str, timeout: float = 4.0) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "iua-InstalaSkill/0.2 (+https://github.com/Ydalgo/InstalaSkill)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("El catálogo remoto no devolvió un objeto JSON válido.")
    return data


def _check_single_manifest_entry(catalog: Catalog, entry: dict[str, Any]) -> dict[str, Any]:
    tid = str(entry.get("tool_id", ""))
    path = Path(str(entry.get("path", "")))
    expected = str(entry.get("sha256", ""))
    installed_version = str(entry.get("version", ""))
    catalog_tool = catalog.tools.get(tid)
    latest_version = catalog_tool.pinned_version if catalog_tool else installed_version
    update_available = bool(catalog_tool and installed_version != latest_version)
    if not path.is_file():
        status, detail = "missing", "Archivo ausente; requiere reinstalación."
    elif sha256_file(path) == expected:
        status, detail = "match", "Hash SHA-256 intacto."
    else:
        status = "hash_changed"
        detail = f"El archivo cambió respecto al manifiesto (esperado {expected[:10]}...)."
    return {
        "tool_id": tid,
        "path": str(path),
        "hash_status": status,
        "installed_version": installed_version,
        "catalog_version": latest_version,
        "update_available": update_available,
        "detail": detail,
    }


def verify_installed_hashes(
    catalog: Catalog,
    *,
    scope: str = "project",
    target_root: Path | None = None,
    home: Path | None = None,
) -> list[dict[str, Any]]:
    """Comprueba si cada herramienta ya instalada conserva exactamente su hash SHA-256."""
    manifest_file = manifest_path_for(scope, target_root or Path.cwd(), home=home)
    if not manifest_file.is_file():
        return []
    manifest = load_manifest(manifest_file)
    return [
        _check_single_manifest_entry(catalog, entry)
        for entry in manifest.get("entries", [])
        if isinstance(entry, dict)
    ]


def _inspect_remote_sources(
    catalog: Catalog,
    sources: list[TrustedSource],
    fetch_fn: Callable[[str], dict[str, Any]],
) -> tuple[str, str | None, list[str], list[str], list[str]]:
    new_tools: list[str] = []
    updated_tools: list[str] = []
    errors: list[str] = []
    for src in sources:
        if not src.enabled or not src.catalog_url:
            continue
        try:
            data = fetch_fn(src.catalog_url)
        except (OSError, ValueError, urllib.error.URLError) as exc:
            errors.append(f"{src.name}: {exc}")
            continue
        tools_list = data.get("tools")
        if not isinstance(tools_list, list):
            errors.append(f"{src.name}: formato sin lista 'tools'.")
            continue
        for item in tools_list:
            if not isinstance(item, dict) or "id" not in item:
                continue
            tid = str(item["id"])
            r_ver = str(item.get("pinned_version", ""))
            if tid not in catalog.tools:
                new_tools.append(tid)
            elif r_ver and r_ver != catalog.tools[tid].pinned_version:
                updated_tools.append(tid)
        status = "updates_available" if (new_tools or updated_tools) else "up_to_date"
        return status, str(data.get("version", "")), new_tools, updated_tools, errors
    return "offline", None, new_tools, updated_tools, errors


def check_catalog_updates(
    catalog: Catalog,
    *,
    scope: str = "project",
    target_root: Path | None = None,
    home: Path | None = None,
    fetch_fn: Callable[[str], dict[str, Any]] = _default_fetch_json,
    check_remote: bool = True,
) -> dict[str, Any]:
    """Verifica fuentes remotas fiables (sin bloquear offline) y hashes locales instalados."""
    official_repo, sources = load_trusted_sources(catalog.catalog_dir)
    if check_remote:
        remote_status, remote_ver, new_t, upd_t, errors = _inspect_remote_sources(
            catalog, sources, fetch_fn
        )
    else:
        remote_status, remote_ver, new_t, upd_t, errors = "skipped", None, [], [], []
    hash_checks = verify_installed_hashes(catalog, scope=scope, target_root=target_root, home=home)
    return {
        "checked_at": utc_iso_now(),
        "official_repo": official_repo,
        "remote_status": remote_status,
        "remote_version": remote_ver,
        "remote_new_tools": sorted(set(new_t)),
        "remote_updated_tools": sorted(set(upd_t)),
        "remote_errors": errors,
        "trusted_sources": [s.to_dict() for s in sources],
        "installed_hash_checks": hash_checks,
        "summary": {
            "checked_files": len(hash_checks),
            "hash_mismatches": sum(1 for h in hash_checks if h["hash_status"] != "match"),
            "local_updates_available": sum(1 for h in hash_checks if h["update_available"]),
            "remote_new_tools": len(set(new_t)),
        },
    }
