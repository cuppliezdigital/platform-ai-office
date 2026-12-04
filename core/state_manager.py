"""SQLite-backed workflow state with immutable artifact and archive records."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Union

from core.schemas import (
    AgentId,
    ApprovalMode,
    ApprovalRecord,
    ArtifactVersion,
    Division,
    IntegrationStatus,
    Platform,
    WorkItem,
    WorkflowStatus,
    can_transition,
)


PathLike = Union[str, Path]


class StateError(RuntimeError):
    """Raised when a workflow state operation violates its invariants."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _approval_to_dict(approval: Optional[ApprovalRecord]) -> Optional[Dict[str, Any]]:
    if approval is None:
        return None
    return {
        "approver_id": approval.approver_id,
        "artifact_version": approval.artifact_version.value,
        "platforms": [platform.value for platform in approval.platforms],
        "decision": approval.decision,
        "timestamp": approval.timestamp,
    }


def _work_item_to_dict(item: WorkItem) -> Dict[str, Any]:
    return {
        "id": item.id,
        "status": item.status.value,
        "approval_mode": item.approval_mode.value,
        "artifact_version": item.artifact_version.value,
        "platforms": [platform.value for platform in item.platforms],
        "division": item.division.value,
        "agent_id": item.agent_id.value,
        "integration_status": item.integration_status.value,
        "approval": _approval_to_dict(item.approval),
    }


def _work_item_from_json(raw: str) -> WorkItem:
    value = json.loads(raw)
    approval_data = value["approval"]
    approval = None
    if approval_data is not None:
        approval = ApprovalRecord(
            approver_id=approval_data["approver_id"],
            artifact_version=ArtifactVersion(approval_data["artifact_version"]),
            platforms=tuple(Platform(platform) for platform in approval_data["platforms"]),
            decision=approval_data["decision"],
            timestamp=approval_data["timestamp"],
        )
    return WorkItem(
        id=value["id"],
        status=WorkflowStatus(value["status"]),
        approval_mode=ApprovalMode(value["approval_mode"]),
        artifact_version=ArtifactVersion(value["artifact_version"]),
        platforms=tuple(Platform(platform) for platform in value["platforms"]),
        division=Division(value["division"]),
        agent_id=AgentId(value["agent_id"]),
        integration_status=IntegrationStatus(value["integration_status"]),
        approval=approval,
    )


