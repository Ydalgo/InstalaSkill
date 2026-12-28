# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Pruebas unitarias para ati.integrity."""

from __future__ import annotations

from pathlib import Path

from ati.catalog import load_catalog
from ati.integrity import backup_file, detect_duplicate_skills, sha256_bytes, sha256_file


def test_sha256_helpers_match(tmp_path: Path) -> None:
    target = tmp_path / "sample.txt"
    payload = b"agent-toolkit-installer"
    target.write_bytes(payload)
    assert sha256_file(target) == sha256_bytes(payload)


def test_backup_file_copies_existing_content(tmp_path: Path) -> None:
    target = tmp_path / "SKILL.md"
    target.write_text("contenido original", encoding="utf-8")
    backup = backup_file(target, tmp_path / "backups")
    assert backup is not None
    assert backup.is_file()
    assert backup.read_text(encoding="utf-8") == "contenido original"


def test_detect_duplicate_skills_flags_divergent_content(tmp_path: Path) -> None:
    catalog = load_catalog()
    canonical = tmp_path / ".agents/skills/impeccable"
    claude = tmp_path / ".claude/skills/impeccable"
    canonical.mkdir(parents=True)
    claude.mkdir(parents=True)
    (canonical / "SKILL.md").write_text("version canonical", encoding="utf-8")
    (claude / "SKILL.md").write_text("version distinta", encoding="utf-8")

    findings = detect_duplicate_skills(catalog, scope="project", target_root=tmp_path)
    assert len(findings) == 1
    assert findings[0].code == "DUPLICATE_DIVERGENT_SKILL"
