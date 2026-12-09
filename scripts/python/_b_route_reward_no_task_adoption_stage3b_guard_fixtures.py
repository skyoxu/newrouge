"""Stage3b guard fixtures."""

from __future__ import annotations

from pathlib import Path


def _construct_stage3b_control_fixture(_owner):
    def _make_sample_3b_repo(base: Path) -> None:
        _owner._write_temp_file(base, _owner.INCREMENTAL_GDD_PATH, b"# Reward Adapter Delta\nControlled production command.\n")
        _owner._write_temp_file(base, _owner.CUMULATIVE_SOURCE_SET_PATH, _owner._encode_json_bytes({
            "schema_version": "chapter3.source-set.v1",
            "active_sources": [_owner.INCREMENTAL_GDD_PATH],
            "active_patterns": [_owner.INCREMENTAL_GDD_PATH],
            "retirements": [],
        }))
        _owner._write_temp_file(
            base,
            "logs/ci/2026-11-26/b-route-source-audit/sample-audit/audit-01/report.json",
            _owner._encode_json_bytes({
                "schema_version": "newrouge.b-route-source-audit.v1",
                "execution_complete": True,
                "independent_audit": True,
                "planning_eligible": True,
                "formal_adoption": False,
                "semantic_blockers": [],
                "evidence_class": "real_model",
                "input_identity": _owner.EXPECTED_INPUT_IDENTITY_3B,
            }),
        )
        _owner._write_temp_file(
            base,
            "logs/ci/sample-contract.json",
            _owner._encode_json_bytes({
                "schema_version": "newrouge.b-route-planning-contract.v1",
                "input_stage": "3b",
                "audit_ref": "logs/ci/2026-11-26/b-route-source-audit/sample-audit/audit-01/report.json",
                "scope": {"scope_id": "combat-reward-return", "kind": "flow", "ids": ["combat-reward-return"]},
                "constraints": [{"path": _owner.INCREMENTAL_GDD_PATH, "format": "text"}],
                "contexts": [],
                "limits": {"max_bytes": 1048576, "max_input_tokens": 96000, "reserved_tokens": 2000},
            }),
        )
    return _make_sample_3b_repo


def _verify_cli_mutation_denominator(_owner, diagnostics, controls, _make_sample_3b_repo):
    with _owner.tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_pos_") as td:
        p_root = _owner.Path(td).resolve()
        _make_sample_3b_repo(p_root)
        g3a = _owner.planning_page.gate_3a_sources(p_root, mode="workspace_preview")
        g3b = _owner.planning_page.gate_3b_planning(p_root, g3a)
        contract_valid = False
        try:
            obs = _owner.route_sources.Observations(p_root)
            parsed_c = _owner.planning_input.read_contract(obs, "logs/ci/sample-contract.json")
            contract_valid = parsed_c.get("input_stage") == "3b" and parsed_c.get("contexts") == []
        except (_owner.codec.CodecError, ValueError, OSError):
            contract_valid = False
        pos_ok = bool(
            g3a.get("allowed") is True
            and g3b.get("allowed") is True
            and g3b.get("requires_tasks") is False
            and g3b.get("requires_chapter5_readiness") is False
            and contract_valid
        )
        controls["positive_missing_change_task_and_readiness"] = {
            "ok": pos_ok,
            "gate_3a_allowed": g3a.get("allowed"),
            "gate_3b_allowed": g3b.get("allowed"),
            "contract_3b_valid": contract_valid,
        }
        if not pos_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "ac6_positive_control",
                "3B allowed without change Task or Chapter 5 readiness when required 3B inputs are valid",
                controls["positive_missing_change_task_and_readiness"],
                None,
            ))


def _verify_readiness_control_without_minimum_inputs(_owner, diagnostics, controls, _make_sample_3b_repo):
    with _owner.tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_neg1_") as td:
        n1_root = _owner.Path(td).resolve()
        _make_sample_3b_repo(n1_root)
        (n1_root / _owner.CUMULATIVE_SOURCE_SET_PATH).unlink()
        g3a_n1 = _owner.planning_page.gate_3a_sources(n1_root, mode="workspace_preview")
        g3b_n1 = _owner.planning_page.gate_3b_planning(n1_root, g3a_n1)
        (n1_root / _owner.INCREMENTAL_GDD_PATH).unlink()
        doc_missing_blocked = False
        try:
            obs = _owner.route_sources.Observations(n1_root)
            _owner.planning_input.document(obs, {"path": _owner.INCREMENTAL_GDD_PATH, "format": "text"}, constraint=True)
        except (_owner.codec.CodecError, ValueError, OSError):
            doc_missing_blocked = True
        n1_ok = (g3a_n1.get("allowed") is False and g3b_n1.get("allowed") is False and doc_missing_blocked)
        controls["negative_missing_source_file"] = {
            "ok": n1_ok,
            "gate_3a_allowed": g3a_n1.get("allowed"),
            "gate_3b_allowed": g3b_n1.get("allowed"),
            "missing_constraint_blocked": doc_missing_blocked,
        }
        if not n1_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "ac6_negative_missing_source",
                "missing source-set and source file blocked",
                controls["negative_missing_source_file"],
                None,
            ))


def _verify_task_progress_scope_control(_owner, diagnostics, controls, _make_sample_3b_repo):
    with _owner.tempfile.TemporaryDirectory(prefix="b_route_s52_ac6_neg2_") as td:
        n2_root = _owner.Path(td).resolve()
        _make_sample_3b_repo(n2_root)
        audit_rel = "logs/ci/2026-11-26/b-route-source-audit/sample-audit/audit-01/report.json"
        _owner._write_temp_file(n2_root, audit_rel, _owner._encode_json_bytes({
            "schema_version": "newrouge.b-route-source-audit.v1",
            "execution_complete": True,
            "independent_audit": True,
            "planning_eligible": False,
            "formal_adoption": False,
            "semantic_blockers": ["unresolved_source_block"],
            "evidence_class": "real_model",
        }))
        g3a_n2 = _owner.planning_page.gate_3a_sources(n2_root, mode="workspace_preview")
        g3b_inelig = _owner.planning_page.gate_3b_planning(n2_root, g3a_n2)
        (n2_root / audit_rel).unlink()
        g3b_missing = _owner.planning_page.gate_3b_planning(n2_root, g3a_n2)
        n2_ok = (g3b_inelig.get("allowed") is False and g3b_missing.get("allowed") is False)
        controls["negative_missing_or_ineligible_3a_audit"] = {
            "ok": n2_ok,
            "ineligible_audit_allowed": g3b_inelig.get("allowed"),
            "missing_audit_allowed": g3b_missing.get("allowed"),
        }
        if not n2_ok:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "ac6_negative_3a_audit",
                "missing or planning_eligible=False 3A audit blocked",
                controls["negative_missing_or_ineligible_3a_audit"],
                None,
            ))
