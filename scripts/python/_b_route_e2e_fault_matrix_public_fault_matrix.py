"""Public fault matrix."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _record_offline_harness_unavailable(_owner, root_path, diagnostics):
    alignment_report = _owner.alignment.audit_b_route_consumer_alignment(
        root_path,
        probe_temp_contracts=False,
    )
    if not alignment_report.get("ok"):
        for d in (alignment_report.get("diagnostics") or []):
            diagnostics.append(d)
    skip_diag = _owner._diag(
        _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
        _owner.codec.Stage.TARGET,
        "include_fault_harness",
        "include_fault_harness=True (real Windows fault & shared-change harness required for PASS)",
        False,
        None,
    )
    diagnostics.append(skip_diag)
    empty_skipped = {"ok": False, "status": "blocked", "skipped_by_flag": True, "diagnostics": [skip_diag]}
    matrices = {
        "windows_fault_injection_matrix": {
            **empty_skipped,
            "platform_evidence": {
                "os_name": _owner.os.name,
                "platform": _owner.platform.platform(),
                "python_version": _owner.sys.version,
                "used_real_windows_msvcrt_lock": False,
                "used_real_child_process_termination": False,
                "mock_os_exception_claimed_as_windows_proof": False,
            },
            "untested_windows_boundaries": list(_owner.UNTESTED_WINDOWS_BOUNDARIES),
        },
        "shared_task_and_scope_drift_matrix": dict(empty_skipped),
        "shared_change_flow_ab_evolution_matrix": dict(empty_skipped),
        "shared_evidence_and_authenticity_matrix": dict(empty_skipped),
        "page_knowledge_observability_parity_matrix": dict(empty_skipped),
    }
    return alignment_report, matrices


def _run_required_fault_matrices(_owner, root_path, diagnostics):
    with _owner._temp_workspace("nr410-workers-") as worker_tmp:
        handles = _owner._start_parallel_workers(
            worker_tmp,
            {
                "ac1": ("ac1_full", [str(root_path)]),
                "ac2": ("ac2_full", [str(root_path)]),
            },
        )
        try:
            alignment_report = _owner.alignment.audit_b_route_consumer_alignment(
                root_path,
                probe_temp_contracts=True,
            )
            ac3_res = _owner._run_ac3_shared_change_flow_ab_evolution_matrix(root_path)
            ac4_res = _owner._run_ac4_shared_evidence_and_authenticity_matrix(root_path)
            ac5_res = _owner._run_ac5_page_knowledge_observability_parity_matrix(root_path)
            worker_res = _owner._collect_parallel_workers(handles, timeout_sec=300.0)
        finally:
            _owner._cleanup_parallel_workers(handles)

    if not alignment_report.get("ok"):
        for d in (alignment_report.get("diagnostics") or []):
            diagnostics.append(d)

    matrices = {
        "windows_fault_injection_matrix": worker_res["ac1"],
        "shared_task_and_scope_drift_matrix": worker_res["ac2"],
        "shared_change_flow_ab_evolution_matrix": ac3_res,
        "shared_evidence_and_authenticity_matrix": ac4_res,
        "page_knowledge_observability_parity_matrix": ac5_res,
    }
    for m in matrices.values():
        for d in (m.get("diagnostics") or []):
            diagnostics.append(d)
    return alignment_report, matrices


def _collect_epic4_acceptance_status(
    _owner, root_path, diagnostics, include_fault_harness, alignment_report, matrices,
):
    all_matrices_ok = bool(include_fault_harness) and all(m.get("ok") for m in matrices.values())
    epic4_capabilities_verified = bool(alignment_report.get("ok")) and all_matrices_ok and not diagnostics

    evidence_locators = []
    for rel in (
        "scripts/python/_b_route_e2e_fault_matrix.py",
        "scripts/python/verify_b_route_e2e_fault_matrix.py",
        "scripts/python/_b_route_consumer_alignment.py",
        "scripts/python/tests/test_b_route_e2e_fault_matrix.py",
        "docs/workflows/b-route-e2e-fault-matrix.md",
    ):
        p = root_path / rel
        evidence_locators.append({
            "path": rel,
            "exists": p.is_file(),
            "sha256": _owner._file_sha(p) if p.is_file() else None,
        })

    ac_status = {
        "AC-1": "passed" if matrices["windows_fault_injection_matrix"].get("ok") else "blocked",
        "AC-2": "passed" if matrices["shared_task_and_scope_drift_matrix"].get("ok") else "blocked",
        "AC-3": "passed" if matrices["shared_change_flow_ab_evolution_matrix"].get("ok") else "blocked",
        "AC-4": "passed" if matrices["shared_evidence_and_authenticity_matrix"].get("ok") else "blocked",
        "AC-5": "passed" if matrices["page_knowledge_observability_parity_matrix"].get("ok") else "blocked",
        "AC-6": "passed" if epic4_capabilities_verified else "blocked",
    }

    align_diags = alignment_report.get("diagnostics") or []
    align_reason_code = (
        alignment_report.get("reason_code")
        or ("ok" if alignment_report.get("ok") else (align_diags[0].get("reason_code") if align_diags else _owner.codec.ReasonCode.CONFLICT.value))
    )
    pre_switch = alignment_report.get("pre_switch_coverage_report") or {}
    ac1_mat = matrices["windows_fault_injection_matrix"]
    ac1_stages = ac1_mat.get("stages") or {}
    ac2_checks = matrices["shared_task_and_scope_drift_matrix"].get("checks") or {}
    ac3_checks = matrices["shared_change_flow_ab_evolution_matrix"].get("checks") or {}
    ac4_checks = matrices["shared_evidence_and_authenticity_matrix"].get("checks") or {}
    return epic4_capabilities_verified, evidence_locators, ac_status, align_reason_code, pre_switch, ac1_mat, ac1_stages, ac2_checks, ac3_checks, ac4_checks


def _build_epic5_handoff(
    _owner, include_fault_harness, alignment_report, epic4_capabilities_verified, evidence_locators,
    ac_status, pre_switch, ac1_mat, ac1_stages, ac2_checks, ac3_checks, ac4_checks,
):
    handoff = {
        "epic4_capabilities_verified": epic4_capabilities_verified,
        "consumer_alignment_ok": bool(alignment_report.get("ok")),
        "fault_harness_executed": bool(include_fault_harness),
        "ac_status": ac_status,
        "consumer_coverage": {
            "counts": dict(pre_switch.get("counts") or {}),
            "group_summary": dict(pre_switch.get("group_summary") or {}),
            "epic4_alignment_ready": bool(pre_switch.get("epic4_alignment_ready", alignment_report.get("ok"))),
            "generic_b_route_ready_without_reward_hacks": bool(pre_switch.get("generic_b_route_ready_without_reward_hacks", False)),
            "switch_blocked": True,
            "switch_blocked_reasons": list(pre_switch.get("switch_blocked_reasons") or []),
        },
        "migration_readiness": {
            "epic4_capabilities_verified": epic4_capabilities_verified,
            "consumer_alignment_ok": bool(alignment_report.get("ok")),
            "default_b_enabled": False,
            "a_write_compatibility_retired": False,
            "switch_ready_now": False,
            "blocked_by_epic5_gates": [g["gate_id"] for g in _owner.EPIC5_DEFERRED_GATES],
        },
        "scope_evidence_summary": {
            "shared_task_multi_scope_verified": bool(ac2_checks.get("applicable_set_digest_expanded") and ac2_checks.get("all_entrypoints_consistent_block")),
            "flow_ab_evolution_verified": bool(ac3_checks.get("phase1_flow_a_fixed_passes_protocol_while_b_stays_future") and ac3_checks.get("phase2_incomplete_flow_b_blocks_completion")),
            "shared_test_reuse_and_isolation_verified": bool(ac4_checks.get("shared_test_executed_once_across_flows") and ac4_checks.get("per_test_isolated_dirs_zero_leak")),
            "cross_snapshot_splicing_rejected": bool(ac4_checks.get("cross_snapshot_splicing_rejected")),
            "authenticity_tiers_enforced": bool(ac4_checks.get("scene_method_without_input_event_rejected") and ac4_checks.get("fortest_backdoor_rejected") and ac4_checks.get("missing_manual_independent_signoff_rejected")),
            "protocol_fixture_is_not_reward_gameplay_acceptance": True,
            "runtime_verified": False,
        },
        "windows_fault_summary": {
            "ok": bool(ac1_mat.get("ok")),
            "platform_evidence": dict(ac1_mat.get("platform_evidence") or {}),
            "windows_lock_contention_ok": bool((ac1_mat.get("windows_lock_contention") or {}).get("ok")),
            "stage_outcomes": {k: bool(v.get("ok")) for k, v in ac1_stages.items()} if isinstance(ac1_stages, dict) else {},
        },
        "evidence_locators": evidence_locators,
        "untested_windows_boundaries": list(_owner.UNTESTED_WINDOWS_BOUNDARIES),
        "epic5_deferred_gates": [dict(g) for g in _owner.EPIC5_DEFERRED_GATES],
        **_owner.INVARIANTS,
    }
    return handoff


def _assemble_fault_matrix_report(
    _owner, started, root_path, diagnostics, alignment_report, matrices, epic4_capabilities_verified,
    align_reason_code, handoff,
):
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "ok": epic4_capabilities_verified,
        "status": "passed" if epic4_capabilities_verified else "blocked",
        "reason_code": "ok" if epic4_capabilities_verified else (diagnostics[0]["reason_code"] if diagnostics else _owner.codec.ReasonCode.CONFLICT.value),
        "elapsed_seconds": round(_owner.time.monotonic() - started, 3),
        "root": root_path.as_posix(),
        "epic4_capabilities_verified": epic4_capabilities_verified,
        "consumer_alignment_summary": {
            "ok": bool(alignment_report.get("ok")),
            "status": alignment_report.get("status"),
            "epic4_alignment_ready": bool(alignment_report.get("epic4_alignment_ready", alignment_report.get("ok"))),
            "reason_code": align_reason_code,
        },
        **matrices,
        "epic5_handoff_readiness_report": handoff,
        "diagnostics": diagnostics,
        **_owner.INVARIANTS,
        "invariants": dict(_owner.INVARIANTS),
    }


def run_b_route_e2e_fault_matrix(_owner, root: Path | str, *, include_fault_harness: bool) -> dict[str, Any]:
    """Run the Story 4.10 read-only E2E Windows fault & shared-change matrix + Epic 5 handoff."""
    started = _owner.time.monotonic()
    root_path = _owner.observability._validate_root(root)
    diagnostics: list[dict[str, _owner.Any]] = []

    if not include_fault_harness:
        alignment_report, matrices = _record_offline_harness_unavailable(_owner, root_path, diagnostics)
    else:
        (alignment_report, matrices) = _run_required_fault_matrices(_owner, root_path, diagnostics)

    epic4_capabilities_verified, evidence_locators, ac_status, align_reason_code, pre_switch, ac1_mat, ac1_stages, ac2_checks, ac3_checks, ac4_checks = _collect_epic4_acceptance_status(
        _owner, root_path, diagnostics, include_fault_harness, alignment_report, matrices,
    )

    handoff = _build_epic5_handoff(
        _owner, include_fault_harness, alignment_report, epic4_capabilities_verified, evidence_locators,
        ac_status, pre_switch, ac1_mat, ac1_stages, ac2_checks, ac3_checks, ac4_checks,
    )

    return _assemble_fault_matrix_report(
        _owner, started, root_path, diagnostics, alignment_report, matrices, epic4_capabilities_verified,
        align_reason_code, handoff,
    )
