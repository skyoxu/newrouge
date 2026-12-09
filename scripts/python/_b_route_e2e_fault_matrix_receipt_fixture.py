"""Receipt fixture."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _seal_receipt_doc(_owner, receipt: dict[str, Any]) -> dict[str, Any]:
    body = {k: v for k, v in receipt.items() if k not in _owner.scope_runner._VOLATILE_RECEIPT_FIELDS}
    receipt["receipt_id"] = _owner.codec.canonical_digest(body)
    return receipt


def _write_raw_trx(_owner, root: Path, run_dir_rel: str, step_id: str, selector: str, *, passed: int, failed: int, skipped: int) -> str:
    rel = f"{run_dir_rel}/{step_id}/results.trx"
    total = passed + failed + skipped
    if total == 0:
        xml = '<TestRun><Counters total="0" passed="0" failed="0"/></TestRun>'
    else:
        outcome = "Passed" if (failed == 0 and skipped == 0) else ("Failed" if failed > 0 else "NotExecuted")
        xml = (
            f'<TestRun><UnitTestResult testName="{selector}.TestCase" outcome="{outcome}"/>'
            f'<Counters total="{total}" passed="{passed}" failed="{failed}" notExecuted="{skipped}"/></TestRun>'
        )
    _owner._put_bytes(root, rel, xml)
    return rel


def _write_raw_gdunit_xml(_owner, root: Path, run_dir_rel: str, step_id: str, suite: str, *, tests: int, failures: int, skipped: int) -> str:
    rel = f"{run_dir_rel}/{step_id}/results.xml"
    body = ""
    if tests > 0:
        if failures > 0:
            body = f'<testcase name="test_case" classname="{suite}"><failure message="failed"/></testcase>'
        elif skipped > 0:
            body = f'<testcase name="test_case" classname="{suite}"><skipped/></testcase>'
        else:
            body = f'<testcase name="test_case" classname="{suite}"/>'
    xml = f'<testsuites><testsuite name="{suite}" tests="{tests}" failures="{failures}" errors="0" skipped="{skipped}">{body}</testsuite></testsuites>'
    _owner._put_bytes(root, rel, xml)
    return rel


def _write_synthetic_real_receipt(_owner, root: Path, run_id: str, *, scope: dict[str, Any], manifest_rel: str, snapshot_digest: str, source_revision: str, executed_tests: list[dict[str, Any]], runtime_verified: bool, protocol_fixture_only: bool) -> str:
    run_dir_rel = f"logs/ci/mvg-acceptance/{run_id}"
    m_sha = _owner.manifest_sha256((root / manifest_rel).read_bytes()) if (root / manifest_rel).is_file() else None
    passed_count = sum(1 for t in executed_tests if t.get("status") == "passed")
    failed_count = sum(1 for t in executed_tests if t.get("status") != "passed")
    receipt = {
        "schema_version": _owner.scope_runner.RECEIPT_SCHEMA,
        "receipt_id": "",
        "run_id": run_id,
        "scope_id": scope["scope_id"],
        "input_set_digest": scope["input_set_digest"],
        "manifest": manifest_rel,
        "manifest_sha256": m_sha,
        "source_revision": source_revision,
        "snapshot_digest": snapshot_digest,
        "workspace_dirty": False,
        "mode": "run",
        "status": "passed" if failed_count == 0 else "failed",
        "reason_code": "ok" if failed_count == 0 else "failed",
        "reason": "ok" if failed_count == 0 else "failed",
        "automated_scope_passed": failed_count == 0,
        "runtime_verified": bool(runtime_verified) and not protocol_fixture_only and failed_count == 0,
        "execution_strategy_used": "scoped",
        "superset_executed": False,
        "selective_execution_claimed": False,
        "superset_extra_tests": [],
        "requested_tests": [t["id"] for t in executed_tests],
        "executed_tests": executed_tests,
        "not_run": [],
        "manual_obligations": list(scope.get("manual_obligations") or []),
        "out_of_scope_future_obligations": list(scope.get("out_of_scope_future") or []),
        "challenges": [],
        "evidence_tiers": _owner.scope_runner._build_evidence_tiers_summary(executed_tests, [], list(scope.get("manual_obligations") or [])),
        "static_wiring": {"applicable": True, "wiring_static_ok": True, "scenes_inspected": ["Game.Godot/Scenes/Reward.tscn"], "adapters_inspected": ["Game.Godot/Scripts/Reward/RewardOfferProvider.cs"], "findings": []},
        "stop_loss": {"triggered": False, "source": None, "signals": [], "task_ids": [], "failed_prerequisite_id": None, "skipped_test_ids": []},
        "drift": {"pre_run_valid": True, "post_run_valid": True, "drift_detected": False, "invalidated_obligations": [], "invalidated_flows": [], "replacement_scope_id": None},
        "lease": {"acquired": True, "scope_keys": [], "uses_global_writer_lock": False, "lock_conflict": False},
        "build_artifacts": {"dotnet_build": None, "godot_prewarm": None},
        "reuse_rejections": [],
        "reuse_summary": {
            "build_reuses": 0, "reused_test_count": 0, "executed_test_count": len(executed_tests),
            "rejected_reuse_count": 0, "unique_test_identities": len(executed_tests),
            "requirement_routes_covered": [], "isolation_checked": True, "pollution_detected": False,
        },
        "environment": {
            "protocol_fixture_only": protocol_fixture_only,
            "evidence_role": "workflow_adapter_protocol_only" if protocol_fixture_only else "real_engine_runtime",
            "godot_bin": "godot.exe", "dotnet_bin": "dotnet.exe",
        },
        "counts": {"requested": len(executed_tests), "executed": len(executed_tests), "passed": passed_count, "failed": failed_count, "not_run": 0, "skipped": 0},
        "observed_active_elapsed_seconds": 0.5,
        "reserved_dispatches": len(executed_tests),
        "observed_dispatches": len(executed_tests),
        "generated_at": "2026-11-26T00:00:00Z",
        "finished_at": "2026-11-26T00:00:01Z",
    }
    _owner._seal_receipt_doc(receipt)
    _owner._put_json(root, f"{run_dir_rel}/input-manifest.json", {
        "mode": "main", "source_revision": source_revision, "snapshot_digest": snapshot_digest, "files": {},
    })
    rel = f"{run_dir_rel}/coverage-receipt.json"
    _owner._put_json(root, rel, receipt)
    return rel


def _write_verified_ch7_report(_owner, root: Path, rel: str, flow_id: str, input_set_digest: str, meta: dict[str, Any]) -> str:
    _owner._put_json(root, rel, {
        "schema_version": _owner.ch7_slice.SCHEMA,
        "ok": True,
        "target_flow_id": flow_id,
        "input_set_digest": input_set_digest,
        "ui_applicability": "applicable",
        "wiring_inspection": {
            "wiring_static_ok": True,
            "scenes_inspected": [meta["scene_a"]],
            "adapters_inspected": [meta["adapter_a"]],
            "findings": [],
        },
        "governed_gap_routing": [],
        "verified_items": [{"id": "ui-reward-claim"}],
        "pending_items": [],
        "blocked_items": [],
        "manual_items": [],
    })
    return rel
