"""Typed workflow schemas and validation for the content office."""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Tuple


class Platform(str, Enum):
    FB_PRO = "fb_pro"
    YOUTUBE = "youtube"
    TIKTOK = "tiktok"


class ApprovalMode(str, Enum):
    SEMI_AUTO = "semi_auto"
    STRICT = "strict"
    FULL_AUTO = "full_auto"


class Division(str, Enum):
    RESEARCH = "research"
    PRODUCTION = "production"
    DISTRIBUTION = "distribution"
    EVALUATION = "evaluation"


class AgentId(str, Enum):
    BRIEF_INTAKE = "brief_intake"
    SOURCE_RESEARCH = "source_research"
    FACT_CHECKER = "fact_checker"
    AUDIENCE_STRATEGY = "audience_strategy"
    CONTENT_PLANNER = "content_planner"
    SCRIPT_WRITER = "script_writer"
    VISUAL_PRODUCER = "visual_producer"
    EDITOR = "editor"
    CHANNEL_ADAPTER = "channel_adapter"
    SCHEDULER = "scheduler"
    CHANNEL_COMPLIANCE = "channel_compliance"
    PUBLISHER = "publisher"
    QUALITY_REVIEWER = "quality_reviewer"
    PERFORMANCE_EVALUATOR = "performance_evaluator"
    LEARNING = "learning"
    AUDIT_LOG = "audit_log"


class WorkflowStatus(str, Enum):
    QUEUED = "QUEUED"
    IN_PROGRESS = "IN_PROGRESS"
    GUARD_REVIEW = "GUARD_REVIEW"
    QA_REVIEW = "QA_REVIEW"
    WAITING_OWNER_APPROVAL = "WAITING_OWNER_APPROVAL"
    REVISION_NEEDED = "REVISION_NEEDED"
    BLOCKED = "BLOCKED"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"


class IntegrationStatus(str, Enum):
    NOT_CONNECTED = "NOT_CONNECTED"
    CONNECTED = "CONNECTED"
    ERROR = "ERROR"


_ARTIFACT_VERSION_PATTERN = re.compile(r"^v[1-9][0-9]*$")


@dataclass(frozen=True)
class ArtifactVersion:
    value: str

    def __post_init__(self) -> None:
        if not _ARTIFACT_VERSION_PATTERN.fullmatch(self.value):
            raise ValueError("Artifact version must use v1, v2, ... format.")

    @property
    def number(self) -> int:
        return int(self.value[1:])

    def next(self) -> "ArtifactVersion":
        return ArtifactVersion(f"v{self.number + 1}")


@dataclass(frozen=True)
class Integration:
    id: str
    status: IntegrationStatus
    connected: bool

    def __post_init__(self) -> None:
        if self.connected != (self.status is IntegrationStatus.CONNECTED):
            raise ValueError("Integration connected flag must match its status.")


@dataclass(frozen=True)
class ApprovalRecord:
    approver_id: str
    artifact_version: ArtifactVersion
    platforms: Tuple[Platform, ...]
    decision: str
    timestamp: str

    def __post_init__(self) -> None:
        if not self.approver_id.strip():
            raise ValueError("Approval must identify the human approver.")
        if not self.platforms:
            raise ValueError("Approval must specify at least one platform.")
        if self.decision not in {"approve", "request_revision", "reject"}:
            raise ValueError("Unsupported approval decision.")
        if not self.timestamp.strip():
            raise ValueError("Approval must include a timestamp.")


@dataclass(frozen=True)
class WorkItem:
    id: str
    status: WorkflowStatus
    approval_mode: ApprovalMode
    artifact_version: ArtifactVersion
    platforms: Tuple[Platform, ...]
    division: Division
    agent_id: AgentId
    integration_status: IntegrationStatus
    approval: Optional[ApprovalRecord] = None

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("Work item id must not be empty.")
        if not self.platforms:
            raise ValueError("Work item must target at least one platform.")
        if (
            self.status is WorkflowStatus.COMPLETED
            and self.approval is None
        ):
            raise ValueError("Completed work requires an explicit approval record.")
        if self.approval is not None:
            if self.approval.decision != "approve":
                raise ValueError("Only an approved decision can complete work.")
            if self.approval.artifact_version != self.artifact_version:
                raise ValueError("Approval must match the current artifact version.")
            if not set(self.platforms).issubset(self.approval.platforms):
                raise ValueError("Approval must cover every target platform.")


def can_transition(current: WorkflowStatus, target: WorkflowStatus) -> bool:
    """Return whether a transition is allowed by the workflow gate definition."""
    allowed = {
        WorkflowStatus.QUEUED: {
            WorkflowStatus.IN_PROGRESS,
            WorkflowStatus.BLOCKED,
        },
        WorkflowStatus.IN_PROGRESS: {
            WorkflowStatus.GUARD_REVIEW,
            WorkflowStatus.BLOCKED,
        },
        WorkflowStatus.GUARD_REVIEW: {
            WorkflowStatus.QA_REVIEW,
            WorkflowStatus.REVISION_NEEDED,
            WorkflowStatus.BLOCKED,
            WorkflowStatus.REJECTED,
        },
        WorkflowStatus.QA_REVIEW: {
            WorkflowStatus.WAITING_OWNER_APPROVAL,
            WorkflowStatus.REVISION_NEEDED,
            WorkflowStatus.BLOCKED,
            WorkflowStatus.REJECTED,
        },
        WorkflowStatus.WAITING_OWNER_APPROVAL: {
            WorkflowStatus.COMPLETED,
            WorkflowStatus.REVISION_NEEDED,
            WorkflowStatus.BLOCKED,
            WorkflowStatus.REJECTED,
        },
        WorkflowStatus.REVISION_NEEDED: {
            WorkflowStatus.QUEUED,
            WorkflowStatus.IN_PROGRESS,
            WorkflowStatus.BLOCKED,
            WorkflowStatus.REJECTED,
        },
        WorkflowStatus.BLOCKED: {
            WorkflowStatus.QUEUED,
            WorkflowStatus.IN_PROGRESS,
            WorkflowStatus.GUARD_REVIEW,
            WorkflowStatus.QA_REVIEW,
            WorkflowStatus.WAITING_OWNER_APPROVAL,
            WorkflowStatus.REVISION_NEEDED,
            WorkflowStatus.REJECTED,
        },
        WorkflowStatus.COMPLETED: set(),
        WorkflowStatus.REJECTED: set(),
    }
    return target in allowed[current]
