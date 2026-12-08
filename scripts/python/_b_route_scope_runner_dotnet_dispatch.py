"""Scope runner dotnet dispatch."""

from __future__ import annotations

from typing import Any
import _b_route_scope_runner_dispatch_state as _dispatch_state
import _b_route_scope_runner_dotnet_execute as _dotnet_execute


def _load_scope_dotnet_build_prior(_owner, state, _emit_event):
    state.dotnet_build_record: dict[str, Any] | None = None
    if state.dotnet_specs and state.reuse_build_from:
        state.dotnet_build_record, br_rejs = _owner.evidence_reuse.load_prior_build_record(
            state.root,
            state.reuse_build_from,
            kind="dotnet_build",
            execution_root=state.execution_root,
            toolchain_env=state.receipt["environment"],
        )
        for rej in br_rejs:
            state.receipt["reuse_rejections"].append(rej)
            _emit_event({
                "event_type": "reuse_rejected",
                "scope_id": state.receipt["scope_id"],
                "snapshot_digest": state.receipt["snapshot_digest"],
                **rej,
            })
        if state.dotnet_build_record is not None:
            state.receipt["build_artifacts"]["dotnet_build"] = state.dotnet_build_record


def _execute_scoped_dotnet(_owner, state, _emit_event):
    _load_scope_dotnet_build_prior(_owner, state, _emit_event)
    for spec in state.dotnet_specs:
        t = spec["test"]
        if not _allow_dotnet_dispatch(_owner, state, spec, t):
            continue
        req_cov, test_identity = _build_dotnet_evidence_identity(_owner, state, spec, t)
        if _reuse_dotnet_test_evidence(_owner, state, spec, t, req_cov, test_identity, _emit_event):
            continue
        build_eval, res, step_elapsed, iso, ev, effective_status, effective_reason = (
            _dotnet_execute._run_new_dotnet_evidence(_owner, state, t, _emit_event)
        )
        _dotnet_execute._record_new_dotnet_evidence(_owner,
            state, spec, t, req_cov, test_identity, build_eval, res, step_elapsed, iso, ev,
            effective_status, effective_reason, _emit_event,
        )


def _allow_dotnet_dispatch(_owner, state, spec, t) -> bool:
    if state.pollution_detected:
        state.receipt["not_run"].append({
            "id": t["id"],
            "obligation_id": spec["obligation_id"],
            "tier": spec["tier"],
            "kind": t["kind"],
            "evidence_level": "domain-xunit",
            "reason_code": "mutable_test_state_pollution_detected",
            "reason": f"Aborted after mutable snapshot state pollution by {state.polluted_test_id}",
            "blocking_current_delivery": True,
        })
        return False
    if _owner.time.monotonic() >= state.deadline:
        state.receipt["not_run"].append({
            "id": t["id"],
            "obligation_id": spec["obligation_id"],
            "tier": spec["tier"],
            "kind": t["kind"],
            "evidence_level": "domain-xunit",
            "reason_code": "timeout_budget_exhausted",
            "reason": "Global runtime budget exhausted",
            "blocking_current_delivery": True,
        })
        return False
    return True


def _build_dotnet_evidence_identity(_owner, state, spec, t):
    req_cov = spec.get("requirement_coverage") or {}
    test_relevant_paths = _dispatch_state._collect_per_test_relevant_paths(_owner, state, spec)
    test_identity = _owner.evidence_reuse.compute_test_evidence_identity(
        state.execution_root,
        test_spec={**t, "relevant_paths": test_relevant_paths},
        snapshot_digest=state.receipt["snapshot_digest"] or "",
        source_revision=state.receipt["source_revision"] or "",
        workspace_dirty=state.receipt["workspace_dirty"],
        toolchain_env=state.receipt["environment"],
        verification_semantics={
            "challenge": t.get("challenge") or "",
            "challenge_input": False,
            "input_authenticity_required": False,
            "input_authenticity_valid": True,
            "evidence_authenticity": state.evidence_authenticity,
            "protocol_fixture_only": state.receipt["environment"]["protocol_fixture_only"],
        },
    )
    return req_cov, test_identity


def _reuse_dotnet_test_evidence(_owner, state, spec, t, req_cov, test_identity, _emit_event) -> bool:
    if state.reuse_candidates:
        reuse_eval = _owner.evidence_reuse.evaluate_test_evidence_reuse(
            state.root,
            state.execution_root,
            test_spec=t,
            current_identity=test_identity,
            candidate_run_dirs=state.reuse_candidates,
            referencing_flow_ids=spec["flow_ids"],
            requirement_routes=req_cov.get("route_memberships"),
        )
        for rej in reuse_eval["rejections"]:
            state.receipt["reuse_rejections"].append(rej)
            _emit_event({
                "event_type": "reuse_rejected",
                "scope_id": state.receipt["scope_id"],
                "snapshot_digest": state.receipt["snapshot_digest"],
                **rej,
            })
        if reuse_eval["reused"] and reuse_eval["reused_entry"] is not None:
            entry = dict(reuse_eval["reused_entry"])
            entry["obligation_id"] = spec["obligation_id"]
            entry["obligation_ids"] = list(spec.get("obligation_ids") or [])
            entry["tier"] = spec["tier"]
            entry["requirement_dispositions"] = dict(req_cov.get("requirement_dispositions") or {})
            state.receipt["executed_tests"].append(entry)
            state.summary["steps"].append(entry)
            state.reused_dispatches += 1
            _emit_event({
                "event_type": "test_evidence_reused",
                "scope_id": state.receipt["scope_id"],
                "snapshot_digest": state.receipt["snapshot_digest"],
                "test_id": t["id"],
                "reused_from_run_id": entry["reused_from_run_id"],
                "reused_evidence_id": entry["reused_evidence_id"],
                "original_executed_at": entry["original_executed_at"],
                "match_reason": entry["match_reason"],
                "referencing_flow_ids": entry["referencing_flow_ids"],
            })
            return True
    return False
