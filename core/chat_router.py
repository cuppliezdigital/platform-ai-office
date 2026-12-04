"""Route direct and @mentioned group messages to the configured office agents."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Tuple, Union

from core.schemas import AgentId, Division


_MENTION_PATTERN = re.compile(r"(?<![A-Za-z0-9_])@([A-Za-z][A-Za-z0-9_]*)")
_DEFAULT_RULES_PATH = Path(__file__).resolve().parents[1] / "config" / "office_rules.json"


@dataclass(frozen=True)
class ChatMessage:
    conversation_id: str
    conversation_type: str
    text: str
    recipient_agent_id: str = ""


@dataclass(frozen=True)
class AgentRoute:
    conversation_id: str
    agent_id: AgentId
    division: Division
    trigger: str


class ChatRouter:
    """Resolve direct recipients and explicit group mentions against office rules."""

    def __init__(self, rules_path: Path = _DEFAULT_RULES_PATH) -> None:
        try:
            rules = json.loads(rules_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Unable to load office agent configuration: {rules_path}") from exc

        agent_divisions: Dict[str, Division] = {}
        for division_data in rules.get("divisions", []):
            division = Division(division_data["id"])
            for agent in division_data.get("agents", []):
                agent_id = AgentId(agent["id"])
                if agent_id.value in agent_divisions:
                    raise ValueError(f"Duplicate agent in office rules: {agent_id.value}")
                agent_divisions[agent_id.value] = division
        if len(agent_divisions) != 16 or set(agent_divisions) != {agent.value for agent in AgentId}:
            raise ValueError("Office rules must define the complete set of 16 configured agents.")
        self._agent_divisions = agent_divisions

    def division_for(self, agent_id: Union[str, AgentId]) -> Division:
        value = agent_id.value if isinstance(agent_id, AgentId) else agent_id
        try:
            return self._agent_divisions[value]
        except KeyError as exc:
            raise ValueError(f"Unknown configured agent: {value}") from exc

    def route(self, message: ChatMessage) -> Tuple[AgentRoute, ...]:
        if not message.conversation_id.strip():
            raise ValueError("Chat message must include a conversation id.")
        if message.conversation_type == "direct":
            if not message.recipient_agent_id:
                raise ValueError("A one-on-one chat requires an explicit agent recipient.")
            agent = self._parse_agent(message.recipient_agent_id)
            return (
                AgentRoute(
                    conversation_id=message.conversation_id,
                    agent_id=agent,
                    division=self._agent_divisions[agent.value],
                    trigger="direct",
                ),
            )
        if message.conversation_type != "group":
            raise ValueError("conversation_type must be 'direct' or 'group'.")

        routes = []
        seen = set()
        for mention in _MENTION_PATTERN.findall(message.text):
            agent = self._parse_agent(mention)
            if agent in seen:
                continue
            seen.add(agent)
            routes.append(
                AgentRoute(
                    conversation_id=message.conversation_id,
                    agent_id=agent,
                    division=self._agent_divisions[agent.value],
                    trigger="mention",
                )
            )
        return tuple(routes)

    @staticmethod
    def _parse_agent(value: str) -> AgentId:
        try:
            return AgentId(value.lstrip("@"))
        except ValueError as exc:
            raise ValueError(f"Unknown agent mention or recipient: {value}") from exc
