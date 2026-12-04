"""Append-only artifact versioning and protected completed/rejected archives."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

from agents.base_agent import AgentValidationError, BaseAgent


_CONFIG = Path(__file__).resolve().parents[2] / "config" / "agents" / "10_archive_librarian.json"
_BATCH_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_VERSION_FILE_PATTERN = re.compile(r"^v([1-9][0-9]*)\.json$")
_ARCHIVE_CATEGORIES = {
    "completed": ("archive_completed", "COMPLETED", "approve"),
    "rejected": ("archive_rejected", "REJECTED", "reject"),
}


class ArchiveLibrarian(BaseAgent):
    def __init__(
        self,
        config_path: Optional[Path] = None,
        *,
        storage_root: Optional[Path] = None,
    ) -> None:
        super().__init__(config_path or _CONFIG)
        self.storage_root = storage_root or Path(__file__).resolve().parents[2] / "storage"

    @staticmethod
    def _validate_batch_id(batch_id: str) -> None:
        if (
            not isinstance(batch_id, str)
            or not _BATCH_ID_PATTERN.fullmatch(batch_id)
            or batch_id in {".", ".."}
        ):
            raise ValueError("batch_id must be a safe identifier without path separators.")

    def _batch_directory(self, category: str, batch_id: str, *, create: bool) -> Path:
        self._validate_batch_id(batch_id)
        if category not in {"batches", "archive_completed", "archive_rejected"}:
            raise ValueError(f"Unsupported storage category: {category}")

        root = Path(self.storage_root)
        root.mkdir(parents=True, exist_ok=True)
        if root.is_symlink():
            raise ValueError("Storage root must not be a symbolic link.")
        root = root.resolve()
        category_path = root / category
        if category_path.is_symlink():
            raise ValueError(f"Storage category must not be a symbolic link: {category}")
        if create:
            category_path.mkdir(exist_ok=True)
        if not category_path.exists():
            raise FileNotFoundError(f"Storage category does not exist: {category}")
        category_path = category_path.resolve()
        if category_path.parent != root:
            raise ValueError("Storage category resolves outside the configured storage root.")

        batch_path = category_path / batch_id
        if batch_path.is_symlink():
            raise ValueError("Batch storage path must not be a symbolic link.")
        if create:
            batch_path.mkdir(exist_ok=True)
        if not batch_path.exists():
            raise FileNotFoundError(f"Batch does not exist in {category}: {batch_id}")
        batch_path = batch_path.resolve()
        if batch_path.parent != category_path:
            raise ValueError("Batch path resolves outside its storage category.")
        return batch_path

    @staticmethod
    def _version_numbers(directory: Path) -> list[int]:
        versions = []
        for path in directory.iterdir():
            if path.is_symlink():
                raise ValueError(f"Symbolic links are not allowed in version storage: {path.name}")
            match = _VERSION_FILE_PATTERN.fullmatch(path.name)
            if match and path.is_file():
                versions.append(int(match.group(1)))
        return versions

    @staticmethod
    def _write_new(path: Path, record: Mapping[str, Any]) -> None:
        encoded = json.dumps(record, ensure_ascii=False, sort_keys=True, indent=2)
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                stream.write(encoded)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            try:
                path.unlink()
            except FileNotFoundError:
                pass
            raise

    def append_version(
        self,
        batch_id: str,
        content: Any,
        *,
        platforms: Sequence[str],
        created_by: str,
        expected_version: Optional[str] = None,
    ) -> Mapping[str, Any]:
        """Append a new batch snapshot as v1, v2, ... without replacing prior files."""
        self._validate_batch_id(batch_id)
        if not isinstance(created_by, str) or not created_by.strip():
            raise ValueError("A responsible actor is required to record an artifact version.")
        normalized_platforms = tuple(dict.fromkeys(platforms))
        if not normalized_platforms or not set(normalized_platforms).issubset(self.supported_platforms):
            raise ValueError("Artifact must name one or more supported target platforms.")

        directory = self._batch_directory("batches", batch_id, create=True)
        try:
            json.dumps(content, ensure_ascii=False, sort_keys=True)
        except (TypeError, ValueError) as exc:
            raise ValueError("Artifact content must be JSON serializable.") from exc

        while True:
            next_number = max(self._version_numbers(directory), default=0) + 1
            version = f"v{next_number}"
            if expected_version is not None and version != expected_version:
                raise AgentValidationError(
                    f"Expected next version {expected_version}; immutable history requires {version}."
                )
            path = directory / f"{version}.json"
            record = {
                "batch_id": batch_id,
                "artifact_version": version,
                "platforms": list(normalized_platforms),
                "created_by": created_by,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "content": content,
            }
            try:
                self._write_new(path, record)
            except FileExistsError:
                if expected_version is not None:
                    raise AgentValidationError(
                        f"Version {expected_version} was concurrently created; no version was overwritten."
                    )
                continue
            return record

    def read_version(self, batch_id: str, version: str) -> Mapping[str, Any]:
        if not re.fullmatch(r"v[1-9][0-9]*", version):
            raise ValueError("Artifact version must use v1, v2, ... format.")
        directory = self._batch_directory("batches", batch_id, create=False)
        path = directory / f"{version}.json"
        if path.is_symlink():
            raise ValueError("Artifact versions must not be symbolic links.")
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise KeyError(f"Unknown artifact version: {batch_id}@{version}") from exc

    def _archive_version(
        self,
        batch_id: str,
        version: str,
        archive_kind: str,
        decision_record: Mapping[str, Any],
        *,
        authorized_human: bool,
    ) -> Mapping[str, Any]:
        if archive_kind not in _ARCHIVE_CATEGORIES:
            raise ValueError(f"Unsupported archive kind: {archive_kind}")
        if not authorized_human:
            raise PermissionError("An authorized human decision is required to archive this version.")
        category, archive_status, required_decision = _ARCHIVE_CATEGORIES[archive_kind]
        artifact = self.read_version(batch_id, version)

        required_fields = {"approver_id", "artifact_version", "platforms", "decision", "timestamp"}
        if not isinstance(decision_record, Mapping) or not required_fields.issubset(decision_record):
            raise AgentValidationError("Archive decision record is missing required approval metadata.")
        decision_platforms = decision_record.get("platforms")
        if not isinstance(decision_platforms, (list, tuple)) or any(
            not isinstance(platform, str) for platform in decision_platforms
        ):
            raise AgentValidationError("Archive decision platforms must be a list of platform ids.")
        if (
            not isinstance(decision_record["approver_id"], str)
            or not decision_record["approver_id"].strip()
            or decision_record["artifact_version"] != version
            or decision_record["decision"] != required_decision
            or not isinstance(decision_record["timestamp"], str)
            or not decision_record["timestamp"].strip()
            or not set(artifact["platforms"]).issubset(set(decision_platforms))
        ):
            raise AgentValidationError(
                "Archive decision must match the exact artifact version and all its platforms."
            )

        directory = self._batch_directory(category, batch_id, create=True)
        archived = dict(artifact)
        archived["archive_status"] = archive_status
        archived["decision_record"] = dict(decision_record)
        archived["archived_at"] = datetime.now(timezone.utc).isoformat()
        path = directory / f"{version}.json"
        self._write_new(path, archived)
        return archived

    def archive_completed_version(
        self,
        batch_id: str,
        version: str,
        approval_record: Mapping[str, Any],
        *,
        authorized_human: bool,
    ) -> Mapping[str, Any]:
        return self._archive_version(
            batch_id,
            version,
            "completed",
            approval_record,
            authorized_human=authorized_human,
        )

    def archive_rejected_version(
        self,
        batch_id: str,
        version: str,
        rejection_record: Mapping[str, Any],
        *,
        authorized_human: bool,
    ) -> Mapping[str, Any]:
        return self._archive_version(
            batch_id,
            version,
            "rejected",
            rejection_record,
            authorized_human=authorized_human,
        )

    def run(self, request: Mapping[str, Any]) -> Mapping[str, Any]:
        self.validate_input(request)
        payload = request["payload"]
        batch_id = payload.get("batch_id")
        action = request.get("requested_action")
        if action == "append_artifact_version":
            record = self.append_version(
                batch_id,
                payload.get("content"),
                platforms=request["platforms"],
                created_by=payload.get("created_by", ""),
                expected_version=request["artifact_version"],
            )
        elif action == "read_artifact_version":
            record = self.read_version(batch_id, request["artifact_version"])
        elif action == "archive_completed_version":
            record = self.archive_completed_version(
                batch_id,
                request["artifact_version"],
                payload.get("decision_record", {}),
                authorized_human=payload.get("authorized_human") is True,
            )
        elif action == "archive_rejected_version":
            record = self.archive_rejected_version(
                batch_id,
                request["artifact_version"],
                payload.get("decision_record", {}),
                authorized_human=payload.get("authorized_human") is True,
            )
        else:
            raise AgentValidationError("Archive action must be explicitly specified.")
        result_summary = {
            "batch_id": record["batch_id"],
            "artifact_version": record["artifact_version"],
            "storage_status": record.get("archive_status", "IN_BATCH"),
            "record_created_at": record.get("created_at", record.get("archived_at")),
        }
        if action == "read_artifact_version":
            result_summary["content"] = record["content"]
        return self.build_output(
            request,
            data={"record": result_summary},
            limitations=["Versions and archive entries are immutable; no older entry was changed."],
        )
