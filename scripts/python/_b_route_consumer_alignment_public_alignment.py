"""Public alignment."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_alignment_default_b_policy(_owner, root_resolved):
    governed_default_b = False
    try:
        pol_rel = "docs/planning/b-route/policy.v1.json"
        cat_rel = "docs/planning/b-route/catalog.v1.json"
        sw_commit_rel = "docs/planning/b-route/commits/OP-b-route-default-switch-58.json"
        ok_pol, _, _ = _owner._safe_existing_file(root_resolved, pol_rel, allow_logs=False)
        ok_cat, _, _ = _owner._safe_existing_file(root_resolved, cat_rel, allow_logs=False)
        ok_sw, _, _ = _owner._safe_existing_file(root_resolved, sw_commit_rel, allow_logs=False)
        if ok_pol and ok_cat and ok_sw:
            pol_raw = _owner._safe_read_bytes(root_resolved, pol_rel, allow_logs=False)
            cat_raw = _owner._safe_read_bytes(root_resolved, cat_rel, allow_logs=False)
            sw_raw = _owner._safe_read_bytes(root_resolved, sw_commit_rel, allow_logs=False)
            pol_doc = _owner.codec.strict_json_loads(pol_raw)
            cat_doc = _owner.codec.strict_json_loads(cat_raw)
            sw_doc = _owner.codec.strict_json_loads(sw_raw)
            pol_dg = _owner.codec.raw_digest(pol_raw)
            sw_dg = _owner.codec.raw_digest(sw_raw)
            sb = pol_doc.get("switch_boundary") if isinstance(pol_doc, dict) else None
            pref = cat_doc.get("policy_ref") if isinstance(cat_doc, dict) else None
            head_rref = next(
                (
                    sh["receipt_ref"]
                    for sh in ((cat_doc.get("scope_heads") or []) if isinstance(cat_doc, dict) else [])
                    if isinstance(sh, dict)
                    and sh.get("scope_id") == "policy:default"
                    and isinstance(sh.get("receipt_ref"), dict)
                ),
                None,
            )
            head_seals_policy = False
            if isinstance(head_rref, dict):
                h_path = head_rref.get("path")
                h_dg = head_rref.get("digest")
                if (
                    type(h_path) is str
                    and h_path.startswith("docs/planning/b-route/commits/")
                    and type(h_dg) is str
                ):
                    ok_hd, _, _ = _owner._safe_existing_file(root_resolved, h_path, allow_logs=False)
                    if ok_hd:
                        h_raw = _owner._safe_read_bytes(root_resolved, h_path, allow_logs=False)
                        if _owner.codec.raw_digest(h_raw) == h_dg and _owner.records.validate_record(h_raw, path=h_path).ok:
                            h_doc = _owner.codec.strict_json_loads(h_raw)
                            if isinstance(h_doc, dict) and any(
                                isinstance(t, dict)
                                and t.get("path") == pol_rel
                                and t.get("after_digest") == pol_dg
                                for t in (h_doc.get("targets") or [])
                            ):
                                if sb and sb.get("a_write_allowed") is True:
                                    head_seals_policy = (
                                        (h_path == sw_commit_rel and h_dg == sw_dg)
                                        or int(pol_doc.get("policy_revision") or 0) >= 4
                                    )
                                elif sb and sb.get("a_write_allowed") is False:
                                    head_seals_policy = (
                                        int(pol_doc.get("policy_revision") or 0) >= 3
                                        and list(sb.get("allowed_a_operations") or []) == ["resume-task", "chapter6-route"]
                                    )
            if (
                isinstance(pol_doc, dict)
                and type(pol_doc.get("policy_revision")) is int
                and pol_doc["policy_revision"] >= 2
                and isinstance(sb, dict)
                and sb.get("default_route") == "B"
                and type(sb.get("a_write_allowed")) is bool
                and isinstance(sw_doc, dict)
                and sw_doc.get("operation_id") == "OP-b-route-default-switch-58"
                and isinstance(pref, dict)
                and pref.get("digest") == pol_dg
                and head_seals_policy
            ):
                governed_default_b = True
    except (OSError, ValueError, _owner.codec.CodecError):
        governed_default_b = False
    return governed_default_b


def _build_final_consumer_alignment_report(
    _owner, ac1, ac2, ac3, ac4, all_diagnostics, epic4_alignment_ready, evidence_locators, invariants,
    default_b_enabled, remaining_gates, switch_blocked, a_exit_blocked, switch_blocked_reasons,
):
    pre_switch_coverage_report = {
        "counts": {
            "total_consumers": ac1["total_consumers"],
            "passed": ac1["passed_count"],
            "blocked": ac1["blocked_count"],
            "not_applicable": ac1["not_applicable_count"],
            "groups_covered": ac1["groups_covered"],
            "groups_expected": ac1["groups_expected"],
        },
        "group_summary": ac1["group_summary"],
        "evidence_locators": evidence_locators,
        "generic_b_route_ready_without_reward_hacks": ac4["generic_b_route_ready_without_reward_hacks"],
        "epic4_alignment_ready": epic4_alignment_ready,
        "switch_blocked": switch_blocked,
        "a_exit_blocked": a_exit_blocked,
        "switch_blocked_reasons": switch_blocked_reasons,
        "default_b_enabled": default_b_enabled,
        "a_write_compatibility_retired": False,
        "second_state_machine_created": False,
        "epic5_remaining_gates": remaining_gates,
    }

    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "ok": epic4_alignment_ready,
        "status": "passed" if epic4_alignment_ready else "blocked",
        "consumer_matrix": ac1,
        "five_state_version_contract": ac2,
        "docs_skills_adr_alignment": ac3,
        "git_layout_and_codec_audit": ac4,
        "pre_switch_coverage_report": pre_switch_coverage_report,
        "diagnostics": all_diagnostics,
        "default_b_enabled": default_b_enabled,
        "a_write_compatibility_retired": False,
        "second_state_machine_created": False,
        "runtime_verified": False,
        "implicit_global_refresh_performed": False,
        "invariants": invariants,
    }


def audit_b_route_consumer_alignment(_owner, root: Path | str, *, probe_temp_contracts: bool) -> dict[str, Any]:
    """Run the full Story 4.9 read-only consumer alignment and pre-switch audit."""
    import _b_route_commit as commit
    import _b_route_task_resolver  # noqa: F401
    with commit.pass_cache_scope():
        return _owner._audit_b_route_consumer_alignment_inner(
            root, probe_temp_contracts=probe_temp_contracts
        )


def _audit_b_route_consumer_alignment_inner(_owner, root: Path | str, *, probe_temp_contracts: bool) -> dict[str, Any]:
    root_resolved = _owner.observability._validate_root(root)

    ac1 = _owner._audit_consumer_matrix(root_resolved)
    ac2 = _owner._audit_five_state_and_migration(root_resolved, probe_temp_contracts=probe_temp_contracts)
    ac3 = _owner._audit_docs_skills_and_adrs(root_resolved)
    ac4 = _owner._audit_git_layout_clean_clone_and_codec(root_resolved, probe_temp_contracts=probe_temp_contracts)

    all_diagnostics: list[dict[str, _owner.Any]] = [
        *ac1["diagnostics"],
        *ac2["diagnostics"],
        *ac3["diagnostics"],
        *ac4["diagnostics"],
    ]
    epic4_alignment_ready = bool(ac1["ok"] and ac2["ok"] and ac3["ok"] and ac4["ok"])

    evidence_locators = [
        {
            "consumer_id": row["consumer_id"],
            "group": row["group"],
            "module_path": row["module_path"],
            "sha256": row["sha256"],
            "pass_evidence_refs": row["pass_evidence_refs"],
            "fail_evidence_refs": row["fail_evidence_refs"],
            "status": row["status"],
        }
        for row in ac1["consumers"]
    ]

    invariants = dict(_owner.INVARIANTS)
    invariants["workflow_md_mutated"] = bool(ac3["workflow_md_mutated"])

    # Inspect committed Story 5.8 governed default-B policy switch state without mutating anything.
    governed_default_b = _read_alignment_default_b_policy(_owner, root_resolved)

    default_b_enabled = bool(governed_default_b and epic4_alignment_ready)
    invariants["default_b_enabled"] = default_b_enabled
    remaining_gates = (
        ["independent_a_exit_gate_and_revocation"]
        if default_b_enabled
        else list(_owner.EPIC5_REMAINING_GATES)
    )
    switch_blocked = not default_b_enabled
    a_exit_blocked = True
    switch_blocked_reasons = (
        []
        if default_b_enabled
        else (
            list(remaining_gates)
            if epic4_alignment_ready
            else ["epic4_consumer_alignment_blocked", *remaining_gates]
        )
    )

    return _build_final_consumer_alignment_report(
        _owner, ac1, ac2, ac3, ac4, all_diagnostics, epic4_alignment_ready, evidence_locators,
        invariants, default_b_enabled, remaining_gates, switch_blocked, a_exit_blocked,
        switch_blocked_reasons,
    )
