# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Auditoría basada estrictamente en evidencias verificables e informes JSON/Markdown."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ati.catalog import Catalog
from ati.detector import probe_tool_cli
from ati.installer import load_manifest, manifest_path_for
from ati.integrity import detect_duplicate_skills, sha256_file, utc_iso_now
from ati.models import AuditFinding, AuditReport, EvidenceRecord


def evaluate_audit_status(evidence: list[EvidenceRecord], findings: list[AuditFinding]) -> str:
    """Regla innegociable: nunca declarar 'passed' sin evidencias verificables y sin errores."""
    if any(f.severity == "error" for f in findings):
        return "failed"
    if not evidence:
        return "unverified"
    if any(e.status == "fail" for e in evidence):
        return "failed"
    if all(e.status in {"ok", "warning"} for e in evidence):
        return "passed"
    return "unverified"


def _verify_single_entry(
    catalog: Catalog,
    entry: dict[str, Any],
    now: str,
) -> tuple[EvidenceRecord, list[AuditFinding]]:
    tid = str(entry.get("tool_id", ""))
    path = Path(str(entry.get("path", "")))
    expected_hash = str(entry.get("sha256", ""))
    findings: list[AuditFinding] = []
    if not path.is_file():
        findings.append(
            AuditFinding(
                "error", "MISSING_MANAGED_FILE", f"Falta archivo para '{tid}': {path}", str(path)
            )
        )
        return EvidenceRecord(
            "sha256_integrity", tid, "fail", f"Archivo no encontrado: {path}", verified_at=now
        ), findings
    actual_hash = sha256_file(path)
    if actual_hash != expected_hash:
        findings.append(
            AuditFinding(
                "error", "HASH_MISMATCH", f"Integridad alterada en '{tid}': {path}", str(path)
            )
        )
        ev = EvidenceRecord(
            "sha256_integrity",
            tid,
            "fail",
            f"Esperado {expected_hash[:12]}..., obtenido {actual_hash[:12]}...",
            sha256=actual_hash,
            verified_at=now,
        )
    else:
        ev = EvidenceRecord(
            "sha256_integrity",
            tid,
            "ok",
            f"SHA-256 verificado en {path}",
            sha256=actual_hash,
            verified_at=now,
        )
    spec = catalog.tools.get(tid)
    if spec and entry.get("version") != spec.pinned_version:
        findings.append(
            AuditFinding(
                "warning",
                "VERSION_DRIFT",
                f"'{tid}' en v{entry.get('version')}, catálogo en v{spec.pinned_version}.",
                str(path),
            )
        )
    return ev, findings


def _probe_installed_binaries(
    catalog: Catalog, seen_tools: set[str], now: str
) -> list[EvidenceRecord]:
    records: list[EvidenceRecord] = []
    for tid in sorted(seen_tools):
        spec = catalog.tools.get(tid)
        if not spec or not spec.verify_command:
            continue
        probe = probe_tool_cli(spec)
        if probe.available:
            records.append(
                EvidenceRecord(
                    "cli_version",
                    tid,
                    "ok",
                    f"{probe.executable_path} -> {probe.version_output}",
                    verified_at=now,
                )
            )
        else:
            records.append(
                EvidenceRecord(
                    "cli_version",
                    tid,
                    "warning",
                    probe.error or "Binario no disponible en PATH.",
                    verified_at=now,
                )
            )
    return records


def audit_installation(
    catalog: Catalog,
    *,
    scope: str = "project",
    target_root: Path | None = None,
    home: Path | None = None,
    check_binaries: bool = False,
) -> AuditReport:
    """Audita integridad de archivos gestionados, duplicados, versiones y binarios opcionales."""
    root = target_root if target_root is not None else Path.cwd()
    manifest_file = manifest_path_for(scope, root, home=home)
    evidence: list[EvidenceRecord] = []
    findings: list[AuditFinding] = []
    now = utc_iso_now()
    if not manifest_file.is_file():
        findings.append(
            AuditFinding(
                "info",
                "NO_MANIFEST",
                "No hay manifiesto ATI en este ámbito todavía.",
                str(manifest_file),
            )
        )
        return AuditReport(
            evaluate_audit_status(evidence, findings),
            scope,
            str(root),
            now,
            evidence,
            findings,
            {"evidence_total": 0, "ok": 0, "fail": 0, "warnings": 0},
        )
    manifest = load_manifest(manifest_file)
    seen_tools: set[str] = set()
    for entry in manifest.get("entries", []):
        seen_tools.add(str(entry.get("tool_id", "")))
        ev, entry_findings = _verify_single_entry(catalog, entry, now)
        evidence.append(ev)
        findings.extend(entry_findings)
    if check_binaries:
        evidence.extend(_probe_installed_binaries(catalog, seen_tools, now))
    findings.extend(detect_duplicate_skills(catalog, scope=scope, target_root=root, home=home))
    summary = {
        "evidence_total": len(evidence),
        "ok": sum(1 for e in evidence if e.status == "ok"),
        "fail": sum(1 for e in evidence if e.status == "fail"),
        "warnings": sum(1 for f in findings if f.severity == "warning")
        + sum(1 for e in evidence if e.status == "warning"),
    }
    return AuditReport(
        evaluate_audit_status(evidence, findings),
        scope,
        str(root),
        now,
        evidence,
        findings,
        summary,
    )


def render_report_markdown(report: AuditReport) -> str:
    """Genera un informe legible en Markdown con las evidencias verificables."""
    lines = [
        "# Informe de Auditoría — iua (InstalaSkill)",
        "",
        f"- **Estado**: `{report.status}`",
        f"- **Ámbito**: `{report.scope}`",
        f"- **Raíz**: `{report.target_root}`",
        f"- **Generado (UTC)**: `{report.generated_at}`",
        f"- **Evidencias verificables**: {report.summary.get('evidence_total', 0)} "
        f"(ok: {report.summary.get('ok', 0)}, fallidas: {report.summary.get('fail', 0)})",
        f"- **Advertencias**: {report.summary.get('warnings', 0)}",
        "",
        "## Hallazgos",
        "",
    ]
    if not report.findings:
        lines.append("Sin hallazgos.")
    else:
        for f in report.findings:
            lines.append(f"- **[{f.severity.upper()}] {f.code}**: {f.message}")
    lines.extend(["", "## Evidencias", ""])
    if not report.evidence:
        lines.append("Sin evidencias registradas (estado `unverified`).")
    else:
        for e in report.evidence:
            hash_part = f" (sha256: `{e.sha256[:12]}...`)" if e.sha256 else ""
            lines.append(
                f"- `[{e.status}]` **{e.check_id}** / `{e.subject}`: {e.detail}{hash_part}"
            )
    lines.append("")
    return "\n".join(lines)


def write_audit_report(report: AuditReport, output_dir: Path) -> tuple[Path, Path]:
    """Persiste el informe de auditoría en JSON y Markdown."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "ati-audit-report.json"
    md_path = output_dir / "ati-audit-report.md"
    json_path.write_text(
        json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    md_path.write_text(render_report_markdown(report), encoding="utf-8")
    return json_path, md_path
