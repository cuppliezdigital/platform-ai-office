"""Evidence-bounded trend analysis agent."""

from pathlib import Path
from typing import Any, Mapping, Optional
from urllib.parse import urlparse

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "01_trend_analyst.json"


class TrendAnalyst(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        observations = request["payload"].get("observations")
        if not isinstance(observations, list) or not observations:
            return self.build_output(
                request,
                data={"observations": [], "excluded_observation_count": 0},
                status="BLOCKED",
                limitations=["No supplied observations are available to analyze; no trends were inferred."],
            )

        accepted = []
        excluded = 0
        for item in observations:
            if not isinstance(item, Mapping):
                excluded += 1
                continue
            source_url = item.get("source_url")
            parsed_url = urlparse(source_url) if isinstance(source_url, str) else None
            if (
                not isinstance(item.get("observation"), str)
                or not item["observation"].strip()
                or parsed_url is None
                or parsed_url.scheme not in {"http", "https"}
                or not parsed_url.netloc
                or not isinstance(item.get("observed_at"), str)
                or not item["observed_at"].strip()
            ):
                excluded += 1
                continue
            accepted.append(dict(item))

        limitations = [
            "Observations are supplied input, not independently fetched or verified trend data."
        ]
        if excluded:
            limitations.append(f"{excluded} observation(s) lacked required provenance and were excluded.")
        if not accepted:
            return self.build_output(
                request,
                data={"observations": [], "excluded_observation_count": excluded},
                status="BLOCKED",
                limitations=limitations,
            )
        return self.build_output(
            request,
            data={"observations": accepted, "excluded_observation_count": excluded},
            limitations=limitations,
        )
