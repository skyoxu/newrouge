"""Shared scope suite."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_shared_scope_initial_readiness(_owner, ac2_tmp, source_root):
    ws = ac2_tmp / "ws_main"
    ws.mkdir(parents=True, exist_ok=True)
    seeded = _owner._seed_shared_scope_repo(ws, source_root)
    # Reconcile real Chapter 5 readiness for BOTH Task 101 and Task 301 BEFORE any drift or Scope 2 join!
    rec_101_init = _owner._reconcile_ac2_task_readiness(
        ws, 101, "REQ-S1", "Game.Core/Contracts/E2E/Scope1Contract.cs", "Game.Core.Tests/E2E/Scope1Tests.cs"
    )
    rec_301_init = _owner._reconcile_ac2_task_readiness(
        ws, 301, "REQ-S3", "Game.Core/Contracts/E2E/Scope3Contract.cs", "Game.Core.Tests/E2E/Scope3Tests.cs"
    )
    origin_101_before = _owner._resolve_matrix_task_origin(ws, 101)
    iset_101_before = _owner._resolve_matrix_input_set(ws, task_id=101)
    origin_301_before = _owner._resolve_matrix_task_origin(ws, 301)
    iset_301_before = _owner._resolve_matrix_input_set(ws, task_id=301)
    gate_101_before = _owner.ch6_gate.evaluate_chapter6_gate(ws, 101, consumer="ac2_before_101", lock_mode="none")
    gate_301_before = _owner.ch6_gate.evaluate_chapter6_gate(ws, 301, consumer="ac2_before_301", lock_mode="none")
    initial_readiness_ok = (
        bool(rec_101_init.get("ok"))
        and bool(rec_301_init.get("ok"))
        and (gate_101_before.get("ok") is True)
        and (gate_301_before.get("ok") is True)
    )
    return ws, seeded, origin_101_before, iset_101_before, origin_301_before, iset_301_before, initial_readiness_ok


def _start_shared_scope_parallel_checks(_owner, ac2_tmp, ws, source_root):
    ws_drift = ac2_tmp / "ws_drift"
    _owner.shutil.copytree(ws, ws_drift)
    ws_io = ac2_tmp / "ws_io"
    ws_io.mkdir(parents=True, exist_ok=True)
    ac2_handles = _owner._start_parallel_workers(
        ac2_tmp,
        {
            "drift": ("ac2_drift", [str(ws_drift)]),
            "intowner": ("ac2_intowner", [str(ws_io), str(source_root)]),
        },
    )
    return ac2_handles


def _join_shared_task_scope(_owner, ws, seeded):
    p2_rel, p2_raw, p2_ref = seeded["build_plan"]("plan-s2", None, "REQ-S2", seeded["src2"], nonflow=True)
    b2_rel, b2_raw, b2_ref = seeded["build_binding"]("plan-s2", p2_ref, 101, "NG-0101", "REQ-S2", None, nonflow=True)
    origins_doc = _owner._read_json(ws, _owner.task_resolver.ORIGINS_PATH)
    src2 = seeded["src2"]
    for row in origins_doc["tasks"]:
        if int(row["task_id"]) == 101:
            row["source_refs"].append(_owner._owned_ref("authority", src2["gdd_rel"], [(src2["gdd_rel"], src2["gdd_raw"])]))
            row["plan_refs"].append(p2_ref)
            row["binding_refs"].append(b2_ref)
    origins_raw = _owner._put_json(ws, _owner.task_resolver.ORIGINS_PATH, origins_doc)
    origins_dg = _owner.codec.raw_digest(origins_raw)
    c1_rel = "docs/planning/b-route/commits/OP-S1.json"
    c1_doc = _owner._read_json(ws, c1_rel)
    for tgt in c1_doc["targets"]:
        if tgt["path"] == _owner.task_resolver.ORIGINS_PATH:
            tgt["after_digest"] = origins_dg
            tgt["projection_digest"] = origins_dg
    c1_raw = _owner._put_json(ws, c1_rel, c1_doc)
    c1_ref = _owner._typed_ref(c1_rel, "newrouge.b-route-commit.v1", "OP-S1", 1, c1_raw)
    c2_ref = seeded["write_commit"]("OP-S2", "scope-s2", p2_rel, p2_raw, p2_ref, b2_rel, b2_raw, b2_ref, seeded["src2"])

    cat = _owner._read_json(ws, _owner.records.CATALOG_PATH)
    cat["revision"] = 2
    cat["origins_ref"] = _owner._typed_ref(_owner.task_resolver.ORIGINS_PATH, "newrouge.b-route-origins.v1", "task-origins", 1, origins_raw)
    for sh in cat["scope_heads"]:
        if sh["scope_id"] == "scope-s1":
            sh["receipt_ref"] = c1_ref
    cat["scope_heads"].append({"scope_id": "scope-s2", "plan_refs": [p2_ref], "binding_refs": [b2_ref], "receipt_ref": c2_ref})
    for trow in cat["task_index"]:
        if int(trow["task_id"]) == 101:
            trow["plan_refs"].append(p2_ref)
            trow["binding_refs"].append(b2_ref)
    _owner._put_json(ws, _owner.records.CATALOG_PATH, cat)
    return c1_rel, cat


def _verify_joined_scope_parity(
    _owner, ws, origin_101_before, iset_101_before, origin_301_before, iset_301_before,
    initial_readiness_ok,
):
    origin_101_after = _owner._resolve_matrix_task_origin(ws, 101)
    iset_101_after = _owner._resolve_matrix_input_set(ws, task_id=101)
    committed_after_join = _owner.commit.read_committed(ws)
    parity_101_after = _owner.parity.evaluate_entrypoint_parity(ws, task_id=101)
    proj_101_after = _owner.knowledge_projection.build_b_route_knowledge_projection(ws, mode="workspace_preview", task_id="101")

    # Unrelated Scope 3 (Task 301) MUST remain unaffected and still admitted (ok=True)!
    origin_301_after = _owner._resolve_matrix_task_origin(ws, 301)
    iset_301_after = _owner._resolve_matrix_input_set(ws, task_id=301)
    gate_301_after = _owner.ch6_gate.evaluate_chapter6_gate(ws, 301, consumer="ac2_after_301", lock_mode="none")

    plans_101_after = sorted(r["entity_id"] for r in (origin_101_after.get("plan_refs") or []))
    digest_expanded = (
        initial_readiness_ok
        and origin_101_before.get("ok")
        and origin_101_after.get("ok")
        and origin_101_before.get("applicable_set_digest") != origin_101_after.get("applicable_set_digest")
        and plans_101_after == ["plan-s1", "plan-s2"]
        and iset_101_before.get("input_set_digest") != iset_101_after.get("input_set_digest")
    )
    ep_map = parity_101_after.get("entrypoints") or {}
    all_entrypoints_consistent = (
        bool(committed_after_join.get("formal_adoption"))
        and bool(parity_101_after.get("parity_ok"))
        and (parity_101_after.get("admitted") is False)
        and parity_101_after.get("public_reason_code") in (_owner.codec.ReasonCode.INPUT_STALE.value, _owner.codec.ReasonCode.DIGEST_MISMATCH.value)
        and set(ep_map.keys()) == {"cli", "direct", "resume", "route", "page"}
        and all(ep_map[k].get("admitted") is False for k in ("cli", "direct", "resume", "route", "page"))
        and parity_101_after.get("applicable_set_digest") == origin_101_after.get("applicable_set_digest")
        and bool(proj_101_after.get("layers", {}).get("tasks"))
    )
    unrelated_scope3_unaffected = (
        origin_301_after.get("ok")
        and origin_301_after.get("applicable_set_digest") == origin_301_before.get("applicable_set_digest")
        and iset_301_after.get("ok")
        and iset_301_after.get("input_set_digest") == iset_301_before.get("input_set_digest")
        and (gate_301_after.get("ok") is True)
    )
    return origin_101_after, plans_101_after, digest_expanded, all_entrypoints_consistent, unrelated_scope3_unaffected


def _prove_legacy_pending_isolation(_owner, ws):
    legacy_dir = ws / "logs/ci/capability-planning/old-legacy"
    legacy_dir.mkdir(parents=True, exist_ok=True)
    cap_rel = "docs/planning/semantic-topology/capabilities.v1.json"
    cap_payload = {"schema_version": "newrouge.semantic-topology.capabilities.v1", "capabilities": []}
    cap_sha = _owner.codec.raw_digest(_owner._encoded_json(cap_payload))
    _owner._put_json(ws, "logs/ci/capability-planning/old-legacy/run.json", {
        "schema_version": "newrouge.capability-planning-run.v1",
        "run_id": "old-legacy", "phase": "prepared", "applied": False,
    })
    legacy_journal_path = legacy_dir / "apply-journal.json"
    _owner.journal.create_journal(
        ws,
        legacy_journal_path,
        {ws / cap_rel: cap_payload},
        {},
        {"status": "applied", "run_id": "old-legacy", "capabilities_sha256": cap_sha},
    )
    _owner._put_json(ws, _owner.op_scope.CAP_PENDING, {
        "run_id": "old-legacy",
        "journal_path": "logs/ci/capability-planning/old-legacy/apply-journal.json",
    })
    legacy_routes = _owner.op_scope.legacy_recovery_routes(ws)
    union_guard_blocked = _owner.parity.verify_shared_task_union_scope_and_pending_guard(ws, task_id=101)
    legacy_pending_ok = (
        bool(legacy_routes)
        and legacy_routes[0].get("owner_api") == "plan_capabilities.apply"
        and bool(legacy_routes[0].get("requires_original_confirmation"))
        and (not union_guard_blocked.get("ok"))
        and bool(union_guard_blocked.get("diagnostics"))
        and all(_owner._is_valid_six_field_diag(d) for d in union_guard_blocked["diagnostics"])
        and bool(union_guard_blocked["diagnostics"][0].get("resume_ref"))
    )
    return cap_rel, cap_sha, legacy_journal_path, legacy_pending_ok


def _verify_pending_legacy_completion(_owner, ws, cap_rel, cap_sha, legacy_journal_path):
    resumed_legacy = _owner.journal.resume_journal(
        ws,
        legacy_journal_path,
        lambda target_path, payload: _owner._put_json(ws, target_path.relative_to(ws).as_posix(), payload),
    )
    resumed_jdoc = _owner._read_json(ws, "logs/ci/capability-planning/old-legacy/apply-journal.json")
    _owner._put_json(ws, "logs/ci/capability-planning/old-legacy/apply-summary.json", {
        "run_id": "old-legacy",
        "status": "applied",
        "capabilities_sha256": cap_sha,
    })
    _owner._put_json(ws, "logs/ci/capability-planning/old-legacy/run.json", {
        "schema_version": "newrouge.capability-planning-run.v1",
        "run_id": "old-legacy",
        "phase": "applied",
        "applied": True,
        "applied_capabilities_sha256": cap_sha,
    })
    if resumed_jdoc.get("status") == "complete" and (ws / _owner.op_scope.CAP_PENDING).is_file():
        (ws / _owner.op_scope.CAP_PENDING).unlink()
    b_intact_after_legacy_clear = (
        resumed_legacy.get("status") == "applied"
        and resumed_jdoc.get("status") == "complete"
        and legacy_journal_path.is_file()
        and (ws / cap_rel).is_file()
        and _owner.op_scope.legacy_recovery_routes(ws) == []
        and bool(_owner._resolve_matrix_task_origin(ws, 101).get("ok"))
        and (_owner.ch6_gate.evaluate_chapter6_gate(ws, 301, consumer="ac2_post_legacy_301", lock_mode="none").get("ok") is True)
    )
    return b_intact_after_legacy_clear


def _verify_read_failures_and_fake_na(_owner, ws, c1_rel):
    anti_bypass: dict[str, bool] = {}

    # 1) Delete task-origins.v1.json -> NEVER downgrades to legacy A!
    origins_backup = (ws / _owner.task_resolver.ORIGINS_PATH).read_bytes()
    (ws / _owner.task_resolver.ORIGINS_PATH).unlink()
    res_no_origins = _owner._resolve_matrix_task_origin(ws, 101)
    anti_bypass["delete_origins_blocked_never_legacy_a"] = (not res_no_origins.get("ok")) and res_no_origins.get("route") == "blocked"
    (ws / _owner.task_resolver.ORIGINS_PATH).write_bytes(origins_backup)

    # 2) Delete manifest -> Chapter 6 gate & InputSet block!
    mvg_backup = (ws / "docs/testing/mvg/e2e-shared.json").read_bytes()
    (ws / "docs/testing/mvg/e2e-shared.json").unlink()
    res_no_mvg = _owner._resolve_matrix_input_set(ws, task_id=101)
    anti_bypass["delete_manifest_blocked"] = not res_no_mvg.get("ok")
    (ws / "docs/testing/mvg/e2e-shared.json").write_bytes(mvg_backup)

    # 3) Delete commit receipt trace -> NEVER downgrades to legacy A!
    c1_backup = (ws / c1_rel).read_bytes()
    (ws / c1_rel).unlink()
    res_no_trace = _owner._resolve_matrix_task_origin(ws, 101)
    anti_bypass["delete_commit_trace_blocked_never_legacy_a"] = (not res_no_trace.get("ok")) and res_no_trace.get("route") == "blocked"
    (ws / c1_rel).write_bytes(c1_backup)

    # 4) Inject fake N/A acceptance label -> NEVER exempts or passes!
    back_backup = (ws / ".taskmaster/tasks/tasks_back.json").read_bytes()
    back_rows = _owner._read_json(ws, ".taskmaster/tasks/tasks_back.json")
    back_rows[0]["labels"] = ["mvg:n/a", "N/A"]
    _owner._put_json(ws, ".taskmaster/tasks/tasks_back.json", back_rows)
    res_fake_na = _owner._resolve_matrix_task_origin(ws, 101)
    gate_fake_na = _owner.ch6_gate.evaluate_chapter6_gate(ws, 101, consumer="ac2_fake_na_probe", lock_mode="none")
    anti_bypass["fake_na_never_bypasses"] = (
        (not gate_fake_na.get("ok"))
        and res_fake_na.get("route") != "A"
        and bool(res_fake_na.get("non_flow_summary", {}).get("detected_non_authoritative_labels"))
        and (not res_fake_na.get("non_flow_summary", {}).get("free_label_exemption_allowed"))
    )
    (ws / ".taskmaster/tasks/tasks_back.json").write_bytes(back_backup)
    return anti_bypass, back_backup


def _verify_unrelated_claims_and_nonflow(_owner, ws, anti_bypass):
    pend_op_id = "OP-DEL-PENDING-PROBE"
    pend_intent_rel, pend_marker_rel = _owner.commit._paths(pend_op_id)
    pend_index_rel = _owner.journal.OPERATION_STORE + "/pending.json"
    _owner._put_json(ws, pend_intent_rel, {
        "schema_version": "newrouge.b-route-commit-intent.v1",
        "operation_id": pend_op_id,
        "status": "pending",
    })
    _owner._put_json(ws, pend_marker_rel, {"operation_id": pend_op_id, "status": "pending"})
    _owner._put_json(ws, pend_index_rel, {
        "schema_version": _owner.journal.PENDING_SCHEMA,
        "operations": [{"operation_id": pend_op_id, "state": "applying"}],
    })
    (ws / pend_marker_rel).unlink()
    read_after_del_pend_blocked = False
    try:
        _owner.commit.read_committed(ws)
    except _owner.codec.CodecError as err:
        read_after_del_pend_blocked = _owner._is_valid_six_field_diag(err.diagnostic.to_dict())
    gate_after_del_pend = _owner.ch6_gate.evaluate_chapter6_gate(ws, 301, consumer="ac2_del_pending_probe", lock_mode="none")
    anti_bypass["delete_pending_marker_never_bypasses"] = (
        read_after_del_pend_blocked and (gate_after_del_pend.get("ok") is False)
    )
    _owner._rmtree_readonly_safe(ws / _owner.journal.OPERATION_STORE)

    # Positive & negative: Legal non-Flow other_verification
    nf_pos = _owner._resolve_matrix_task_origin(ws, 401)
    nf_pos_ok = bool(nf_pos.get("ok")) and nf_pos.get("route") == "B" and nf_pos["non_flow_summary"]["dispositions_by_kind"]["other_verification"] >= 1
    # Negative: delete other_verification_refs file -> InputSet blocks!
    ov_path = ws / "docs/testing/nonflow-static-rule.md"
    ov_backup = ov_path.read_bytes()
    ov_path.unlink()
    nf_neg = _owner._resolve_matrix_input_set(ws, task_id=401)
    nf_neg_blocked = not nf_neg.get("ok")
    ov_path.write_bytes(ov_backup)
    return nf_pos_ok, ov_path, ov_backup, nf_neg_blocked


def _summarize_shared_scope_drift(
    _owner, diagnostics, origin_101_before, initial_readiness_ok, origin_101_after, plans_101_after,
    digest_expanded, all_entrypoints_consistent, unrelated_scope3_unaffected, legacy_pending_ok,
    b_intact_after_legacy_clear, anti_bypass, nf_pos_ok, nf_neg_blocked, source_drift_isolated, io_check,
):
    checks = {
        "initial_readiness_tasks_101_and_301_ok": initial_readiness_ok,
        "applicable_set_digest_expanded": digest_expanded,
        "all_entrypoints_consistent_block": all_entrypoints_consistent,
        "unrelated_scope3_unaffected": unrelated_scope3_unaffected,
        "source_drift_isolated_to_affected_scope": source_drift_isolated,
        "legacy_pending_blocked_and_original_contract_preserved": legacy_pending_ok and b_intact_after_legacy_clear,
        "anti_bypass": anti_bypass,
        "non_flow_positive_ok": nf_pos_ok and io_check["nonflow_verdict_pos_ok"],
        "non_flow_negative_blocked": nf_neg_blocked and io_check["nonflow_verdict_neg_blocked"],
        "integration_owner_positive_non_self_locking": io_check["integration_owner_pos_ok"],
        "integration_owner_negative_blocked": io_check["integration_owner_neg_blocked"],
    }
    all_ok = (
        initial_readiness_ok
        and digest_expanded
        and all_entrypoints_consistent
        and unrelated_scope3_unaffected
        and source_drift_isolated
        and legacy_pending_ok
        and b_intact_after_legacy_clear
        and all(anti_bypass.values())
        and nf_pos_ok
        and nf_neg_blocked
        and io_check["nonflow_verdict_pos_ok"]
        and io_check["nonflow_verdict_neg_blocked"]
        and io_check["integration_owner_pos_ok"]
        and io_check["integration_owner_neg_blocked"]
    )
    if not all_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "ac2_shared_scope",
            "all shared-task multi-scope, drift, legacy pending, anti-bypass, and non-flow/integration-owner checks pass",
            checks,
            None,
        ))
    return {
        "ok": all_ok,
        "status": "passed" if all_ok else "blocked",
        "applicable_set_digest_before": origin_101_before.get("applicable_set_digest"),
        "applicable_set_digest_after": origin_101_after.get("applicable_set_digest"),
        "plans_for_shared_task_after": plans_101_after,
        "checks": checks,
        "diagnostics": diagnostics,
    }


def _run_ac2_shared_task_and_scope_drift_matrix(_owner, source_root: Path) -> dict[str, Any]:
    diagnostics: list[dict[str, _owner.Any]] = []
    with _owner._temp_workspace("nr410-ac2-") as ac2_tmp:
        ws, seeded, origin_101_before, iset_101_before, origin_301_before, iset_301_before, initial_readiness_ok = _read_shared_scope_initial_readiness(
            _owner, ac2_tmp, source_root,
        )

        # Snapshot reconciled workspace for parallel drift parity worker + parallel integration-owner worker!
        ac2_handles = _start_shared_scope_parallel_checks(_owner, ac2_tmp, ws, source_root)
        try:
            # Now adopt Scope 2 (plan-s2) that ALSO maps to shared Task 101!
            c1_rel, cat = _join_shared_task_scope(_owner, ws, seeded)

            # Evaluate real 5-entrypoint parity + committed reader + Knowledge projection after Scope 2 joins Task 101
            origin_101_after, plans_101_after, digest_expanded, all_entrypoints_consistent, unrelated_scope3_unaffected = _verify_joined_scope_parity(
                _owner, ws, origin_101_before, iset_101_before, origin_301_before, iset_301_before,
                initial_readiness_ok,
            )

            # Inject unknown legacy pending journal -> blocks with resume_ref, recovers via real journal.resume_journal
            # following the exact plan_capabilities.apply completion contract (keeping apply-journal.json intact!).
            cap_rel, cap_sha, legacy_journal_path, legacy_pending_ok = _prove_legacy_pending_isolation(
                _owner, ws,
            )
            # Recover legacy pending through real journal.resume_journal + original apply completion records
            b_intact_after_legacy_clear = _verify_pending_legacy_completion(
                _owner, ws, cap_rel, cap_sha, legacy_journal_path,
            )

            # Anti-bypass negative controls: delete origins / delete manifest / delete commit trace / fake N/A / delete .pending
            anti_bypass, back_backup = _verify_read_failures_and_fake_na(_owner, ws, c1_rel)

            # 5) Delete a .pending sync/commit marker on an incomplete operation -> NEVER grants unverified pass!
            nf_pos_ok, ov_path, ov_backup, nf_neg_blocked = _verify_unrelated_claims_and_nonflow(
                _owner, ws, anti_bypass,
            )

            ac2_sub = _owner._collect_parallel_workers(ac2_handles, timeout_sec=180.0)
        finally:
            _owner._cleanup_parallel_workers(ac2_handles)

        source_drift_isolated = bool(ac2_sub["drift"].get("ok"))
        io_check = ac2_sub["intowner"]

    return _summarize_shared_scope_drift(
        _owner, diagnostics, origin_101_before, initial_readiness_ok, origin_101_after, plans_101_after,
        digest_expanded, all_entrypoints_consistent, unrelated_scope3_unaffected, legacy_pending_ok,
        b_intact_after_legacy_clear, anti_bypass, nf_pos_ok, nf_neg_blocked, source_drift_isolated,
        io_check,
    )
