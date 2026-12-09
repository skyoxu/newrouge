"""Read model parity suite."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _seed_report_observation_authority(_owner, ws, source_root):
    _owner._seed_shared_scope_repo(ws, source_root)
    # Ensure branch is named main for refs/heads/main immutability verification
    _owner._git(ws, "branch", "-M", "main")
    _owner._put_json(ws, "docs/workflows/chapter3-source-set.json", {
        "schema_version": "chapter3.source-set.v1",
        "active_patterns": ["docs/gdd/scope1.md"],
        "active_sources": ["docs/gdd/scope1.md"],
        "retirements": [],
    })
    # Publication pointers + committed catalog that MUST stay 100% byte-identical!
    pointer_rels = (
        "knowledge/indexes/current.json",
        "knowledge/indexes/last-known-good.json",
        "logs/ci/project-health-knowledge/latest.json",
        "logs/ci/project-health-knowledge/runtime/latest.json",
    )
    for prel in pointer_rels:
        _owner._put_json(ws, prel, {"pointer": prel, "revision": "a" * 40})

    _owner._git(ws, "add", "docs", "knowledge")
    _owner._git(ws, "commit", "-q", "-m", "main baseline for ac5")
    main_sha_before = _owner._git(ws, "rev-parse", "refs/heads/main")
    pointers_before = {p: (ws / p).read_bytes() for p in pointer_rels}
    catalog_before = (ws / _owner.records.CATALOG_PATH).read_bytes()
    return pointer_rels, main_sha_before, pointers_before, catalog_before


def _seed_pending_and_historical_report_observations(_owner, ws):
    _owner._put_bytes(ws, "docs/gdd/scope1.md", "# Scope 1\n\nDirty workspace preview edit.\n")
    pend_op_id = "OP-AC5-PEND"
    pend_intent_rel, pend_marker_rel = _owner.commit._paths(pend_op_id)
    _owner._put_bytes(ws, pend_intent_rel, b'{"truncated_ac5_pending":')
    _owner._put_json(ws, pend_marker_rel, {"operation_id": pend_op_id, "status": "pending"})
    _owner._put_json(ws, _owner.journal.OPERATION_STORE + "/pending.json", {
        "schema_version": _owner.journal.PENDING_SCHEMA,
        "operations": [{"operation_id": pend_op_id, "state": "applying"}],
    })

    # Seed 3A audit report + mvg-recovery epoch bump + reopen revocation + fast zero-dispatch quality-floor violation
    _owner._put_json(ws, "logs/ci/2026-11-26/b-route-source-audit/run-a/attempt-1/report.json", {
        "schema_version": "newrouge.b-route-source-audit.v1",
        "planning_eligible": True, "execution_complete": True, "independent_audit": True,
        "evidence_class": "real_model", "semantic_blockers": [], "formal_adoption": False, "diagnostics": [],
    })
    _owner._put_json(ws, "logs/ci/mvg-recovery/registry.json", {
        "schema_version": "newrouge.mvg-completed-registry.v1",
        "epoch": 1, "entries": [], "revoked": ["tx-revoked-01"],
    })
    _owner._put_json(ws, "logs/ci/mvg-recovery/clears/epoch-0.json", {
        "schema_version": "newrouge.mvg-completed-registry.v1",
        "epoch": 0, "cleared_at": "2026-11-26T00:00:00Z", "reason": "mvg-clear epoch bump",
    })
    _owner._put_json(ws, "logs/ci/mvg-planning/run-epoch-old/run.json", {
        "phase": "generate", "input_stage": "3b", "recovery": {"epoch": 0},
        "planning_runtime": {"profile": "mvg_3b", "prepared_ref": "logs/ci/b-route-planning-input/r0/prepared.json"},
        "capability_selection": {"selected": [{"checkpoint": {"transaction_id": "tx-old"}}], "total": 1, "total_invocations": 1},
        "mvg": {"run_invocation_limit": 4},
        "request_budget": {"limit": 4, "used": 1},
    })
    _owner._put_json(ws, "logs/ci/mvg-planning/run-revoked-01/run.json", {
        "phase": "generate", "input_stage": "3b", "recovery": {"epoch": 1},
        "planning_runtime": {"profile": "mvg_3b", "prepared_ref": "logs/ci/b-route-planning-input/r0/prepared.json"},
        "capability_selection": {"selected": [{"checkpoint": {"transaction_id": "tx-revoked-01"}}], "total": 1, "total_invocations": 1},
        "mvg": {"run_invocation_limit": 4},
        "request_budget": {"limit": 4, "used": 1},
    })
    _owner._put_json(ws, "logs/ci/b-route-reopen/reopen-global.json", {
        "status": "reopened", "reopened": True, "global": True,
        "reason": "Story 2.9 reopen revocation",
    })
    return pend_op_id, pend_intent_rel, pend_marker_rel


def _seed_event_and_metric_observations(_owner, ws):
    events_rel = "logs/ci/2026-11-26/e2e/ac5-events.jsonl"
    ev_rows = [
        {
            "event_id": "ev-ac5-1",
            "operation_id": "OP-AC5",
            "run_id": "run-epoch-old",
            "scope_id": "scope-ac5",
            "flow_id": "FLOW-AC5",
            "stage": "3b",
            "attempt": 1,
            "status": "blocked",
            "observed_active_elapsed_seconds": 0.25,
            "paused_wall_clock_seconds": 12.0,
            "reserved_requests": 4,
            "actual_dispatches": 0,
            "billed_cost": "unknown",
            "diagnostic": _owner._diag(_owner.codec.ReasonCode.INPUT_STALE, _owner.codec.Stage.BUNDLE, "run-epoch-old", "epoch==1", "epoch==0", "logs/ci/mvg-planning/run-epoch-old/run.json"),
        },
        {
            "event_id": "ev-ac5-2",
            "operation_id": "OP-AC5",
            "run_id": "run-revoked-01",
            "scope_id": "scope-ac5",
            "flow_id": "FLOW-AC5",
            "stage": "6",
            "attempt": 1,
            "status": "blocked",
            "observed_active_elapsed_seconds": 0.01,
            "actual_dispatches": 0,
            "quality_floor_violations": ["weakened_acceptance"],
            "diagnostic": _owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.CONTENT, "FLOW-AC5", "preserved acceptance criteria", "weakened_acceptance", "logs/ci/b-route-reopen/reopen-global.json"),
        },
    ]
    _owner._put_bytes(ws, events_rel, "".join(_owner.json.dumps(r, ensure_ascii=True) + "\n" for r in ev_rows))

    # Fast zero-dispatch verdict violating a non-offsettable quality floor (failure_reclassification)
    qf_verdict_rel = "logs/ci/2026-11-26/e2e/ac5-qf-verdict.json"
    _owner._put_json(ws, qf_verdict_rel, {
        "schema_version": "newrouge.b-route-completion-verdict.v1",
        "run_id": "run-fast-qf",
        "flow_id": "FLOW-AC5",
        "status": "passed",
        "active_elapsed_seconds": 0.05,
        "failure_reclassification": True,
        "reclassified_failed_flows": ["FLOW-AC5"],
    })
    return events_rel, qf_verdict_rel


def _collect_operational_consumer_observations(_owner, ws, pend_op_id):
    ch6_probe = _owner.ch6_gate.evaluate_chapter6_gate(ws, 101, consumer="ac5_zero_refresh_gate", lock_mode="none")
    defect_probe = _owner.defect_routing.evaluate_defect_routing(
        ws,
        101,
        defect_input={"summary": "AC-5 local bug probe", "changed_paths": ["Game.Core/Contracts/E2E/Scope1Contract.cs"]},
    )
    rec_probe = _owner.ch6_rec.evaluate_chapter6_recovery(ws, 101, consumer="resume-task", recommendation_only=True)
    recover_blocked_diag: dict[str, _owner.Any] | None = None
    try:
        _owner.commit.recover(ws, operation_id=pend_op_id)
    except _owner.codec.CodecError as err:
        recover_blocked_diag = err.diagnostic.to_dict()
    return ch6_probe, defect_probe, rec_probe, recover_blocked_diag


def _collect_read_model_views(_owner, ws, events_rel, qf_verdict_rel):
    proj_ws = _owner.knowledge_projection.build_b_route_knowledge_projection(ws, mode="workspace_preview")
    proj_att = _owner.knowledge_projection.build_b_route_knowledge_projection(ws, mode="attempt")
    page_ws = _owner.planning_page.inspect_planning_page_state(ws, mode="workspace_preview")
    page_att = _owner.planning_page.inspect_planning_page_state(ws, mode="attempt")
    obs_rep = _owner.observability.build_b_route_observability_report(
        ws,
        events_logs=[events_rel],
        verdict_or_scope_refs=[qf_verdict_rel],
    )

    # Attempt to resume BOTH epoch-invalidated and reopen-revoked runs -> MUST NEVER resurrect!
    resume_epoch = _owner.planning_page.execute_planning_page_action(
        ws, {"action": "3b_mvg", "invocation_mode": "resume", "run_id": "run-epoch-old", "mode": "workspace_preview"}
    )
    resume_epoch_2 = _owner.planning_page.execute_planning_page_action(
        ws, {"action": "3b_mvg", "invocation_mode": "resume", "run_id": "run-epoch-old", "mode": "workspace_preview"}
    )
    resume_revoked = _owner.planning_page.execute_planning_page_action(
        ws, {"action": "3b_mvg", "invocation_mode": "resume", "run_id": "run-revoked-01", "mode": "workspace_preview"}
    )
    return proj_ws, proj_att, page_ws, page_att, obs_rep, resume_epoch, resume_epoch_2, resume_revoked


def _verify_report_inputs_unchanged(
    _owner, ws, pointer_rels, main_sha_before, pointers_before, catalog_before,
):
    main_sha_after = _owner._git(ws, "rev-parse", "refs/heads/main")
    pointers_after = {p: (ws / p).read_bytes() for p in pointer_rels}
    catalog_after = (ws / _owner.records.CATALOG_PATH).read_bytes()
    pointers_unchanged = (
        (pointers_before == pointers_after)
        and (catalog_before == catalog_after)
        and (main_sha_before == main_sha_after)
    )
    return pointers_unchanged


def _verify_consumer_provenance_and_pending_parity(
    _owner, ch6_probe, defect_probe, rec_probe, recover_blocked_diag, proj_ws, proj_att, page_ws,
    page_att, obs_rep, resume_epoch, resume_epoch_2, resume_revoked, pointers_unchanged,
):
    proj_prov = proj_ws.get("provenance") or {}
    page_prov = page_ws.get("provenance") or {}
    proj_diags = proj_ws.get("diagnostics") or []
    page_diags = page_ws.get("diagnostics") or []
    obs_diags = obs_rep.get("diagnostics") or []
    proj_reason_codes = {d.get("reason_code") for d in proj_diags if isinstance(d, dict)}
    page_reason_codes = {d.get("reason_code") for d in page_diags if isinstance(d, dict)}
    obs_reason_codes = {d.get("reason_code") for d in obs_diags if isinstance(d, dict)}
    all_three_six_field_diags_valid = (
        bool(proj_diags)
        and bool(page_diags)
        and bool(obs_diags)
        and all(_owner._is_valid_six_field_diag(d) for d in proj_diags)
        and all(_owner._is_valid_six_field_diag(d) for d in page_diags)
        and all(_owner._is_valid_obs_diag(d) for d in obs_diags)
        and proj_reason_codes == page_reason_codes
        and bool(obs_reason_codes & {_owner.codec.ReasonCode.INPUT_STALE.value, _owner.codec.ReasonCode.CONFLICT.value})
    )
    snapshot_identity_consistent = (
        proj_ws.get("mode") == "workspace_preview"
        and page_ws.get("mode") == "workspace_preview"
        and proj_att.get("mode") == "attempt"
        and page_att.get("mode") == "attempt"
        and page_prov.get("mode") == proj_prov.get("mode")
        and page_prov.get("snapshot_digest") == proj_prov.get("snapshot_digest")
        and bool(proj_ws.get("pending_operations"))
        and proj_ws.get("pending_operations") == page_ws.get("pending_operations")
        and bool(proj_ws.get("chapter6_reopen", {}).get("global"))
        and bool(page_ws.get("chapter6_reopen", {}).get("global"))
        and all_three_six_field_diags_valid
    )
    revoked_never_resurrects = (
        (not resume_epoch.get("ok"))
        and (not resume_epoch_2.get("ok"))
        and (not resume_revoked.get("ok"))
        and all(_owner._is_valid_six_field_diag(d) for d in (resume_epoch.get("diagnostics") or []))
        and all(_owner._is_valid_six_field_diag(d) for d in (resume_revoked.get("diagnostics") or []))
        and resume_epoch.get("reason_code") in (_owner.codec.ReasonCode.INPUT_STALE.value, _owner.codec.ReasonCode.CONFLICT.value)
        and resume_revoked.get("reason_code") == _owner.codec.ReasonCode.CONFLICT.value
    )
    zero_implicit_refresh = (
        (not ch6_probe.get("ok"))
        and (not rec_probe.get("ok"))
        and (defect_probe.get("global_knowledge_refresh") == "forbidden")
        and _owner._is_valid_six_field_diag(recover_blocked_diag)
        and (proj_ws.get("implicit_global_refresh_performed", False) is False)
        and (page_ws.get("implicit_global_refresh_performed", False) is False)
        and (obs_rep.get("implicit_global_refresh_performed", False) is False)
        and pointers_unchanged
    )
    return obs_diags, snapshot_identity_consistent, revoked_never_resurrects, zero_implicit_refresh


def _verify_observability_metric_labels(_owner, obs_rep, obs_diags):
    tc = obs_rep.get("timing_and_cost_summary") or {}
    qf = obs_rep.get("quality_floor") or {}
    metrics_honest_and_non_offsetting = (
        tc.get("billed_cost") == "unknown"
        and (tc.get("billed_cost_verified") is False)
        and isinstance(tc.get("observed_active_elapsed_seconds"), (int, float))
        and tc.get("observed_active_elapsed_seconds", 0.0) > 0.0
        and (not obs_rep.get("ok"))
        and bool(qf.get("violated"))
        and (qf.get("process_metrics_can_offset") is False)
        and bool(qf.get("checks", {}).get("failure_reclassification"))
        and all(_owner._is_valid_obs_diag(d) for d in obs_diags)
    )
    return metrics_honest_and_non_offsetting


def _summarize_reporting_parity(
    _owner, diagnostics, pointers_unchanged, snapshot_identity_consistent, revoked_never_resurrects,
    zero_implicit_refresh, metrics_honest_and_non_offsetting,
):
    checks = {
        "snapshot_identity_and_reopen_consistent_across_surfaces": snapshot_identity_consistent,
        "revoked_epoch_and_reopen_never_resurrect": revoked_never_resurrects,
        "preview_and_attempt_leave_pointers_and_main_byte_identical": pointers_unchanged,
        "zero_implicit_global_knowledge_refresh": zero_implicit_refresh,
        "unknown_vs_measured_separated_and_quality_floor_non_offsetting": metrics_honest_and_non_offsetting,
    }
    all_ok = all(checks.values())
    if not all_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "ac5_surface_parity",
            "all page, knowledge projection, and observability parity checks pass",
            checks,
            None,
        ))
    return {
        "ok": all_ok,
        "status": "passed" if all_ok else "blocked",
        "checks": checks,
        "diagnostics": diagnostics,
    }


def _run_ac5_page_knowledge_observability_parity_matrix(_owner, source_root: Path) -> dict[str, Any]:
    diagnostics: list[dict[str, _owner.Any]] = []
    with _owner._temp_workspace("nr410-ac5-") as ws:
        pointer_rels, main_sha_before, pointers_before, catalog_before = _seed_report_observation_authority(
            _owner, ws, source_root,
        )

        # Introduce dirty workspace edit + pending operation (corrupt commit.json so commit.recover blocks cleanly)
        pend_op_id, pend_intent_rel, pend_marker_rel = _seed_pending_and_historical_report_observations(
            _owner, ws,
        )

        # Events log with measured active/paused elapsed, reserved budget, unknown billed cost,
        # AND a fast zero-dispatch quality-floor violation (weakened_acceptance)!
        events_rel, qf_verdict_rel = _seed_event_and_metric_observations(_owner, ws)

        # Invoke real Ch6 gate, defect_routing, ch6_rec, and commit.recover to prove zero implicit Knowledge refresh/publish!
        ch6_probe, defect_probe, rec_probe, recover_blocked_diag = _collect_operational_consumer_observations(
            _owner, ws, pend_op_id,
        )

        # Invoke all three surfaces (4.6, 4.7, 4.8) in workspace_preview / attempt modes
        proj_ws, proj_att, page_ws, page_att, obs_rep, resume_epoch, resume_epoch_2, resume_revoked = _collect_read_model_views(
            _owner, ws, events_rel, qf_verdict_rel,
        )

        # Verify pointer, catalog.v1.json & refs/heads/main immutability + zero implicit global Knowledge refresh
        pointers_unchanged = _verify_report_inputs_unchanged(
            _owner, ws, pointer_rels, main_sha_before, pointers_before, catalog_before,
        )

        # Verify consistent snapshot identity, pending ops & exact 6-field Diagnostic parity across 4.6, 4.7, and 4.8!
        obs_diags, snapshot_identity_consistent, revoked_never_resurrects, zero_implicit_refresh = _verify_consumer_provenance_and_pending_parity(
            _owner, ch6_probe, defect_probe, rec_probe, recover_blocked_diag, proj_ws, proj_att, page_ws,
            page_att, obs_rep, resume_epoch, resume_epoch_2, resume_revoked, pointers_unchanged,
        )

        # Verify unknown billed_cost vs measured active/paused/reserved separation AND non-offsettable quality floor!
        metrics_honest_and_non_offsetting = _verify_observability_metric_labels(_owner, obs_rep, obs_diags)

    return _summarize_reporting_parity(
        _owner, diagnostics, pointers_unchanged, snapshot_identity_consistent, revoked_never_resurrects,
        zero_implicit_refresh, metrics_honest_and_non_offsetting,
    )
