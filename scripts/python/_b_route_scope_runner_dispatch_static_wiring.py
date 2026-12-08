"""Scope runner dispatch static wiring."""

from __future__ import annotations


def _execute_scoped_static_wiring(_owner, state):
    if state.has_static_wiring:
        if _owner.time.monotonic() >= state.deadline:
            state.receipt["not_run"].append({
                "id": "static-wiring:scoped",
                "obligation_id": "static-wiring:scoped",
                "tier": state.sw_tier,
                "kind": "static-wiring",
                "evidence_level": "static-wiring",
                "reason_code": "timeout_budget_exhausted",
                "reason": "Global runtime budget exhausted",
                "blocking_current_delivery": True,
            })
        else:
            sw_mono = _owner.time.monotonic()
            sw_result = _owner.inspect_scoped_static_wiring(
                state.execution_root,
                scene_paths=state.scene_paths,
                adapter_paths=state.adapter_paths,
                binding_objects=state.binding_objects,
            )
            sw_elapsed = round(max(0.0, _owner.time.monotonic() - sw_mono), 4)
            sw_finished = _owner._now()
            state.receipt["static_wiring"] = sw_result
            sw_dir = state.out / "static-wiring"
            sw_report_path = sw_dir / "report.json"
            sw_cmd_path = sw_dir / "command.json"
            _owner._write_json(sw_report_path, sw_result)
            _owner._write_json(sw_cmd_path, {
                "id": "static-wiring:scoped",
                "kind": "static-wiring",
                "evidence_level": "static-wiring",
                "cwd": str(state.execution_root),
                "scenes_inspected": sw_result["scenes_inspected"],
                "adapters_inspected": sw_result["adapters_inspected"],
                "exit_code": 0 if sw_result["wiring_static_ok"] else 1,
                "finished_at": sw_finished,
                "elapsed_seconds": sw_elapsed,
                "report_paths": [str(sw_report_path)],
            })
            sw_ok = bool(sw_result["wiring_static_ok"])
            state.receipt["executed_tests"].append({
                "id": "static-wiring:scoped",
                "obligation_id": "static-wiring:scoped",
                "tier": state.sw_tier,
                "kind": "static-wiring",
                "evidence_level": "static-wiring",
                "manifest_evidence_level": "static-wiring",
                "evidence_authenticity": "real_static_inspection",
                "command": ["static-wiring-inspector", *sw_result["scenes_inspected"], *sw_result["adapters_inspected"]],
                "command_record": str(sw_cmd_path),
                "exit_code": 0 if sw_ok else 1,
                "status": "passed" if sw_ok else "failed",
                "passed_cases": len(sw_result["scenes_inspected"]) + len(sw_result["adapters_inspected"]) if sw_ok else 0,
                "failed_cases": len(sw_result["findings"]),
                "skipped_cases": 0,
                "log_path": str(sw_report_path),
                "report_paths": [str(sw_report_path)],
                "input_authenticity": {"checked": False, "valid": True, "reason": "static_wiring"},
                "evidence_reason": "verified" if sw_ok else "static_wiring_failed",
                "reused": False,
                "freshly_executed": True,
                "original_executed_at": sw_finished,
                "referencing_flow_ids": sorted(state.selected_flows),
                "elapsed_seconds": sw_elapsed,
            })
            if not sw_ok:
                state.deterministic_failed_id = "static-wiring:scoped"
