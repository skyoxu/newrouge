"""Story 4.4 identity-verified build/prewarm reuse, shared test evidence deduplication,
and per-test mutable state isolation.

Reuses existing runtime artifacts (`logs/ci/mvg-acceptance/<run-id>/summary.json`,
`coverage-receipt.json`, `input-manifest.json`, and raw `.trx`/`results.xml` reports)
without creating a second Task/MVG completion cache or second proof format.

Strictly separates:
- Build/prewarm reuse vs test result reuse (build reuse NEVER implies test pass)
- Runtime evidence reuse vs Story 2.9 planning capability adoption
- Read-only shared build/prewarm vs per-test isolated mutable user/temp state
- Machine automated reuse vs human manual verification obligations
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import stat
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import _b_route_codec as codec
import _b_route_inventory as inventory
from _mvg_execution import read_test_evidence
from _mvg_manifest import safe_path
from _project_health_runtime_snapshot import (
    _is_regenerable_gdunit_import,
    _is_workspace_ignored,
    snapshot_digest as compute_snapshot_digest,
)
from functools import partial as _bind_child
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_evidence_reuse_path_authority as _path_authority
import _b_route_evidence_reuse_artifact_inventory as _artifact_inventory
import _b_route_evidence_reuse_receipt_admission as _receipt_admission
import _b_route_evidence_reuse_build_identity as _build_identity
import _b_route_evidence_reuse_build_eligibility as _build_eligibility
import _b_route_evidence_reuse_build_hydration as _build_hydration
import _b_route_evidence_reuse_transitive_test_sources as _transitive_test_sources
import _b_route_evidence_reuse_test_identity as _test_identity
import _b_route_evidence_reuse_requirement_coverage as _requirement_coverage
import _b_route_evidence_reuse_runtime_origin_proof as _runtime_origin_proof
import _b_route_evidence_reuse_test_reuse_entry as _test_reuse_entry
import _b_route_evidence_reuse_test_snapshot_isolation as _test_snapshot_isolation
import _b_route_evidence_reuse_runtime_event_dedupe as _runtime_event_dedupe

_OWNER = _LiveModuleProxy()
_OWNER.bind(globals())

EXECUTION_RECEIPT_SCHEMA = "newrouge.b-route-execution-receipt.v1"
MVG_SUMMARY_SCHEMA = "newrouge.mvg-acceptance.v1"

_PLANNING_ADOPTION_SCHEMAS = frozenset({
    "newrouge.mvg-capability-adoption.v1",
    "newrouge.b-route-commit.v1",
    "newrouge.b-route-plan.v1",
    "newrouge.b-route-catalog.v1",
    "newrouge.b-route-candidate.v1",
    "newrouge.b-route-review.v1",
    "newrouge.b-route-binding.v1",
    "newrouge.b-route-origins.v1",
    "newrouge.b-route-policy.v1",
    "newrouge.capabilities.v1",
})

_VOLATILE_RECEIPT_FIELDS = frozenset({"receipt_id", "generated_at", "finished_at"})
_VOLATILE_EVENT_FIELDS = frozenset({"event_id", "recorded_at", "timestamp"})

_DOTNET_SOURCE_EXTS = frozenset({".cs", ".csproj", ".sln"})
_DOTNET_CONFIG_NAMES = frozenset({"global.json", "nuget.config"})
_GODOT_SOURCE_EXTS = frozenset({".cs", ".gd", ".tscn", ".tres"})
_GODOT_PROJECT_FILES = frozenset({"project.godot", "Tests.Godot/project.godot"})

_RES_REF_RE = re.compile(
    r"""(?:preload|load)\s*\(\s*["']res://([^"']+\.(?:gd|tscn|tres|cs))["']\s*\)"""
)
_EXT_RES_RE = re.compile(
    r"""\[ext_resource\b[^\]]*\bpath="res://([^"]+)\""""
)
_GD_EXTENDS_RE = re.compile(
    r"""^\s*extends\s+["']res://([^"']+\.gd)["']""",
    re.MULTILINE,
)

_ALLOWED_DOTNET_ARTIFACT_PREFIXES = (
    "Game.Core/bin/",
    "Game.Core/obj/",
    "Game.Core.Tests/bin/",
    "Game.Core.Tests/obj/",
)
_ALLOWED_GODOT_ARTIFACT_PREFIXES = (
    "Tests.Godot/.godot/",
    ".godot/",
)
_EPHEMERAL_TEST_DIRS = (
    "logs",
    "reports",
    "Tests.Godot/reports",
)

REUSE_INVARIANT_FLAGS: dict[str, bool] = {
    "build_reuse_implies_test_pass": False,
    "manual_satisfied_by_machine_reuse": False,
    "planning_adoption_interchangeable": False,
    "speedup_or_cost_gate_enforced": False,
    "reserved_budget_claimed_as_savings": False,
}


_now = _bind_child(_path_authority._now, _OWNER)
_sha256_file = _bind_child(_path_authority._sha256_file, _OWNER)

def _check_ancestors_no_reparse(path: Path, stop_at: Path | None=None) -> None:
    return _path_authority._check_ancestors_no_reparse(_OWNER, path, stop_at)


def _normalize_repo_rel(root: Path, raw_path: str | Path, *, allow_logs: bool=True) -> tuple[Path, str]:
    return _path_authority._normalize_repo_rel(_OWNER, root, raw_path, allow_logs=allow_logs)
_is_benign_engine_metadata = _bind_child(_path_authority._is_benign_engine_metadata, _OWNER)
_is_allowed_tests_godot_junction = _bind_child(_path_authority._is_allowed_tests_godot_junction, _OWNER)

def _walk_safe_files(root: Path, *, ignore_workspace_dirs: bool=True) -> list[tuple[str, Path]]:
    """Walk files under root without crossing reparse points; returns sorted (posix_rel, Path)."""
    return _artifact_inventory._walk_safe_files(_OWNER, root, ignore_workspace_dirs=ignore_workspace_dirs)


def _collect_artifact_files(
    base_dir: Path, root: Path, *, extensions: frozenset[str] | None=None,
    marker_names: frozenset[str] | None=None,
) -> dict[str, str]:
    """Hash verified build/prewarm artifact files under base_dir."""
    return _artifact_inventory._collect_artifact_files(_OWNER, base_dir, root, extensions=extensions, marker_names=marker_names)


def is_planning_adoption_payload(doc: Any) -> bool:
    """Return True if a JSON payload is a Story 2.9 planning adoption or formal planning record."""
    return _receipt_admission.is_planning_adoption_payload(_OWNER, doc)


def verify_receipt_seal(receipt_doc: Any) -> bool:
    """Re-verify Story 4.3/4.4 coverage-receipt.json canonical receipt_id seal."""
    return _receipt_admission.verify_receipt_seal(_OWNER, receipt_doc)
_normalize_evidence_level = _bind_child(_receipt_admission._normalize_evidence_level, _OWNER)

# ---------------------------------------------------------------------------
# AC-1: Separate Build / Prewarm Artifact Identity & Reuse
# ---------------------------------------------------------------------------

_is_volatile_nuget_metadata = _bind_child(_receipt_admission._is_volatile_nuget_metadata, _OWNER)

def compute_build_artifact_identity(execution_root: Path, *, kind: str, toolchain_env: dict[str, Any] | None, configuration: str='Debug') -> dict[str, Any]:
    """Compute canonical identity for a dotnet_build or godot_prewarm artifact."""
    return _build_identity.compute_build_artifact_identity(_OWNER, execution_root, kind=kind, toolchain_env=toolchain_env, configuration=configuration)


def evaluate_build_reuse(
    execution_root: Path, *, kind: str, toolchain_env: dict[str, Any] | None,
    prior_build_record: dict[str, Any] | None=None, configuration: str='Debug',
) -> dict[str, Any]:
    """Decide whether a prior dotnet_build or godot_prewarm artifact may be reused.

    Build/prewarm reuse NEVER implies test pass and NEVER claims reserved budget as savings.
    """
    return _build_eligibility.evaluate_build_reuse(_OWNER, execution_root, kind=kind, toolchain_env=toolchain_env, prior_build_record=prior_build_record, configuration=configuration)


def load_prior_build_record(
    root: Path, prior_ref: str, *, kind: str, execution_root: Path,
    toolchain_env: dict[str, Any] | None, configuration: str='Debug',
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Validate a --reuse-build-from prior run and hydrate read-only build outputs when identity matches."""
    return _build_hydration.load_prior_build_record(_OWNER, root, prior_ref, kind=kind, execution_root=execution_root, toolchain_env=toolchain_env, configuration=configuration)


