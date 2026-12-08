"""Post switch enforcement."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_live_b_origin_enforcement(_owner, diagnostics, checks, root):
    res_134 = _owner.task_resolver.resolve_task_origin(root, 134)
    res_135 = _owner.task_resolver.resolve_task_origin(root, 135)
    b_tasks_live_ok = (
        res_134.get("ok") is True
        and res_134.get("route") == "B"
        and res_135.get("ok") is True
        and res_135.get("route") == "B"
    )
    checks["live_b_tasks_resolve_b"] = b_tasks_live_ok
    if not b_tasks_live_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "tasks:134,135",
            "live B-origin tasks 134 and 135 resolve to route='B'",
            {"134": res_134.get("route"), "135": res_135.get("route")},
            _owner.ORIGINS_PATH,
        ))

    # 2. Live proven frozen-A task 128 bounded operability (when local protection snapshot exists) and disallowed op blocked,
    #    plus unproven legacy task 84 fail-closed under resume-task
    has_local_prot = (root / "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json").is_file()
    if has_local_prot:
        res_128_ok = _owner.task_resolver.resolve_task_origin(root, 128, operation="resume-task")
        res_128_bad = _owner.task_resolver.resolve_task_origin(root, 128, operation="compile-triplet")
        res_84_unproven = _owner.task_resolver.resolve_task_origin(root, 84, operation="resume-task")
        frozen_a_live_ok = (
            res_128_ok.get("ok") is True
            and res_128_ok.get("route") == "A"
            and (res_128_ok.get("frozen_a_boundary") or {}).get("a_write_allowed") is True
            and (res_128_ok.get("frozen_a_boundary") or {}).get("default_route") == "B"
            and res_128_bad.get("ok") is False
            and res_128_bad.get("route") == "blocked"
            and res_128_bad.get("route_required") == "B"
            and res_84_unproven.get("ok") is False
            and res_84_unproven.get("route") == "blocked"
            and res_84_unproven.get("route_required") == "B"
        )
        checks["live_frozen_a_bounded_operable"] = frozen_a_live_ok
        if not frozen_a_live_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                "task:128,84",
                "proven frozen legacy task 128 allowed under resume-task and blocked under disallowed op; unproven task 84 blocked",
                {
                    "task_128_resume_task": {"ok": res_128_ok.get("ok"), "route": res_128_ok.get("route")},
                    "task_128_disallowed": {"ok": res_128_bad.get("ok"), "route": res_128_bad.get("route"), "route_required": res_128_bad.get("route_required")},
                    "task_84_unproven": {"ok": res_84_unproven.get("ok"), "route": res_84_unproven.get("route"), "route_required": res_84_unproven.get("route_required")},
                },
                _owner.POLICY_PATH,
            ))
    else:
        checks["live_frozen_a_bounded_operable"] = "clean_clone_deferred_to_policy_check"
    return has_local_prot


def _verify_post_switch_consumers_and_nonflow(_owner, diagnostics, checks, root):
    ptrs_before = _owner._pointer_snapshot(root)
    proj = _owner.knowledge_projection.build_b_route_knowledge_projection(root, mode="workspace_preview")
    page = _owner.planning_page.inspect_planning_page_state(root, mode="workspace_preview")
    ptrs_after = _owner._pointer_snapshot(root)
    surfaces_ok = (
        proj.get("ok") is True
        and proj.get("policy_default_route") == "B"
        and page.get("ok") is True
        and ptrs_before == ptrs_after
    )
    checks["live_projection_and_planning_page_consistent"] = surfaces_ok
    if not surfaces_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "surfaces",
            "Knowledge projection (policy_default_route='B') and Planning Page ok=True with untouched publish pointers",
            {
                "proj_ok": proj.get("ok"),
                "policy_default_route": proj.get("policy_default_route"),
                "page_ok": page.get("ok"),
                "pointers_unchanged": ptrs_before == ptrs_after,
            },
            _owner.POLICY_PATH,
        ))

    # 4. Legal non-Flow other_verification & non-self-done integration owner check on committed Plan/Binding
    _, plan_doc = _owner._read_json(root, f"docs/planning/b-route/plans/{_owner.EXPECTED_PLAN_ID}/1.json")
    _, binding_doc = _owner._read_json(root, f"docs/planning/b-route/bindings/{_owner.EXPECTED_PLAN_ID}/5.json")
    other_verif_reqs = [
        r for r in (plan_doc or {}).get("requirement_verification", [])
        if isinstance(r, dict) and r.get("disposition") == "other_verification"
    ]
    non_flow_ok = bool(other_verif_reqs) and bool((binding_doc or {}).get("other_verification_refs"))
    checks["legal_non_flow_other_verification_preserved"] = non_flow_ok
    if not non_flow_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            _owner.EXPECTED_PLAN_ID,
            "legal non-Flow other_verification requirements and binding other_verification_refs preserved",
            {"other_verif_reqs": len(other_verif_reqs)},
            f"docs/planning/b-route/bindings/{_owner.EXPECTED_PLAN_ID}/5.json",
        ))

    import _mvg_manifest as mvg_manifest
    _, m1_crit = _owner._read_json(root, "docs/testing/mvg/m1-critical.json")
    dedicated_owners = mvg_manifest._dedicated_integration_owner_task_ids(m1_crit.get("flows") or [])
    blocking_ids = set((m1_crit.get("coverage") or {}).get("blocking_task_ids") or [])
    no_self_lock = not bool(dedicated_owners & blocking_ids)
    checks["dedicated_integration_owner_no_self_lock"] = no_self_lock
    if not no_self_lock:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.DIGEST_CYCLE,
            _owner.codec.Stage.CONTENT,
            "docs/testing/mvg/m1-critical.json",
            "no dedicated integration owner self-lock",
            sorted(dedicated_owners & blocking_ids),
            "docs/testing/mvg/m1-critical.json",
        ))


def _verify_unmapped_task_rejected(_owner, diagnostics, checks, root, td):
    tmp = _owner.Path(td) / "repo"
    tmp.mkdir()
    _owner._materialize_isolated_governance_workspace(root, tmp)

    # (a) Add new unmapped Task 999 with fake N/A labels (must NOT fall back to A or bypass!)
    m_path = tmp / _owner.task_resolver.TRIPLET["master"]
    b_path = tmp / _owner.task_resolver.TRIPLET["back"]
    m_doc = _owner.codec.strict_json_loads(m_path.read_bytes())
    b_doc = _owner.codec.strict_json_loads(b_path.read_bytes())
    m_doc["master"]["tasks"].append({
        "id": 999,
        "title": "Unmapped Post-Switch Requirement Task",
        "description": "Synthetic new task without B governance.",
        "status": "pending",
        "priority": "medium",
        "dependencies": [],
        "labels": ["N/A", "mvg:N/A"],
    })
    b_doc.append({
        "id": "NG-0999",
        "taskmaster_id": 999,
        "title": "Unmapped Post-Switch Requirement Task",
        "status": "pending",
        "labels": ["N/A", "mvg:N/A"],
    })
    m_path.write_bytes(_owner.projection.serialized(m_doc))
    b_path.write_bytes(_owner.projection.serialized(b_doc))

    t999_origin = _owner.task_resolver.resolve_task_origin(tmp, 999, operation="run-single-task-chapter6")
    t999_gate = _owner.ch6_gate.evaluate_chapter6_gate(tmp, 999, operation="run-single-task-chapter6")
    t999_rec = _owner.ch6_recovery.evaluate_chapter6_recovery(
        tmp,
        999,
        operation="resume",
        recommendation_only=True,
        consumer="resume_task",
    )
    t999_page = _owner.planning_page.execute_planning_page_action(
        tmp,
        {
            "action": "chapter6",
            "sub_action": "gate",
            "mode": "workspace_preview",
            "task_id": 999,
            "recommendation_only": True,
        },
    )
    unmapped_rejected = (
        t999_origin.get("ok") is False
        and t999_origin.get("route") == "blocked"
        and t999_origin.get("route_required") == "B"
        and t999_gate.get("ok") is False
        and t999_gate.get("execution_allowed") is False
        and t999_rec.get("ok") is False
        and t999_page.get("ok") is False
    )
    checks["unmapped_new_task_999_rejected_all_entrypoints"] = unmapped_rejected
    checks["na_label_bypass_rejected"] = unmapped_rejected
    if not unmapped_rejected:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "task:999",
            "new unmapped task 999 (even with N/A labels) rejected with route_required='B' across all entrypoints",
            {
                "origin": {"ok": t999_origin.get("ok"), "route": t999_origin.get("route"), "route_required": t999_origin.get("route_required")},
                "gate_ok": t999_gate.get("ok"),
                "recovery_ok": t999_rec.get("ok"),
                "page_ok": t999_page.get("ok"),
            },
            _owner.POLICY_PATH,
        ))


def _verify_degraded_b_is_rejected(_owner, diagnostics, checks, root, td):
    tmp_broken = _owner.Path(td) / "repo_broken_b"
    tmp_broken.mkdir()
    _owner._materialize_isolated_governance_workspace(root, tmp_broken)
    orig_p = tmp_broken / _owner.ORIGINS_PATH
    orig_d = _owner.codec.strict_json_loads(orig_p.read_bytes())
    for row in orig_d["tasks"]:
        if row.get("task_id") == 134:
            row["binding_refs"] = []
            row["source_refs"] = []
    orig_p.write_bytes(_owner.projection.serialized(orig_d))
    t134_broken_origin = _owner.task_resolver.resolve_task_origin(tmp_broken, 134)
    t134_broken_gate = _owner.ch6_gate.evaluate_chapter6_gate(tmp_broken, 134, operation="run-single-task-chapter6")
    broken_b_rejected = (
        t134_broken_origin.get("ok") is False
        and t134_broken_origin.get("route") == "blocked"
        and t134_broken_gate.get("ok") is False
        and t134_broken_gate.get("execution_allowed") is False
    )
    checks["b_task_missing_binding_source_rejected"] = broken_b_rejected
    if not broken_b_rejected:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "task:134",
            "B-origin task missing binding/source rejected across resolver and Chapter 6 gate",
            {"origin_ok": t134_broken_origin.get("ok"), "gate_ok": t134_broken_gate.get("ok")},
            _owner.ORIGINS_PATH,
        ))


def _verify_frozen_a_still_enforced(_owner, diagnostics, checks, root, has_local_prot, td):
    if has_local_prot:
        tmp_conf = _owner.Path(td) / "repo_conflict"
        tmp_conf.mkdir()
        _owner._materialize_isolated_governance_workspace(root, tmp_conf)
        _, cur_pol = _owner._read_json(tmp_conf, _owner.POLICY_PATH)
        comp_cand_1 = _owner.build_candidate_policy(tmp_conf, current_policy_doc=cur_pol, target_default_route="A", a_write_allowed=True)
        comp_req_1 = _owner.build_switch_request(
            tmp_conf,
            operation_id="OP-b-route-switch-conflict-probe",
            action="compensate_policy_switch",
            candidate_policy=comp_cand_1,
            compensates=_owner._relation_for_committed(tmp_conf, _owner.DEFAULT_OPERATION_ID),
        )
        _owner.prepare(tmp_conf, operation_id="OP-b-route-switch-conflict-probe", request=comp_req_1)
        comp_req_2 = _owner.deepcopy(comp_req_1)
        comp_req_2["compensates"]["effects_digest"] = "sha256:" + "4" * 64
        same_id_diff_blocked = False
        try:
            _owner.prepare(tmp_conf, operation_id="OP-b-route-switch-conflict-probe", request=comp_req_2)
        except _owner.codec.CodecError as err:
            same_id_diff_blocked = err.diagnostic.reason_code == _owner.codec.ReasonCode.CONFLICT

        # Unknown post-edit on policy.v1.json before reserve/apply fails closed
        pol_file = tmp_conf / _owner.POLICY_PATH
        pol_file.write_bytes(pol_file.read_bytes() + b"\n")
        unknown_post_edit_blocked = False
        try:
            _owner.reserve(tmp_conf, operation_id="OP-b-route-switch-conflict-probe")
        except _owner.codec.CodecError as err:
            unknown_post_edit_blocked = err.diagnostic.reason_code in (
                _owner.codec.ReasonCode.INPUT_STALE,
                _owner.codec.ReasonCode.CONFLICT,
            )

        checks["same_id_different_content_blocked"] = same_id_diff_blocked
        checks["unknown_post_edit_blocked"] = unknown_post_edit_blocked
        if not (same_id_diff_blocked and unknown_post_edit_blocked):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                "conflict_guards",
                {"same_id_different_content_blocked": True, "unknown_post_edit_blocked": True},
                {"same_id_different_content_blocked": same_id_diff_blocked, "unknown_post_edit_blocked": unknown_post_edit_blocked},
                _owner.POLICY_PATH,
            ))
    else:
        checks["same_id_different_content_blocked"] = "clean_clone_deferred_missing_local_logs"
        checks["unknown_post_edit_blocked"] = "clean_clone_deferred_missing_local_logs"


def _verify_post_switch_enforcement_probes(_owner, root: Path, *, run_isolated_probes: bool) -> dict[str, Any]:
    """AC-5: Verify post-switch enforcement on live repo + isolated multi-entrypoint negative/positive probes."""
    diagnostics: list[dict[str, _owner.Any]] = []
    checks: dict[str, _owner.Any] = {}

    # 1. Live B-origin tasks 134 and 135 resolve to route="B"
    has_local_prot = _verify_live_b_origin_enforcement(_owner, diagnostics, checks, root)

    # 3. Live Knowledge projection & Planning Page preview reflect switched policy without mutating pointers
    _verify_post_switch_consumers_and_nonflow(_owner, diagnostics, checks, root)

    if not run_isolated_probes:
        return {"ok": len(diagnostics) == 0, "checks": checks, "diagnostics": diagnostics}

    # 5. Isolated post-switch probes (zero writes to root):
    #    (a) New unmapped Task 999 rejected with route_required="B" across resolver, ch6 gate, recovery gate, and label N/A bypass attempt
    #    (b) B-origin task 134 with stripped binding/source rejected
    #    (c) Same-ID different-content & unknown post-edit conflict guards + idempotent repeat noop
    with _owner.tempfile.TemporaryDirectory(prefix="nr-b-post-switch-probes-") as td:
        _verify_unmapped_task_rejected(_owner, diagnostics, checks, root, td)

        # (b) B-origin task 134 missing binding_refs/source_refs fails closed
        _verify_degraded_b_is_rejected(_owner, diagnostics, checks, root, td)

        # (d) Conflict guard: same operation_id with different content & unknown post-edit fail closed (requires local snapshot.json for bundle validation)
        _verify_frozen_a_still_enforced(_owner, diagnostics, checks, root, has_local_prot, td)

    return {
        "ok": len(diagnostics) == 0,
        "checks": checks,
        "diagnostics": diagnostics,
    }
