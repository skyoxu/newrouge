"""Defect routing defect local checks."""

from __future__ import annotations

from typing import Any


def _classify_local_defect_verification(_owner, state):
    state.local_in = state.di.get("local_verification") if isinstance(state.di.get("local_verification"), dict) else {}
    raw_local_status = str(state.local_in.get("status") or "").strip().lower()
    if raw_local_status in {"pass", "passed", "ok"}:
        state.local_status = "passed"
    elif raw_local_status in {"fail", "failed"}:
        state.local_status = "failed"
    elif raw_local_status == "blocked":
        state.local_status = "blocked"
    elif state.durable_info["latest_status"] == "ok":
        state.local_status = "passed"
    elif state.durable_info["latest_status"] in {"fail", "stopped", "indeterminate"}:
        state.local_status = "failed"
    else:
        state.local_status = "pending"

    state.required_self_checks = [
        f"py -3 -B scripts/python/dev_cli.py run-acceptance-preflight --task-id {state.validated_tid}",
        "py -3 -B scripts/python/dev_cli.py run-local-hard-checks-preflight",
    ]
    state.required_regressions = sorted(
        set(state.obligations["implemented_test_files"])
        | set(state.obligations["planned_test_files"])
        | set(state.obligations["other_verification_refs"])
    )
    state.manual_items = list(state.obligations["manual_obligations"])
    if isinstance(state.di.get("manual_obligations"), list):
        for m in state.di["manual_obligations"]:
            if isinstance(m, str) and m.strip() and m.strip() not in state.manual_items:
                state.manual_items.append(m.strip())


def _summarize_unfinished_defect_obligations(_owner, state):
    state.incomplete_obligations: list[dict[str, Any]] = []
    executed_tests = {_owner._norm_rel(str(x)) for x in list(state.local_in.get("executed_tests") or []) if str(x).strip()}
    for ptest in state.obligations["planned_test_files"]:
        state.incomplete_obligations.append({"kind": "planned_test", "ref": ptest, "status": "pending"})
    for itest in state.obligations["implemented_test_files"]:
        if state.local_status != "passed" or (executed_tests and itest not in executed_tests):
            state.incomplete_obligations.append(
                {
                    "kind": "applicable_regression",
                    "ref": itest,
                    "status": "blocked" if state.local_status in {"failed", "blocked"} else "pending",
                }
            )
    if state.obligations["applicable_flow_ids"]:
        state.incomplete_obligations.append(
            {
                "kind": "runtime_mvg_verification",
                "flows": list(state.obligations["applicable_flow_ids"]),
                "status": "pending" if state.rec_res.get("ok") else "blocked",
            }
        )
    for mitem in state.manual_items:
        state.incomplete_obligations.append({"kind": "manual_obligation", "description": mitem, "status": "pending"})
    for bf in state.needs_fix_eval.get("must_fix_blocking_findings") or []:
        state.incomplete_obligations.append(
            {
                "kind": "needs_fix_blocking_finding",
                "finding_id": bf["finding_id"],
                "severity": bf["severity"],
                "status": "blocked",
            }
        )

    state.verification_breakdown = {
        "local_verification": {
            "status": state.local_status,
            "required_local_self_checks": state.required_self_checks,
            "required_applicable_regressions": state.required_regressions,
            "executed_tests": sorted(executed_tests),
            "never_skips_readiness": True,
            "never_skips_applicable_regressions": True,
        },
        "runtime_verification": {
            "status": "pending" if state.rec_res.get("ok") else "blocked",
            "runtime_verified": False,
            "required_mvg_flows": list(state.obligations["applicable_flow_ids"]),
            "pending_reason": "local_repair_does_not_establish_runtime_engine_verification",
        },
        "manual_obligations": {
            "status": "pending" if state.manual_items else "not_applicable",
            "items": state.manual_items,
        },
        "incomplete_obligations": state.incomplete_obligations,
    }
