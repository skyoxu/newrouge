"""Validate live gate, recovery, handoff and milestones."""

from __future__ import annotations

import _run_single_task_chapter6_lane_execution as _lane_execution
from pathlib import Path
from typing import Any
import _b_route_chapter6_gate as ch6_gate
import argparse


def _blocked_gate_summary(m, exc, repo_path_root, task_id, out_dir, profile_policy):
    res = exc.gate_result
    reason_code = str(res.get("reason_code") or "conflict")
    return_stage = str(res.get("return_stage") or "5")
    defect_handoff = None
    if not res.get("legacy_a_passthrough"):
        import _b_route_defect_routing as _defect_routing

        defect_handoff = _defect_routing.build_chapter6_handoff_summary(
            repo_path_root,
            task_id,
            fix_through=str(profile_policy.get("fix_through") or "P1"),
        )
    if isinstance(defect_handoff, dict) and defect_handoff.get("defect_class") == "disguised_definition_change":
        d_rc = str(defect_handoff.get("reason_code") or "conflict")
        d_rs = str(defect_handoff.get("return_stage") or "5")
        payload = {
            "cmd": "run-single-task-chapter6",
            "task_id": task_id,
            "status": "blocked",
            "blocked_by": "b_route_defect_routing",
            "stop_reason": f"b_route_defect_routing:{d_rc}:return_stage={d_rs}",
            "reason_code": d_rc,
            "return_stage": d_rs,
            "resume_ref": defect_handoff.get("resume_ref"),
            "b_route_gate": res,
            "b_route_defect_routing": defect_handoff,
            "runtime_verified": False,
            "default_b_enabled": False,
            "steps": [],
            "out_dir": str(out_dir).replace("\\", "/"),
        }
        m._write_json(out_dir / "summary.json", payload)
        print(f"SINGLE_TASK_CHAPTER6 status=blocked task={task_id} stop={payload['stop_reason']}")
        return 2
    payload = {
        "cmd": "run-single-task-chapter6",
        "task_id": task_id,
        "status": "blocked",
        "blocked_by": "b_route_chapter6_gate",
        "stop_reason": f"b_route_chapter6_gate:{reason_code}:return_stage={return_stage}",
        "reason_code": reason_code,
        "return_stage": return_stage,
        "b_route_gate": res,
        "b_route_defect_routing": defect_handoff,
        "runtime_verified": False,
        "default_b_enabled": False,
        "steps": [],
        "out_dir": str(out_dir).replace("\\", "/"),
    }
    m._write_json(out_dir / "summary.json", payload)
    print(f"SINGLE_TASK_CHAPTER6 status=blocked task={task_id} stop={payload['stop_reason']}")
    return 2



def _check_recovery(m, args, task_id, out_dir, profile_policy, gate_handle):
    if gate_handle is not None and not gate_handle.legacy_a_passthrough:
        import _b_route_chapter6_recovery as _ch6_recovery
        import _b_route_defect_routing as _defect_routing

        rec_check = _ch6_recovery.evaluate_chapter6_recovery(
            m._repo_root(),
            task_id,
            operation="chapter6_lane",
            recommendation_only=False,
            consumer="run_single_task_chapter6_lane",
            enforce_durable_stop_loss=not bool(args.self_check),
            current_run_dir=out_dir,
        )

        if not rec_check.get("ok"):
            return _blocked_recovery(m, _defect_routing, task_id, out_dir, profile_policy, rec_check)
        return _verify_local_repair(m, _ch6_recovery, _defect_routing, args, task_id, out_dir,
                                    profile_policy, gate_handle, rec_check)
    return None


