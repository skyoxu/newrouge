"""Stage3b closed paths."""

from __future__ import annotations

from _b_route_reward_no_task_adoption_stage3b_gate_checks import _verify_bound_stage3b_gate_controls
from _b_route_reward_no_task_adoption_stage3b_gate_checks import _verify_stage3b_recovery_not_promoted
from _b_route_reward_no_task_adoption_stage3b_gate_checks import _verify_unresolved_reward_governance_controls
from _b_route_reward_no_task_adoption_stage3b_guard_fixtures import _construct_stage3b_control_fixture
from _b_route_reward_no_task_adoption_stage3b_guard_fixtures import _verify_cli_mutation_denominator
from _b_route_reward_no_task_adoption_stage3b_guard_fixtures import _verify_readiness_control_without_minimum_inputs
from _b_route_reward_no_task_adoption_stage3b_guard_fixtures import _verify_task_progress_scope_control
from pathlib import Path
from typing import Any


def _verify_stage3b_closed_output_namespace(_owner, diagnostics, root, commit_doc, operation_id):
    closure = {
        "input_stage": "3b",
        "target_flow_key": _owner.EXPECTED_LOGICAL_FLOW_KEY,
        "adopted_flow_id": _owner.EXPECTED_FLOW_ID,
        "input_identity": _owner.EXPECTED_INPUT_IDENTITY_3B,
        "source_manifest_digest": _owner.EXPECTED_SOURCE_MANIFEST_DIGEST,
        "required_inputs": [
            _owner.INCREMENTAL_GDD_PATH,
            _owner.REWARD_SOURCE_SET_PATH,
            _owner.RETAINED_3A_ACCOUNT_REPORT,
            _owner.RETAINED_3A_AUDIT_REPORT,
            _owner.RETAINED_3B_CONTRACT,
        ],
        "optional_legacy_context": {
            "role": "optional_reuse_context_only",
            "legacy_task_ids": list(_owner.LEGACY_REWARD_TASK_IDS),
            "required_for_3b": False,
        },
        "change_scope_task_required": False,
        "change_scope_readiness_required": False,
        "real_taskmaster_emptied": False,
        "governance_files_deleted": False,
        "contract_samples_substitute_for_real_adoption": False,
    }

    # Verify retained prepared.json, admission-review.json, and commit_doc.authority bind exact same 760b00ef... prepared.json
    prep_doc, prep_dg, _ = _owner._safe_read_json(
        root, _owner.RETAINED_3B_PREPARED, diagnostics, allow_logs=True, optional=True
    )
    admit_doc, _, _ = _owner._safe_read_json(
        root, _owner.RETAINED_3B_ADMISSION, diagnostics, allow_logs=True, optional=True
    )
    if prep_doc is not None:
        if not isinstance(prep_doc, dict) or prep_doc.get("input_identity") != _owner.EXPECTED_INPUT_IDENTITY_3B:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.CONTENT,
                _owner.RETAINED_3B_PREPARED,
                _owner.EXPECTED_INPUT_IDENTITY_3B,
                (prep_doc or {}).get("input_identity") if isinstance(prep_doc, dict) else type(prep_doc).__name__,
                _owner.RETAINED_3B_PREPARED,
            ))
        if isinstance(commit_doc, dict):
            auth_prep_dgs = [
                row.get("after_digest")
                for row in (commit_doc.get("authority") or [])
                if isinstance(row, dict) and row.get("path") == _owner.RETAINED_3B_PREPARED
            ]
            if auth_prep_dgs != [prep_dg]:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.DIGEST_MISMATCH,
                    _owner.codec.Stage.REFERENCE,
                    _owner.RETAINED_3B_PREPARED,
                    prep_dg,
                    auth_prep_dgs,
                    f"docs/planning/b-route/commits/{operation_id}.json",
                ))
    if isinstance(admit_doc, dict):
        seed_id = (admit_doc.get("seed") or {}).get("input_identity") if isinstance(admit_doc.get("seed"), dict) else None
        if admit_doc.get("analysis_identity_sha256") != _owner.EXPECTED_INPUT_IDENTITY_3B or seed_id != _owner.EXPECTED_INPUT_IDENTITY_3B:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.DIGEST_MISMATCH,
                _owner.codec.Stage.CONTENT,
                _owner.RETAINED_3B_ADMISSION,
                _owner.EXPECTED_INPUT_IDENTITY_3B,
                {"analysis_identity_sha256": admit_doc.get("analysis_identity_sha256"), "seed_input_identity": seed_id},
                _owner.RETAINED_3B_ADMISSION,
            ))
    return closure


def _verify_ac6_stage_3b_closure_and_gate_matrix(_owner, root: Path, operation_id: str, plan_id: str, plan_doc: dict[str, Any] | None, commit_doc: dict[str, Any] | None, include_contract_probes: bool, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)

    closure = _verify_stage3b_closed_output_namespace(_owner, diagnostics, root, commit_doc, operation_id)

    controls: dict[str, _owner.Any] = {"executed": bool(include_contract_probes)}
    if not include_contract_probes:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "stage_3b_gate_matrix",
            "isolated AC-6 Stage-3B positive/negative gate controls executed (fail-closed on --skip-contract-probes)",
            "skipped",
            None,
        ))
        return {"ok": False, "closure": closure, "controls": controls}

    _make_sample_3b_repo = _construct_stage3b_control_fixture(_owner)

    # Positive Control: missing change Task & missing Chapter 5 readiness with valid sources, 3A audit, and 3B governance -> ALLOWED
    _verify_cli_mutation_denominator(_owner, diagnostics, controls, _make_sample_3b_repo)

    # Negative Control 1: missing source file / source-set -> BLOCKED
    _verify_readiness_control_without_minimum_inputs(_owner, diagnostics, controls, _make_sample_3b_repo)

    # Negative Control 2: missing or planning_eligible=False 3A independent audit -> BLOCKED
    _verify_task_progress_scope_control(_owner, diagnostics, controls, _make_sample_3b_repo)

    # Negative Control 3: draft/allow_unready bypass, bad 3B contract governance, or injected task_id in 3B plan -> BLOCKED
    _verify_bound_stage3b_gate_controls(
        _owner, diagnostics, controls, _make_sample_3b_repo, plan_doc, plan_id,
    )

    # Negative Control 4: stolen/cross-input historical proof rejected by REAL Stage-3B gate (_b_route_planning_input / _b_route_source_audit)
    _verify_unresolved_reward_governance_controls(_owner, diagnostics, controls, _make_sample_3b_repo)

    # Negative Control 5: emptying real Taskmaster or deleting policy/catalog/origins to fake zero-Task -> BLOCKED
    _verify_stage3b_recovery_not_promoted(
        _owner, diagnostics, root, commit_doc, operation_id, controls, plan_id,
    )

    return {
        "ok": len(diagnostics) == start_len,
        "closure": closure,
        "controls": controls,
    }
