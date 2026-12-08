"""Evidence reuse reuse result."""

from __future__ import annotations


def _format_reused_test_evidence(
    _owner, prior_run_dir, matched_entry, prior_receipt, raw_ev, original_ts, test_id, kind,
    current_identity, cur_sem, referencing_flow_ids, requirement_routes, rejections,
):
    reused_from_run_id = str(
        matched_entry.get("reused_from_run_id")
        or prior_receipt.get("run_id")
        or prior_run_dir.name
    )
    reused_evidence_id = str(
        matched_entry.get("reused_evidence_id")
        or prior_receipt.get("receipt_id")
    )

    routes = list(requirement_routes or [])
    req_ids = sorted({r["requirement_id"] for r in routes if isinstance(r, dict) and isinstance(r.get("requirement_id"), str)})
    obs_roles = sorted({r["observable_role"] for r in routes if isinstance(r, dict) and r.get("observable_role")})
    passed_cases = max(
        0,
        int(raw_ev.get("tests", 0)) - int(raw_ev.get("failed", 0)) - int(raw_ev.get("skipped", 0)),
    )
    reused_entry = {
        "id": test_id,
        "kind": kind,
        "evidence_level": current_identity["evidence_level"],
        "manifest_evidence_level": current_identity["manifest_evidence_level"],
        "evidence_authenticity": cur_sem.get("evidence_authenticity", "protocol_fixture"),
        "command": list(matched_entry.get("command") or []),
        "command_record": matched_entry.get("command_record"),
        "exit_code": 0,
        "status": "passed",
        "passed_cases": passed_cases,
        "failed_cases": 0,
        "skipped_cases": 0,
        "log_path": matched_entry.get("log_path") or matched_entry.get("log") or "",
        "report_paths": list(raw_ev.get("reports") or matched_entry.get("report_paths") or []),
        "input_authenticity": matched_entry.get("input_authenticity") or {"checked": False, "valid": True, "reason": "reused"},
        "evidence_reason": "reused_verified_same_snapshot_evidence",
        "reused": True,
        "freshly_executed": False,
        "reused_from_run_id": reused_from_run_id,
        "reused_evidence_id": reused_evidence_id,
        "original_executed_at": original_ts,
        "match_reason": "exact_snapshot_input_semantics_and_toolchain_identity_match",
        "referencing_flow_ids": sorted(set(referencing_flow_ids)),
        "requirement_ids": req_ids,
        "observable_roles": obs_roles,
        "requirement_routes": routes,
        "test_identity": current_identity,
        "build_reuse": {
            "reused": False,
            "kind": "dotnet_build" if kind == "dotnet" else "godot_prewarm",
            "reason_code": "skipped_due_to_test_evidence_reuse",
            "reason": "Test execution was satisfied by verified same-snapshot test evidence reuse",
            "build_reuse_implies_test_pass": False,
            "reserved_budget_claimed_as_savings": False,
        },
        "state_isolation": {
            "isolated": True,
            "pollution_detected": False,
            "reason_code": "reused_read_only_evidence",
            "reason": "No child process executed; verified read-only evidence reused",
            "modified_files": [],
            "added_files": [],
            "deleted_files": [],
        },
        "elapsed_seconds": 0.0,
    }
    return {
        "reused": True,
        "reused_entry": reused_entry,
        "rejections": rejections,
        "manual_satisfied_by_machine_reuse": False,
        "planning_adoption_interchangeable": False,
    }


def _empty_test_reuse_result(_owner, rejections):
    return {
        "reused": False,
        "reused_entry": None,
        "rejections": rejections,
        "manual_satisfied_by_machine_reuse": False,
        "planning_adoption_interchangeable": False,
    }
