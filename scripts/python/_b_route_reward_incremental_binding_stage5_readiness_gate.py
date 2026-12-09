"""Stage5 readiness gate."""

from __future__ import annotations

from _b_route_reward_incremental_binding_stage5_clean_clone_probe import _prepare_stage5_clean_clone_task_views
from _b_route_reward_incremental_binding_stage5_clean_clone_probe import _verify_stage5_non_done_gate_in_clean_clone
from _b_route_reward_incremental_binding_stage5_clean_clone_probe import _verify_stale_missing_and_unknown_blocked
from _b_route_reward_incremental_binding_stage5_live_gate import _observe_clean_clone_input_set
from _b_route_reward_incremental_binding_stage5_live_gate import _observe_live_task_gate_and_readiness
from _b_route_reward_incremental_binding_stage5_probe_cache import _fingerprint_readiness_fixture_inputs
from _b_route_reward_incremental_binding_stage5_probe_cache import _read_cached_stage5_contract_result
from _b_route_reward_incremental_binding_stage5_probe_cache import _record_stage5_contract_outcomes
from pathlib import Path
from typing import Any


def _report_missing_stage5_semantic_input(_owner, diagnostics):
    diagnostics.append(_owner._diag(
        _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
        _owner.codec.Stage.BUNDLE,
        "stage5_inputs",
        "valid plan and active Stage-5 binding",
        "missing",
        None,
    ))
    return {"ok": False}, False


def _check_stage5_semantic_readiness_bounds(_owner, diagnostics, active_b_rel, sem5):
    by_cat = sem5.get("impact_classification") or sem5.get("by_category") or {}
    obls_by_id = {o["id"]: o for o in sem5.get("obligations") or [] if isinstance(o, dict) and o.get("id")}
    rev_tasks = ((sem5.get("reverification_summary") or {}).get("tasks") or sem5.get("reverification_by_task") or [])
    reverify_by_tid = {
        r["task_id"]: r for r in rev_tasks if isinstance(r, dict) and type(r.get("task_id")) is int
    }

    sem5_ok = (
        len(by_cat.get("existing_required") or []) >= 1
        and len(by_cat.get("current_new") or []) >= 3
        and _owner.EXPECTED_PRODUCER_TASK_ID in reverify_by_tid
        and _owner.EXPECTED_CONSUMER_TASK_ID in reverify_by_tid
        and reverify_by_tid[_owner.EXPECTED_PRODUCER_TASK_ID].get("requires_reverification_on_done") is True
        and reverify_by_tid[_owner.EXPECTED_CONSUMER_TASK_ID].get("requires_reverification_on_done") is True
        and any(
            o.get("stage5_meta", {}).get("exemption_basis") == "3b_applicability"
            or (
                not o.get("flow_ids")
                and any(
                    v.get("owner") == "other_verification"
                    for v in (o.get("verification_refs") or [])
                    if isinstance(v, dict)
                )
            )
            for o in obls_by_id.values()
        )
    )
    if not sem5_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            _owner.codec.Stage.CONTENT,
            "stage5_semantics",
            "valid existing_required + current_new + 3b_applicability non-Flow obligations and reverification flags",
            {"categories": {k: len(v) for k, v in by_cat.items()}},
            active_b_rel,
        ))
    return sem5_ok


def _check_knowledge_pointers_remain_current(_owner, diagnostics, kp_before, root):
    kp_after = _owner._snapshot_knowledge_pointers(root)
    knowledge_pointers_unchanged = kp_before == kp_after
    if not knowledge_pointers_unchanged:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "knowledge_pointers",
            kp_before,
            kp_after,
            None,
        ))
    return knowledge_pointers_unchanged


def _summarize_stage5_readiness(
    _owner, start_len, diagnostics, sem5_ok, log_retention_mode, iset_summary, old_done_covers_false_all,
    live_gate_summary, knowledge_pointers_unchanged, probes,
):
    return (
        {
            "ok": len(diagnostics) == start_len,
            "log_retention_mode": log_retention_mode,
            "stage5_semantics_ok": sem5_ok,
            "input_set_resolution": iset_summary,
            "live_gate_summary": live_gate_summary,
            "knowledge_pointers_unchanged": knowledge_pointers_unchanged,
            "old_done_covers_new_obligations_verified_false": old_done_covers_false_all,
            "probes": probes,
        },
        old_done_covers_false_all,
    )


def _bind_live_readiness_paths_and_initial_state(_owner, root):
    kp_before = _owner._snapshot_knowledge_pointers(root)
    r134_path = _owner._safe_path(root, f"logs/ci/chapter5/readiness/task-{_owner.EXPECTED_PRODUCER_TASK_ID}.json", allow_logs=True)
    r135_path = _owner._safe_path(root, f"logs/ci/chapter5/readiness/task-{_owner.EXPECTED_CONSUMER_TASK_ID}.json", allow_logs=True)
    has_live_readiness = r134_path.is_file() and r135_path.is_file()
    log_retention_mode = "retained_local_logs" if has_live_readiness else "clean_clone_formal_only"

    # Verify Story 3.5 InputSet & live Chapter 5 readiness / Chapter 6 gate without redundant hashing:
    # When live readiness exists and status is pending, b-route-chapter6-gate already runs
    # 3.3 -> 3.5 (resolve_input_set) -> 3.6 -> 3.7 in a single pass.
    iset_summary: dict[str, _owner.Any] = {}
    iset_ok = True
    old_done_covers_false_all = True
    live_gate_summary: dict[str, _owner.Any] = {}
    return kp_before, has_live_readiness, log_retention_mode, iset_summary, iset_ok, old_done_covers_false_all, live_gate_summary


