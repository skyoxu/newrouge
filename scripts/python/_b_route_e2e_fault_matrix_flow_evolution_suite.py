"""Flow evolution suite."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_initial_flow_impact_and_scope(_owner, ws, source_root):
    meta = _owner._seed_flow_ab_git_repo(ws, source_root, flow_b_implemented=False, include_flow_b_in_manifest=False)
    dotnet_bin, godot_bin = _owner._write_protocol_fixture_wrappers(ws)
    flow_a = meta["flow_a"]
    flow_b = meta["flow_b"]
    manifest_rel = meta["manifest_rel"]

    # Step 1 (4.1): Compute transitive impact closure on shared contract
    imp = _owner.impact_closure.compute_impact_closure(
        ws,
        change_roots=[{"kind": "contract", "id": meta["contract_a"]}],
        manifest_paths=[manifest_rel],
    )
    impacted_flows = sorted(
        f["entity_id"] if isinstance(f, dict) else str(f)
        for f in (imp.get("impacted_flows") or [])
    )
    both_ab_impacted = bool(imp.get("ok")) and (flow_a in impacted_flows) and (flow_b in impacted_flows)

    # Step 2 (4.2 Phase 1): Build VerificationScope with ONLY Flow A in scope; Flow B is out_of_scope_future
    sc_p1 = _owner.verification_scope.build_verification_scope(
        ws,
        impact_proof=imp,
        in_scope_flow_ids=[flow_a],
        manifest_paths=[manifest_rel],
    )
    sc_p1_rel = "logs/ci/2026-11-26/e2e/scope-phase1.json"
    _owner._put_json(ws, sc_p1_rel, sc_p1)
    p1_obls = sc_p1.get("obligations") or []
    p1_existing = {fid for o in p1_obls if o.get("tier") == "existing_required" for fid in (o.get("flow_ids") or [])}
    p1_future = {fid for o in p1_obls if o.get("tier") == "out_of_scope_future" for fid in (o.get("flow_ids") or [])}
    p1_buckets_ok = bool(sc_p1.get("ok")) and (flow_a in p1_existing) and (flow_b in p1_future)
    return meta, dotnet_bin, godot_bin, flow_a, flow_b, manifest_rel, imp, both_ab_impacted, sc_p1_rel, p1_obls, p1_buckets_ok


def _verify_initial_flow_launch_failure(_owner, ws, godot_bin, flow_a, manifest_rel, sc_p1_rel):
    rc_launch, _, rcpt_launch = _owner.scope_runner.run_scoped_mvg(
        root=ws,
        out=ws / "logs/ci/mvg-acceptance/ac3-launch-fail-a",
        run_id="ac3-launch-fail-a",
        verification_scope_arg=sc_p1_rel,
        manifest_arg=manifest_rel,
        mode="run",
        snapshot_mode="worktree",
        revision_arg="HEAD",
        base_arg="HEAD",
        godot_bin=godot_bin,
        dotnet_bin=str(ws / "_nonexistent_dotnet_runner.cmd"),
        timeout_sec=30,
        challenge_input=False,
        protocol_fixture=True,
    )
    verdict_launch_a = _owner._evaluate_matrix_completion_verdict(
        ws,
        level="flow",
        flow_id=flow_a,
        manifest_path=manifest_rel,
        verification_scope_path=sc_p1_rel,
        receipt_paths=["logs/ci/mvg-acceptance/ac3-launch-fail-a/coverage-receipt.json"],
    )
    flow_a_launch_failure_blocked = (
        rc_launch != 0
        and (not rcpt_launch.get("automated_scope_passed"))
        and (not rcpt_launch.get("runtime_verified"))
        and (not verdict_launch_a.get("ok"))
    )
    return flow_a_launch_failure_blocked


def _verify_initial_flow_test_failure(
    _owner, ws, dotnet_bin, godot_bin, flow_a, manifest_rel, sc_p1_rel, flow_a_launch_failure_blocked,
):
    old_fail_sel = _owner.os.environ.get("E2E_FIXTURE_FAIL_SELECTOR")
    _owner.os.environ["E2E_FIXTURE_FAIL_SELECTOR"] = "RewardTests"
    try:
        rc_fail, _, rcpt_fail = _owner.scope_runner.run_scoped_mvg(
            root=ws,
            out=ws / "logs/ci/mvg-acceptance/ac3-fail-a",
            run_id="ac3-fail-a",
            verification_scope_arg=sc_p1_rel,
            manifest_arg=manifest_rel,
            mode="run",
            snapshot_mode="worktree",
            revision_arg="HEAD",
            base_arg="HEAD",
            godot_bin=godot_bin,
            dotnet_bin=dotnet_bin,
            timeout_sec=60,
            challenge_input=False,
            protocol_fixture=True,
        )
    finally:
        if old_fail_sel is None:
            _owner.os.environ.pop("E2E_FIXTURE_FAIL_SELECTOR", None)
        else:
            _owner.os.environ["E2E_FIXTURE_FAIL_SELECTOR"] = old_fail_sel

    verdict_fail_a = _owner._evaluate_matrix_completion_verdict(
        ws,
        level="flow",
        flow_id=flow_a,
        manifest_path=manifest_rel,
        verification_scope_path=sc_p1_rel,
        receipt_paths=["logs/ci/mvg-acceptance/ac3-fail-a/coverage-receipt.json"],
    )
    flow_a_failure_blocked = (
        flow_a_launch_failure_blocked
        and rc_fail != 0
        and (not rcpt_fail.get("automated_scope_passed"))
        and (not rcpt_fail.get("runtime_verified"))
        and (not verdict_fail_a.get("ok"))
    )
    return flow_a_failure_blocked


def _verify_initial_flow_repair_and_future_obligation(
    _owner, ws, dotnet_bin, godot_bin, flow_b, manifest_rel, sc_p1_rel, p1_obls,
):
    rc_pass_a, _, rcpt_pass_a = _owner.scope_runner.run_scoped_mvg(
        root=ws,
        out=ws / "logs/ci/mvg-acceptance/ac3-pass-a",
        run_id="ac3-pass-a",
        verification_scope_arg=sc_p1_rel,
        manifest_arg=manifest_rel,
        mode="run",
        snapshot_mode="worktree",
        revision_arg="HEAD",
        base_arg="HEAD",
        godot_bin=godot_bin,
        dotnet_bin=dotnet_bin,
        timeout_sec=60,
        challenge_input=False,
        protocol_fixture=True,
    )
    verdict_p1_b = _owner._evaluate_matrix_completion_verdict(
        ws,
        level="flow",
        flow_id=flow_b,
        manifest_path=manifest_rel,
        verification_scope_path=sc_p1_rel,
        receipt_paths=["logs/ci/mvg-acceptance/ac3-pass-a/coverage-receipt.json"],
    )
    executed_ids_p1 = {t["id"] for t in (rcpt_pass_a.get("executed_tests") or []) if not str(t.get("id") or "").startswith("static-wiring:")}
    declared_ids_p1 = {
        tid
        for o in p1_obls
        if o.get("tier") in ("existing_required", "current_new")
        for tid in (o.get("test_ids") or [])
    }
    future_preserved_in_receipt = any(
        flow_b in (o.get("flow_ids") or [])
        for o in (rcpt_pass_a.get("out_of_scope_future_obligations") or [])
    )
    phase1_b_verdict_future = (
        (not verdict_p1_b.get("ok"))
        and verdict_p1_b.get("verdict_status") == "out_of_scope_future"
        and flow_b in (verdict_p1_b.get("out_of_scope_future_tracked") or [])
    )
    phase1_fixed_ok = (
        rc_pass_a == 0
        and bool(rcpt_pass_a.get("automated_scope_passed"))
        and (rcpt_pass_a.get("runtime_verified") is False)
        and (rcpt_pass_a.get("environment", {}).get("protocol_fixture_only") is True)
        and (rcpt_pass_a.get("environment", {}).get("evidence_authenticity") == "protocol_fixture")
        and bool(executed_ids_p1)
        and (executed_ids_p1 == declared_ids_p1)
        and future_preserved_in_receipt
        and phase1_b_verdict_future
    )
    return phase1_fixed_ok


def _verify_wrong_phase_and_stale_manifest(_owner, ws, meta, flow_a, manifest_rel, sc_p1_rel):
    m_doc = _owner._read_json(ws, manifest_rel)
    m_reclass = _owner.copy.deepcopy(m_doc)
    for fl in m_reclass["flows"]:
        if fl["id"] == flow_a:
            fl["status"] = "planned"
    reclass_rel = "docs/testing/mvg/m1-reclass-bad.json"
    _owner._put_json(ws, reclass_rel, m_reclass)
    sc_reclass = _owner.verification_scope.build_verification_scope(
        ws,
        change_roots=[{"kind": "contract", "id": meta["contract_a"]}],
        in_scope_flow_ids=[flow_a],
        manifest_paths=[reclass_rel],
        cumulative_baseline_manifests=[manifest_rel],
    )
    reclass_rejected = not sc_reclass.get("ok")

    # Anti-evasion 2: Swap an older manifest missing Flow A against the PASSING receipt & scope builder -> REJECTED!
    m_older = _owner.copy.deepcopy(m_doc)
    m_older["flows"] = [fl for fl in m_older["flows"] if fl["id"] != flow_a]
    m_older["coverage"]["required_flow_ids"] = [fid for fid in m_older["coverage"]["required_flow_ids"] if fid != flow_a]
    m_older["tests"] = [t for t in m_older["tests"] if t["id"] not in ("reward-core", "reward-input")]
    older_rel = "docs/testing/mvg/m0-older-missing-a.json"
    _owner._put_json(ws, older_rel, m_older)
    sc_older = _owner.verification_scope.build_verification_scope(
        ws,
        change_roots=[{"kind": "contract", "id": meta["contract_a"]}],
        in_scope_flow_ids=[flow_a],
        manifest_paths=[older_rel],
        cumulative_baseline_manifests=[manifest_rel],
    )
    verdict_older_manifest = _owner._evaluate_matrix_completion_verdict(
        ws,
        level="flow",
        flow_id=flow_a,
        manifest_path=older_rel,
        verification_scope_path=sc_p1_rel,
        receipt_paths=["logs/ci/mvg-acceptance/ac3-pass-a/coverage-receipt.json"],
    )
    older_manifest_rejected = (not sc_older.get("ok")) and (not verdict_older_manifest.get("ok"))
    (ws / reclass_rel).unlink()
    (ws / older_rel).unlink()
    return reclass_rel, reclass_rejected, older_rel, older_manifest_rejected


def _verify_future_flow_moved_to_current(
    _owner, ws, dotnet_bin, godot_bin, flow_a, flow_b, manifest_rel, imp,
):
    sc_p2 = _owner.verification_scope.build_verification_scope(
        ws,
        impact_proof=imp,
        in_scope_flow_ids=[flow_a, flow_b],
        manifest_paths=[manifest_rel],
    )
    sc_p2_rel = "logs/ci/2026-11-26/e2e/scope-phase2.json"
    _owner._put_json(ws, sc_p2_rel, sc_p2)
    p2_obls = sc_p2.get("obligations") or []
    p2_current_new = {fid for o in p2_obls if o.get("tier") == "current_new" for fid in (o.get("flow_ids") or [])}
    p2_future = {fid for o in p2_obls if o.get("tier") == "out_of_scope_future" for fid in (o.get("flow_ids") or [])}
    flow_b_moved_to_current_new = bool(sc_p2.get("ok")) and (flow_b in p2_current_new) and (flow_b not in p2_future)

    rc_p2, _, rcpt_p2 = _owner.scope_runner.run_scoped_mvg(
        root=ws,
        out=ws / "logs/ci/mvg-acceptance/ac3-phase2-b-unready",
        run_id="ac3-phase2-b-unready",
        verification_scope_arg=sc_p2_rel,
        manifest_arg=manifest_rel,
        mode="run",
        snapshot_mode="worktree",
        revision_arg="HEAD",
        base_arg="HEAD",
        godot_bin=godot_bin,
        dotnet_bin=dotnet_bin,
        timeout_sec=60,
        challenge_input=False,
        protocol_fixture=True,
    )
    verdict_p2_b = _owner._evaluate_matrix_completion_verdict(
        ws,
        level="flow",
        flow_id=flow_b,
        manifest_path=manifest_rel,
        verification_scope_path=sc_p2_rel,
        receipt_paths=["logs/ci/mvg-acceptance/ac3-phase2-b-unready/coverage-receipt.json"],
    )
    p2_not_run = rcpt_p2.get("not_run") or []
    p2_b_in_not_run_or_missing = any(
        flow_b in (item.get("flow_ids") or []) or flow_b in str(item.get("obligation_id") or "") or flow_b in str(item.get("id") or "")
        for item in p2_not_run
        if isinstance(item, dict)
    ) or bool((verdict_p2_b.get("missing_flow_obligations") or {}).get("missing_implementations"))
    phase2_b_blocked_until_implemented = (
        flow_b_moved_to_current_new
        and (rc_p2 != 0)
        and (rcpt_p2.get("scope_id") == sc_p2.get("scope_id"))
        and (not rcpt_p2.get("automated_scope_passed"))
        and (not rcpt_p2.get("runtime_verified"))
        and p2_b_in_not_run_or_missing
        and (not verdict_p2_b.get("ok"))
    )
    return flow_b_moved_to_current_new, phase2_b_blocked_until_implemented


def _summarize_flow_evolution(
    _owner, diagnostics, both_ab_impacted, p1_buckets_ok, flow_a_launch_failure_blocked,
    flow_a_failure_blocked, phase1_fixed_ok, reclass_rejected, older_manifest_rejected,
    flow_b_moved_to_current_new, phase2_b_blocked_until_implemented,
):
    checks = {
        "both_flow_a_and_flow_b_impacted": both_ab_impacted,
        "phase1_buckets_existing_a_and_future_b": p1_buckets_ok,
        "phase1_flow_a_launch_failure_blocked": flow_a_launch_failure_blocked,
        "phase1_flow_a_failure_blocks_runner_and_verdict": flow_a_failure_blocked,
        "failed_flow_reclassification_to_planned_rejected": reclass_rejected,
        "older_manifest_hiding_flow_a_rejected": older_manifest_rejected,
        "phase1_flow_a_fixed_passes_protocol_while_b_stays_future": phase1_fixed_ok,
        "phase2_flow_b_moves_to_current_new": flow_b_moved_to_current_new,
        "phase2_incomplete_flow_b_blocks_completion": phase2_b_blocked_until_implemented,
    }
    all_ok = all(checks.values())
    if not all_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "ac3_flow_ab_evolution",
            "all Phase 1 and Phase 2 Flow A/B evolution checks pass",
            checks,
            None,
        ))
    return {
        "ok": all_ok,
        "status": "passed" if all_ok else "blocked",
        "checks": checks,
        "diagnostics": diagnostics,
    }


def _run_ac3_shared_change_flow_ab_evolution_matrix(_owner, source_root: Path) -> dict[str, Any]:
    diagnostics: list[dict[str, _owner.Any]] = []
    with _owner._temp_workspace("nr410-ac3-") as ws:
        meta, dotnet_bin, godot_bin, flow_a, flow_b, manifest_rel, imp, both_ab_impacted, sc_p1_rel, p1_obls, p1_buckets_ok = _read_initial_flow_impact_and_scope(
            _owner, ws, source_root,
        )

        # Step 3a (4.3 + 4.5 Phase 1 - Flow A RUNNER LAUNCH FAILURE before test execution):
        flow_a_launch_failure_blocked = _verify_initial_flow_launch_failure(
            _owner, ws, godot_bin, flow_a, manifest_rel, sc_p1_rel,
        )

        # Step 3b (4.3 + 4.5 Phase 1 - Flow A TEST FAILURE):
        flow_a_failure_blocked = _verify_initial_flow_test_failure(
            _owner, ws, dotnet_bin, godot_bin, flow_a, manifest_rel, sc_p1_rel,
            flow_a_launch_failure_blocked,
        )

        # Step 4 (Phase 1 - Flow A FIXED while Flow B stays out_of_scope_future):
        phase1_fixed_ok = _verify_initial_flow_repair_and_future_obligation(
            _owner, ws, dotnet_bin, godot_bin, flow_b, manifest_rel, sc_p1_rel, p1_obls,
        )

        # Anti-evasion 1: Reclassify failing Flow A to "planned" -> REJECTED!
        reclass_rel, reclass_rejected, older_rel, older_manifest_rejected = _verify_wrong_phase_and_stale_manifest(
            _owner, ws, meta, flow_a, manifest_rel, sc_p1_rel,
        )

        # Step 5 (Phase 2 - Flow B moved into current delivery boundary while still incomplete/untested):
        flow_b_moved_to_current_new, phase2_b_blocked_until_implemented = _verify_future_flow_moved_to_current(
            _owner, ws, dotnet_bin, godot_bin, flow_a, flow_b, manifest_rel, imp,
        )

    return _summarize_flow_evolution(
        _owner, diagnostics, both_ab_impacted, p1_buckets_ok, flow_a_launch_failure_blocked,
        flow_a_failure_blocked, phase1_fixed_ok, reclass_rejected, older_manifest_rejected,
        flow_b_moved_to_current_new, phase2_b_blocked_until_implemented,
    )
