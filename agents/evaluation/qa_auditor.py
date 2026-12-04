"""Fail-closed quality and per-platform audit gate for content artifacts."""

from pathlib import Path
from typing import Any, Mapping, Optional
from urllib.parse import urlparse

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "14_qa_auditor.json"


class QAAuditor(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        payload = request["payload"]
        content = payload.get("content_by_platform")
        policy_checks = payload.get("policy_checks")
        content = content if isinstance(content, Mapping) else {}
        policy_checks = policy_checks if isinstance(policy_checks, Mapping) else {}
        factual_claims = payload.get("factual_claims", [])
        blockers = []
        platform_results = {}

        for platform in request["platforms"]:
            artifact = content.get(platform)
            if not isinstance(artifact, Mapping) or not artifact:
                blockers.append(f"{platform}: platform-specific content is missing")

            check = policy_checks.get(platform)
            source_url = check.get("source_url") if isinstance(check, Mapping) else None
            parsed = urlparse(source_url) if isinstance(source_url, str) else None
            check_valid = (
                isinstance(check, Mapping)
                and check.get("result") == "PASS"
                and isinstance(check.get("checked_at"), str)
                and bool(check["checked_at"].strip())
                and isinstance(check.get("findings"), list)
                and parsed is not None
                and parsed.scheme in {"http", "https"}
                and bool(parsed.netloc)
            )
            if not check_valid:
                blockers.append(f"{platform}: a sourced, recorded policy check is missing or not passing")
            platform_results[platform] = {
                "content_present": isinstance(artifact, Mapping) and bool(artifact),
                "policy_check_recorded": check_valid,
                "policy_source_url": source_url if check_valid else None,
            }

        if not isinstance(factual_claims, list):
            blockers.append("Factual claim metadata is not a list")
            factual_claims = []
        unsupported_claims = [
            claim
            for claim in factual_claims
            if not isinstance(claim, Mapping)
            or claim.get("classification") == "fact"
            and not claim.get("sources")
        ]
        if unsupported_claims:
            blockers.append(f"{len(unsupported_claims)} factual claim(s) lack source references")

        dependency_state = {
            entry["id"]: entry["status"] for entry in self.dependency_snapshot()
        }
        source_status = dependency_state.get("external_research_sources", "NOT_CONNECTED")
        if source_status != "CONNECTED":
            blockers.append(
                f"external_research_sources is {source_status}; evidence cannot be independently verified"
            )

        result = "BLOCKED" if blockers else "PASS_REQUIRES_OWNER_APPROVAL"
        limitations = [
            "This audit does not grant owner approval or certify platform policy beyond the supplied evidence."
        ]
        limitations.extend(blockers)
        return self.build_output(
            request,
            data={
                "gate_result": result,
                "platform_results": platform_results,
                "unsupported_claim_count": len(unsupported_claims),
            },
            status="BLOCKED" if blockers else "NEEDS_REVIEW",
            limitations=limitations,
        )