class StateManager:
    """Persist work items, append-only artifact versions, audits, and archives."""

    def __init__(self, database_path: PathLike) -> None:
        self.database_path = Path(database_path)
        self._memory_connection: Optional[sqlite3.Connection] = None
        if str(database_path) == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:", timeout=10)
            self._memory_connection.row_factory = sqlite3.Row
            self._memory_connection.execute("PRAGMA foreign_keys = ON")
            self._memory_connection.execute("PRAGMA busy_timeout = 10000")
        else:
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        connection = sqlite3.connect(str(self.database_path), timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS work_items (
                    work_item_id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS artifact_versions (
                    work_item_id TEXT NOT NULL,
                    version TEXT NOT NULL,
                    content_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (work_item_id, version),
                    FOREIGN KEY (work_item_id) REFERENCES work_items(work_item_id)
                );
                CREATE TABLE IF NOT EXISTS workflow_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    work_item_id TEXT,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS archive_entries (
                    archive_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    work_item_id TEXT NOT NULL,
                    archive_status TEXT NOT NULL CHECK (archive_status IN ('COMPLETED', 'REJECTED')),
                    artifact_version TEXT NOT NULL,
                    snapshot_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dependency_status (
                    dependency_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL CHECK (status IN ('NOT_CONNECTED', 'CONNECTED', 'ERROR')),
                    evidence TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS artifact_versions_no_update
                BEFORE UPDATE ON artifact_versions
                BEGIN
                    SELECT RAISE(ABORT, 'artifact versions are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS artifact_versions_no_delete
                BEFORE DELETE ON artifact_versions
                BEGIN
                    SELECT RAISE(ABORT, 'artifact versions are immutable');
                END;
                CREATE TRIGGER IF NOT EXISTS archive_entries_no_update
                BEFORE UPDATE ON archive_entries
                BEGIN
                    SELECT RAISE(ABORT, 'archive entries are append-only');
                END;
                CREATE TRIGGER IF NOT EXISTS archive_entries_no_delete
                BEFORE DELETE ON archive_entries
                BEGIN
                    SELECT RAISE(ABORT, 'archive entries are append-only');
                END;
                """
            )
            for dependency_id in (
                "fb_pro",
                "youtube",
                "tiktok",
                "platform_analytics",
                "external_research_sources",
            ):
                connection.execute(
                    """
                    INSERT OR IGNORE INTO dependency_status
                        (dependency_id, status, evidence, updated_at)
                    VALUES (?, 'NOT_CONNECTED', 'Not verified as connected', ?)
                    """,
                    (dependency_id, _utc_now()),
                )

    def create_work_item(self, item: WorkItem, initial_content: Any) -> None:
        if item.artifact_version != ArtifactVersion("v1"):
            raise StateError("A new work item must begin at version v1.")
        payload_json = json.dumps(_work_item_to_dict(item), ensure_ascii=False, sort_keys=True)
        content_json = json.dumps(initial_content, ensure_ascii=False, sort_keys=True)
        created_at = _utc_now()
        try:
            with self._connect() as connection:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "INSERT INTO work_items VALUES (?, ?, ?)",
                    (item.id, payload_json, created_at),
                )
                connection.execute(
                    "INSERT INTO artifact_versions VALUES (?, ?, ?, ?)",
                    (item.id, item.artifact_version.value, content_json, created_at),
                )
                self._insert_event(
                    connection,
                    item.id,
                    "WORK_ITEM_CREATED",
                    {"status": item.status.value, "artifact_version": "v1"},
                    created_at,
                )
        except sqlite3.IntegrityError as exc:
            raise StateError(f"Work item already exists or could not be created: {item.id}") from exc

    def get_work_item(self, work_item_id: str) -> WorkItem:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM work_items WHERE work_item_id = ?",
                (work_item_id,),
            ).fetchone()
        if row is None:
            raise KeyError(f"Unknown work item: {work_item_id}")
        return _work_item_from_json(row["payload_json"])

    def get_artifact(self, work_item_id: str, version: Optional[str] = None) -> Any:
        item = self.get_work_item(work_item_id)
        requested_version = version or item.artifact_version.value
        ArtifactVersion(requested_version)
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT content_json FROM artifact_versions
                WHERE work_item_id = ? AND version = ?
                """,
                (work_item_id, requested_version),
            ).fetchone()
        if row is None:
            raise KeyError(f"Unknown artifact version: {work_item_id}@{requested_version}")
        return json.loads(row["content_json"])

    def transition(
        self,
        work_item_id: str,
        target: WorkflowStatus,
        *,
        approval: Optional[ApprovalRecord] = None,
        event_type: Optional[str] = None,
        event_data: Optional[Mapping[str, Any]] = None,
    ) -> WorkItem:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT payload_json FROM work_items WHERE work_item_id = ?",
                (work_item_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown work item: {work_item_id}")
            current = _work_item_from_json(row["payload_json"])
            if not can_transition(current.status, target):
                raise StateError(f"Transition {current.status.value} -> {target.value} is not allowed.")
            if approval is not None and target is not WorkflowStatus.COMPLETED:
                raise StateError("An approval record may only be attached at completion.")
            updated = WorkItem(
                id=current.id,
                status=target,
                approval_mode=current.approval_mode,
                artifact_version=current.artifact_version,
                platforms=current.platforms,
                division=current.division,
                agent_id=current.agent_id,
                integration_status=current.integration_status,
                approval=approval,
            )
            now = _utc_now()
            connection.execute(
                "UPDATE work_items SET payload_json = ?, updated_at = ? WHERE work_item_id = ?",
                (json.dumps(_work_item_to_dict(updated), ensure_ascii=False, sort_keys=True), now, work_item_id),
            )
            details = dict(event_data or {})
            if target in {WorkflowStatus.COMPLETED, WorkflowStatus.REJECTED}:
                details["archive_status"] = target.value
            details.update(
                {
                    "from_status": current.status.value,
                    "to_status": target.value,
                    "artifact_version": current.artifact_version.value,
                }
            )
            self._insert_event(connection, work_item_id, event_type or "STATUS_CHANGED", details, now)
            if target in {WorkflowStatus.COMPLETED, WorkflowStatus.REJECTED}:
                self._append_archive(connection, updated, now)
        return updated

    def revise_artifact(
        self,
        work_item_id: str,
        new_content: Any,
        *,
        changed_by: str,
        change_note: str,
    ) -> WorkItem:
        if not changed_by.strip() or not change_note.strip():
            raise ValueError("Artifact revisions require a responsible actor and change note.")
        content_json = json.dumps(new_content, ensure_ascii=False, sort_keys=True)
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT payload_json FROM work_items WHERE work_item_id = ?",
                (work_item_id,),
            ).fetchone()
            if row is None:
                raise KeyError(f"Unknown work item: {work_item_id}")
            current = _work_item_from_json(row["payload_json"])
            if current.status is not WorkflowStatus.REVISION_NEEDED:
                raise StateError("Artifact changes are only accepted from REVISION_NEEDED.")
            next_version = current.artifact_version.next()
            now = _utc_now()
            connection.execute(
                "INSERT INTO artifact_versions VALUES (?, ?, ?, ?)",
                (work_item_id, next_version.value, content_json, now),
            )
            updated = WorkItem(
                id=current.id,
                status=WorkflowStatus.IN_PROGRESS,
                approval_mode=current.approval_mode,
                artifact_version=next_version,
                platforms=current.platforms,
                division=current.division,
                agent_id=current.agent_id,
                integration_status=current.integration_status,
                approval=None,
            )
            connection.execute(
                "UPDATE work_items SET payload_json = ?, updated_at = ? WHERE work_item_id = ?",
                (json.dumps(_work_item_to_dict(updated), ensure_ascii=False, sort_keys=True), now, work_item_id),
            )
            self._insert_event(
                connection,
                work_item_id,
                "ARTIFACT_VERSION_CREATED",
                {
                    "from_version": current.artifact_version.value,
                    "to_version": next_version.value,
                    "changed_by": changed_by,
                    "change_note": change_note,
                    "approval_invalidated": current.approval is not None,
                },
                now,
            )
        return updated

    def record_dependency_status(
        self,
        dependency_id: str,
        status: IntegrationStatus,
        *,
        evidence: str,
    ) -> None:
        if not dependency_id.strip() or not evidence.strip():
            raise ValueError("Dependency updates require an id and verification evidence.")
        now = _utc_now()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                INSERT INTO dependency_status (dependency_id, status, evidence, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(dependency_id) DO UPDATE SET
                    status = excluded.status,
                    evidence = excluded.evidence,
                    updated_at = excluded.updated_at
                """,
                (dependency_id, status.value, evidence, now),
            )
            self._insert_event(
                connection,
                None,
                "DEPENDENCY_STATUS_CHANGED",
                {"dependency_id": dependency_id, "status": status.value, "evidence": evidence},
                now,
            )

    def dependency_statuses(self) -> Dict[str, IntegrationStatus]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT dependency_id, status FROM dependency_status ORDER BY dependency_id"
            ).fetchall()
        return {row["dependency_id"]: IntegrationStatus(row["status"]) for row in rows}

    def list_events(self, work_item_id: Optional[str] = None) -> list[Dict[str, Any]]:
        query = """
            SELECT event_id, work_item_id, event_type, payload_json, created_at
            FROM workflow_events
        """
        parameters: tuple[Any, ...] = ()
        if work_item_id is not None:
            query += " WHERE work_item_id = ?"
            parameters = (work_item_id,)
        query += " ORDER BY event_id"
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [
            {
                "event_id": row["event_id"],
                "work_item_id": row["work_item_id"],
                "event_type": row["event_type"],
                "payload": json.loads(row["payload_json"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    @staticmethod
    def _insert_event(
        connection: sqlite3.Connection,
        work_item_id: Optional[str],
        event_type: str,
        payload: Mapping[str, Any],
        created_at: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO workflow_events (work_item_id, event_type, payload_json, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (work_item_id, event_type, json.dumps(payload, ensure_ascii=False, sort_keys=True), created_at),
        )

    def _append_archive(
        self,
        connection: sqlite3.Connection,
        item: WorkItem,
        created_at: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO archive_entries
                (work_item_id, archive_status, artifact_version, snapshot_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                item.id,
                item.status.value,
                item.artifact_version.value,
                json.dumps(_work_item_to_dict(item), ensure_ascii=False, sort_keys=True),
                created_at,
            ),
        )
