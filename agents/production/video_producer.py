"""Video production planning without implying that media was rendered or exported."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "09_video_producer.json"


class VideoProducer(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        payload = request["payload"]
        shots = payload.get("shot_list")
        captions = payload.get("captions")
        if not isinstance(shots, list) or not shots:
            return self.build_output(
                request,
                data={"shot_list": [], "rendered": False},
                status="BLOCKED",
                limitations=["A supplied shot list is required; no video was produced."],
            )
        if not isinstance(captions, str) or not captions.strip():
            return self.build_output(
                request,
                data={"shot_list": shots, "rendered": False},
                status="NEEDS_REVIEW",
                limitations=["Captions are missing; accessible video delivery is not ready."],
            )
        unverified_assets = [
            asset
            for asset in payload.get("assets", [])
            if not isinstance(asset, Mapping) or asset.get("rights_status") != "VERIFIED"
        ]
        return self.build_output(
            request,
            data={
                "shot_list": shots,
                "captions": captions,
                "rendered": False,
                "unverified_asset_count": len(unverified_assets),
            },
            status="NEEDS_REVIEW" if unverified_assets else "DRAFT",
            limitations=(
                ["Some asset rights are unverified; do not use those assets."]
                if unverified_assets
                else ["This is a production plan only; no render or export was performed."]
            ),
        )
