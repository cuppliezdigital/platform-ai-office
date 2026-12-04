"""Community moderation drafts; never sends or posts replies."""

from pathlib import Path
from typing import Any, Mapping, Optional

from agents.base_agent import BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "13_community_manager.json"


class CommunityManager(BaseAgent):
    def __init__(self, config_path: Optional[Path] = None) -> None:
        super().__init__(config_path or _CONFIG)

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        payload = request["payload"]
        comments = payload.get("comments")
        drafts = payload.get("draft_responses")
        if not isinstance(comments, list) or not isinstance(drafts, Mapping):
            return self.build_output(
                request,
                data={"draft_responses": [], "sent": False},
                status="BLOCKED",
                limitations=["Comments and human-reviewable draft responses are required; no reply was generated or sent."],
            )
        comment_ids = {
            comment.get("id")
            for comment in comments
            if isinstance(comment, Mapping) and isinstance(comment.get("id"), str)
        }
        prepared = []
        unmatched = []
        for comment_id, response in drafts.items():
            if (
                comment_id not in comment_ids
                or not isinstance(response, str)
                or not response.strip()
            ):
                unmatched.append(str(comment_id))
                continue
            prepared.append({"comment_id": comment_id, "response_draft": response})
        limitations = ["Responses are drafts only and require human review; no message was sent."]
        if unmatched:
            limitations.append("Some supplied replies did not match a valid comment and were excluded.")
        return self.build_output(
            request,
            data={
                "draft_responses": prepared,
                "unmatched_response_ids": unmatched,
                "sent": False,
            },
            status="NEEDS_REVIEW" if unmatched else "DRAFT",
            limitations=limitations,
        )
