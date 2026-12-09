"""Build governed blocking route output."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _b_route_blocked_route_payload(
    m,
    task_id: str,
    run_id: str,
    rec_eval: dict[str, Any],
    *,
    repo_root: Path | None,
    run_dir: Path | None,
    fix_through: str,
) -> dict[str, Any]:
    defect_handoff = None
    if repo_root is not None and str(task_id or "").strip():
        defect_handoff = m._defect_handoff(
            repo_root,
            task_id,
            run_dir=run_dir,
            recovery_result=rec_eval,
            fix_through=fix_through,
        )
    forbidden_commands = [
        "Chapter 6 RED/GREEN/REFACTOR",
        f"py -3 scripts/sc/run_review_pipeline.py --task-id {task_id} --resume",
        f"py -3 scripts/sc/run_review_pipeline.py --task-id {task_id} --fork",
        f"py -3 scripts/sc/run_review_pipeline.py --task-id {task_id}",
        f"py -3 scripts/sc/llm_review_needs_fix_fast.py --task-id {task_id} --delivery-profile fast-ship --rerun-failing-only --max-rounds 1",
    ]
    if isinstance(defect_handoff, dict) and defect_handoff.get("defect_class") == "disguised_definition_change":

        return _definition_change_payload(task_id, run_id, rec_eval, forbidden_commands, defect_handoff)
    return {
        "task_id": task_id,
        "run_id": run_id,
        "execution_allowed": False,
        "preferred_lane": "blocked-by-b-route-gate",
        "recommended_command": "",
        "forbidden_commands": forbidden_commands,
        "reviewer_anchor_hit": False,
        "changed_paths": [],
        "six_eight_worthwhile": False,
        "full_67_recommended": False,
        "repo_noise_classification": "task-issue",
        "repo_noise_reason": str(rec_eval.get("reason") or "b_route_gate_blocked"),
        "recommended_action": "blocked-by-b-route-gate",
        "recommended_action_why": m._ch6_recovery.format_recovery_block_message("chapter6-route", rec_eval),
        "latest_reason": str(rec_eval.get("reason") or "b_route_gate_blocked"),
        "chapter6_next_action": "blocked-by-b-route-gate",
        "blocked_by": "b_route_chapter6_gate",
        "reason_code": rec_eval.get("reason_code"),
        "return_stage": rec_eval.get("return_stage"),
        "resume_ref": rec_eval.get("resume_ref"),
        "b_route_recovery": rec_eval,
        "b_route_defect_routing": defect_handoff,
        "runtime_verified": False,
        "default_b_enabled": False,
        "residual_recording": {"eligible": False, "performed": False},
    }


def _definition_change_payload(task_id, run_id, rec_eval, forbidden_commands, defect_handoff):
    return {
        "task_id": task_id,
        "run_id": run_id,
        "execution_allowed": False,
        "preferred_lane": "return-to-owning-stage",
        "recommended_command": str(
            (defect_handoff.get("governed_handoff") or {}).get("entrypoint_command") or ""
        ),
        "forbidden_commands": forbidden_commands,
        "reviewer_anchor_hit": False,
        "changed_paths": [],
        "six_eight_worthwhile": False,
        "full_67_recommended": False,
        "repo_noise_classification": "task-issue",
        "repo_noise_reason": str(defect_handoff.get("reason") or "disguised_definition_change"),
        "recommended_action": "return-to-owning-stage",
        "recommended_action_why": str(
            defect_handoff.get("classification_rationale") or defect_handoff.get("reason") or ""
        ),
        "latest_reason": str(defect_handoff.get("reason") or "disguised_definition_change"),
        "chapter6_next_action": "return-to-owning-stage",
        "blocked_by": "b_route_defect_routing",
        "diagnostic_blocked_by": "b_route_defect_routing",
        "reason_code": defect_handoff.get("reason_code"),
        "return_stage": defect_handoff.get("return_stage"),
        "resume_ref": defect_handoff.get("resume_ref"),
        "b_route_recovery": rec_eval,
        "b_route_defect_routing": defect_handoff,
        "runtime_verified": False,
        "default_b_enabled": False,
        "residual_recording": {
            "eligible": False,
            "reason": "blocked_by_b_route_defect_routing",
            "performed": False,
            "register_path": "",
            "register_status": "",
        },
    }
