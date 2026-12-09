"""Stage3b gate checks."""

from __future__ import annotations

from typing import Any


def _verify_bound_stage3b_gate_controls(
    _owner, diagnostics, controls, _make_sample_3b_repo, plan_doc, plan_id,
):
    with _owner.tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_neg3_") as td:
        n3_root = _owner.Path(td).resolve()
        _make_sample_3b_repo(n3_root)
        draft_blocked = False
        allow_unready_blocked = False
        try:
            _owner.planning_page.validate_request(n3_root, {"action": "3b_mvg", "draft": True})
        except _owner.codec.CodecError:
            draft_blocked = True
        try:
            _owner.planning_page.validate_request(n3_root, {"action": "3b_mvg", "allow_unready": True})
        except _owner.codec.CodecError:
            allow_unready_blocked = True

        _owner._write_temp_file(n3_root, "logs/ci/bad-contract.json", _owner._encode_json_bytes({
            "schema_version": "newrouge.b-route-planning-contract.v1",
            "input_stage": "allow_unready_draft",
            "audit_ref": "logs/ci/2026-11-26/b-route-source-audit/sample-audit/audit-01/report.json",
            "scope": {"scope_id": "combat-reward-return", "kind": "flow", "ids": ["combat-reward-return"]},
            "constraints": [{"path": _owner.INCREMENTAL_GDD_PATH, "format": "text"}],
            "contexts": [],
            "limits": {"max_bytes": 1048576, "max_input_tokens": 96000, "reserved_tokens": 2000},
        }))
        bad_stage_blocked = False
        try:
            obs = _owner.route_sources.Observations(n3_root)
            _owner.planning_input.read_contract(obs, "logs/ci/bad-contract.json")
        except (_owner.codec.CodecError, ValueError, OSError):
            bad_stage_blocked = True

        injected_task_blocked = False
        if isinstance(plan_doc, dict):
            bad_plan = _owner.copy.deepcopy(plan_doc)
            bad_plan["task_id"] = 999
            chk = _owner.records.validate_record(
                _owner._encode_json_bytes(bad_plan), path=f"docs/planning/b-route/plans/{plan_id}/1.json"
            )
            injected_task_blocked = not chk.ok

        n3_ok = bool(draft_blocked and allow_unready_blocked and bad_stage_blocked and injected_task_blocked)
        controls["negative_governance_draft_bypass_or_injected_task_id"] = {
            "ok": n3_ok,
            "draft_blocked": draft_blocked,
            "allow_unready_blocked": allow_unready_blocked,
            "bad_input_stage_blocked": bad_stage_blocked,
            "injected_task_id_blocked": injected_task_blocked,
        }
        if not n3_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "ac6_negative_draft_or_task_id",
                "draft/allow_unready bypass and injected task_id in 3B blocked",
                controls["negative_governance_draft_bypass_or_injected_task_id"],
                None,
            ))


