"""Publication-package preparation with no publishing or scheduling capability."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import AgentValidationError, BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "12_platform_publisher.json"


class PlatformPublisher(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    @staticmethod
    def _approval_matches(
        approval: Any, artifact_version: str, platforms: list[str]
    ) -> bool:
        return (
            isinstance(approval, Mapping)
            and approval.get("decision") == "approve"
            and approval.get("artifact_version") == artifact_version
            and isinstance(approval.get("approver_id"), str)
            and bool(approval["approver_id"].strip())
            and isinstance(approval.get("timestamp"), str)
            and bool(approval["timestamp"].strip())
            and isinstance(approval.get("platforms"), list)
            and all(isinstance(item, str) for item in approval["platforms"])
            and set(platforms).issubset(set(approval["platforms"]))
        )

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        action = request.get("requested_action")
        if action == "check_integration_readiness":
            return self.build_output(
                request,
                data={
                    "integration_readiness": self.dependency_snapshot(),
                    "external_action_performed": False,
                },
                limitations=["Readiness status is informational; no external API was invoked."],
            )
        if action != "prepare_publish_package":
            raise AgentValidationError("Only package preparation or integration-readiness checks are allowed.")

        payloads = request["payload"].get("platform_payloads")
        if not isinstance(payloads, Mapping):
            payloads = {}
        package = {}
        missing = []
        for platform in request["platforms"]:
            value = payloads.get(platform)
            if not isinstance(value, Mapping) or not value:
                missing.append(platform)
            else:
                package[platform] = dict(value)
        approval_matches = self._approval_matches(
            request["payload"].get("approval_record"),
            request["artifact_version"],
            request["platforms"],
        )
        if missing:
            return self.build_output(
                request,
                data={
                    "package": package,
                    "missing_platforms": missing,
                    "approval_matches_current_version": approval_matches,
                    "publish_allowed": False,
                },
                status="BLOCKED",
                limitations=["A complete channel-specific package is required; nothing was published."],
            )
        return self.build_output(
            request,
            data={
                "package": package,
                "approval_matches_current_version": approval_matches,
                "publish_allowed": False,
                "external_action_performed": False,
            },
            limitations=[
                "This module only prepares a package. A human approval gate and connected integration are required before any external publication."
            ],
        )