# ---------------------------------------------------------------------------
# AC-2 & AC-4: Test Evidence Identity, Multi-Flow Coverage & Cross-Run Reuse
# ---------------------------------------------------------------------------

_collect_gd_transitive_files = _bind_child(_transitive_test_sources._collect_gd_transitive_files, _OWNER)

def compute_test_evidence_identity(
    execution_root: Path, *, test_spec: dict[str, Any], snapshot_digest: str,
    source_revision: str, workspace_dirty: bool, toolchain_env: dict[str, Any] | None,
    verification_semantics: dict[str, Any] | None,
) -> dict[str, Any]:
    """Compute canonical identity for a test execution bound to exact snapshot, inputs, semantics, and toolchain."""
    return _test_identity.compute_test_evidence_identity(_OWNER, execution_root, test_spec=test_spec, snapshot_digest=snapshot_digest, source_revision=source_revision, workspace_dirty=workspace_dirty, toolchain_env=toolchain_env, verification_semantics=verification_semantics)


def collect_requirement_route_coverage(
    execution_root: Path, scope_doc: dict[str, Any], flow_ids: list[str], *,
    fallback_requirement_ids: list[str] | None=None,
) -> dict[str, Any]:
    """Collect unique Requirement verification dispositions and multi-Flow route observable roles."""
    return _requirement_coverage.collect_requirement_route_coverage(_OWNER, execution_root, scope_doc, flow_ids, fallback_requirement_ids=fallback_requirement_ids)
