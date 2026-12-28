# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Hashing SHA-256, copias de seguridad atómicas y detección de duplicados/conflictos."""

from __future__ import annotations

import hashlib
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from ati.catalog import Catalog
from ati.detector import expand_candidate_path
from ati.models import AuditFinding


def sha256_bytes(data: bytes) -> str:
    """Calcula el hash SHA-256 hexadecimal de una secuencia de bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """Calcula el hash SHA-256 de un archivo leyendo en bloques."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_timestamp_compact() -> str:
    """Marca temporal UTC compacta para nombres de copia de seguridad."""
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def utc_iso_now() -> str:
    """Marca temporal UTC ISO-8601."""
    return datetime.now(timezone.utc).isoformat()


def backup_file(target: Path, backup_root: Path) -> Path | None:
    """Crea una copia de seguridad del archivo destino si ya existe."""
    if not target.is_file():
        return None
    stamp = utc_timestamp_compact()
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", target.name)
    backup_dir = backup_root / stamp
    backup_dir.mkdir(parents=True, exist_ok=True)
    digest_prefix = sha256_file(target)[:8]
    backup_path = backup_dir / f"{digest_prefix}_{safe_name}"
    shutil.copy2(target, backup_path)
    return backup_path


def detect_duplicate_skills(
    catalog: Catalog,
    *,
    scope: str,
    target_root: Path,
    home: Path | None = None,
) -> list[AuditFinding]:
    """Detecta skills con el mismo ID en varias carpetas con contenido divergente."""
    seen: dict[str, list[tuple[Path, str]]] = {}
    search_dirs: list[Path] = []
    if scope == "global":
        search_dirs.append(expand_candidate_path(catalog.canonical_global_dir, home=home))
        for agent in catalog.agents.values():
            search_dirs.append(expand_candidate_path(agent.global_skills_dir, home=home))
    else:
        search_dirs.append(target_root / catalog.canonical_project_dir)
        for agent in catalog.agents.values():
            search_dirs.append(target_root / agent.project_skills_dir)

    unique_dirs: list[Path] = []
    seen_dir_strs: set[str] = set()
    for directory in search_dirs:
        resolved = str(directory.resolve()) if directory.exists() else str(directory)
        if resolved not in seen_dir_strs:
            seen_dir_strs.add(resolved)
            unique_dirs.append(directory)

    for directory in unique_dirs:
        if not directory.is_dir():
            continue
        for child in sorted(directory.iterdir()):
            skill_file = child / "SKILL.md"
            if child.is_dir() and skill_file.is_file():
                seen.setdefault(child.name, []).append((skill_file, sha256_file(skill_file)))

    findings: list[AuditFinding] = []
    for skill_id, entries in sorted(seen.items()):
        if len(entries) <= 1:
            continue
        hashes = {digest for _, digest in entries}
        locations = ", ".join(str(p) for p, _ in entries)
        if len(hashes) > 1:
            findings.append(
                AuditFinding(
                    severity="warning",
                    code="DUPLICATE_DIVERGENT_SKILL",
                    message=(
                        f"La skill '{skill_id}' existe en múltiples rutas con contenido distinto: "
                        f"{locations}"
                    ),
                    path=str(entries[0][0]),
                )
            )
    return findings