def _blocked_recovery(m, _defect_routing, task_id, out_dir, profile_policy, rec_check):
    reason_code = str(rec_check.get("reason_code") or "conflict")
    return_stage = str(rec_check.get("return_stage") or "5")
    is_stop_loss = str(rec_check.get("reason") or "").startswith("durable_stop_loss:")
    defect_handoff = _defect_routing.build_chapter6_handoff_summary(
        m._repo_root(),
        task_id,
        recovery_result=rec_check,
        fix_through=str(profile_policy.get("fix_through") or "P1"),
    )
    if isinstance(defect_handoff, dict) and defect_handoff.get("defect_class") == "disguised_definition_change":
        d_rc = str(defect_handoff.get("reason_code") or "conflict")
        d_rs = str(defect_handoff.get("return_stage") or "5")
        payload = {
            "cmd": "run-single-task-chapter6",
            "task_id": task_id,
            "status": "blocked",
            "blocked_by": "b_route_defect_routing",
            "stop_reason": f"b_route_defect_routing:{d_rc}:return_stage={d_rs}",
            "reason_code": d_rc,
            "return_stage": d_rs,
            "resume_ref": defect_handoff.get("resume_ref"),
            "b_route_recovery": rec_check,
            "b_route_defect_routing": defect_handoff,
            "runtime_verified": False,
            "default_b_enabled": False,
            "steps": [],
            "out_dir": str(out_dir).replace("\\", "/"),
        }
        m._write_json(out_dir / "summary.json", payload)
        print(f"SINGLE_TASK_CHAPTER6 status=blocked task={task_id} stop={payload['stop_reason']}")
        return 2
    payload = {
        "cmd": "run-single-task-chapter6",
        "task_id": task_id,
        "status": "blocked",
        "blocked_by": (
            str(rec_check.get("stop_loss_blocked_by") or "rerun_guard")
            if is_stop_loss
            else "b_route_chapter6_recovery"
        ),
        "stop_reason": (
            str(rec_check.get("reason") or "durable_stop_loss")
            if is_stop_loss
            else f"b_route_chapter6_recovery:{reason_code}:return_stage={return_stage}"
        ),
        "reason_code": reason_code,
        "return_stage": return_stage,
        "resume_ref": rec_check.get("resume_ref"),
        "b_route_recovery": rec_check,
        "b_route_defect_routing": defect_handoff,
        "runtime_verified": False,
        "default_b_enabled": False,
        "steps": [],
        "out_dir": str(out_dir).replace("\\", "/"),
    }
    m._write_json(out_dir / "summary.json", payload)
    print(f"SINGLE_TASK_CHAPTER6 status=blocked task={task_id} stop={payload['stop_reason']}")
    return 1 if is_stop_loss else 2



def _verify_local_repair(m, _ch6_recovery, _defect_routing, args, task_id, out_dir,
                        profile_policy, gate_handle, rec_check):
    latest_durable_rel = str((rec_check.get("durable_signals") or {}).get("latest_durable_run_dir") or "").strip()
    latest_run_dir = (m._repo_root() / latest_durable_rel).resolve() if latest_durable_rel else None
    if latest_run_dir is not None and not latest_run_dir.is_dir():
        latest_run_dir = None
    defect_check = _defect_routing.build_chapter6_handoff_summary(
        m._repo_root(),
        task_id,
        run_dir=latest_run_dir,
        recovery_result=rec_check,
        fix_through=str(profile_policy.get("fix_through") or "P1"),
    )
    if not defect_check.get("local_repair_allowed"):
        reason_code = str(defect_check.get("reason_code") or "conflict")
        return_stage = str(defect_check.get("return_stage") or "5")
        payload = {
            "cmd": "run-single-task-chapter6",
            "task_id": task_id,
            "status": "blocked",
            "blocked_by": "b_route_defect_routing",
            "stop_reason": f"b_route_defect_routing:{reason_code}:return_stage={return_stage}",
            "reason_code": reason_code,
            "return_stage": return_stage,
            "resume_ref": defect_check.get("resume_ref"),
            "b_route_recovery": rec_check,
            "b_route_defect_routing": defect_check,
            "runtime_verified": False,
            "default_b_enabled": False,
            "steps": [],
            "out_dir": str(out_dir).replace("\\", "/"),
        }
        m._write_json(out_dir / "summary.json", payload)
        print(f"SINGLE_TASK_CHAPTER6 status=blocked task={task_id} stop={payload['stop_reason']}")
        return 2
    if not bool(args.self_check):
        _ch6_recovery.write_recovery_input_set(
            m._repo_root(),
            out_dir,
            rec_check,
            input_set_snapshot=gate_handle.input_set_snapshot,
        )
    return None



