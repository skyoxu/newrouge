"""Durable roll-forward for a reviewed multi-file planning apply."""
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import threading
from typing import Any, Callable

from _planning_skill_common import atomic_json, atomic_json_win32_paths_fit, canonical_sha, file_sha, load_json, normalized_file_sha, relative, repo_path, text_sha

import _planning_apply_journal_replay as _replay
import _planning_apply_journal_validation as _validation
import _planning_apply_journal_paths as _paths
import _planning_apply_journal_request as _request
import _planning_apply_journal_inventory as _inventory
import _planning_apply_journal_storage as _storage
import _planning_apply_journal_state as _state
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())


def create_journal(root: Path, path: Path, targets: dict[Path, Any], authority: dict[str, Any],
                   result: dict[str, Any], *, mutable_json_keys: dict[Path, list[str]] | None = None) -> dict[str, Any]:
    return _replay.create_journal(
        _M, root, path, targets, authority, result, mutable_json_keys=mutable_json_keys,
    )


def resume_journal(root: Path, path: Path, writer: Callable) -> dict[str, Any]:
    return _replay.resume_journal(_M, root, path, writer)


# Auxiliary operation storage is intentionally separate from v1 target replay.
# Its caller owns eligibility, semantic review, allocation and common leases.
OPERATION_SCHEMA = "newrouge.b-route-adoption-operation.v1"
ADOPTION_V2_SCHEMA = "newrouge.b-route-adoption-operation.v2"
ADOPTION_V2_REQUEST = "newrouge.b-route-adoption-request.v2"
COMPENSATION_SCHEMA = "newrouge.b-route-compensation-operation.v2"
COMPENSATION_REQUEST = "newrouge.b-route-compensation-request.v2"
TASK_COMPILATION_SCHEMA = "newrouge.b-route-task-compilation-operation.v1"
TASK_COMPILATION_REQUEST = "newrouge.b-route-task-compilation-request.v1"
CHAPTER4_BINDING_SCHEMA = "newrouge.b-route-chapter4-binding-operation.v1"
CHAPTER4_BINDING_REQUEST = "newrouge.b-route-chapter4-binding-request.v1"
STAGE5_OBLIGATIONS_SCHEMA = "newrouge.b-route-stage5-obligations-operation.v1"
STAGE5_OBLIGATIONS_REQUEST = "newrouge.b-route-stage5-obligations-request.v1"
POLICY_SWITCH_SCHEMA = "newrouge.b-route-policy-switch-operation.v1"
POLICY_SWITCH_REQUEST = "newrouge.b-route-policy-switch-request.v1"
A_REVOCATION_SCHEMA = "newrouge.b-route-a-revocation-operation.v1"
A_REVOCATION_REQUEST = "newrouge.b-route-a-revocation-request.v1"
EXTRA_OPERATION_SCHEMAS = ("policy-switch-operation", "a-revocation-operation")
PENDING_SCHEMA = "newrouge.b-route-adoption-pending.v1"
OPERATION_STORE = "logs/ci/b-route-operations"
_VALIDATED_OP_BY_DIGEST: dict[str, dict] = {}
# Guards every module-level cache in this module (thread-safe under executors).
_JOURNAL_CACHE_LOCK = threading.RLock()


def operation_validator(schema_id, directory=None):
    return _validation.operation_validator(_M, schema_id, directory)


def _operation_fail(code, expected, actual, *, operation_id=None, resume_ref=None):
    return _validation._operation_fail(
        _M, code, expected, actual, operation_id=operation_id, resume_ref=resume_ref,
    )


def _operation_schema(value, definition=None, *, schema_id=None):
    return _validation._operation_schema(_M, value, definition, schema_id=schema_id)


def _operation_no_reparse(path):
    return _paths._operation_no_reparse(_M, path)


_WIN_DEVICE_STEMS = frozenset({
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
})
_SENTINEL = object()


