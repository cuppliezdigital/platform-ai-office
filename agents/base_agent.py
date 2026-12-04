"""Shared configuration, input, and output validation for content-office agents."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence


SUPPORTED_PLATFORMS = frozenset({"fb_pro", "youtube", "tiktok"})
ARTIFACT_VERSION_PATTERN = re.compile(r"^v[1-9][0-9]*$")
DEFAULT_OFFICE_RULES = Path(__file__).resolve().parents[1] / "config" / "office_rules.json"
UNVERIFIED_ACTION_CLAIMS = frozenset(
    {"published", "scheduled", "sent", "approved", "deleted", "overwritten"}
)
ACTION_FIELDS = frozenset({"action", "actions", "requested_action", "external_action"})


class AgentConfigurationError(ValueError):
    """Raised when an agent definition is incomplete or inconsistent."""


class AgentValidationError(ValueError):
    """Raised when agent input or output violates its declared contract."""


class IntegrationNotConnectedError(AgentValidationError):
    """Raised when requested work requires an unconnected external dependency."""

    def __init__(self, dependency_statuses: Sequence[Mapping[str, Any]]) -> None:
        self.dependency_statuses = tuple(dict(status) for status in dependency_statuses)
        details = ", ".join(
            f"{status['id']}={status['status']}" for status in self.dependency_statuses
        )
        super().__init__(f"Required external integration/data is not connected: {details}")


_JSON_TYPES = {
    "object": Mapping,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
}


def _type_matches(value: Any, expected: str) -> bool:
    python_type = _JSON_TYPES.get(expected)
    if python_type is None:
        raise AgentConfigurationError(f"Unsupported JSON schema type: {expected}")
    if expected in {"integer", "number"} and isinstance(value, bool):
        return False
    return isinstance(value, python_type)


def _validate_schema(value: Any, schema: Mapping[str, Any], path: str) -> None:
    expected_type = schema.get("type")
    if expected_type and not _type_matches(value, expected_type):
        raise AgentValidationError(
            f"{path} must have type {expected_type}, got {type(value).__name__}."
        )

    if "const" in schema and value != schema["const"]:
        raise AgentValidationError(f"{path} must equal {schema['const']!r}.")
    if "enum" in schema and value not in schema["enum"]:
        raise AgentValidationError(f"{path} must be one of {schema['enum']!r}.")

    if isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            raise AgentValidationError(f"{path} is shorter than its minimum length.")
        pattern = schema.get("pattern")
        if pattern and re.fullmatch(pattern, value) is None:
            raise AgentValidationError(f"{path} does not match the required format.")

    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            raise AgentValidationError(f"{path} has fewer items than required.")
        item_schema = schema.get("items")
        if item_schema:
            for index, item in enumerate(value):
                _validate_schema(item, item_schema, f"{path}[{index}]")

    if isinstance(value, Mapping):
        required = schema.get("required", ())
        missing = [key for key in required if key not in value]
        if missing:
            raise AgentValidationError(f"{path} is missing required fields: {missing}.")
        properties = schema.get("properties", {})
        for key, child_schema in properties.items():
            if key in value:
                _validate_schema(value[key], child_schema, f"{path}.{key}")
        if schema.get("additionalProperties") is False:
            unexpected = set(value) - set(properties)
            if unexpected:
                raise AgentValidationError(f"{path} contains unexpected fields: {sorted(unexpected)}.")


class BaseAgent:
    """Load one agent definition and enforce its input/output and action boundaries."""

    def __init__(
        self,
        config: Any,
        *,
        office_rules_path: Optional[Path] = None,
    ) -> None:
        if isinstance(config, Mapping):
            self.config = dict(config)
            self.config_path: Optional[Path] = None
        else:
            self.config_path = Path(config)
            try:
                self.config = json.loads(self.config_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise AgentConfigurationError(
                    f"Unable to load agent configuration: {self.config_path}"
                ) from exc

        self._validate_configuration()
        self.agent_id = self.config["id"]
        self.allowed_actions = frozenset(self.config["allowed_actions"])
        self.forbidden_actions = frozenset(self.config["forbidden_actions"])
        self.supported_platforms = frozenset(self.config["supported_platforms"])
        self.external_dependency_ids = tuple(self.config["external_dependencies"])
        self._dependency_registry = self._load_dependency_registry(
            office_rules_path or DEFAULT_OFFICE_RULES
        )

        unknown_dependencies = set(self.external_dependency_ids) - set(self._dependency_registry)
        if unknown_dependencies:
            raise AgentConfigurationError(
                f"{self.agent_id} references unknown external dependencies: "
                f"{sorted(unknown_dependencies)}."
            )

    def _validate_configuration(self) -> None:
        required = {
            "id",
            "order",
            "name",
            "division",
            "purpose",
            "input_schema",
            "output_schema",
            "supported_platforms",
            "allowed_actions",
            "forbidden_actions",
            "hard_prohibitions",
            "external_dependencies",
        }
        missing = required - set(self.config)
        if missing:
            raise AgentConfigurationError(
                f"Agent configuration is missing required keys: {sorted(missing)}."
            )
        if not isinstance(self.config["id"], str) or not self.config["id"].strip():
            raise AgentConfigurationError("Agent id must be a non-empty string.")
        if not isinstance(self.config["order"], int) or not 1 <= self.config["order"] <= 16:
            raise AgentConfigurationError("Agent order must be an integer from 1 to 16.")
        if self.config.get("division") not in {
            "research_strategy",
            "content_production",
            "distribution_interaction",
            "evaluation_management",
        }:
            raise AgentConfigurationError("Agent must belong to one of the four configured divisions.")
        if not isinstance(self.config.get("name"), str) or not self.config["name"].strip():
            raise AgentConfigurationError("Agent name must be a non-empty string.")
        if not isinstance(self.config.get("purpose"), str) or not self.config["purpose"].strip():
            raise AgentConfigurationError("Agent purpose must be a non-empty string.")
        for key in ("allowed_actions", "forbidden_actions", "hard_prohibitions", "external_dependencies"):
            if not isinstance(self.config[key], list):
                raise AgentConfigurationError(f"{key} must be a list.")
            if any(not isinstance(item, str) or not item.strip() for item in self.config[key]):
                raise AgentConfigurationError(f"{key} must contain only non-empty strings.")
        if len(set(self.config["external_dependencies"])) != len(
            self.config["external_dependencies"]
        ):
            raise AgentConfigurationError("external_dependencies must not contain duplicates.")
        if not self.config["hard_prohibitions"] or any(
            not isinstance(rule, str) or not rule.strip()
            for rule in self.config["hard_prohibitions"]
        ):
            raise AgentConfigurationError("Every agent must declare explicit hard prohibitions.")
        overlap = set(self.config["allowed_actions"]) & set(self.config["forbidden_actions"])
        if overlap:
            raise AgentConfigurationError(
                f"Actions cannot be both allowed and forbidden: {sorted(overlap)}."
            )
        platforms = self.config["supported_platforms"]
        if (
            not isinstance(platforms, list)
            or not platforms
            or not set(platforms).issubset(SUPPORTED_PLATFORMS)
        ):
            raise AgentConfigurationError(
                f"supported_platforms must use only {sorted(SUPPORTED_PLATFORMS)}."
            )
        if not isinstance(self.config["input_schema"], Mapping) or not isinstance(
            self.config["output_schema"], Mapping
        ):
            raise AgentConfigurationError("Input and output schemas must be JSON schema objects.")
        if self.config["input_schema"].get("type") != "object" or not {
            "task_id",
            "artifact_version",
            "platforms",
            "payload",
        }.issubset(self.config["input_schema"].get("required", [])):
            raise AgentConfigurationError("Agent input schema must require a complete task envelope.")
        if self.config["output_schema"].get("type") != "object" or not {
            "agent_id",
            "status",
            "artifact_version",
            "platforms",
            "data",
            "limitations",
            "external_dependencies",
            "approval_required",
        }.issubset(self.config["output_schema"].get("required", [])):
            raise AgentConfigurationError("Agent output schema must require safety and provenance fields.")

    @staticmethod
    def _load_dependency_registry(path: Path) -> Dict[str, Dict[str, Any]]:
        try:
            office_rules = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise AgentConfigurationError(
                f"Unable to verify external dependencies from office rules: {path}"
            ) from exc

        registry: Dict[str, Dict[str, Any]] = {}
        for key in ("integrations", "data_sources"):
            entries = office_rules.get(key)
            if not isinstance(entries, list):
                raise AgentConfigurationError(f"office_rules.{key} must be a list.")
            for entry in entries:
                dependency_id = entry.get("id")
                status = entry.get("status")
                connected = entry.get("connected")
                if (
                    not isinstance(dependency_id, str)
                    or status not in {"NOT_CONNECTED", "CONNECTED", "ERROR"}
                    or not isinstance(connected, bool)
                    or connected != (status == "CONNECTED")
                ):
                    raise AgentConfigurationError(
                        f"Invalid or inconsistent dependency record in office_rules.{key}."
                    )
                if dependency_id in registry:
                    raise AgentConfigurationError(f"Duplicate dependency id: {dependency_id}.")
                registry[dependency_id] = {
                    "id": dependency_id,
                    "status": status,
                    "connected": connected,
                    "last_verified_at": entry.get("last_verified_at"),
                }
        return registry

    def dependency_snapshot(self) -> list[Dict[str, Any]]:
        """Return explicit current states; absent or unverified links never imply success."""
        return [
            dict(self._dependency_registry[dependency_id])
            for dependency_id in self.external_dependency_ids
        ]

    def require_connected(self, dependency_ids: Sequence[str]) -> None:
        """Stop an action when any requested external link is absent or not connected."""
        statuses = []
        for dependency_id in dependency_ids:
            status = self._dependency_registry.get(dependency_id)
            if status is None:
                statuses.append(
                    {
                        "id": dependency_id,
                        "status": "NOT_CONNECTED",
                        "connected": False,
                        "last_verified_at": None,
                    }
                )
            elif not status["connected"]:
                statuses.append(dict(status))
        if statuses:
            raise IntegrationNotConnectedError(statuses)

    def validate_input(self, payload: Mapping[str, Any]) -> Mapping[str, Any]:
        """Validate a task envelope and reject prohibited or unavailable actions."""
        if not isinstance(payload, Mapping):
            raise AgentValidationError("Agent input must be a JSON object.")
        _validate_schema(payload, self.config["input_schema"], "input")

        platforms = payload.get("platforms", [])
        unsupported = set(platforms) - self.supported_platforms
        if unsupported:
            raise AgentValidationError(
                f"{self.agent_id} does not support platforms: {sorted(unsupported)}."
            )
        version = payload.get("artifact_version")
        if version and ARTIFACT_VERSION_PATTERN.fullmatch(version) is None:
            raise AgentValidationError("artifact_version must use v1, v2, ... format.")

        action = payload.get("requested_action")
        if action is not None:
            if action in self.forbidden_actions:
                raise AgentValidationError(
                    f"{self.agent_id} is prohibited from performing action {action!r}."
                )
            if action not in self.allowed_actions:
                raise AgentValidationError(
                    f"{self.agent_id} is not configured to perform action {action!r}."
                )

        required_dependencies = payload.get("requires_integrations", [])
        if not isinstance(required_dependencies, list) or any(
            not isinstance(item, str) for item in required_dependencies
        ):
            raise AgentValidationError("requires_integrations must be a list of dependency ids.")
        self.require_connected(required_dependencies)
        return payload

    def validate_output(self, payload: Mapping[str, Any]) -> Mapping[str, Any]:
        """Validate agent output and prevent fabricated connection or approval states."""
        if not isinstance(payload, Mapping):
            raise AgentValidationError("Agent output must be a JSON object.")
        _validate_schema(payload, self.config["output_schema"], "output")
        self._validate_output_actions(payload["data"], "output.data")

        if payload["agent_id"] != self.agent_id:
            raise AgentValidationError("Output agent_id does not match this agent.")
        unsupported = set(payload["platforms"]) - self.supported_platforms
        if unsupported:
            raise AgentValidationError(
                f"Output contains unsupported platforms: {sorted(unsupported)}."
            )
        if ARTIFACT_VERSION_PATTERN.fullmatch(payload["artifact_version"]) is None:
            raise AgentValidationError("Output artifact_version must use v1, v2, ... format.")
        if payload["approval_required"] is not True:
            raise AgentValidationError("Human approval is required before publication.")

        declared_dependencies = payload["external_dependencies"]
        declared_by_id = {entry["id"]: entry for entry in declared_dependencies}
        if len(declared_by_id) != len(declared_dependencies):
            raise AgentValidationError("Output contains duplicate external dependency markers.")
        if set(declared_by_id) != set(self.external_dependency_ids):
            raise AgentValidationError(
                "Output must explicitly report every configured external dependency."
            )
        for current in self.dependency_snapshot():
            declared = declared_by_id[current["id"]]
            if (
                declared["status"] != current["status"]
                or declared["connected"] is not current["connected"]
            ):
                raise AgentValidationError(
                    f"Output misstates external dependency status for {current['id']}."
                )
        return payload

    def build_output(
        self,
        request: Mapping[str, Any],
        *,
        data: Mapping[str, Any],
        limitations: Sequence[str],
        status: str = "NEEDS_REVIEW",
    ) -> Mapping[str, Any]:
        """Create a validated result envelope with current dependency and approval markers."""
        if not isinstance(request, Mapping):
            raise AgentValidationError("Agent request must be a JSON object.")
        _validate_schema(request, self.config["input_schema"], "input")
        if status != "BLOCKED":
            self.validate_input(request)
        if not isinstance(data, Mapping):
            raise AgentValidationError("Agent result data must be a JSON object.")
        output = {
            "agent_id": self.agent_id,
            "status": status,
            "artifact_version": request["artifact_version"],
            "platforms": list(request["platforms"]),
            "data": dict(data),
            "limitations": list(limitations),
            "external_dependencies": self.dependency_snapshot(),
            "approval_required": True,
        }
        return self.validate_output(output)

    def _validate_output_actions(self, value: Any, path: str) -> None:
        if isinstance(value, Mapping):
            for key, child in value.items():
                normalized_key = str(key).casefold()
                child_path = f"{path}.{key}"
                if normalized_key in ACTION_FIELDS:
                    actions = child if isinstance(child, list) else [child]
                    for action in actions:
                        if not isinstance(action, str):
                            continue
                        if action in self.forbidden_actions:
                            raise AgentValidationError(
                                f"{self.agent_id} output declares prohibited action {action!r}."
                            )
                        if action not in self.allowed_actions:
                            raise AgentValidationError(
                                f"{self.agent_id} output declares unconfigured action {action!r}."
                            )
                if normalized_key in UNVERIFIED_ACTION_CLAIMS and child is True:
                    raise AgentValidationError(
                        f"{self.agent_id} cannot claim {normalized_key!r} without a verified action record."
                    )
                self._validate_output_actions(child, child_path)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                self._validate_output_actions(child, f"{path}[{index}]")
