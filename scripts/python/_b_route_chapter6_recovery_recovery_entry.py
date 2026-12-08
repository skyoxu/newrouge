"""Chapter6 recovery recovery entry."""

from __future__ import annotations

from _b_route_chapter6_recovery_evaluation_state import RecoveryEvaluation
from pathlib import Path
from typing import Any
import _b_route_chapter6_recovery_recovery_current_result as _recovery_current_result
import _b_route_chapter6_recovery_recovery_legacy_result as _recovery_legacy_result


def _observe_current_recovery_inputs(_owner, state):
    state.run_dir_path: Path | None = None
    if state.run_dir is not None and str(state.run_dir).strip():
        cand = Path(state.run_dir)
        state.run_dir_path = cand.resolve() if cand.is_absolute() else (state.root_path / cand).resolve()

    state.current_run_path: Path | None = None
    if state.current_run_dir is not None and str(state.current_run_dir).strip():
        ccand = Path(state.current_run_dir)
        state.current_run_path = ccand.resolve() if ccand.is_absolute() else (state.root_path / ccand).resolve()
    elif state.operation in {"fresh", "implement"} and state.run_dir_path is not None:
        state.current_run_path = state.run_dir_path

    state.durable_signals = _owner.scan_durable_recovery_signals(
        state.root_path,
        state.validated_tid,
        current_run_dir=state.current_run_path,
    )
    state.run_baseline = _owner.load_run_recovery_baseline(state.root_path, state.run_dir_path)


def _verify_current_recovery_input_boundaries(_owner, state):
    candidate_scopes = _owner._resolve_candidate_task_scopes(state.root_path, state.validated_tid, state.operation)
    pending_check = _owner._inspect_pending_and_post_edits(state.root_path, state.validated_tid, scope_ids=candidate_scopes)
    if pending_check["blocked"]:
        return _owner._blocked_recovery_result(
            task_id=state.validated_tid,
            operation=state.operation,
            consumer=state.consumer,
            recommendation_only=state.recommendation_only,
            route="blocked",
            reason_code=str(pending_check["reason_code"] or _owner.codec.ReasonCode.PENDING.value),
            reason=str(pending_check["reason"] or "pending_journal"),
            return_stage=pending_check.get("return_stage") or "3C",
            resume_ref=pending_check.get("resume_ref"),
            diagnostics=list(pending_check.get("diagnostics") or []),
            started=state.started,
            durable_signals=state.durable_signals,
            extra={
                "post_edit_preserved": bool(pending_check.get("post_edit_preserved", True)),
                "pending_check": pending_check,
            },
        )

    # 1b. Fail closed if recovery-input-set.json exists on disk in run_dir but is corrupt / reparse / invalid.
    if isinstance(state.run_baseline, dict) and state.run_baseline.get("_corrupt") is True:
        corrupt_path = str(state.run_baseline.get("_path") or _owner.RECOVERY_INPUT_SET_FILENAME)
        diag = _owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.DECODE,
            entity_id=str(state.validated_tid),
            expected="valid recovery-input-set.json",
            actual={"path": corrupt_path, "error": state.run_baseline.get("_error"), "return_stage": "5"},
            resume_ref=corrupt_path,
        )
        return _owner._blocked_recovery_result(
            task_id=state.validated_tid,
            operation=state.operation,
            consumer=state.consumer,
            recommendation_only=state.recommendation_only,
            route="blocked",
            reason_code=_owner.codec.ReasonCode.CONFLICT.value,
            reason="corrupt_recovery_input_set_baseline",
            return_stage="5",
            resume_ref=corrupt_path,
            diagnostics=[diag],
            started=state.started,
            durable_signals=state.durable_signals,
        )


def _observe_governed_recovery_presence(_owner, state):
    state.presence = _owner.ch6_gate.detect_b_route_presence(state.root_path, state.validated_tid)
    has_b_or_markers = bool(
        state.presence.get("has_b_traces")
        or state.presence.get("capability_apply_pending")
        or state.presence.get("pending_journals")
        or state.presence.get("na_labels")
        or state.presence.get("has_lease_env")
    )
    return has_b_or_markers


def evaluate_chapter6_recovery(
    _owner, root: Path | str, task_id: Any, *, run_dir: Path | str | None, operation: str,
    recommendation_only: bool, consumer: str, lock_mode: str, enforce_durable_stop_loss: bool,
    current_run_dir: Path | str | None,
) -> dict[str, Any]:
    """Read-only zero-write live recovery revalidator across gate, pending, eligibility, baseline, reopen, and stop-loss."""
    started = _owner.time.monotonic()
    validated_tid: int | None = None
    try:
        root_path = _owner.task_resolver._validate_root(Path(root))
        validated_tid = _owner.ch6_gate.parse_strict_task_id(task_id)
    except _owner.codec.CodecError as err:
        diag = err.diagnostic.to_dict()
        if diag.get("entity_id") is None and validated_tid is not None:
            diag["entity_id"] = str(validated_tid)
        return _owner._blocked_recovery_result(
            task_id=validated_tid,
            operation=operation,
            consumer=consumer,
            recommendation_only=recommendation_only,
            route="blocked",
            reason_code=diag["reason_code"],
            reason=f"invalid_arguments:{diag['reason_code']}",
            return_stage="3C",
            resume_ref=diag.get("resume_ref"),
            diagnostics=[diag],
            started=started,
        )

    state = RecoveryEvaluation(
        root_path, validated_tid, run_dir, operation, recommendation_only, consumer, lock_mode,
        enforce_durable_stop_loss, current_run_dir, started,
    )
    _observe_current_recovery_inputs(_owner, state)
    blocked = _verify_current_recovery_input_boundaries(_owner, state)
    if blocked is not None:
        return blocked

    if not _observe_governed_recovery_presence(_owner, state):
        return _recovery_legacy_result._evaluate_legacy_recovery(_owner, state)
    return _recovery_current_result._evaluate_governed_recovery(_owner, state)