_resolve_verified_origin_run_dir = _bind_child(_runtime_origin_proof._resolve_verified_origin_run_dir, _OWNER)
_reverify_raw_reports = _bind_child(_runtime_origin_proof._reverify_raw_reports, _OWNER)
_extract_original_timestamp = _bind_child(_runtime_origin_proof._extract_original_timestamp, _OWNER)

def evaluate_test_evidence_reuse(
    root: Path, execution_root: Path, *, test_spec: dict[str, Any],
    current_identity: dict[str, Any], candidate_run_dirs: list[str | Path],
    referencing_flow_ids: list[str], requirement_routes: list[dict[str, Any]] | None=None,
) -> dict[str, Any]:
    """Evaluate prior MVG runs for exact same-snapshot, same-identity test evidence reuse.

    Never splices across different integration snapshots, never allows protocol fixtures to
    satisfy genuine runs, never substitutes planning adoption for runtime evidence, never
    refreshes original_executed_at, and re-parses raw .trx/results.xml from disk.
    """
    return _test_reuse_entry.evaluate_test_evidence_reuse(_OWNER, root, execution_root, test_spec=test_spec, current_identity=current_identity, candidate_run_dirs=candidate_run_dirs, referencing_flow_ids=referencing_flow_ids, requirement_routes=requirement_routes)


# ---------------------------------------------------------------------------
# AC-3: Per-Test Mutable State Isolation & Post-Test Immutability Check
# ---------------------------------------------------------------------------

def prepare_isolated_test_env(base_env: dict[str, str] | None, step_out_dir: Path) -> dict[str, str]:
    """Create fresh per-test isolated user-data and temp directories and return isolated env."""
    return _test_snapshot_isolation.prepare_isolated_test_env(_OWNER, base_env, step_out_dir)


def capture_snapshot_file_hashes(execution_root: Path) -> dict[str, str]:
    """Capture sha256 hashes of all tracked/non-regenerable files inside execution_root."""
    return _test_snapshot_isolation.capture_snapshot_file_hashes(_OWNER, execution_root)
_safe_clean_ephemeral_dir = _bind_child(_test_snapshot_isolation._safe_clean_ephemeral_dir, _OWNER)

def verify_post_test_isolation(execution_root: Path, pre_snapshot_hashes: dict[str, str], step_out_dir: Path) -> dict[str, Any]:
    """Verify a test step did not mutate tracked files or create foreign reparse points inside execution_root."""
    return _test_snapshot_isolation.verify_post_test_isolation(_OWNER, execution_root, pre_snapshot_hashes, step_out_dir)


# ---------------------------------------------------------------------------
# AC-5: Deterministic Deduplicated Event Log Writer (with OS file lock)
# ---------------------------------------------------------------------------

@contextlib.contextmanager
def _events_file_lock(events_path: Path, timeout_sec: float = 10.0):
    lock_path = events_path.with_name(events_path.name + ".lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    _check_ancestors_no_reparse(lock_path)
    if os.path.lexists(lock_path):
        inventory.no_reparse(lock_path)
    fh = lock_path.open("a+b")
    locked = False
    try:
        fh.seek(0, os.SEEK_END)
        if fh.tell() == 0:
            fh.write(b"\0")
            fh.flush()
        deadline = time.monotonic() + max(0.5, timeout_sec)
        while True:
            try:
                fh.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Timed out acquiring events log lock: {lock_path}")
                time.sleep(0.02)
        yield
    finally:
        if locked:
            try:
                fh.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        fh.close()


def append_deduplicated_event(events_path: Path, event_payload: dict[str, Any]) -> bool:
    """Append a JSONL event only if its deterministic canonical event_id is not already recorded.

    Uses a sidecar .lock file with Windows msvcrt.locking so concurrent appends never race.
    Returns True if appended, False if deduplicated (already present).
    """
    return _runtime_event_dedupe.append_deduplicated_event(_OWNER, events_path, event_payload)
