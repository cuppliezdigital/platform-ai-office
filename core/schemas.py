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
    RESEARCH_STRATEGY = "research_strategy"
    CONTENT_PRODUCTION = "content_production"
    DISTRIBUTION_INTERACTION = "distribution_interaction"
    EVALUATION_MANAGEMENT = "evaluation_management"


class AgentId(str, Enum):
    TREND_ANALYST = "01_trend_analyst"
    AUDIENCE_RESEARCHER = "02_audience_researcher"
    POLICY_GUARD = "03_policy_guard"
    CONTENT_STRATEGIST = "04_content_strategist"
    CONTENT_PLANNER = "05_content_planner"
    SCRIPTWRITER = "06_scriptwriter"
    COPYWRITER = "07_copywriter"
    VISUAL_DIRECTOR = "08_visual_director"
    VIDEO_PRODUCER = "09_video_producer"
    ARCHIVE_LIBRARIAN = "10_archive_librarian"
    PLATFORM_ADAPTER = "11_platform_adapter"
    PLATFORM_PUBLISHER = "12_platform_publisher"
    COMMUNITY_MANAGER = "13_community_manager"
    QA_AUDITOR = "14_qa_auditor"
    QUALITY_EVALUATOR = "15_quality_evaluator"
    ORCHESTRATOR = "16_orchestrator"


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
