"""Scope runner dispatch state."""

from __future__ import annotations

from typing import Any
import _b_route_scope_runner_scheduled_receipt_requests as _scheduled_receipt_requests


def _initialize_scoped_dispatch(_owner, state):
    state.base_env = dict(_owner.os.environ)
    state.base_env["GDUNIT_STRICT_EXIT_CODE"] = "1"
    state.base_env.pop("MVG_INPUT_CHALLENGE", None)

    state.deterministic_failed_id: str | None = None
    state.pollution_detected = False
    state.polluted_test_id: str | None = None
    state.pre_snapshot_hashes = _owner.evidence_reuse.capture_snapshot_file_hashes(state.execution_root)
    state.reserved_dispatches = len(state.scoped_other_scripts) + len(state.run_test_specs)


def _collect_per_test_relevant_paths(_owner, state, spec_row: dict[str, Any]) -> list[str]:
    t_obj = spec_row["test"]
    paths_set: set[str] = set()
    t_path = str(t_obj.get("path") or "").strip().replace("\\", "/")
    while t_path.startswith("./"):
        t_path = t_path.removeprefix("./")
    if t_path:
        paths_set.add(t_path)
        if t_obj.get("kind") == "gdunit" or t_path.lower().endswith((".gd", ".tscn", ".tres")):
            paths_set.update(_owner.evidence_reuse._collect_gd_transitive_files(state.execution_root, t_path))
    for extra in t_obj.get("relevant_paths") or []:
        if isinstance(extra, str) and extra.strip():
            clean = extra.strip().replace("\\", "/")
            while clean.startswith("./"):
                clean = clean.removeprefix("./")
            if clean:
                paths_set.add(clean)
    return sorted(paths_set)


def _select_runtime_dispatch_inputs(_owner, state):
    state.dotnet_specs = [s for s in state.run_test_specs if s["test"]["kind"] == "dotnet"]
    state.gdunit_specs = [s for s in state.run_test_specs if s["test"]["kind"] == "gdunit"]
    state.reuse_candidates = list(state.reuse_evidence_from or [])


def _allow_scope_execution(_owner, state) -> bool:
    if state.mode != "run":
        comparison_revision = state.revision if state.snapshot_mode == "commit" else _owner._git_output(state.root, "rev-parse", "HEAD")
        cpaths, unknown = _owner._changed_paths_for_recommendation(
            state.root, state.base_arg, comparison_revision, workspace=state.snapshot_mode == "workspace"
        )
        rec_info = _owner.recommend(state.manifest_doc, cpaths, unknown_reason=unknown)
        rec_info["comparison_target"] = (
            state.receipt.get("source_revision") or "workspace" if state.snapshot_mode == "workspace" else state.revision
        )
        rec_info["includes_working_changes"] = state.snapshot_mode == "workspace"
        state.summary["recommendation"] = rec_info
        _scheduled_receipt_requests._append_all_scheduled_to_not_run(_owner, state, "non_execution_mode", f"mode={state.mode}; tests not executed")
        state.receipt["status"] = "planned" if state.mode == "plan" else "recommended"
        state.receipt["reason_code"] = "ok"
        state.receipt["reason"] = "Non-execution mode; runtime_verified remains false"
        state.exit_code = 0
        return False
    return True


def _check_scope_durable_stop_loss(_owner, state) -> bool:
    task_id_set = set((state.scope_doc.get("delivery_boundary") or {}).get("in_scope_task_ids") or [])
    for obl in state.scope_doc.get("obligations") or []:
        if isinstance(obl, dict) and obl.get("tier") in {"existing_required", "current_new"}:
            for tid in obl.get("task_ids") or []:
                if type(tid) is int and tid >= 1:
                    task_id_set.add(tid)
    if state.is_superset:
        for flow in state.manifest_doc.get("flows") or []:
            if isinstance(flow, dict):
                for tid in flow.get("task_ids") or []:
                    if type(tid) is int and tid >= 1:
                        task_id_set.add(tid)
    state.in_scope_tasks = sorted(task_id_set)
    durable_sl = _owner._check_durable_stop_loss(state.root, state.in_scope_tasks)
    state.receipt["stop_loss"] = durable_sl
    if durable_sl["triggered"]:
        first_sig = durable_sl["signals"][0]
        sl_reason = f"stopped_by_durable_stop_loss:{first_sig['blocked_by']}:{first_sig['blocking_reason']}"
        durable_sl["skipped_test_ids"] = _scheduled_receipt_requests._append_all_scheduled_to_not_run(_owner, state, "stop_loss_active", sl_reason)
        state.receipt["status"] = "blocked"
        state.receipt["reason_code"] = "stop_loss_active"
        state.receipt["reason"] = sl_reason
        return False
    return True
