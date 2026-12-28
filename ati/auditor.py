"""Auditoría basada estrictamente en evidencias verificables e informes JSON/Markdown."""

from __future__ import annotations

import json
from pathlib import Path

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
                severity="info",
                code="NO_MANIFEST",
                message="No hay manifiesto ATI en este ámbito todavía.",
                path=str(manifest_file),
            )
        )
        return AuditReport(
            status=evaluate_audit_status(evidence, findings),
            scope=scope,
            target_root=str(root),
            generated_at=now,
            evidence=evidence,
            findings=findings,
            summary={"evidence_total": 0, "ok": 0, "fail": 0, "warnings": 0},
        )

    manifest = load_manifest(manifest_file)
    entries = manifest.get("entries", [])
    seen_tools: set[str] = set()

    for entry in entries:
        tid = str(entry.get("tool_id", ""))
        path = Path(str(entry.get("path", "")))
        expected_hash = str(entry.get("sha256", ""))
        seen_tools.add(tid)

        if not path.is_file():
            findings.append(
                AuditFinding(
                    severity="error",
                    code="MISSING_MANAGED_FILE",
                    message=f"Falta archivo gestionado para '{tid}': {path}",
                    path=str(path),
                )
            )
            evidence.append(
                EvidenceRecord(
                    check_id="sha256_integrity",
                    subject=tid,
                    status="fail",
                    detail=f"Archivo no encontrado: {path}",
                    verified_at=now,
                )
            )
            continue

        actual_hash = sha256_file(path)
        if actual_hash != expected_hash:
            findings.append(
                AuditFinding(
                    severity="error",
                    code="HASH_MISMATCH",
                    message=f"Integridad comprometida o edición manual en '{tid}': {path}",
                    path=str(path),
                )
            )
            evidence.append(
                EvidenceRecord(
                    check_id="sha256_integrity",
                    subject=tid,
                    status="fail",
                    detail=f"Esperado {expected_hash[:12]}..., obtenido {actual_hash[:12]}...",
                    sha256=actual_hash,
                    verified_at=now,
                )
            )
        else:
            evidence.append(
                EvidenceRecord(
                    check_id="sha256_integrity",
                    subject=tid,
                    status="ok",
                    detail=f"SHA-256 verificado en {path}",
                    sha256=actual_hash,
                    verified_at=now,
                )
            )

        spec = catalog.tools.get(tid)
        if spec and entry.get("version") != spec.pinned_version:
            findings.append(
                AuditFinding(
                    severity="warning",
                    code="VERSION_DRIFT",
                    message=(
                        f"'{tid}' está en versión {entry.get('version')}, "
                        f"catálogo fijado en {spec.pinned_version}."
                    ),
                    path=str(path),
                )
            )

    if check_binaries:
        for tid in sorted(seen_tools):
            spec = catalog.tools.get(tid)
            if not spec or not spec.verify_command:
                continue
            probe = probe_tool_cli(spec)
            if probe.available:
                evidence.append(
                    EvidenceRecord(
                        check_id="cli_version",
                        subject=tid,
                        status="ok",
                        detail=f"{probe.executable_path} -> {probe.version_output}",
                        verified_at=now,
                    )
                )
            else:
                evidence.append(
                    EvidenceRecord(
                        check_id="cli_version",
                        subject=tid,
                        status="warning",
                        detail=probe.error or "Binario no disponible en PATH.",
                        verified_at=now,
                    )
                )

    duplicate_findings = detect_duplicate_skills(catalog, scope=scope, target_root=root, home=home)
    findings.extend(duplicate_findings)

    ok_count = sum(1 for e in evidence if e.status == "ok")
    fail_count = sum(1 for e in evidence if e.status == "fail")
    warning_count = sum(1 for f in findings if f.severity == "warning") + sum(
        1 for e in evidence if e.status == "warning"
    )

    return AuditReport(
        status=evaluate_audit_status(evidence, findings),
        scope=scope,
        target_root=str(root),
        generated_at=now,
        evidence=evidence,
        findings=findings,
        summary={
            "evidence_total": len(evidence),
            "ok": ok_count,
            "fail": fail_count,
            "warnings": warning_count,
        },
    )


def render_report_markdown(report: AuditReport) -> str:
    """Genera un informe legible en Markdown con las evidencias verificables."""
    lines = [
        "# Informe de Auditoría — Agent Toolkit Installer (ATI)",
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
