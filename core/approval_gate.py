"""Human approval and external-action gates for workflow artifacts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping, Optional, Union

from core.schemas import (
    ApprovalRecord,
    ArtifactVersion,
    Integration,
    IntegrationStatus,
    Platform,
    WorkItem,
    WorkflowStatus,
)


class ApprovalGateError(PermissionError):
    """Raised when approval requirements are not satisfied."""


class IntegrationUnavailableError(RuntimeError):
    """Raised when an external action depends on an unconnected integration."""

    def __init__(self, dependency_id: str, status: IntegrationStatus) -> None:
        self.dependency_id = dependency_id
        self.status = status
        super().__init__(
            f"External action blocked: {dependency_id} integration status is {status.value}."
        )


@dataclass(frozen=True)
class ApprovalOutcome:
    status: WorkflowStatus
    approval: Optional[ApprovalRecord]
    decision: str
    timestamp: str


class ApprovalGate:
    """Validate owner decisions and require connected integrations before action."""

    def decide(
        self,
        item: WorkItem,
        *,
        decision: str,
        approver_id: str,
        is_authorized_owner: bool,
        artifact_version: str,
        platforms: tuple[Platform, ...],
        timestamp: Optional[str] = None,
    ) -> ApprovalOutcome:
        if item.status is not WorkflowStatus.WAITING_OWNER_APPROVAL:
            raise ApprovalGateError("Work item is not waiting for owner approval.")
        if not is_authorized_owner:
            raise ApprovalGateError("Only an explicitly authorized human owner may decide.")
        if not approver_id.strip():
            raise ApprovalGateError("Approval must identify the human owner.")
        if ArtifactVersion(artifact_version) != item.artifact_version:
            raise ApprovalGateError("Approval version does not match the current artifact.")
        approved_platforms = tuple(dict.fromkeys(platforms))
        if not approved_platforms or not set(item.platforms).issubset(approved_platforms):
            raise ApprovalGateError("Approval must explicitly cover every target platform.")
        if decision not in {"approve", "request_revision", "reject"}:
            raise ApprovalGateError("Decision must be approve, request_revision, or reject.")

        decided_at = timestamp or datetime.now(timezone.utc).isoformat()
        record = ApprovalRecord(
            approver_id=approver_id,
            artifact_version=item.artifact_version,
            platforms=approved_platforms,
            decision=decision,
            timestamp=decided_at,
        )
        status_by_decision = {
            "approve": WorkflowStatus.COMPLETED,
            "request_revision": WorkflowStatus.REVISION_NEEDED,
            "reject": WorkflowStatus.REJECTED,
        }
        return ApprovalOutcome(
            status=status_by_decision[decision],
            approval=record if decision == "approve" else None,
            decision=decision,
            timestamp=decided_at,
        )

    def authorize_external_action(
        self,
        item: WorkItem,
        platform: Platform,
        integrations: Mapping[
            str, Union[Integration, IntegrationStatus, str]
        ],
    ) -> None:
        approval = item.approval
        if item.status is not WorkflowStatus.COMPLETED or approval is None:
            raise ApprovalGateError("External action requires a completed, approved work item.")
        if approval.decision != "approve" or approval.artifact_version != item.artifact_version:
            raise ApprovalGateError("Approval is missing, invalid, or stale for this artifact version.")
        if platform not in item.platforms or platform not in approval.platforms:
            raise ApprovalGateError("The exact platform must be included in the owner approval.")

        raw_status = integrations.get(platform.value, IntegrationStatus.NOT_CONNECTED)
        if isinstance(raw_status, Integration):
            status = raw_status.status
            if raw_status.id != platform.value:
                raise ApprovalGateError("Integration record does not match the requested platform.")
        elif isinstance(raw_status, IntegrationStatus):
            status = raw_status
        else:
            try:
                status = IntegrationStatus(raw_status)
            except ValueError as exc:
                raise ApprovalGateError(
                    f"Invalid integration status for {platform.value}: {raw_status!r}"
                ) from exc
        if status is not IntegrationStatus.CONNECTED:
            raise IntegrationUnavailableError(platform.value, status)
