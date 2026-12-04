"""Consent-aware audience evidence handling agent."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "02_audience_researcher.json"


class AudienceResearcher(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        samples = request["payload"].get("feedback_samples")
        if not isinstance(samples, list):
            return self.build_output(
                request,
                data={"feedback_samples": [], "excluded_sample_count": 0},
                status="BLOCKED",
                limitations=["No consented audience evidence was supplied; audience conclusions were not generated."],
            )

        accepted = []
        excluded = 0
        for sample in samples:
            if (
                not isinstance(sample, Mapping)
                or sample.get("consent_recorded") is not True
                or not isinstance(sample.get("feedback"), str)
                or not sample["feedback"].strip()
                or not isinstance(sample.get("source"), str)
                or not sample["source"].strip()
            ):
                excluded += 1
                continue
            accepted.append(
                {
                    "feedback": sample["feedback"],
                    "source": sample["source"],
                }
            )
        limitations = [
            "Feedback is a supplied sample and must not be treated as representative without a valid sampling basis.",
            "No sensitive traits or individual audience profiles were inferred.",
        ]
        if excluded:
            limitations.append(f"{excluded} sample(s) lacking consent or provenance were excluded.")
        if not accepted:
            return self.build_output(
                request,
                data={"feedback_samples": [], "excluded_sample_count": excluded},
                status="BLOCKED",
                limitations=limitations,
            )
        return self.build_output(
            request,
            data={"feedback_samples": accepted, "excluded_sample_count": excluded},
            limitations=limitations,
        )