def _verify_unresolved_reward_governance_controls(_owner, diagnostics, controls, _make_sample_3b_repo):
    with _owner.tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_neg4_") as td:
        n4_root = _owner.Path(td).resolve()
        _make_sample_3b_repo(n4_root)
        # Write incomplete/stolen cross-input audit event in temp workspace and invoke real planning_input.assemble / verify_current_proof
        audit_dir = "logs/ci/2026-11-26/b-route-source-audit/sample-audit/audit-01"
        stolen_rep_raw = _owner._safe_read_bytes(n4_root, f"{audit_dir}/report.json", allow_logs=True)
        _owner._write_temp_file(n4_root, f"{audit_dir}/event.json", _owner._encode_json_bytes({
            "run_id": "sample-audit",
            "scope_id": "other-unrelated-scope",
            "stage": "audit",
            "attempt_id": "audit-01",
            "event_key": ["sample-audit", "other-unrelated-scope", "audit", "audit-01"],
            "artifacts": {"report.json": _owner.codec.raw_digest(stolen_rep_raw)},
        }))
        real_assemble_blocked = False
        try:
            obs_n4 = _owner.route_sources.Observations(n4_root)
            _owner.planning_input.assemble(obs_n4, "logs/ci/sample-contract.json")
        except (_owner.codec.CodecError, ValueError, OSError, KeyError):
            real_assemble_blocked = True

        real_audit_verify_blocked = False
        try:
            obs_n4b = _owner.route_sources.Observations(n4_root)
            _owner.source_audit.verify_current_proof(
                obs_n4b, f"{audit_dir}/report.json", scope_id="combat-reward-return"
            )
        except (_owner.codec.CodecError, ValueError, OSError, KeyError):
            real_audit_verify_blocked = True

        frozen_identity_mismatch_blocked = False
        try:
            _owner.planning_input.validate_frozen({
                "schema_version": _owner.planning_input.PREPARED,
                "input_stage": "3b",
                "input_identity": "sha256:" + ("f" * 64),
                "inputs": {"schema_version": _owner.planning_input.PREPARED, "evidence": []},
                "transport": {"batches": []},
            })
        except (_owner.codec.CodecError, ValueError, KeyError):
            frozen_identity_mismatch_blocked = True

        n4_ok = bool(real_assemble_blocked and real_audit_verify_blocked and frozen_identity_mismatch_blocked)
        controls["negative_stolen_cross_input_proof"] = {
            "ok": n4_ok,
            "real_planning_input_assemble_blocked": real_assemble_blocked,
            "real_source_audit_verify_blocked": real_audit_verify_blocked,
            "frozen_input_identity_mismatch_blocked": frozen_identity_mismatch_blocked,
        }
        if not n4_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "ac6_negative_stolen_proof",
                "real Stage-3B planning_input/source_audit gates reject stolen/cross-input historical proofs fail-closed",
                controls["negative_stolen_cross_input_proof"],
                None,
            ))


def _verify_stage3b_recovery_not_promoted(
    _owner, diagnostics, root, commit_doc, operation_id, controls, plan_id,
):
    with _owner.tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_neg5_") as td:
        n5_root = _owner.Path(td).resolve()
        if isinstance(commit_doc, dict):
            _owner._seed_isolated_formal_repo(root, n5_root, plan_id, operation_id, operation_id, commit_doc)
        _owner._write_temp_file(n5_root, _owner.TASKS_MASTER_PATH, _owner._encode_json_bytes({"master": {"tasks": []}}))
        _owner._write_temp_file(n5_root, _owner.TASKS_BACK_PATH, _owner._encode_json_bytes([]))
        _owner._write_temp_file(n5_root, _owner.TASKS_GAMEPLAY_PATH, _owner._encode_json_bytes([]))
        for mpath in (_owner.MVG_CRITICAL_PATH, _owner.MVG_FULL_PATH, _owner.MVG_PILOT_PATH):
            _owner._write_temp_file(n5_root, mpath, _owner._safe_read_bytes(root, mpath))
        empty_tm_diags: list[dict[str, _owner.Any]] = []
        _owner._verify_ac3_shared_publication_and_identity(
            n5_root, operation_id, plan_id, strict_pre_3c=False, diagnostics=empty_tm_diags
        )
        emptied_taskmaster_blocked = any(
            d.get("entity_id") == _owner.TASKS_MASTER_PATH for d in empty_tm_diags
        )
        (n5_root / _owner.TASKS_MASTER_PATH).unlink()

        deleted_gov_blocked = True
        for gov_path in (_owner.POLICY_PATH, _owner.CATALOG_PATH, _owner.ORIGINS_PATH):
            orig_b = _owner._safe_read_bytes(n5_root, gov_path)
            (n5_root / gov_path).unlink()
            rc_del, out_del, _ = _owner._run_adoption_cli(
                n5_root, ["--stage", "read", "--operation-id", operation_id, "--context"]
            )
            _owner._write_temp_file(n5_root, gov_path, orig_b)
            if rc_del != 2 or (out_del or {}).get("formal_adoption") is not False:
                deleted_gov_blocked = False
        n5_ok = bool(emptied_taskmaster_blocked and deleted_gov_blocked)
        controls["negative_emptied_taskmaster_or_deleted_governance"] = {
            "ok": n5_ok,
            "emptied_taskmaster_blocked": emptied_taskmaster_blocked,
            "deleted_governance_files_blocked": deleted_gov_blocked,
        }
        if not n5_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "ac6_negative_fake_zero_task",
                "emptied Taskmaster or deleted policy/catalog/origins blocked",
                controls["negative_emptied_taskmaster_or_deleted_governance"],
                None,
            ))
