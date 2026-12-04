"""Agent routing recommendations and workflow status summaries."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import AgentValidationError, BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "16_orchestrator.json"
_ROUTES = {
    "01_trend_analyst": "agents.research.trend_analyst.TrendAnalyst",
    "02_audience_researcher": "agents.research.audience_researcher.AudienceResearcher",
    "03_policy_guard": "agents.research.policy_guard.PolicyGuard",
    "04_content_strategist": "agents.production.content_strategist.ContentStrategist",
    "05_content_planner": "agents.production.content_planner.ContentPlanner",
    "06_scriptwriter": "agents.production.scriptwriter.Scriptwriter",
    "07_copywriter": "agents.production.copywriter.Copywriter",
    "08_visual_director": "agents.production.visual_director.VisualDirector",
    "09_video_producer": "agents.production.video_producer.VideoProducer",
    "10_archive_librarian": "agents.production.archive_librarian.ArchiveLibrarian",
    "11_platform_adapter": "agents.distribution.platform_adapter.PlatformAdapter",
    "12_platform_publisher": "agents.distribution.platform_publisher.PlatformPublisher",
    "13_community_manager": "agents.distribution.community_manager.CommunityManager",
    "14_qa_auditor": "agents.evaluation.qa_auditor.QAAuditor",
    "15_quality_evaluator": "agents.evaluation.quality_evaluator.QualityEvaluator",
    "16_orchestrator": "agents.evaluation.orchestrator.WorkflowOrchestratorAgent",
}
_WORKFLOW_STATUSES = {
    "QUEUED",
    "IN_PROGRESS",
    "GUARD_REVIEW",
    "QA_REVIEW",
    "WAITING_OWNER_APPROVAL",
    "REVISION_NEEDED",
    "BLOCKED",
    "COMPLETED",
    "REJECTED",
}


class WorkflowOrchestratorAgent(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        payload = request["payload"]
        action = request.get("requested_action")
        if action == "route_workflow":
            target = payload.get("target_agent_id")
            route = _ROUTES.get(target) if isinstance(target, str) else None
            if route is None:
                return self.build_output(
                    request,
                    data={"route_recommendation": None},
                    status="BLOCKED",
                    limitations=["Target agent is missing or not in the configured 16-agent registry."],
                )
            return self.build_output(
                request,
                data={"route_recommendation": {"agent_id": target, "module": route}},
                limitations=["This is a routing recommendation; it does not claim that another agent has run."],
            )
        if action == "summarize_workflow_status":
            items = payload.get("work_items")
            if not isinstance(items, list):
                return self.build_output(
                    request,
                    data={"work_item_count": None, "status_counts": {}},
                    status="BLOCKED",
                    limitations=["No structured work-item state was supplied; status counts were not inferred."],
                )
            counts = {}
            for item in items:
                if (
                    not isinstance(item, Mapping)
                    or item.get("status") not in _WORKFLOW_STATUSES
                ):
                    return self.build_output(
                        request,
                        data={"work_item_count": len(items), "status_counts": {}},
                        status="BLOCKED",
                        limitations=["A work item has no valid recorded status; summary is incomplete."],
                    )
                counts[item["status"]] = counts.get(item["status"], 0) + 1
            return self.build_output(
                request,
                data={"work_item_count": len(items), "status_counts": counts},
                limitations=["Counts reflect only the supplied work-item records."],
            )
        if action == "request_human_approval":
            return self.build_output(
                request,
                data={
                    "approval_request": {
                        "artifact_version": request["artifact_version"],
                        "platforms": list(request["platforms"]),
                        "approver_id": payload.get("approver_id"),
                    },
                    "approval_granted": False,
                },
                limitations=["A request is not an approval; the authorized human must record a decision."],
            )
        raise AgentValidationError("Unsupported orchestration action.")