def _bind_milestone_handoff(m, args, task_id, out_dir, gate_result):
    milestone_handoff_payload: dict[str, Any] = {}
    from _mvg_obligations import check_task_obligations
    obligations_ok, obligations_reason, obligations = check_task_obligations(m._repo_root(), task_id)
    if not obligations_ok:
        m._write_json(out_dir / "summary.json", {"cmd": "run-single-task-chapter6", "task_id": task_id,
            "status": "blocked", "stop_reason": obligations_reason, "blocked_by": "mvg_obligations",
            "reason_code": obligations.get("reason_code") if isinstance(obligations, dict) else None,
            "return_stage": obligations.get("return_stage") if isinstance(obligations, dict) else None,
            "b_route_gate": obligations if isinstance(obligations, dict) and obligations.get("schema_version") == m.ch6_gate.SCHEMA else gate_result,
            "runtime_verified": False, "default_b_enabled": False, "steps": []})
        print(f"SINGLE_TASK_CHAPTER6 status=blocked task={task_id} stop={obligations_reason}")
        return 2, {}
    bound_handoffs = obligations.get("milestone_handoff_paths", [])
    if len(bound_handoffs) > 1 or (bound_handoffs and args.milestone_handoff and str(args.milestone_handoff) not in bound_handoffs):
        m._write_json(out_dir / "summary.json", {"status": "blocked", "stop_reason": "mvg_milestone_handoff_scope_mismatch", "runtime_verified": False, "default_b_enabled": False, "steps": []})
        return 2, {}
    if bound_handoffs:
        args.milestone_handoff = bound_handoffs[0]
    if str(args.milestone_handoff or "").strip():
        milestone_path = (m._repo_root() / str(args.milestone_handoff)).resolve()
        ok, reason, milestone_handoff_payload = m.validate_task_handoff(m._repo_root(), milestone_path, task_id)
        if not ok:
            payload = {
                "cmd": "run-single-task-chapter6",
                "task_id": task_id,
                "status": "blocked",
                "stop_reason": reason,
                "runtime_verified": False,
                "default_b_enabled": False,
                "steps": [],
                "out_dir": str(out_dir).replace("\\", "/"),
            }
            m._write_json(out_dir / "summary.json", payload)
            print(f"SINGLE_TASK_CHAPTER6 status=blocked task={task_id} stop={reason}")
            return 2, {}
    return None, milestone_handoff_payload


def _write_self_check(m, args, task_id, out_dir, profile_policy, gate_handle, gate_result, handoff):
    if gate_handle is not None:
        gate_result = gate_handle.revalidate_boundary(step_name="self-check")
        m.ch6_gate.record_chapter6_gate_event(
            m._repo_root(),
            task_id=task_id,
            consumer="run_single_task_chapter6_lane",
            event_kind="execution",
            gate_result=gate_result,
            out_dir=out_dir,
            extra={"mode": "self-check"},
        )
    placeholder_route = {
        "preferred_lane": "inspect-first",
        "run_id": "n/a",
        "latest_reason": "n/a",
        "blocked_by": "n/a",
    }
    plan = m.build_execution_plan(
        task_id=task_id,
        godot_bin=str(args.godot_bin),
        profile_policy=profile_policy,
        initial_route=placeholder_route,
        post_review_route={"preferred_lane": "inspect-first"},
        final_route={"preferred_lane": "inspect-first"},
        resume_payload={},
        frozen_context=args.frozen_context,
        impact_report=args.impact_report,
        revision=args.revision,
    )
    if handoff.identity is not None:
        plan = m._stop_plan_at_review_context_boundary(plan)
    payload = {
        "cmd": "run-single-task-chapter6",
        "task_id": task_id,
        "status": "ok",
        "profile_policy": profile_policy,
        "plan_status": plan["status"],
        "stop_reason": str(plan.get("stop_reason") or ""),
        "steps": plan["steps"],
        "b_route_gate": gate_result,
        "runtime_verified": False,
        "default_b_enabled": False,
        "out_dir": str(out_dir).replace("\\", "/"),
    }
    for key in ("pending_step", "next_action"):
        if key in plan:
            payload[key] = plan[key]
    m._write_json(out_dir / "summary.json", payload)
    print(
        "SINGLE_TASK_CHAPTER6_SELF_CHECK "
        f"status=ok task={task_id} profile={profile_policy['delivery_profile']} "
        f"out={str((out_dir / 'summary.json')).replace('\\', '/')}"
    )
    return 0


