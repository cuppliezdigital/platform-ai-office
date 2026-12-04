"""Script validation and drafting handoff agent."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "06_scriptwriter.json"


class Scriptwriter(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        payload = request["payload"]
        script = payload.get("script")
        if not isinstance(script, str) or not script.strip():
            return self.build_output(
                request,
                data={"script": None},
                status="BLOCKED",
                limitations=["No supplied script draft was provided; no factual or creative text was invented."],
            )
        claims = payload.get("claims", [])
        if not isinstance(claims, list):
            return self.build_output(
                request,
                data={"script": script, "claim_review": []},
                status="BLOCKED",
                limitations=["Claim metadata must be a list before factual review."],
            )
        unsupported = [
            claim
            for claim in claims
            if not isinstance(claim, Mapping)
            or claim.get("classification") == "fact"
            and not claim.get("sources")
        ]
        return self.build_output(
            request,
            data={
                "script": script,
                "claim_review": claims,
                "unsupported_claim_count": len(unsupported),
            },
            status="NEEDS_REVIEW" if unsupported else "DRAFT",
            limitations=(
                ["One or more factual claims lack source references and require review."]
                if unsupported
                else ["Script text is a draft and still requires editorial and owner approval."]
            ),
        )
