"""Match real engine evidence to current scoped execution."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _evaluate_evidence_reuse(
    m,
    root_path: Path,
    *,
    raw_records: list[dict[str, Any]],
    task_contexts: dict[int, dict[str, Any]],
    target_flow_ids: set[str],
    target_slice: str | None,
    expected_profile: str | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """AC-2: Match Chapter 6 UI evidence to current InputSet & test identity; separate failed runtime blockers."""
    reused: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    failed_runtime: list[dict[str, Any]] = []

    for idx, rec in enumerate(raw_records):
        entry = _evaluate_ui_evidence_record(m,
            root_path, idx, rec, task_contexts, target_flow_ids, target_slice, expected_profile,
            rejected, failed_runtime,
        )
        if entry is not None:
            reused.append(entry)
    return reused, rejected, failed_runtime


def _evaluate_ui_evidence_record(
    m,
    root_path, idx, rec, task_contexts, target_flow_ids, target_slice, expected_profile, rejected, failed_runtime,
):
    src_path = str(rec.get("evidence_path") or rec.get("_source_path") or f"evidence:{idx}")
    src_digest = rec.get("evidence_sha256") or rec.get("_source_digest") or m._file_raw_digest(root_path, src_path)
    raw_tid = rec.get("task_id")
    try:
        tid = int(raw_tid) if raw_tid is not None and not isinstance(raw_tid, bool) else None
    except (TypeError, ValueError):
        tid = None
    flow_id = str(rec.get("flow_id") or "").strip() or None
    raw_binding_ref = str(rec.get("binding_ref") or "").strip() or None
    binding_ref = m._norm_rel(raw_binding_ref) if raw_binding_ref else None
    ev_kind = str(rec.get("evidence_kind") or "").strip().lower()
    raw_test_path = str(rec.get("test_path") or "").strip()
    recorded_test_sha = str(rec.get("test_sha256") or "").strip()
    rec_iset = str(rec.get("input_set_digest") or "").strip()
    state = str(rec.get("state") or "passed").strip().lower()
    tests_count = m._strict_nonneg_int(rec.get("tests"))
    failures_count = m._strict_nonneg_int(rec.get("failures"), default=0)
    errors_count = m._strict_nonneg_int(rec.get("errors"), default=0)
    skipped_count = m._strict_nonneg_int(rec.get("skipped"), default=0)
    real_engine_input = rec.get("real_engine_input")
    def _reject(reason: str, reason_code: str, *, blocks_closure: bool = False) -> None:
        entry = {
            "task_id": tid,
            "flow_id": flow_id,
            "binding_ref": binding_ref,
            "evidence_path": m._norm_rel(src_path),
            "evidence_sha256": src_digest,
            "evidence_kind": ev_kind or "unknown",
            "test_path": raw_test_path or None,
            "reason": reason,
            "reason_code": reason_code,
            "input_set_digest": rec_iset or None,
            "blocks_closure": blocks_closure,
        }
        rejected.append(entry)
        if blocks_closure:
            failed_runtime.append(entry)
    if tid is None or tid not in task_contexts:
        _reject("task_not_in_target_slice", m.codec.ReasonCode.MAPPING_MISMATCH.value)
        return None

    tctx = task_contexts[tid]
    live_iset = str(tctx.get("input_set_digest") or "")
    live_bindings = {str(r.get("path")) for r in (tctx.get("binding_refs") or []) if isinstance(r, dict) and r.get("path")}
    revs_by_path: dict[str, int] = dict(tctx.get("binding_revisions_by_path") or {})

    # 1. InputSet exact digest match.
    if not rec_iset or not live_iset or rec_iset != live_iset:
        _reject("stale_input_set_digest", m.codec.ReasonCode.INPUT_STALE.value)
        return None

    def set_binding_ref(canonical):
        nonlocal binding_ref
        binding_ref = canonical

    binding_ok, resolved_binding_ref = _resolve_evidence_binding(m,
        root_path, idx, rec, binding_ref, live_bindings, revs_by_path, flow_id,
        target_flow_ids, target_slice, expected_profile, _reject, set_binding_ref,
    )
    if not binding_ok:
        return None
    canon_test_path, integrity = _verify_engine_ui_test(m,
        root_path, idx, ev_kind, real_engine_input, raw_test_path, recorded_test_sha,
        state, tests_count, failures_count, errors_count, skipped_count, _reject,
    )
    if integrity is None:
        return None
    return _reused_evidence_entry(m,
        rec, tid, flow_id, target_flow_ids, resolved_binding_ref, ev_kind, src_path, src_digest,
        canon_test_path, integrity, live_iset, tests_count,
    )


def _resolve_evidence_binding(
    m,
    root_path, idx, rec, binding_ref, live_bindings, revs_by_path, flow_id,
    target_flow_ids, target_slice, expected_profile, _reject, set_binding_ref,
):
    if binding_ref:
        _bt, canon_bref, berr = m._resolve_contained_path(
            root_path, binding_ref, label="binding_ref", entity_id=f"evidence:{idx}"
        )
        if berr is not None or canon_bref is None:
            _reject("unsafe_binding_ref", m.codec.ReasonCode.UNSAFE_PATH.value)
            return False, None
        binding_ref = canon_bref
        set_binding_ref(canon_bref)
        if live_bindings and binding_ref not in live_bindings:
            _reject("mismatched_binding_ref", m.codec.ReasonCode.INPUT_STALE.value)
            return False, None
    if flow_id and target_flow_ids and flow_id not in target_flow_ids:
        _reject("mismatched_flow_id", m.codec.ReasonCode.MAPPING_MISMATCH.value)
        return False, None
    if not _evidence_conditions_match(m, rec, live_bindings, target_flow_ids, target_slice, expected_profile, _reject):
        return False, None
    resolved_binding_ref = binding_ref or (sorted(live_bindings)[0] if live_bindings else None)
    rec_binding_rev = rec.get("binding_revision")
    if rec_binding_rev is not None:
        if type(rec_binding_rev) is not int:
            _reject("invalid_binding_revision_type", m.codec.ReasonCode.INVALID_TYPE.value)
            return False, None
        if resolved_binding_ref and resolved_binding_ref in revs_by_path:
            if rec_binding_rev != revs_by_path[resolved_binding_ref]:
                _reject("mismatched_binding_revision", m.codec.ReasonCode.REVISION_MISMATCH.value)
                return False, None
        elif revs_by_path and rec_binding_rev not in set(revs_by_path.values()):
            _reject("mismatched_binding_revision", m.codec.ReasonCode.REVISION_MISMATCH.value)
            return False, None
    return True, resolved_binding_ref


def _evidence_conditions_match(m, rec, live_bindings, target_flow_ids, target_slice, expected_profile, _reject):
    rec_slice = str(rec.get("slice_name") or rec.get("target_slice") or "").strip()
    if rec_slice and target_slice and rec_slice != target_slice:
        _reject("mismatched_target_slice", m.codec.ReasonCode.INPUT_STALE.value)
        return False
    rec_condition = str(rec.get("condition") or "").strip()
    allowed_conditions = {"default", "target_slice", "windows_godot"}
    if target_slice:
        allowed_conditions.add(f"slice:{target_slice.lower()}")
    if rec_condition and rec_condition.lower() not in allowed_conditions:
        _reject("mismatched_execution_condition", m.codec.ReasonCode.INPUT_STALE.value)
        return False
    rec_conditions = rec.get("conditions")
    if isinstance(rec_conditions, dict):
        cond_slice = str(rec_conditions.get("slice") or rec_conditions.get("target_slice") or "").strip()
        cond_flow = str(rec_conditions.get("flow_id") or "").strip()
        cond_prof = str(rec_conditions.get("delivery_profile") or "").strip()
        cond_bref = str(rec_conditions.get("binding_ref") or "").strip()
        if cond_slice and target_slice and cond_slice != target_slice:
            _reject("mismatched_execution_condition", m.codec.ReasonCode.INPUT_STALE.value)
            return False
        if cond_flow and target_flow_ids and cond_flow not in target_flow_ids:
            _reject("mismatched_execution_condition", m.codec.ReasonCode.INPUT_STALE.value)
            return False
        if cond_prof and expected_profile and cond_prof != expected_profile:
            _reject("mismatched_delivery_profile", m.codec.ReasonCode.INPUT_STALE.value)
            return False
        if cond_bref and live_bindings and m._norm_rel(cond_bref) not in live_bindings:
            _reject("mismatched_binding_ref", m.codec.ReasonCode.INPUT_STALE.value)
            return False
    rec_profile = str(rec.get("delivery_profile") or "").strip()
    if expected_profile and rec_profile and rec_profile != expected_profile:
        _reject("mismatched_delivery_profile", m.codec.ReasonCode.INPUT_STALE.value)
        return False
    return True


def _verify_engine_ui_test(
    m,
    root_path, idx, ev_kind, real_engine_input, raw_test_path, recorded_test_sha, state,
    tests_count, failures_count, errors_count, skipped_count, _reject,
):
    # 3. Reject static-wiring-only, method-call-only, and non-engine evidence unconditionally.
    if ev_kind in m._STATIC_EVIDENCE_KINDS:
        _reject("static_wiring_cannot_satisfy_real_engine_input", m.codec.ReasonCode.SEMANTIC_ERROR.value)
        return None, None
    if ev_kind in m._METHOD_CALL_EVIDENCE_KINDS:
        _reject("method_call_only_cannot_satisfy_real_engine_input", m.codec.ReasonCode.SEMANTIC_ERROR.value)
        return None, None
    if real_engine_input is not True:
        _reject("real_engine_input_not_exercised", m.codec.ReasonCode.SEMANTIC_ERROR.value)
        return None, None
    if ev_kind not in m._REAL_ENGINE_EVIDENCE_KINDS:
        _reject("unrecognized_non_engine_evidence_kind", m.codec.ReasonCode.SEMANTIC_ERROR.value)
        return None, None

    # Canonicalize test_path via safe_input + no_reparse before prefix check!
    _tp_target, canon_test_path, tp_err = m._resolve_contained_path(
        root_path, raw_test_path, label="test_path", entity_id=f"evidence:{idx}"
    )
    if tp_err is not None or not canon_test_path:
        _reject("unsafe_or_missing_test_path", m.codec.ReasonCode.UNSAFE_PATH.value)
        return None, None
    if canon_test_path.lower().startswith("game.core.tests/"):
        _reject("method_call_only_cannot_satisfy_real_engine_input", m.codec.ReasonCode.SEMANTIC_ERROR.value)
        return None, None
    if not canon_test_path.lower().startswith("tests.godot/"):
        _reject("missing_godot_engine_test_path", m.codec.ReasonCode.SEMANTIC_ERROR.value)
        return None, None

    # 4. Reject planned / empty / skipped / failing execution (and block closure on failed/skipped/zero-test!).
    if state == "planned":
        _reject("planned_evidence_is_not_executed", m.codec.ReasonCode.PENDING.value, blocks_closure=False)
        return None, None
    counts_invalid = (
        tests_count is None
        or failures_count is None
        or errors_count is None
        or skipped_count is None
    )
    if counts_invalid:
        _reject("invalid_test_count_type", m.codec.ReasonCode.INVALID_TYPE.value, blocks_closure=True)
        return None, None
    if state != "passed" or tests_count <= 0 or failures_count > 0 or errors_count > 0 or skipped_count > 0:
        _reject("empty_skipped_or_failed_execution", m.codec.ReasonCode.CONFLICT.value, blocks_closure=True)
        return None, None

    # 5. Live test file identity match (exact sha256 + not empty/skipped/unsafe).
    integrity = m._inspect_test_file_integrity(root_path, canon_test_path)
    if integrity["status"] != "valid":
        _reject(
            f"test_file_invalid:{integrity['reason']}",
            m.codec.ReasonCode.CONFLICT.value,
            blocks_closure=True,
        )
        return None, None
    if not recorded_test_sha or integrity["sha256"] != recorded_test_sha:
        _reject("test_identity_mismatch", m.codec.ReasonCode.DIGEST_MISMATCH.value)
        return None, None
    return canon_test_path, integrity


def _reused_evidence_entry(
    m,
    rec, tid, flow_id, target_flow_ids, resolved_binding_ref, ev_kind, src_path, src_digest,
    canon_test_path, integrity, live_iset, tests_count,
):
    resolved_flow = flow_id or (sorted(target_flow_ids)[0] if target_flow_ids else None)
    return {
            "task_id": tid,
            "flow_id": resolved_flow,
            "binding_ref": resolved_binding_ref,
            "obligation_id": str(rec.get("obligation_id") or f"UI-INPUT-T{tid}"),
            "requirement_ids": [str(r) for r in (rec.get("requirement_ids") or []) if str(r).strip()],
            "obligation_categories": list(rec.get("covered_categories") or ["real_engine_input", "scene_entry", "feedback"]),
            "evidence_kind": ev_kind,
            "evidence_path": m._norm_rel(src_path),
            "evidence_sha256": src_digest,
            "test_path": canon_test_path,
            "test_sha256": integrity["sha256"],
            "test_identity_matched": True,
            "input_set_digest": live_iset,
            "tests": tests_count,
            "real_engine_input": True,
            "reused_from_chapter6": True,
        }
