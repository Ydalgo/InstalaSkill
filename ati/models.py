# SPDX-FileCopyrightText: 2026 Autor del proyecto
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only
"""Modelos de datos tipados para Agent Toolkit Installer (ATI)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class ToolSpec:
    """Especificación de una capacidad o herramienta en el catálogo ATI."""

    id: str
    name: str
    module: str
    kind: str  # "skill" | "cli"
    priority: str
    pinned_version: str
    description: str
    source_url: str
    offline: bool
    requires_consent: bool
    privacy_warning: str | None
    maintenance_note: str | None
    supported_agents: tuple[str, ...]
    context_impact: str
    verify_command: tuple[str, ...] | None
    install_commands: dict[str, str]
    skill_summary: str
    tags: tuple[str, ...] = ()
    rating: float = 0.0
    rating_label: str = ""
    license: str = "Desconocida"
    license_note: str = ""
    tips: tuple[str, ...] = ()
    usage_examples: tuple[str, ...] = ()
    external_deps: tuple[str, ...] = ()
    origin_format: str = "universal"
    vibecoding_integration: str = ""
    featured: bool = False
    tutorial_steps: tuple[dict[str, str], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AgentAdapterSpec:
    """Definición declarativa de un adaptador de agente."""

    id: str
    name: str
    detect_commands: tuple[str, ...]
    detect_paths: tuple[str, ...]
    project_skills_dir: str
    global_skills_dir: str
    config_format: str
    supports_canonical_agents_dir: bool
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ProfileSpec:
    """Perfil de capacidades recomendado para un tipo de proyecto."""

    id: str
    name: str
    description: str
    tools: tuple[str, ...]
    recommended_for: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DetectedAgent:
    """Resultado de detección automática de un agente."""

    agent_id: str
    name: str
    installed: bool
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ToolProbeResult:
    """Evidencia de disponibilidad y versión de una herramienta CLI externa."""

    tool_id: str
    available: bool
    version_output: str | None
    executable_path: str | None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PlannedAction:
    """Acción planificada por el instalador antes de aplicarla."""

    action_type: (
        str  # "write_canonical" | "write_adapter" | "skip" | "blocked_consent" | "binary_hint"
    )
    tool_id: str
    version: str
    target_path: str
    agent_id: str | None
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class InstallPlan:
    """Plan completo de instalación generado para simulación o ejecución."""

    scope: str
    target_root: str
    canonical_dir: str
    agents: list[str]
    tools: list[str]
    actions: list[PlannedAction] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    blocked_tools: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scope": self.scope,
            "target_root": self.target_root,
            "canonical_dir": self.canonical_dir,
            "agents": list(self.agents),
            "tools": list(self.tools),
            "actions": [a.to_dict() for a in self.actions],
            "warnings": list(self.warnings),
            "blocked_tools": list(self.blocked_tools),
        }


@dataclass(frozen=True)
class ManifestEntry:
    """Entrada registrada en el manifiesto local de ATI para integridad y desinstalación limpia."""

    tool_id: str
    version: str
    path: str
    sha256: str
    agent_id: str | None
    role: str  # "canonical" | "adapter"
    installed_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class EvidenceRecord:
    """Evidencia verificable de un control o auditoría."""

    check_id: str
    subject: str
    status: str  # "ok" | "fail" | "missing" | "warning"
    detail: str
    sha256: str | None = None
    verified_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AuditFinding:
    """Incidencia o hallazgo detectado por el auditor de ATI."""

    severity: str  # "error" | "warning" | "info"
    code: str
    message: str
    path: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AuditReport:
    """Informe de auditoría basado estrictamente en evidencias verificables."""

    status: str  # "passed" | "failed" | "unverified"
    scope: str
    target_root: str
    generated_at: str
    evidence: list[EvidenceRecord] = field(default_factory=list)
    findings: list[AuditFinding] = field(default_factory=list)
    summary: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "scope": self.scope,
            "target_root": self.target_root,
            "generated_at": self.generated_at,
            "summary": dict(self.summary),
            "evidence": [e.to_dict() for e in self.evidence],
            "findings": [f.to_dict() for f in self.findings],
        }