def _operation_path(root, reference):
    """Validate even absent targets without following an existing reparse point."""
    return _paths._operation_path(_M, root, reference)


def _operation_key(operation_id):
    return _paths._operation_key(_M, operation_id)


def _operation_ref(operation_id):
    return _paths._operation_ref(_M, operation_id)


def _operation_read(root, path):
    return _paths._operation_read(_M, root, path)


def _operation_references(root, references):
    return _paths._operation_references(_M, root, references)


def validate_operation_request(value):
    """Validate the single auxiliary request schema without stripping its content."""
    return _request.validate_operation_request(_M, value)


def _operation_validate(root, value):
    return _request._operation_validate(_M, root, value)


_OP_PATH_SUMMARY_BY_DIGEST = {}


def _iter_request_reference_paths(frozen: dict) -> list[str]:
    """Extract all request-specific reference paths from a validated frozen request."""
    return _inventory._iter_request_reference_paths(_M, frozen)


def _extract_operation_path_summary(value: dict) -> tuple[tuple[str, ...], tuple[str, ...]]:
    return _inventory._extract_operation_path_summary(_M, value)


def _recheck_operation_paths(root, value, *, _path_summary=None):
    return _inventory._recheck_operation_paths(_M, root, value, _path_summary=_path_summary)


def _operation_index_row(value):
    return _inventory._operation_index_row(_M, value)




def operation_inventory(root, *, _skip_local_commit=False):
    """Read the complete store/index pair; never repair an orphan or missing index."""
    return _inventory.operation_inventory(_M, root, _skip_local_commit=_skip_local_commit)


def read_operation(root, *, operation_id):
    """Inspect an intact operation without changing any file or allocation."""
    return _storage.read_operation(_M, root, operation_id=operation_id)


def _operation_write(root, value, inventory, *, verify=True):
    return _storage._operation_write(_M, root, value, inventory, verify=verify)


def draft_operation(root, *, request_raw, frozen, state='prepared'):
    """Validate an auxiliary draft before the caller's short write boundary."""
    return _storage.draft_operation(_M, root, request_raw=request_raw, frozen=frozen, state=state)


def prepare_operation(root, *, operation_id, request_raw, frozen):
    """Persist already-reviewed frozen content; never allocate or apply a target."""
    return _storage.prepare_operation(
        _M, root, operation_id=operation_id, request_raw=request_raw, frozen=frozen,
    )


def reserve_operation(root, *, operation_id):
    """Advance only the lifecycle state under the caller's common lease."""
    return _storage.reserve_operation(_M, root, operation_id=operation_id)


def classify_frozen_target(root, target, *, expected_before_raw_digest=None, expected_after_raw_digest=None):
    """Read an exact frozen image without writing, creating or repairing anything.

    This is not apply authorization or a TOCTOU-proof write reservation. The
    commit owner must hold shared leases and call again immediately before any
    replacement. Unknown bytes are preserved and reported as a conflict.
    """
    return _storage.classify_frozen_target(
        _M, root, target, expected_before_raw_digest=expected_before_raw_digest, expected_after_raw_digest=expected_after_raw_digest,
    )


def active_operation_inventory(root):
    """Keep all original history; release only certified explicit terminals.

    The original exact operation/index pair stays unchanged. Absence of a
    marker, a receipt or a catalog alone never completes an operation.
    Public callers always receive independent deep copies.
    """
    return _state.active_operation_inventory(_M, root)


def operation_state_graph(root):
    """Public graph view: an independent deep copy never sharing cached objects."""
    return _state.operation_state_graph(_M, root)


def _operation_state_graph_shared(root):
    """Derive resolution from one immutable inventory and actual terminal proofs.

    Never mutate an old operation, index row, marker, budget or native journal.
    Terminal proof does not call active inventory, so cycles cannot recurse.
    Internal only: the result may share read-only cached objects.
    """
    return _state._operation_state_graph_shared(_M, root)
