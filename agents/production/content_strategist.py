"""Content-strategy agent for evidence-backed editorial direction."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "04_content_strategist.json"


class ContentStrategist(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        brief = request["payload"].get("brief")
        if not isinstance(brief, Mapping) or not brief:
            return self.build_output(
                request,
                data={"strategy": None},
                status="BLOCKED",
                limitations=["A documented brief is required; no strategy was inferred."],
            )
        if not brief.get("objective") or not brief.get("audience"):
            return self.build_output(
                request,
                data={"strategy": {"brief": dict(brief)}},
                status="BLOCKED",
                limitations=["The brief is missing its objective or audience; request clarification."],
            )
        return self.build_output(
            request,
            data={
                "strategy": {
                    "objective": brief["objective"],
                    "audience": brief["audience"],
                    "editorial_direction": brief.get("editorial_direction"),
                    "evidence_references": brief.get("evidence_references", []),
                }
            },
            limitations=["This is an editorial proposal based only on the supplied brief and references."],
        )