def _record_stage5_input_set_failure(_owner, diagnostics, iset_summary, iset_ok):
    if not iset_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "input_set_resolution",
            "valid_input_set=True and route='B' for 134 and 135",
            iset_summary,
            _owner.CATALOG_PATH,
        ))


def _verify_ac4_stage5_readiness_and_chapter6_gate(_owner, root: Path, plan_id: str, plan_doc: dict[str, Any] | None, active_binding_doc: dict[str, Any] | None, master_by_id: dict[int, dict[str, Any]], manifests_by_path: dict[str, dict[str, Any]], include_contract_probes: bool, diagnostics: list[dict[str, Any]], *, active_stage5_binding_path: str | None, iset_by_tid: dict[int, dict[str, Any]] | None) -> tuple[dict[str, Any], bool]:
    start_len = len(diagnostics)
    active_b_rel = active_stage5_binding_path or f"docs/planning/b-route/bindings/{plan_id}/3.json"
    if not isinstance(plan_doc, dict) or not isinstance(active_binding_doc, dict):
        return _report_missing_stage5_semantic_input(_owner, diagnostics)

    try:
        sem5 = _owner.s5_obligations.extract_stage5_semantics(
            plan_doc,
            active_binding_doc,
            master_tasks=master_by_id,
            manifests=manifests_by_path,
        )
    except _owner.codec.CodecError as exc:
        diagnostics.append(exc.diagnostic.to_dict())
        return {"ok": False}, False

    sem5_ok = _check_stage5_semantic_readiness_bounds(_owner, diagnostics, active_b_rel, sem5)

    kp_before, has_live_readiness, log_retention_mode, iset_summary, iset_ok, old_done_covers_false_all, live_gate_summary = _bind_live_readiness_paths_and_initial_state(
        _owner, root,
    )
    for tid in (_owner.EXPECTED_PRODUCER_TASK_ID, _owner.EXPECTED_CONSUMER_TASK_ID):
        live_status = (master_by_id.get(tid) or {}).get("status")
        if has_live_readiness and live_status == "pending":
            iset_ok, old_done_covers_false_all = _observe_live_task_gate_and_readiness(
                _owner, diagnostics, root, iset_summary, iset_ok, old_done_covers_false_all,
                live_gate_summary, tid,
            )
        else:
            iset_ok = _observe_clean_clone_input_set(
                _owner, root, has_live_readiness, iset_summary, iset_ok, live_gate_summary, tid,
                live_status, iset_by_tid,
            )

    _record_stage5_input_set_failure(_owner, diagnostics, iset_summary, iset_ok)

    knowledge_pointers_unchanged = _check_knowledge_pointers_remain_current(
        _owner, diagnostics, kp_before, root,
    )

    probes: dict[str, _owner.Any] = {}
    if include_contract_probes:
        probe_cache_key = _fingerprint_readiness_fixture_inputs(_owner, active_b_rel, plan_id, root)

        if probe_cache_key in _owner._CACHED_AC4_PROBE_OUT:
            old_done_covers_false_all, probes = _read_cached_stage5_contract_result(
                _owner, diagnostics, old_done_covers_false_all, probe_cache_key,
            )
        else:
            probe_old_done_false = True
            with _owner.tempfile.TemporaryDirectory(prefix="b_route_s53_ac4_") as td:
                probe_root = _prepare_stage5_clean_clone_task_views(_owner, plan_id, root, td)

                # Positive clean-clone readiness + Chapter 6 gate probe on planned/non-done tasks 134 & 135
                (old_done_covers_false_all, probe_old_done_false, pos_ok) = _verify_stage5_non_done_gate_in_clean_clone(
                    _owner, active_b_rel, plan_id, old_done_covers_false_all, probes, probe_old_done_false,
                    probe_root,
                )

                # Negative Probe 1: stale input_set_digest (contract/overlay drift after readiness) -> gate blocks
                stale_blocked, missing_blocked, unknown_blocked = _verify_stale_missing_and_unknown_blocked(
                    _owner, active_b_rel, plan_id, probes, probe_root,
                )

                _record_stage5_contract_outcomes(
                    _owner, diagnostics, probes, probe_cache_key, probe_old_done_false, pos_ok,
                    stale_blocked, missing_blocked, unknown_blocked,
                )

    return _summarize_stage5_readiness(
        _owner, start_len, diagnostics, sem5_ok, log_retention_mode, iset_summary,
        old_done_covers_false_all, live_gate_summary, knowledge_pointers_unchanged, probes,
    )
