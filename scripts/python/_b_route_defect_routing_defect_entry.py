"""Defect routing defect entry."""

from __future__ import annotations

from _b_route_defect_routing_evaluation_state import DefectEvaluation
from pathlib import Path
from typing import Any
import _b_route_defect_routing_defect_blocked_recovery as _defect_blocked_recovery
import _b_route_defect_routing_defect_governed_handoff as _defect_governed_handoff
import _b_route_defect_routing_defect_implementation_repair as _defect_implementation_repair
import _b_route_defect_routing_defect_local_checks as _defect_local_checks
import _b_route_defect_routing_defect_recovery_authority as _defect_recovery_authority


def _validate_defect_entry_path(_owner, root, task_id, _finish):
    validated_tid: int | None = None
    try:
        root_path = _owner.task_resolver._validate_root(Path(root))
        validated_tid = _owner.ch6_gate.parse_strict_task_id(task_id)
    except _owner.codec.CodecError as err:
        diag = err.diagnostic.to_dict()
        if diag.get("entity_id") is None and validated_tid is not None:
            diag["entity_id"] = str(validated_tid)
        return None, None, _finish(
            {
                "schema_version": _owner.SCHEMA,
                "ok": False,
                "task_id": validated_tid,
                "route": "blocked",
                "legacy_a_passthrough": False,
                "defect_class": "invalid_arguments",
                "action": "blocked",
                "local_repair_allowed": False,
                "reruns_3a_3b": False,
                "owning_stage": "3C",
                "return_stage": "3C",
                "reason_code": diag["reason_code"],
                "reason": f"invalid_arguments:{diag['reason_code']}",
                "diagnostics": [diag],
                "governed_handoff": None,
                "delta_governance": None,
                "upstream_reuse": {"upstream_reused": False, "reused_artifacts": []},
                "recurrence_analysis": {},
                "verification_breakdown": {},
                "needs_fix_policy": {},
                "report_path": None,
            }
        )
    return root_path, validated_tid, None


def _verify_defect_fix_floor(_owner, state, _finish):
    state.entity_id = str(state.validated_tid)
    state.norm_fix_through, ft_diag = _owner._validate_fix_through(state.fix_through, state.entity_id)
    if ft_diag is not None:
        return _finish(
            {
                "schema_version": _owner.SCHEMA,
                "ok": False,
                "task_id": state.validated_tid,
                "route": "blocked",
                "legacy_a_passthrough": False,
                "defect_class": "policy_violation",
                "action": "blocked",
                "local_repair_allowed": False,
                "reruns_3a_3b": False,
                "owning_stage": "5",
                "return_stage": "5",
                "reason_code": ft_diag["reason_code"],
                "reason": "fix_through_below_p1_floor",
                "diagnostics": [ft_diag],
                "governed_handoff": None,
                "delta_governance": None,
                "upstream_reuse": {"upstream_reused": False, "reused_artifacts": []},
                "recurrence_analysis": {},
                "verification_breakdown": {},
                "needs_fix_policy": {"fix_through": state.norm_fix_through, "p1_floor_enforced": True},
                "report_path": None,
            }
        )


def _read_defect_input(_owner, state, _finish):
    state.defect_doc, state.defect_rel, defect_err = _owner._safe_load_json_arg(
        state.root_path, state.defect_input, label="defect-input", entity_id=state.entity_id
    )
    if defect_err is not None:
        return _finish(
            {
                "schema_version": _owner.SCHEMA,
                "ok": False,
                "task_id": state.validated_tid,
                "route": "blocked",
                "legacy_a_passthrough": False,
                "defect_class": "invalid_arguments",
                "action": "blocked",
                "local_repair_allowed": False,
                "reruns_3a_3b": False,
                "owning_stage": "5",
                "return_stage": "5",
                "reason_code": defect_err["reason_code"],
                "reason": f"invalid_defect_input:{defect_err['reason_code']}",
                "diagnostics": [defect_err],
                "governed_handoff": None,
                "delta_governance": None,
                "upstream_reuse": {"upstream_reused": False, "reused_artifacts": []},
                "recurrence_analysis": {},
                "verification_breakdown": {},
                "needs_fix_policy": {"fix_through": state.norm_fix_through, "p1_floor_enforced": True},
                "report_path": None,
            }
        )


def _read_repair_delta_intents(_owner, state, _finish):
    state.delta_doc, state.delta_rel, delta_err = _owner._safe_load_json_arg(
        state.root_path, state.delta_intents, label="delta-intents", entity_id=state.entity_id
    )
    if delta_err is not None:
        return _finish(
            {
                "schema_version": _owner.SCHEMA,
                "ok": False,
                "task_id": state.validated_tid,
                "route": "blocked",
                "legacy_a_passthrough": False,
                "defect_class": "invalid_arguments",
                "action": "blocked",
                "local_repair_allowed": False,
                "reruns_3a_3b": False,
                "owning_stage": "3C",
                "return_stage": "3C",
                "reason_code": delta_err["reason_code"],
                "reason": f"invalid_delta_intents:{delta_err['reason_code']}",
                "diagnostics": [delta_err],
                "governed_handoff": None,
                "delta_governance": None,
                "upstream_reuse": {"upstream_reused": False, "reused_artifacts": []},
                "recurrence_analysis": {},
                "verification_breakdown": {},
                "needs_fix_policy": {"fix_through": state.norm_fix_through, "p1_floor_enforced": True},
                "report_path": None,
            }
        )


