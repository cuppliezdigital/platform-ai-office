"""Platform-specific adaptation checks for Facebook Pro, YouTube, and TikTok."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "11_platform_adapter.json"
_REQUIRED_FIELDS = ("title", "body", "call_to_action")


class PlatformAdapter(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        adaptations = request["payload"].get("adaptations")
        if not isinstance(adaptations, Mapping):
            adaptations = {}
        checked = {}
        missing = []
        for platform in request["platforms"]:
            adaptation = adaptations.get(platform)
            if not isinstance(adaptation, Mapping) or any(
                not isinstance(adaptation.get(field), str) or not adaptation[field].strip()
                for field in _REQUIRED_FIELDS
            ):
                missing.append(platform)
                continue
            checked[platform] = {field: adaptation[field] for field in _REQUIRED_FIELDS}
        if missing:
            return self.build_output(
                request,
                data={"adaptations": checked, "missing_platform_adaptations": missing},
                status="BLOCKED",
                limitations=[
                    "Each target needs a separate title, body, and call to action; missing adaptations were not fabricated."
                ],
            )
        return self.build_output(
            request,
            data={"adaptations": checked},
            limitations=[
                "Platform rules and integrations are reported separately; these drafts are not published or scheduled."
            ],
        )
