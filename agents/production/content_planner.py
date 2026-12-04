"""Content planning agent; produces draft plans, never live schedules."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "05_content_planner.json"


class ContentPlanner(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        items = request["payload"].get("content_items")
        if not isinstance(items, list) or not items:
            return self.build_output(
                request,
                data={"content_plan": []},
                status="BLOCKED",
                limitations=["No approved content items were supplied; a plan cannot be drafted."],
            )
        if any(not isinstance(item, Mapping) or not item.get("topic") for item in items):
            return self.build_output(
                request,
                data={"content_plan": []},
                status="BLOCKED",
                limitations=["Every planned item must include a supplied topic or brief reference."],
            )
        return self.build_output(
            request,
            data={
                "content_plan": [dict(item) for item in items],
                "schedule_status": "DRAFT_ONLY",
            },
            limitations=["Dates and sequence are proposals only; nothing has been scheduled or published."],
        )
