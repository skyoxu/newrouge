"""Chapter6 gate gate core."""

from __future__ import annotations

from _b_route_chapter6_gate_evaluation_state import GateEvaluation
from pathlib import Path
from typing import Any
import _b_route_chapter6_gate_gate_b_readiness as _gate_b_readiness
import _b_route_chapter6_gate_gate_frozen_a_readiness as _gate_frozen_a_readiness
import _b_route_chapter6_gate_gate_legacy_only as _gate_legacy_only


def _review_gate_pending_operations(_owner, state, ch6_recovery):
    cand_scopes = ch6_recovery._resolve_candidate_task_scopes(state.root_path, state.tid, state.operation)
    pending_chk = ch6_recovery._inspect_pending_and_post_edits(state.root_path, state.tid, scope_ids=cand_scopes)
    if pending_chk.get("blocked"):
        p_diags = list(pending_chk.get("diagnostics") or [])
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="blocked",
                reason_code=str(pending_chk.get("reason_code") or _owner.codec.ReasonCode.PENDING.value),
                reason=str(pending_chk.get("reason") or "pending_journal"),
                return_stage=str(pending_chk.get("return_stage") or "3C"),
                diagnostics=p_diags,
                started=state.started,
            ),
            None,
        )


def _classify_gate_task_origin(_owner, state):
    state.origin_op = state.operation
    if state.origin_op is None:
        pol_preview = _owner._preview_json(state.root_path / _owner.task_resolver.POLICY_PATH)
        if pol_preview is not None and (pol_preview.get("switch_boundary") or {}).get("a_write_allowed") is False:
            state.origin_op = "run-single-task-chapter6"
    state.origin = _owner._resolve_gate_task_origin(state.root_path, state.tid, operation=state.origin_op)
    if state.origin.get("route") == "blocked" or not state.origin.get("ok") or not state.origin.get("stable"):
        diags = list(state.origin.get("diagnostics") or [])
        if not diags:
            diags = [
                _owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=state.entity_id,
                    expected="valid Task origin classification",
                    actual={"route": state.origin.get("route"), "return_stage": "3C"},
                    resume_ref=_owner.task_resolver.ORIGINS_PATH,
                )
            ]
        first_code = str(diags[0].get("reason_code") or _owner.codec.ReasonCode.CONFLICT.value)
        rstage = _owner._earliest_stage([_owner._extract_return_stage_from_diag(d, default="3C") for d in diags]) or "3C"
        return (
            _owner._blocked_result(
                task_id=state.tid,
                operation=state.operation,
                consumer=state.consumer,
                lock_mode=state.lock_mode,
                route="blocked",
                reason_code=first_code,
                reason=f"origin_blocked:{first_code}",
                return_stage=rstage,
                diagnostics=diags,
                started=state.started,
                route_required=state.origin.get("route_required"),
            ),
            None,
        )


def _evaluate_gate_core(
    _owner, root_path: Path, tid: int, *, operation: str | None,
    expected_input_set_digest: str | None, expected_input_set_snapshot: dict[str, Any] | None,
    consumer: str, lock_mode: str, check_legacy_a_obligations: bool, started: float,
    enforce_eligibility: bool, _preverified_iset: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    with _owner.commit.pass_cache_scope():
        return _owner._evaluate_gate_core_inner(
            root_path,
            tid,
            operation=operation,
            expected_input_set_digest=expected_input_set_digest,
            expected_input_set_snapshot=expected_input_set_snapshot,
            consumer=consumer,
            lock_mode=lock_mode,
            check_legacy_a_obligations=check_legacy_a_obligations,
            started=started,
            enforce_eligibility=enforce_eligibility,
            _preverified_iset=_preverified_iset,
        )


def _evaluate_gate_core_inner(
    _owner, root_path: Path, tid: int, *, operation: str | None,
    expected_input_set_digest: str | None, expected_input_set_snapshot: dict[str, Any] | None,
    consumer: str, lock_mode: str, check_legacy_a_obligations: bool, started: float,
    enforce_eligibility: bool, _preverified_iset: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Core read-only gate evaluator returning (gate_result, live_input_set_or_None)."""
    import _b_route_chapter6_recovery as ch6_recovery

    state = GateEvaluation(
        root_path, tid, operation, expected_input_set_digest, expected_input_set_snapshot,
        consumer, lock_mode, check_legacy_a_obligations, started, enforce_eligibility,
        _preverified_iset, str(tid),
    )
    blocked = _review_gate_pending_operations(_owner, state, ch6_recovery)
    if blocked is not None:
        return blocked
    blocked = _classify_gate_task_origin(_owner, state)
    if blocked is not None:
        return blocked

    state.route = str(state.origin["route"])
    if state.route == "explicit_not_enabled_a":
        return _gate_legacy_only._evaluate_explicit_legacy_gate(_owner, state)
    if state.route == "A":
        return _gate_frozen_a_readiness._evaluate_frozen_a_gate(_owner, state, ch6_recovery)
    return _gate_b_readiness._evaluate_governed_b_gate(_owner, state, ch6_recovery)
