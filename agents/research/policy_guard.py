"""Platform-policy gate that fails closed when policy evidence is incomplete."""

from pathlib import Path
from typing import Any, Mapping, Optional
from urllib.parse import urlparse

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "03_policy_guard.json"
_PLATFORMS = ("fb_pro", "youtube", "tiktok")
_RESULTS = {"PASS", "FAIL", "UNKNOWN"}


class PolicyGuard(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        checks = request["payload"].get("platform_checks", {})
        checks = checks if isinstance(checks, Mapping) else {}
        reviewed = {}
        gate_blockers = []

        for platform in request["platforms"]:
            entry = checks.get(platform)
            valid = isinstance(entry, Mapping)
            source_url = entry.get("source_url") if valid else None
            parsed_url = urlparse(source_url) if isinstance(source_url, str) else None
            result = entry.get("result") if valid else "UNKNOWN"
            findings = entry.get("findings") if valid else None
            evidence_complete = (
                parsed_url is not None
                and parsed_url.scheme in {"http", "https"}
                and bool(parsed_url.netloc)
                and isinstance(entry.get("checked_at"), str)
                and bool(entry["checked_at"].strip())
                and result in _RESULTS
                and isinstance(findings, list)
            )
            if not evidence_complete:
                result = "UNKNOWN"
                gate_blockers.append(f"{platform}: missing or invalid policy evidence")
            elif result != "PASS":
                gate_blockers.append(f"{platform}: policy result is {result}")
            reviewed[platform] = {
                "result": result,
                "source_url": source_url if evidence_complete else None,
                "checked_at": entry["checked_at"] if evidence_complete else None,
                "findings": findings if evidence_complete else [],
            }

        research_status = {
            entry["id"]: entry["status"] for entry in self.dependency_snapshot()
        }.get("external_research_sources", "NOT_CONNECTED")
        if research_status != "CONNECTED":
            gate_blockers.append(
                f"external_research_sources: {research_status}; policy sources are not independently verified"
            )

        limitations = [
            "Checks assess supplied records only; they do not certify live platform compliance."
        ]
        if gate_blockers:
            limitations.extend(gate_blockers)
        gate_result = "BLOCKED" if gate_blockers else "PASS_REQUIRES_HUMAN_REVIEW"
        return self.build_output(
            request,
            data={"gate_result": gate_result, "platform_checks": reviewed},
            status="BLOCKED" if gate_blockers else "NEEDS_REVIEW",
            limitations=limitations,
        )
