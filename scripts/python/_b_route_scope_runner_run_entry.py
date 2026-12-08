"""Scope runner run entry."""

from __future__ import annotations

from _b_route_scope_runner_run_state import ScopedRunState
from pathlib import Path
from typing import Any
import _b_route_scope_runner_run_execution as _run_execution
import _b_route_scope_runner_run_finalize as _run_finalize
import _b_route_scope_runner_run_initial_receipt as _run_initial_receipt
import _b_route_scope_runner_run_preflight as _run_preflight
import _b_route_scope_runner_run_snapshot as _run_snapshot


def run_scoped_mvg(
    _owner, *, root: Path, out: Path, run_id: str, verification_scope_arg: str, manifest_arg: str,
    mode: str, snapshot_mode: str, revision_arg: str, base_arg: str, godot_bin: str,
    dotnet_bin: str, timeout_sec: int, challenge_input: bool, execution_strategy: str,
    protocol_fixture: bool, stop_on_deterministic_failure: bool,
    reuse_evidence_from: list[str] | None, reuse_build_from: str | None, events_log: str | None,
) -> tuple[int, dict[str, Any], dict[str, Any]]:
    """Consume a VerificationScope, execute tests under business lease & snapshot, emit coverage receipt."""
    state = ScopedRunState(
        root, out, run_id, verification_scope_arg, manifest_arg, mode, snapshot_mode, revision_arg, base_arg,
        godot_bin, dotnet_bin, timeout_sec, challenge_input, execution_strategy, protocol_fixture,
        stop_on_deterministic_failure, reuse_evidence_from, reuse_build_from, events_log,
    )
    _run_initial_receipt._initialize_scope_run(_owner, state)

    def _emit_event(payload: dict[str, Any]) -> None:
        _run_finalize._emit_scope_run_event(_owner, state, payload)

    def _finalize() -> tuple[int, dict[str, Any], dict[str, Any]]:
        return _run_finalize._finalize_scope_run(_owner, state, _emit_event)

    try:
        if not _run_preflight._validate_run_options(_owner, state):
            return _finalize()
        if not _run_preflight._read_scope_contract(_owner, state):
            return _finalize()
        _run_preflight._record_manual_and_future_obligations(_owner, state)
        if not _run_snapshot._validate_live_manifest_authority(_owner, state):
            return _finalize()

        lease_ctx = _run_preflight._enter_scope_lease(_owner, state)
        if lease_ctx is None:
            return _finalize()
        try:
            _run_execution._operate_under_scope_lease(_owner, state, _emit_event)
            return _finalize()
        finally:
            lease_ctx.__exit__(None, None, None)

    except (ValueError, KeyError, TypeError, OSError, RuntimeError, _owner.subprocess.SubprocessError, TimeoutError) as exc:
        state.receipt["status"] = "blocked"
        state.receipt["reason_code"] = "runner_error"
        state.receipt["reason"] = str(exc)
        state.receipt["automated_scope_passed"] = False
        state.receipt["runtime_verified"] = False
        state.exit_code = 1
        return _finalize()
