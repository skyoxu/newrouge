"""Lossless Capability transport checks performed before any model request."""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from _planning_skill_common import atomic_json, canonical_sha, file_sha, load_json, repo_path

import _capability_input_integrity_identity as _identity
import _capability_input_integrity_batches as _batches
import _capability_input_integrity_views as _views
import _capability_input_integrity_measurement as _measurement
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())

DEFAULT_MAX_INPUT_TOKENS = 96000
TASK_VIEW_CHUNK_CHAR_BUDGET = 65000
# Codex CLI rejects stdin above 1,048,576 characters. Keep the byte check too;
# it is conservative for non-ASCII evidence and prevents encoding surprises.
CODEX_MAX_TURN_BYTES = 1 * 1024 * 1024
REPORT_NAME = 'runner-input-integrity.json'


def task_master_rows(payload: Any) -> list[dict[str, Any]]:
    """Return canonical Taskmaster rows from either supported snapshot shape."""
    return _identity.task_master_rows(_M, payload)


def task_master_identity(row: dict[str, Any]) -> str | None:
    return _identity.task_master_identity(_M, row)


def task_master_status(row: dict[str, Any]) -> str:
    return _identity.task_master_status(_M, row)


def configured_input_limit() -> int:
    """Operator input allowance; never infer capacity from a default model name."""
    return _identity.configured_input_limit(_M)


def _rows_by_id(rows: Any, key: str) -> dict[str, dict]:
    return _identity._rows_by_id(_M, rows, key)


def retired_source_blocks(workspace: Path) -> list[dict[str, Any]]:
    """Exclude only unreferenced task rows with authoritative retired owners.

    Structured task_ids are preferred. The frozen task-baseline GDD also has
    a strict table-row identity (the first cell is exactly T<id>); prose and
    references elsewhere in a row are never interpreted as ownership.
    """
    return _identity.retired_source_blocks(_M, workspace)


def project_source_batch(workspace: Path, batch: dict) -> dict:
    return _identity.project_source_batch(_M, workspace, batch)


def validate_batches(workspace: Path, index: dict) -> dict:
    """Compare entire rows, not just model-returned IDs or source file hashes."""
    return _batches.validate_batches(_M, workspace, index)


def compact_file_section(workspace: Path, path: Path) -> str:
    """Minify JSON whitespace without dropping any key, list item or string."""
    return _batches.compact_file_section(_M, workspace, path)


def task_related_evidence(workspace: Path, rows_by_path: dict[str, list[dict[str, Any]]]) -> dict:
    """Project complete evidence related to a task chunk without guessing refs.

    Task rows remain the primary payload. When they declare Requirement refs,
    include the exact Requirement objects and their Source Blocks so the model
    receives the same authoritative bodies without replaying the whole ledger.
    A task with no refs deliberately receives no inferred evidence.
    """
    return _batches.task_related_evidence(_M, workspace, rows_by_path)


def task_related_evidence_section(workspace: Path, rows_by_path: dict[str, list[dict[str, Any]]]) -> str:
    return _batches.task_related_evidence_section(_M, workspace, rows_by_path)


def _task_view_requirement_refs(row: dict[str, Any]) -> set[str]:
    return _views._task_view_requirement_refs(_M, row)


def _task_view_is_active(row: dict[str, Any], master_statuses: dict[str, str] | None = None) -> bool:
    """Only active task views are model-generation evidence.

    Retired/cancelled views remain available for audit history, but their old
    semantic references must never be projected into a new Capability input.
    """
    return _views._task_view_is_active(_M, row, master_statuses)


def _load_master_task_statuses(workspace: Path) -> dict[str, str] | None:
    """Load the master task status map when the prepared bundle contains it."""
    return _views._load_master_task_statuses(_M, workspace)


def task_view_batch_rows(workspace: Path, batch_index: dict[str, Any]) -> tuple[list[dict[str, list[dict[str, Any]]]], dict[str, Any]]:
    """Pack complete task-view rows into the Requirement batches they support."""
    return _views.task_view_batch_rows(_M, workspace, batch_index)


def task_view_batch_sections(workspace: Path, batch_index: dict[str, Any]) -> tuple[list[str], dict[str, Any]]:
    """Serialize complete task-view rows for their assigned model batches."""
    return _views.task_view_batch_sections(_M, workspace, batch_index)


def task_view_payload_chunks(workspace: Path, *, char_budget: int = TASK_VIEW_CHUNK_CHAR_BUDGET) -> list[dict[str, list[dict[str, Any]]]]:
    """Split complete task-view rows into size-bounded, independently addressable chunks."""
    return _views.task_view_payload_chunks(_M, workspace, char_budget=char_budget)


def request_measurement(payload: str, *, max_bytes: int, max_input_tokens: int,
                        reserved_tokens: int = 0) -> dict:
    """Measure without admitting context; retain truthful reports on refusal."""
    return _measurement.request_measurement(
        _M, payload, max_bytes=max_bytes, max_input_tokens=max_input_tokens, reserved_tokens=reserved_tokens,
    )


def measure_request(payload: str, *, max_bytes: int, max_input_tokens: int,
                    reserved_tokens: int = 0) -> dict:
    """Bound the final serialized request, including wrappers and prompt text."""
    return _measurement.measure_request(
        _M, payload, max_bytes=max_bytes, max_input_tokens=max_input_tokens, reserved_tokens=reserved_tokens,
    )


def schema_max_json_chars(schema: dict[str, Any]) -> int:
    """Conservative character bound for one JSON value accepted by a bounded schema."""
    return _measurement.schema_max_json_chars(_M, schema)


def check_workspace_request(workspace: Path, payload: str, *, max_bytes: int,
                            max_input_tokens: int) -> dict:
    """Persist final input admission without modifying or trimming evidence."""
    return _measurement.check_workspace_request(
        _M, workspace, payload, max_bytes=max_bytes, max_input_tokens=max_input_tokens,
    )
