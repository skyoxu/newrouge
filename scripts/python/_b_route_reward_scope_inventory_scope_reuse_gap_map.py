"""Scope reuse gap map."""

from __future__ import annotations

from _b_route_reward_scope_inventory_scope_handoff_inventory import _inspect_scope_handoffs_and_task_refs
from pathlib import Path
from typing import Any


def _read_scope_contract_flows(_owner, parsed_json, diagnostics):
    m1_full = parsed_json.get("docs/testing/mvg/m1-full.json")
    m1_critical = parsed_json.get("docs/testing/mvg/m1-critical.json")
    reward_pilot = parsed_json.get("docs/testing/mvg/reward-pilot.json")

    target_flow: dict[str, _owner.Any] | None = None
    if isinstance(m1_full, dict):
        for flow in m1_full.get("flows", []):
            if isinstance(flow, dict) and flow.get("id") == _owner.TARGET_FLOW_ID:
                target_flow = flow
                break
    if target_flow is None:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            _owner.TARGET_FLOW_ID,
            f"flow '{_owner.TARGET_FLOW_ID}' present in docs/testing/mvg/m1-full.json",
            "missing",
            "docs/testing/mvg/m1-full.json",
        ))
        target_flow = {}

    critical_has_target = False
    if isinstance(m1_critical, dict):
        critical_has_target = any(
            isinstance(f, dict) and f.get("id") == _owner.TARGET_FLOW_ID
            for f in m1_critical.get("flows", [])
        )
    if not critical_has_target:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            _owner.TARGET_FLOW_ID,
            f"flow '{_owner.TARGET_FLOW_ID}' present in docs/testing/mvg/m1-critical.json",
            "missing",
            "docs/testing/mvg/m1-critical.json",
        ))

    flow_test_ids = [str(t) for t in target_flow.get("test_ids", []) if isinstance(t, str)]
    missing_reward_tests = [t for t in _owner.EXPECTED_REWARD_TEST_IDS if t not in flow_test_ids]
    if missing_reward_tests:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
            _owner.codec.Stage.CONTENT,
            _owner.TARGET_FLOW_ID,
            list(_owner.EXPECTED_REWARD_TEST_IDS),
            {"flow_test_ids": flow_test_ids, "missing": missing_reward_tests},
            "docs/testing/mvg/m1-full.json",
        ))

    tests_by_id: dict[str, dict[str, _owner.Any]] = {}
    if isinstance(m1_full, dict):
        for t in m1_full.get("tests", []):
            if isinstance(t, dict) and isinstance(t.get("id"), str):
                tests_by_id[t["id"]] = t
    return m1_full, reward_pilot, target_flow, critical_has_target, flow_test_ids, tests_by_id


def _map_scope_covered_tests(_owner, diagnostics, flow_test_ids, tests_by_id, root):
    mapped_tests: list[dict[str, _owner.Any]] = []
    for tid in flow_test_ids:
        tinfo = tests_by_id.get(tid, {})
        tpath = tinfo.get("path")
        verified_on_disk = False
        if not isinstance(tpath, str) or not tpath.strip():
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                _owner.codec.Stage.CONTENT,
                tid,
                "valid repository-relative test path in docs/testing/mvg/m1-full.json",
                tpath,
                "docs/testing/mvg/m1-full.json",
            ))
        else:
            try:
                raw_t = _owner._safe_read_bytes(root, tpath, allow_logs=False)
                raw_t.decode("utf-8-sig", errors="strict")
                verified_on_disk = True
            except _owner.codec.CodecError as exc:
                diagnostics.append(exc.diagnostic.to_dict())
            except UnicodeDecodeError as exc:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.INVALID_UTF8,
                    _owner.codec.Stage.CONTENT,
                    tpath,
                    "valid UTF-8 encoded mapped test file",
                    str(exc)[:200],
                    tpath,
                ))
            except (OSError, ValueError) as exc:
                diagnostics.append(_owner._diag(
                    _owner._classify_read_exc(exc),
                    _owner.codec.Stage.PATH,
                    tpath,
                    "existing readable mapped test file without reparse",
                    str(exc)[:200],
                    tpath,
                ))
        mapped_tests.append({
            "test_id": tid,
            "kind": tinfo.get("kind"),
            "evidence_level": tinfo.get("evidence_level"),
            "path": tpath,
            "state": tinfo.get("state"),
            "verified_on_disk": verified_on_disk,
        })
    return mapped_tests


def _audit_ac1_reuse_gap_map(_owner, root: Path, parsed_json: dict[str, Any], file_digests: dict[str, dict[str, Any]], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    m1_full, reward_pilot, target_flow, critical_has_target, flow_test_ids, tests_by_id = _read_scope_contract_flows(
        _owner, parsed_json, diagnostics,
    )

    mapped_tests = _map_scope_covered_tests(_owner, diagnostics, flow_test_ids, tests_by_id, root)

    (flow_handoffs, inspected_task_refs, pilot_flow_ids) = _inspect_scope_handoffs_and_task_refs(
        _owner, m1_full, parsed_json, reward_pilot, target_flow,
    )

    return {
        "target_flow_id": _owner.TARGET_FLOW_ID,
        "critical_manifest_contains_target_flow": critical_has_target,
        "pilot_manifest_flow_ids": pilot_flow_ids,
        "requirement_ids": [str(r) for r in target_flow.get("requirement_ids", []) if isinstance(r, str)],
        "capability_refs": [str(c) for c in target_flow.get("capability_refs", []) if isinstance(c, str)],
        "flow_task_ids": [int(x) for x in target_flow.get("task_ids", []) if type(x) is int],
        "expected_reward_test_ids": list(_owner.EXPECTED_REWARD_TEST_IDS),
        "mapped_tests": mapped_tests,
        "flow_handoffs": flow_handoffs,
        "inspection_reference_tasks": {
            "task_ids": list(_owner.INSPECTION_REFERENCE_TASK_IDS),
            "role": "inspection_reference_only",
            "is_new_task_allocation": False,
            "mandatory_rebuild_or_rerun_count": None,
            "entries": inspected_task_refs,
        },
        "tracked_file_digests": [file_digests[rel] for rel in _owner.TRACKED_INVENTORY_FILES if rel in file_digests],
    }
