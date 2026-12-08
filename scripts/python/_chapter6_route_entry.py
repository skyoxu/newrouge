"""Resolve live Chapter 6 route gates."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any


def route_chapter6(
    m,
    *,
    repo_root: Path,
    task_id: str,
    latest: str,
    run_id: str,
    record_residual: bool,
    fix_through: str,
    recommendation_only: bool,
) -> tuple[int, dict[str, Any]]:
    root = Path(repo_root).resolve()
    tid_str = str(task_id or "").strip()
    latest_str = str(latest or "").strip()
    pre_latest_out_dir: Path | None = None
    if not tid_str and latest_str:
        latest_doc = m._read_json(m._resolve_path(root, latest_str))
        tid_str = str(latest_doc.get("task_id") or "").strip()
        raw_out = str(latest_doc.get("latest_out_dir") or "").strip()
        if raw_out:
            pre_latest_out_dir = m._resolve_path(root, raw_out)
    effective_record_residual = False if recommendation_only else bool(record_residual)

    checked, blocked = _check_initial_route(
        m, root, task_id, tid_str, latest_str, pre_latest_out_dir, run_id, recommendation_only, fix_through,
    )
    if blocked is not None:
        return blocked
    blocked = _check_task_from_payload(m, root, checked, run_id, recommendation_only, fix_through)
    if blocked is None:
        blocked = _check_run_route(m, root, checked, run_id, recommendation_only, fix_through)
    if blocked is not None:
        return blocked
    if not checked.readiness_ok and not checked.has_existing_run:
        return _readiness_blocked(task_id, run_id, checked.readiness, checked.readiness_reason)
    details = m._assessment._read_route_details(m, root, checked.payload, checked.rec_eval)
    defect_handoff, blocked = m._assessment._check_defect_route(m, root, checked, details, fix_through)
    if blocked is not None:
        return blocked
    preferred_lane, recommended_command, residual_recording = m._assessment._select_route_lane(
        m, root, checked.payload, details, fix_through, effective_record_residual,
    )
    return m._assessment._route_result(
        checked, details, defect_handoff, preferred_lane, recommended_command, residual_recording,
    )


def _check_initial_route(
    m, root, task_id, tid_str, latest_str, pre_latest_out_dir, run_id, recommendation_only, fix_through,
):
    rec_eval: dict[str, Any] | None = None
    if tid_str:
        rec_eval = m._ch6_recovery.evaluate_chapter6_recovery(
            root,
            tid_str,
            run_dir=pre_latest_out_dir,
            operation="route",
            recommendation_only=recommendation_only,
            consumer="chapter6_route",
        )
        if not rec_eval.get("legacy_a_passthrough") and not rec_eval.get("ok"):
            return None, (3, m._b_route_blocked_route_payload(
                tid_str,
                str(run_id or "").strip(),
                rec_eval,
                repo_root=root,
                run_dir=pre_latest_out_dir,
                fix_through=fix_through,
            ))
    readiness_ok, readiness, readiness_reason = m.load_task_readiness(root, tid_str)
    from _mvg_obligations import check_task_obligations
    obligations_ok, obligations_reason, obligations = check_task_obligations(root, tid_str)
    if not obligations_ok:
        return None, (3, {"task_id": str(tid_str or task_id), "execution_allowed": False, "preferred_lane": "blocked",
            "blocked_by": "mvg_obligations", "latest_reason": obligations_reason,
            "recommended_action": "rebind_mvg_obligations", "mvg_obligations": obligations,
            "recommended_command": "py -3 scripts/python/plan_mvg.py rebind-handoff --run-id <applied-run> --task-id " + str(tid_str or task_id),
            "forbidden_commands": ["Chapter 6 RED/GREEN/REFACTOR"]})
    payload: dict[str, Any] = {}
    has_existing_run = False
    try:
        _resume_rc, payload = m.build_resume_payload(
            repo_root=root,
            task_id=tid_str,
            latest=latest_str,
            run_id=str(run_id or "").strip(),
            recommendation_only=recommendation_only,
        )
        has_existing_run = bool(
            isinstance(payload, dict)
            and (str(payload.get("run_id") or "").strip() or isinstance(payload.get("inspection"), dict))
        )
    except FileNotFoundError:
        if readiness_ok:
            raise
    return SimpleNamespace(
        payload=payload, has_existing_run=has_existing_run, tid_str=tid_str, rec_eval=rec_eval,
        readiness_ok=readiness_ok, readiness=readiness, readiness_reason=readiness_reason,
    ), None



def _check_task_from_payload(m, root, checked, run_id, recommendation_only, fix_through):
    tid_str = checked.tid_str
    payload = checked.payload
    rec_eval = checked.rec_eval
    readiness_ok = checked.readiness_ok
    readiness = checked.readiness
    readiness_reason = checked.readiness_reason
    from _mvg_obligations import check_task_obligations

    resolved_from_payload = str(payload.get("task_id") or "").strip()
    if not tid_str and resolved_from_payload:
        tid_str = resolved_from_payload
        insp_paths_late = ((payload.get("inspection") or {}).get("paths") or {}) if isinstance(payload.get("inspection"), dict) else {}
        out_dir_late = m._resolve_path(root, str(insp_paths_late.get("out_dir") or "").strip())
        rec_eval = m._ch6_recovery.evaluate_chapter6_recovery(
            root,
            tid_str,
            run_dir=out_dir_late,
            operation="route",
            recommendation_only=recommendation_only,
            consumer="chapter6_route",
        )
        if not rec_eval.get("legacy_a_passthrough") and not rec_eval.get("ok"):
            return 3, m._b_route_blocked_route_payload(
                tid_str,
                str(payload.get("run_id") or run_id or "").strip(),
                rec_eval,
                repo_root=root,
                run_dir=out_dir_late,
                fix_through=fix_through,
            )
        readiness_ok, readiness, readiness_reason = m.load_task_readiness(root, tid_str)
        obligations_ok, obligations_reason, obligations = check_task_obligations(root, tid_str)
        if not obligations_ok:
            return 3, {"task_id": tid_str, "execution_allowed": False, "preferred_lane": "blocked",
                "blocked_by": "mvg_obligations", "latest_reason": obligations_reason,
                "recommended_action": "rebind_mvg_obligations", "mvg_obligations": obligations,
                "recommended_command": "py -3 scripts/python/plan_mvg.py rebind-handoff --run-id <applied-run> --task-id " + tid_str,
                "forbidden_commands": ["Chapter 6 RED/GREEN/REFACTOR"]}
    checked.tid_str, checked.rec_eval = tid_str, rec_eval
    checked.readiness_ok, checked.readiness, checked.readiness_reason = readiness_ok, readiness, readiness_reason
    return None



def _check_run_route(m, root, checked, run_id, recommendation_only, fix_through):
    tid_str = checked.tid_str
    payload = checked.payload
    has_existing_run = checked.has_existing_run
    rec_eval = checked.rec_eval
    if not tid_str:
        if m._detect_route_presence(root).get("should_enforce_gate"):
            blocked_missing_tid = m._ch6_recovery.evaluate_chapter6_recovery(
                root,
                "",
                operation="route",
                recommendation_only=recommendation_only,
                consumer="chapter6_route",
            )
            return 3, m._b_route_blocked_route_payload("", str(payload.get("run_id") or run_id or "").strip(), blocked_missing_tid)
    if has_existing_run and tid_str and rec_eval is not None and not rec_eval.get("legacy_a_passthrough"):
        insp_paths = ((payload.get("inspection") or {}).get("paths") or {}) if isinstance(payload.get("inspection"), dict) else {}
        out_dir_rel = str(insp_paths.get("out_dir") or "").strip()
        if out_dir_rel:
            rec_with_run = m._ch6_recovery.evaluate_chapter6_recovery(
                root,
                tid_str,
                run_dir=m._resolve_path(root, out_dir_rel),
                operation="route",
                recommendation_only=recommendation_only,
                consumer="chapter6_route",
            )
            rec_eval = rec_with_run
            if not rec_with_run.get("ok"):
                return 3, m._b_route_blocked_route_payload(
                    tid_str,
                    str(payload.get("run_id") or run_id or "").strip(),
                    rec_with_run,
                    repo_root=root,
                    run_dir=m._resolve_path(root, out_dir_rel),
                    fix_through=fix_through,
                )
    checked.rec_eval = rec_eval
    return None



def _readiness_blocked(task_id, run_id, readiness, readiness_reason):
    return 3, {
        "task_id": str(task_id or "").strip(),
        "run_id": str(run_id or "").strip(),
        "preferred_lane": "blocked",
        "recommended_command": (
            f"py -3 scripts/python/chapter5_semantic_reconciliation.py check-readiness --task-id {str(task_id or '').strip()}"
        ),
        "forbidden_commands": ["Chapter 6 RED/GREEN/REFACTOR"],
        "reviewer_anchor_hit": False,
        "changed_paths": [],
        "six_eight_worthwhile": False,
        "full_67_recommended": False,
        "repo_noise_classification": "task-issue",
        "repo_noise_reason": readiness_reason,
        "recommended_action": "blocked",
        "recommended_action_why": "Chapter 5 readiness must allow closure before Chapter 6.",
        "latest_reason": readiness_reason,
        "chapter6_next_action": "return_to_chapter5",
        "blocked_by": "chapter5_readiness",
        "chapter5_readiness": readiness,
        "residual_recording": {"eligible": False, "performed": False},
    }
