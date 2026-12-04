"""Coordinate workflow state, approval gates, and chat routing."""

from __future__ import annotations

from typing import Any, Mapping, Optional, Tuple

from core.approval_gate import ApprovalGate, ApprovalOutcome
from core.chat_router import AgentRoute, ChatMessage, ChatRouter
from core.schemas import (
    AgentId,
    ApprovalMode,
    ArtifactVersion,
    IntegrationStatus,
    Platform,
    WorkItem,
    WorkflowStatus,
)
from core.state_manager import StateManager


class WorkflowOrchestrator:
    """Orchestrate the configured 16-agent workflow without publishing content."""

    def __init__(
        self,
        state_manager: StateManager,
        *,
        approval_gate: Optional[ApprovalGate] = None,
        chat_router: Optional[ChatRouter] = None,
    ) -> None:
        self.state_manager = state_manager
        self.approval_gate = approval_gate or ApprovalGate()
        self.chat_router = chat_router or ChatRouter()

    def create_work_item(
        self,
        *,
        work_item_id: str,
        agent_id: AgentId,
        platforms: Tuple[Platform, ...],
        approval_mode: ApprovalMode,
        content: Any,
    ) -> WorkItem:
        if not platforms:
            raise ValueError("At least one target platform is required.")
        division = self.chat_router.division_for(agent_id)
        item = WorkItem(
            id=work_item_id,
            status=WorkflowStatus.QUEUED,
            approval_mode=approval_mode,
            artifact_version=ArtifactVersion("v1"),
            platforms=tuple(dict.fromkeys(platforms)),
            division=division,
            agent_id=agent_id,
            integration_status=IntegrationStatus.NOT_CONNECTED,
        )
        self.state_manager.create_work_item(item, content)
        return item

    def route_chat(self, message: ChatMessage) -> Tuple[AgentRoute, ...]:
        return self.chat_router.route(message)

    def transition(
        self,
        work_item_id: str,
        target: WorkflowStatus,
        *,
        actor: str,
        reason: str = "",
    ) -> WorkItem:
        if not actor.strip():
            raise ValueError("Workflow transitions require a responsible actor.")
        return self.state_manager.transition(
            work_item_id,
            target,
            event_type="WORKFLOW_TRANSITION",
            event_data={"actor": actor, "reason": reason},
        )

    def submit_for_guard_review(self, work_item_id: str, *, actor: str) -> WorkItem:
        return self.transition(work_item_id, WorkflowStatus.GUARD_REVIEW, actor=actor)

    def finish_guard_review(
        self, work_item_id: str, *, passed: bool, reviewer_id: str, reason: str = ""
    ) -> WorkItem:
        target = WorkflowStatus.QA_REVIEW if passed else WorkflowStatus.REVISION_NEEDED
        return self.transition(
            work_item_id,
            target,
            actor=reviewer_id,
            reason=reason,
        )

    def finish_qa_review(
        self, work_item_id: str, *, passed: bool, reviewer_id: str, reason: str = ""
    ) -> WorkItem:
        target = (
            WorkflowStatus.WAITING_OWNER_APPROVAL
            if passed
            else WorkflowStatus.REVISION_NEEDED
        )
        return self.transition(
            work_item_id,
            target,
            actor=reviewer_id,
            reason=reason,
        )

    def revise_artifact(
        self,
        work_item_id: str,
        content: Any,
        *,
        changed_by: str,
        change_note: str,
    ) -> WorkItem:
        return self.state_manager.revise_artifact(
            work_item_id,
            content,
            changed_by=changed_by,
            change_note=change_note,
        )

    def decide_owner_approval(
        self,
        work_item_id: str,
        *,
        decision: str,
        approver_id: str,
        is_authorized_owner: bool,
        artifact_version: str,
        platforms: Tuple[Platform, ...],
        timestamp: Optional[str] = None,
    ) -> ApprovalOutcome:
        item = self.state_manager.get_work_item(work_item_id)
        outcome = self.approval_gate.decide(
            item,
            decision=decision,
            approver_id=approver_id,
            is_authorized_owner=is_authorized_owner,
            artifact_version=artifact_version,
            platforms=platforms,
            timestamp=timestamp,
        )
        self.state_manager.transition(
            work_item_id,
            outcome.status,
            approval=outcome.approval,
            event_type="OWNER_APPROVAL_DECISION",
            event_data={
                "approver_id": approver_id,
                "decision": decision,
                "artifact_version": artifact_version,
                "platforms": [platform.value for platform in platforms],
                "timestamp": outcome.timestamp,
            },
        )
        return outcome

    def record_dependency_status(
        self,
        dependency_id: str,
        status: IntegrationStatus,
        *,
        evidence: str,
    ) -> None:
        self.state_manager.record_dependency_status(
            dependency_id, status, evidence=evidence
        )

    def authorize_publish(
        self,
        work_item_id: str,
        platform: Platform,
        *,
        integrations: Optional[Mapping[str, IntegrationStatus]] = None,
    ) -> None:
        """Check eligibility only; this method never invokes a publishing API."""
        item = self.state_manager.get_work_item(work_item_id)
        statuses = integrations or self.state_manager.dependency_statuses()
        self.approval_gate.authorize_external_action(item, platform, statuses)