def build_parser(m) -> argparse.ArgumentParser:
    parser = m.argparse.ArgumentParser(description="Run the Chapter 6 single-task orchestrator.")
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--godot-bin", default=str(m.os.environ.get("GODOT_BIN") or ""))
    parser.add_argument("--delivery-profile", default=str(m.os.environ.get("DELIVERY_PROFILE") or "fast-ship"))
    parser.add_argument("--security-profile", default="")
    parser.add_argument("--fix-through", default="")
    parser.add_argument("--out-dir", default="")
    parser.add_argument("--self-check", action="store_true")
    parser.add_argument("--frozen-context", default="")
    parser.add_argument("--impact-report", default="")
    parser.add_argument("--revision", default="")
    parser.add_argument("--binding-evidence", default="")
    parser.add_argument("--milestone-handoff", default="", help="Reviewed task-local milestone handoff from Chapter 5.")
    parser.add_argument("--milestone-regression-summary", default="", help="Passed MVG run summary binding the required regressions to this revision.")
    parser.add_argument("--execution-plan-signal", action="append", default=[], help="Explicit durable coordination signal for 6.3 plan policy.")
    return parser


def _main_under_gate(
    m,
    *,
    args: argparse.Namespace,
    task_id: str,
    out_dir: Path,
    profile_policy: dict[str, str],
    gate_handle: ch6_gate.Chapter6ExecutionHandle | None,
) -> int:
    gate_result = gate_handle.gate_result if gate_handle is not None else None
    blocked = _check_recovery(m, args, task_id, out_dir, profile_policy, gate_handle)
    if blocked is not None:
        return blocked
    handoff = m.validate_handoff(args.frozen_context, args.impact_report, args.revision, repo_root=m._repo_root(), consumer="chapter6", task_id=task_id, binding_evidence=args.binding_evidence)
    if not handoff.ok:
        payload = {"cmd": "run-single-task-chapter6", "task_id": task_id, "status": "fail", "stop_reason": handoff.code, "handoff": {"code": handoff.code, "reason": handoff.reason}, "b_route_gate": gate_result, "runtime_verified": False, "default_b_enabled": False, "steps": [], "out_dir": str(out_dir).replace("\\", "/")}
        m._write_json(out_dir / "summary.json", payload)
        print(f"SINGLE_TASK_CHAPTER6 status=fail task={task_id} stop={handoff.code}")
        return handoff.exit_code

    milestone_status, milestone_handoff_payload = _bind_milestone_handoff(m, args, task_id, out_dir, gate_result)
    if milestone_status is not None:
        return milestone_status
    if bool(args.self_check):
        return _write_self_check(m, args, task_id, out_dir, profile_policy, gate_handle, gate_result, handoff)
    return _lane_execution._execute_under_gate(
        m, args, task_id, out_dir, profile_policy, gate_handle, gate_result, handoff, milestone_handoff_payload
    )
