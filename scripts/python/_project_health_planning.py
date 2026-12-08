"""Durable local planning jobs using the existing planners and real main checkout."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path

from functools import partial as _bind_health
import _project_health_planning_job_state as _health_job_state
import _project_health_planning_freshness as _health_freshness
import _project_health_planning_create as _health_create
import _project_health_planning_knowledge as _health_knowledge
import _project_health_planning_validation as _health_validation
import _project_health_planning_job_run as _health_job_run
import _project_health_planning_view as _health_view
from _plan_mvg_runtime import _LiveModuleProxy

from _planning_skill_common import (
    _terminate_process_tree, atomic_json, canonical_sha, file_sha, load_json,
    normalized_file_sha, repo_path,
)
from _project_health_planning_inputs import (
    LOCAL_DERIVED_TOPOLOGY, MainCheckout, TOPOLOGY_ROOT, git, prepare_checkout, task_scope, validate_checkout,
    workspace_revision,
)

import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())

JOB_ROOT = Path('logs/ci/knowledge-planning')
_JOB_LOCKS: dict[str, threading.Lock] = {}
_JOB_LOCKS_GUARD = threading.Lock()
_RUN_LOCKS: dict[str, threading.Lock] = {}
_RUN_LOCKS_GUARD = threading.Lock()
_ACTIVE_JOB_CONTEXT: ContextVar[tuple[Path, str] | None] = ContextVar(
    'project_health_active_job_context', default=None
)


class PlanningCancelled(RuntimeError):
    pass


_job_lock = _bind_health(_health_job_state._job_lock, _M)
_run_lock = _bind_health(_health_job_state._run_lock, _M)


def update_job(root: Path, job: dict, **values) -> dict:
    """Merge worker updates with a concurrent cancellation request."""
    return _health_job_state.update_job(_M, root, job, **values)


def request_cancel(root: Path, job_id: str) -> dict:
    # Set the cancellation token under the durable job lock first.  The worker
    # checks this token while holding the run lock before publishing a latest
    # pointer, so a request arriving in that narrow window wins deterministically.
    return _health_job_state.request_cancel(_M, root, job_id)


def recover_stale_jobs(root: Path) -> list[str]:
    """Close jobs left active after the previous server process exited."""
    return _health_job_state.recover_stale_jobs(_M, root)
_pid_alive = _bind_health(_health_job_state._pid_alive, _M)
_cancel_requested = _bind_health(_health_job_state._cancel_requested, _M)
_applied_truth = _bind_health(_health_job_state._applied_truth, _M)
_close_attempt_records = _bind_health(_health_job_state._close_attempt_records, _M)
_isolate_cancelled_result = _bind_health(_health_job_state._isolate_cancelled_result, _M)
_revoke_latest_pointer = _bind_health(_health_job_state._revoke_latest_pointer, _M)
_write_result_if_not_cancelled = _bind_health(_health_job_state._write_result_if_not_cancelled, _M)
_publish_latest_if_not_cancelled = _bind_health(_health_job_state._publish_latest_if_not_cancelled, _M)
_mark_run_cancelled = _bind_health(_health_job_state._mark_run_cancelled, _M)
_touch_job = _bind_health(_health_job_state._touch_job, _M)


def compact_error(value: str) -> str:
    return _health_job_state.compact_error(_M, value)


def job_path(root: Path, job_id: str) -> Path:
    return _health_job_state.job_path(_M, root, job_id)


def public_job(job: dict) -> dict:
    return _health_job_state.public_job(_M, job)


def read_job(root: Path, job_id: str) -> dict:
    return _health_job_state.read_job(_M, root, job_id)
_planning_input_fresh = _bind_health(_health_freshness._planning_input_fresh, _M)
_derived_output_is_current = _bind_health(_health_freshness._derived_output_is_current, _M)


def selected_result(root: Path, action: str) -> dict | None:
    return _health_freshness.selected_result(_M, root, action)


def execution_root(root: Path, job: dict) -> Path:
    # `checkout_job_id` records the selected Capability source for dependent
    # MVG runs.  It must not identify the physical checkout: each planning job
    # needs its own revision-bound worktree, otherwise an MVG job can reuse a
    # Capability worktree at a different commit.
    return _health_freshness.execution_root(_M, root, job)


def create_job(root: Path, action: str, manifest: str | None = None, *, fresh: bool = False) -> dict:
    return _health_create.create_job(_M, root, action, manifest, fresh=fresh)


def invoke(checkout: Path, script: str, arguments: list[str], log: Path) -> dict:
    return _health_create.invoke(_M, checkout, script, arguments, log)
_refresh_capability_knowledge = _bind_health(_health_knowledge._refresh_capability_knowledge, _M)


def capability_runner_path() -> Path:
    return _health_knowledge.capability_runner_path(_M)


def runner_path() -> Path:
    """Resolve the configurable runner used by non-Capability planning jobs."""
    return _health_knowledge.runner_path(_M)


def mvg_backend() -> str:
    return _health_knowledge.mvg_backend(_M)


def build_result(checkout: Path, job: dict) -> dict:
    return _health_knowledge.build_result(_M, checkout, job)
_capability_valid_candidates = _bind_health(_health_validation._capability_valid_candidates, _M)
_mvg_valid_candidates = _bind_health(_health_validation._mvg_valid_candidates, _M)


def validate_mvg_capability_binding(root: Path, checkout: Path, job: dict) -> None:
    """Verify the prepared MVG run still consumes its bound Capability.

    ``create_job`` binds the selected parent, but the durable prepared bundle
    is the runtime authority.  Check both identities before invoking any stage
    so stale or tampered run inputs cannot be resumed under a newer Capability.
    """
    return _health_validation.validate_mvg_capability_binding(_M, root, checkout, job)
_capability_review_artifacts_available = _bind_health(_health_validation._capability_review_artifacts_available, _M)
_capability_recovery_stage = _bind_health(_health_validation._capability_recovery_stage, _M)


def run_job(root: Path, job: dict) -> dict:
    return _health_job_run.run_job(_M, root, job)


def generated_view(root: Path, action: str) -> dict | None:
    return _health_view.generated_view(_M, root, action)
_mvg_epoch_current = _bind_health(_health_view._mvg_epoch_current, _M)


def mvg_progress(root: Path) -> dict:
    """Current-epoch committed state survives failed jobs and server restart."""
    return _health_view.mvg_progress(_M, root)


def planning_source(root: Path, job_id: str, path: str) -> dict:
    return _health_view.planning_source(_M, root, job_id, path)
