"""Copy validation agent requiring distinct supplied copy for each target channel."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "07_copywriter.json"


class Copywriter(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        copies = request["payload"].get("copies_by_platform")
        platforms = request["platforms"]
        if not isinstance(copies, Mapping):
            return self.build_output(
                request,
                data={"copies_by_platform": {}},
                status="BLOCKED",
                limitations=["Separate platform copy was not supplied; no copy was fabricated."],
            )
        missing = [platform for platform in platforms if not isinstance(copies.get(platform), str) or not copies[platform].strip()]
        if missing:
            return self.build_output(
                request,
                data={"copies_by_platform": dict(copies)},
                status="BLOCKED",
                limitations=[f"Platform-specific copy is missing for: {', '.join(missing)}."],
            )
        return self.build_output(
            request,
            data={"copies_by_platform": {platform: copies[platform] for platform in platforms}},
            limitations=["Copy is supplied draft material; factual claims and owner approval remain outstanding."],
        )
