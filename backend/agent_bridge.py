"""Future AI Agent integration bridge for Parul's Hayagriva.

Currently operates in standby mode (no active LLM calls). Future agents can
implement `AcademicAgentPlugin` and register via `AgentBridge.register(...)`
to extract subjects from uploaded Government Curriculum PDFs or audit faculty
teaching-hour distributions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from .database import HayagrivaDatabase


class AcademicAgentPlugin(Protocol):
    """Protocol that future AI agents must satisfy to plug into Hayagriva."""

    name: str
    version: str

    def capabilities(self) -> list[str]: ...

    def analyze_workload(self, context: dict[str, Any]) -> dict[str, Any]: ...


@dataclass
class AgentBridge:
    """Registry and context builder for future AI agent integration."""

    db: HayagrivaDatabase
    plugin: AcademicAgentPlugin | None = field(default=None)

    def register(self, plugin: AcademicAgentPlugin) -> None:
        self.plugin = plugin

    def status(self) -> dict[str, Any]:
        if self.plugin is None:
            return {
                "enabled": False,
                "mode": "standby",
                "message": (
                    "AI Agent bridge is ready in standby mode. "
                    "Attach an AcademicAgentPlugin implementation when ready."
                ),
                "planned_capabilities": [
                    "curriculum_pdf_subject_extraction",
                    "semester_workload_anomaly_audit",
                    "faculty_load_allocation_assistant",
                ],
            }
        return {
            "enabled": True,
            "mode": "active",
            "agent_name": self.plugin.name,
            "agent_version": self.plugin.version,
            "capabilities": self.plugin.capabilities(),
        }

    def build_context(
        self, branch_id: int | None = None, semester_number: int | None = None
    ) -> dict[str, Any]:
        """Serialize current FET workload state into a structured context payload."""
        return {
            "application": "Parul's Hayagriva",
            "faculty": "FACULTY OF ENGINEERING AND TECHNOLOGY",
            "rules": {
                "theory_credit_to_hours": 1,
                "lab_credit_to_hours_per_batch": 2,
                "unit": "hours_per_week",
            },
            "overview": self.db.get_fet_overview(),
            "timeline": self.db.list_timeline(branch_id=branch_id, semester_number=semester_number),
            "curriculum_references": self.db.list_curriculum_refs(),
        }
