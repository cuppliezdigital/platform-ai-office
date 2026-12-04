"""Visual brief validation with rights and accessibility safeguards."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "08_visual_director.json"


class VisualDirector(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        brief = request["payload"].get("visual_brief")
        if not isinstance(brief, Mapping) or not brief:
            return self.build_output(
                request,
                data={"visual_brief": None},
                status="BLOCKED",
                limitations=["No visual brief was supplied; no assets were created."],
            )
        assets = brief.get("assets", [])
        if not isinstance(assets, list):
            assets = []
        unverified_rights = [
            asset
            for asset in assets
            if not isinstance(asset, Mapping) or asset.get("rights_status") != "VERIFIED"
        ]
        accessible = bool(brief.get("alt_text")) and bool(brief.get("reduced_motion_alternative"))
        limitations = []
        if unverified_rights:
            limitations.append("One or more asset rights are unverified; do not use those assets.")
        if not accessible:
            limitations.append("Alt text and a reduced-motion alternative are required.")
        if not limitations:
            limitations.append("This is an approved-input visual brief only; no asset or render was created.")
        return self.build_output(
            request,
            data={
                "visual_brief": dict(brief),
                "rights_verified": not unverified_rights,
                "accessibility_fields_present": accessible,
                "asset_created": False,
            },
            status="NEEDS_REVIEW" if unverified_rights or not accessible else "DRAFT",
            limitations=limitations,
        )