def _resolve_defect_run_directory(_owner, state, _finish):
    state.run_dir_path: Path | None = None
    if state.run_dir is not None and str(state.run_dir).strip():
        rd_target, _rd_rel, rd_err = _owner._resolve_contained_path(
            state.root_path, state.run_dir, label="run-dir", entity_id=state.entity_id
        )
        if rd_err is not None:
            return _finish(
                {
                    "schema_version": _owner.SCHEMA,
                    "ok": False,
                    "task_id": state.validated_tid,
                    "route": "blocked",
                    "legacy_a_passthrough": False,
                    "defect_class": "invalid_arguments",
                    "action": "blocked",
                    "local_repair_allowed": False,
                    "reruns_3a_3b": False,
                    "owning_stage": "5",
                    "return_stage": "5",
                    "reason_code": rd_err["reason_code"],
                    "reason": f"invalid_run_dir:{rd_err['reason_code']}",
                    "diagnostics": [rd_err],
                    "governed_handoff": None,
                    "delta_governance": None,
                    "upstream_reuse": {"upstream_reused": False, "reused_artifacts": []},
                    "recurrence_analysis": {},
                    "verification_breakdown": {},
                    "needs_fix_policy": {"fix_through": state.norm_fix_through, "p1_floor_enforced": True},
                    "report_path": None,
                }
            )
        state.run_dir_path = rd_target


def _classify_governed_repair_paths(_owner, state):
    state.delta_gov: dict[str, Any] | None = None
    if state.delta_doc is not None:
        state.delta_gov = _owner.validate_repair_task_delta(
            state.root_path,
            state.validated_tid,
            state.delta_doc,
            gate_res=state.gate_res,
            obligations=state.obligations,
        )

    # 7. Classify changed paths & declared gap categories (AC-1 vs AC-2).
    state.def_paths: list[str] = []
    state.def_stages: list[str] = []
    state.impl_paths: list[str] = []
    for p in state.cand_paths:
        cls, stg = _owner._classify_path(p, root_path=state.root_path)
        if cls == "definition":
            state.def_paths.append(p)
            state.def_stages.append(stg)
        else:
            state.impl_paths.append(p)

    state.gap_categories: list[str] = []
    for raw_cat in list(state.di.get("gap_categories") or []) + list(state.di.get("change_kinds") or []):
        cat = str(raw_cat or "").strip().lower()
        if not cat or cat == "pure_implementation":
            continue
        state.gap_categories.append(cat)
        mapped_stage = _owner._GAP_CATEGORY_STAGE.get(cat, "4")
        state.def_stages.append(mapped_stage)

    if state.delta_doc is not None:
        state.def_stages.append("3C")
        state.gap_categories.append("task_delta_required")


def _evaluate_authorized_defect_route(_owner, state, _finish):
    blocked = _verify_defect_fix_floor(_owner, state, _finish)
    if blocked is not None:
        return blocked
    blocked = _read_defect_input(_owner, state, _finish)
    if blocked is not None:
        return blocked
    blocked = _read_repair_delta_intents(_owner, state, _finish)
    if blocked is not None:
        return blocked
    blocked = _resolve_defect_run_directory(_owner, state, _finish)
    if blocked is not None:
        return blocked

    _defect_recovery_authority._collect_defect_recovery_authority(_owner, state)
    _defect_recovery_authority._collect_review_and_reuse_observations(_owner, state)
    _defect_local_checks._classify_local_defect_verification(_owner, state)
    _defect_local_checks._summarize_unfinished_defect_obligations(_owner, state)
    _defect_recovery_authority._summarize_defect_recurrence_and_cost(_owner, state)

    blocked = _defect_blocked_recovery._block_defect_policy_violations(_owner, state, _finish)
    if blocked is not None:
        return blocked
    blocked = _defect_blocked_recovery._block_disguised_defect_changes(_owner, state, _finish)
    if blocked is not None:
        return blocked
    blocked = _defect_blocked_recovery._observe_legacy_defect_route(_owner, state, _finish)
    if blocked is not None:
        return blocked
    blocked = _defect_blocked_recovery._observe_unavailable_defect_recovery(_owner, state, _finish)
    if blocked is not None:
        return blocked

    _classify_governed_repair_paths(_owner, state)
    if state.def_stages:
        return _defect_governed_handoff._format_governed_defect_handoff(_owner, state, _finish)
    return _defect_implementation_repair._format_implementation_repair(_owner, state, _finish)


def evaluate_defect_routing(
    _owner, root: Path | str, task_id: Any, *, run_dir: Path | str | None,
    defect_input: dict[str, Any] | str | Path | None,
    delta_intents: dict[str, Any] | str | Path | None, fix_through: str,
    changed_paths: list[str] | None, recovery_result: dict[str, Any] | None,
) -> dict[str, Any]:
    """Read-only zero-write defect classifier, anti-disguise guard, delta validator, and handoff reporter."""
    started = _owner.time.monotonic()

    def _finish(payload: dict[str, Any]) -> dict[str, Any]:
        elapsed = round(max(0.0, _owner.time.monotonic() - started), 6)
        metrics = dict(payload.get("metrics") or {})
        metrics["active_elapsed_seconds"] = elapsed
        metrics.setdefault("model_invocation_count", 0)
        metrics.setdefault("durable_model_invocation_count", 0)
        metrics.setdefault("reused_upstream_artifacts", 0)
        metrics.setdefault("rework_count", 0)
        payload["metrics"] = metrics
        payload["runtime_verified"] = False
        payload["default_b_enabled"] = False
        payload["flow_completed"] = False
        payload["cumulative_milestone_completed"] = False
        payload["global_knowledge_refresh"] = "forbidden"
        return payload

    root_path, validated_tid, blocked = _validate_defect_entry_path(_owner, root, task_id, _finish)
    if blocked is not None:
        return blocked

    state = DefectEvaluation(
        root_path, validated_tid, run_dir, defect_input, delta_intents, fix_through, changed_paths,
        recovery_result,
    )
    return _evaluate_authorized_defect_route(_owner, state, _finish)
