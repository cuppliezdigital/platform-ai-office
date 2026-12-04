"""Review supplied quality-check records without self-approving artifacts."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "15_quality_evaluator.json"
_REQUIRED_CHECKS = {
    "brief_match",
    "factual_support",
    "platform_adaptation",
    "accessibility",
    "version_recorded",
}


class QualityEvaluator(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        supplied = request["payload"].get("quality_checks")
        if not isinstance(supplied, Mapping):
            return self.build_output(
                request,
                data={"check_results": {}, "gate_result": "BLOCKED"},
                status="BLOCKED",
                limitations=["No structured quality evidence was supplied; the artifact was not evaluated as passing."],
            )
        missing = sorted(_REQUIRED_CHECKS - set(supplied))
        invalid = sorted(
            key
            for key, value in supplied.items()
            if key in _REQUIRED_CHECKS and not isinstance(value, bool)
        )
        failed = sorted(
            key for key in _REQUIRED_CHECKS if supplied.get(key) is False
        )
        blockers = []
        if missing:
            blockers.append(f"Missing checks: {', '.join(missing)}.")
        if invalid:
            blockers.append(f"Checks must be explicit booleans: {', '.join(invalid)}.")
        if failed:
            blockers.append(f"Failed checks: {', '.join(failed)}.")
        passed = not blockers
        return self.build_output(
            request,
            data={
                "check_results": {
                    key: supplied[key]
                    for key in _REQUIRED_CHECKS
                    if key in supplied and isinstance(supplied[key], bool)
                },
                "gate_result": "PASS_REQUIRES_OWNER_APPROVAL" if passed else "BLOCKED",
            },
            status="NEEDS_REVIEW" if passed else "BLOCKED",
            limitations=(
                ["Checks are supplied evidence, not an owner approval or publication authorization."]
                if passed
                else blockers
            ),
        )
