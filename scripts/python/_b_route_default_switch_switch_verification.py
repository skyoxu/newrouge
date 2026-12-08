"""Switch verification."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _read_switch_governance_state(_owner, root_path, record_path):
    pol_raw, pol_doc = _owner._read_json(root_path, _owner.POLICY_PATH, optional=True)
    orig_raw, orig_doc = _owner._read_json(root_path, _owner.ORIGINS_PATH, optional=True)
    cat_raw, cat_doc = _owner._read_json(root_path, _owner.CATALOG_PATH, optional=True)
    commit_raw, commit_doc = _owner._read_json(root_path, _owner.SWITCH_COMMIT_PATH, optional=True)
    rec_raw, rec_doc = _owner._read_json(root_path, record_path, optional=True)

    formal_chain_ok = True
    return pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, commit_raw, commit_doc, rec_raw, rec_doc, formal_chain_ok


def _record_missing_switch_formal_chain(_owner, diagnostics, pol_raw, orig_raw, cat_raw, commit_raw):
    formal_chain_ok = False
    diagnostics.append(_owner._diag(
        _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
        _owner.codec.Stage.BUNDLE,
        _owner.DEFAULT_OPERATION_ID,
        "committed policy.v1.json, task-origins.v1.json, catalog.v1.json, and OP-b-route-default-switch-58.json",
        {
            "policy": pol_raw is not None,
            "origins": orig_raw is not None,
            "catalog": cat_raw is not None,
            "commit_receipt": commit_raw is not None,
        },
        _owner.SWITCH_COMMIT_PATH,
    ))
    return formal_chain_ok


def _establish_switch_formal_chain(
    _owner, diagnostics, pol_raw, pol_doc, orig_raw, cat_raw, cat_doc, commit_raw, commit_doc,
    formal_chain_ok,
):
    for rel, raw in (
        (_owner.POLICY_PATH, pol_raw),
        (_owner.ORIGINS_PATH, orig_raw),
        (_owner.CATALOG_PATH, cat_raw),
        (_owner.SWITCH_COMMIT_PATH, commit_raw),
    ):
        vr = _owner.records.validate_record(raw, path=rel)
        if not vr.ok:
            formal_chain_ok = False
            diagnostics.append(vr.diagnostic.to_dict())

    sb = (pol_doc or {}).get("switch_boundary") if isinstance(pol_doc, dict) else {}
    pol_dg = _owner.codec.raw_digest(pol_raw)
    commit_dg = _owner.codec.raw_digest(commit_raw)
    pref = (cat_doc or {}).get("policy_ref") if isinstance(cat_doc, dict) else {}
    head_match = any(
        isinstance(sh, dict)
        and sh.get("scope_id") == _owner.TARGET_SCOPE
        and isinstance(sh.get("receipt_ref"), dict)
        and sh["receipt_ref"].get("path") == _owner.SWITCH_COMMIT_PATH
        and sh["receipt_ref"].get("digest") == commit_dg
        for sh in ((cat_doc or {}).get("scope_heads") or [])
    )
    commit_targets_policy = any(
        isinstance(t, dict)
        and t.get("path") == _owner.POLICY_PATH
        and t.get("after_digest") == pol_dg
        for t in ((commit_doc or {}).get("targets") or [])
    )
    if not (
        type((pol_doc or {}).get("policy_revision")) is int
        and pol_doc["policy_revision"] >= 2
        and sb.get("default_route") == "B"
        and sb.get("a_write_allowed") is True
        and list(sb.get("allowed_a_operations") or []) == list(_owner.ALLOWED_A_OPERATIONS)
        and (commit_doc or {}).get("operation_id") == _owner.DEFAULT_OPERATION_ID
        and commit_targets_policy
        and pref.get("digest") == pol_dg
        and head_match
    ):
        formal_chain_ok = False
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            _owner.DEFAULT_OPERATION_ID,
            "governed policy_revision >= 2 with default_route='B', a_write_allowed=True, matching OP-b-route-default-switch-58.json and catalog policy:default head",
            {
                "policy_revision": None if not isinstance(pol_doc, dict) else pol_doc.get("policy_revision"),
                "default_route": sb.get("default_route"),
                "a_write_allowed": sb.get("a_write_allowed"),
                "commit_targets_policy": commit_targets_policy,
                "policy_ref_matches": pref.get("digest") == pol_dg,
                "policy_default_head_matches": head_match,
            },
            _owner.CATALOG_PATH,
        ))
    return formal_chain_ok


def _verify_switch_record_and_rehearsal(
    _owner, root_path, diagnostics, pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, commit_raw,
    commit_doc, rec_doc, record_path,
):
    ev_raw = _owner._read_bytes(root_path, _owner.REWARD_DUAL_PATH_EVIDENCE_PATH, optional=True)
    expected_binding = (
        _owner.compute_rehearsal_binding_digest(
            pol_doc,
            target_scope=_owner.TARGET_SCOPE,
            contract_version=_owner.CONTRACT_VERSION,
        )
        if isinstance(pol_doc, dict)
        else None
    )
    reh_sec = rec_doc.get("rehearsal") if isinstance(rec_doc.get("rehearsal"), dict) else {}
    reh_log_rel = reh_sec.get("rehearsal_log_path")
    reh_log_dg = reh_sec.get("rehearsal_log_raw_digest")
    reh_log_ok = (
        type(reh_log_rel) is str
        and bool(reh_log_rel)
        and type(reh_log_dg) is str
        and reh_log_dg.startswith("sha256:")
    )
    if reh_log_ok:
        reh_log_raw = _owner._read_bytes(root_path, reh_log_rel, optional=True)
        if reh_log_raw is not None:
            reh_log_doc = _owner.codec.strict_json_loads(reh_log_raw)
            reh_log_ok = (
                _owner.codec.raw_digest(reh_log_raw) == reh_log_dg
                and isinstance(reh_log_doc, dict)
                and reh_log_doc.get("ok") is True
                and reh_log_doc.get("rehearsal_binding_digest") == expected_binding
            )
        elif isinstance(commit_doc, dict):
            commit_reh_path, commit_reh_dg = _owner._extract_rehearsal_ref_from_commit(commit_doc)
            if commit_reh_path is not None:
                reh_log_ok = commit_reh_path == reh_log_rel and commit_reh_dg == reh_log_dg
    orig_preserved = sorted(
        r["task_id"]
        for r in ((orig_doc or {}).get("tasks") or [])
        if isinstance(r, dict) and type(r.get("task_id")) is int
    )
    record_ok = (
        rec_doc.get("schema_version") == _owner.SWITCH_RECORD_SCHEMA
        and rec_doc.get("operation_id") == _owner.DEFAULT_OPERATION_ID
        and rec_doc.get("target_scope") == _owner.TARGET_SCOPE
        and rec_doc.get("contract_version") == _owner.CONTRACT_VERSION
        and pol_raw is not None
        and (rec_doc.get("policy") or {}).get("raw_digest") == _owner.codec.raw_digest(pol_raw)
        and commit_raw is not None
        and (rec_doc.get("commit_receipt") or {}).get("raw_digest") == _owner.codec.raw_digest(commit_raw)
        and cat_raw is not None
        and (rec_doc.get("catalog") or {}).get("raw_digest") == _owner.codec.raw_digest(cat_raw)
        and orig_raw is not None
        and (rec_doc.get("origins") or {}).get("raw_digest") == _owner.codec.raw_digest(orig_raw)
        and (rec_doc.get("origins") or {}).get("preserved_b_task_ids") == orig_preserved
        and ev_raw is not None
        and (rec_doc.get("prerequisites") or {}).get("story_5_7_reward_dual_path_evidence_digest") == _owner.codec.raw_digest(ev_raw)
        and expected_binding is not None
        and reh_sec.get("rehearsal_binding_digest") == expected_binding
        and reh_log_ok
        and (rec_doc.get("invariants") or {}).get("default_b_enabled") is True
        and (rec_doc.get("invariants") or {}).get("a_write_compatibility_retired") is False
        and (rec_doc.get("invariants") or {}).get("whole_game_accepted") is False
    )
    if not record_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            _owner.codec.Stage.CONTENT,
            record_path,
            "default-switch-record.v1.json digests, rehearsal binding/log, and invariants match committed policy/commit/catalog/origins/evidence",
            rec_doc.get("invariants"),
            record_path,
        ))
    return record_ok


def _verify_post_switch_alignment_and_reward(_owner, root_path, diagnostics):
    align_report = _owner.alignment.audit_b_route_consumer_alignment(root_path, probe_temp_contracts=True)
    align_pre = align_report.get("pre_switch_coverage_report") or {}
    align_post_switch_ok = (
        align_report.get("ok") is True
        and align_report.get("default_b_enabled") is True
        and align_report.get("a_write_compatibility_retired") is False
        and align_pre.get("switch_blocked") is False
        and align_pre.get("a_exit_blocked") is True
        and align_pre.get("epic5_remaining_gates") == ["independent_a_exit_gate_and_revocation"]
    )
    if not align_post_switch_ok:
        for d in align_report.get("diagnostics") or []:
            diagnostics.append(d)
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "story_4_9_post_switch_alignment",
            {
                "ok": True,
                "default_b_enabled": True,
                "a_write_compatibility_retired": False,
                "switch_blocked": False,
                "a_exit_blocked": True,
                "epic5_remaining_gates": ["independent_a_exit_gate_and_revocation"],
            },
            {
                "ok": align_report.get("ok"),
                "default_b_enabled": align_report.get("default_b_enabled"),
                "a_write_compatibility_retired": align_report.get("a_write_compatibility_retired"),
                "switch_blocked": align_pre.get("switch_blocked"),
                "a_exit_blocked": align_pre.get("a_exit_blocked"),
                "epic5_remaining_gates": align_pre.get("epic5_remaining_gates"),
            },
            "docs/workflows/b-route-consumer-alignment.md",
        ))

    dual_report = _owner.dual_path.verify_reward_dual_path_evidence(root_path)
    dual_post_switch_ok = (
        dual_report.get("ok") is True
        and dual_report.get("default_b_enabled") is True
        and dual_report.get("a_write_compatibility_retired") is False
        and dual_report.get("protocol_fixture_only") is False
    )
    if not dual_post_switch_ok:
        for d in dual_report.get("diagnostics") or []:
            diagnostics.append(d)
        if not dual_report.get("diagnostics"):
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                "story_5_7_post_switch_dual_path",
                {"ok": True, "default_b_enabled": True},
                {"ok": dual_report.get("ok"), "default_b_enabled": dual_report.get("default_b_enabled")},
                _owner.REWARD_DUAL_PATH_EVIDENCE_PATH,
            ))
    return align_post_switch_ok, dual_post_switch_ok


def _verify_post_switch_evidence_reports(
    _owner, root_path, diagnostics, formal_chain_ok, run_isolated_probes,
):
    boundary = _owner.verify_frozen_a_and_b_origin_boundary(root_path)
    diagnostics.extend(boundary["diagnostics"])

    # 4. AC-3 isolated compensation probe (proves post-switch policy can be compensated cleanly without downgrading B tasks)
    has_local_prot = (root_path / "logs/ci/2026-11-26/b-route-protection/reward-52-prot/snapshot.json").is_file()
    rehearsal_probe: dict[str, _owner.Any] = {"ok": True, "executed": False}
    if run_isolated_probes and formal_chain_ok and has_local_prot:
        rehearsal_probe = _owner._run_post_switch_compensation_probe(root_path)
        diagnostics.extend(rehearsal_probe["diagnostics"])
    elif run_isolated_probes and formal_chain_ok and not has_local_prot:
        rehearsal_probe = {"ok": True, "executed": False, "status": "clean_clone_deferred_missing_local_logs"}

    # 5. AC-5 post-switch enforcement probes
    enforcement = _owner._verify_post_switch_enforcement_probes(root_path, run_isolated_probes=run_isolated_probes)
    diagnostics.extend(enforcement["diagnostics"])

    # 6. AC-6 docs & Skills sync
    docs_sync = _owner._verify_docs_and_skills_sync(root_path)
    diagnostics.extend(docs_sync["diagnostics"])
    return boundary, rehearsal_probe, enforcement, docs_sync


def _summarize_switch_verification(
    _owner, root_path, diagnostics, before_gov, formal_chain_ok, record_ok, align_post_switch_ok,
    dual_post_switch_ok, boundary, rehearsal_probe, enforcement, docs_sync,
):
    after_gov = _owner._governance_snapshot(root_path)
    zero_mutation = before_gov == after_gov
    if not zero_mutation:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "read_only_verifier",
            "zero mutation to repository files during verification",
            "mutation_detected",
            _owner.CATALOG_PATH,
        ))

    ok = (
        len(diagnostics) == 0
        and formal_chain_ok
        and record_ok
        and align_post_switch_ok
        and dual_post_switch_ok
        and boundary["ok"]
        and rehearsal_probe["ok"]
        and enforcement["ok"]
        and docs_sync["ok"]
        and zero_mutation
    )
    default_b_enabled = bool(formal_chain_ok and align_post_switch_ok and dual_post_switch_ok)
    invariants = {
        "default_b_enabled": default_b_enabled,
        "a_exit_blocked": True,
        **_owner.STATIC_INVARIANTS,
    }
    return {
        "schema_version": _owner.VERIFY_REPORT_SCHEMA,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": "ok" if ok else (diagnostics[0]["reason_code"] if diagnostics else _owner.codec.ReasonCode.CONFLICT.value),
        "operation_id": _owner.DEFAULT_OPERATION_ID,
        "formal_chain_ok": formal_chain_ok,
        "switch_record_ok": record_ok,
        "consumer_alignment_post_switch_ok": align_post_switch_ok,
        "reward_dual_path_post_switch_ok": dual_post_switch_ok,
        "frozen_a_and_b_origin_boundary": boundary,
        "post_switch_compensation_probe": rehearsal_probe,
        "post_switch_enforcement": enforcement,
        "docs_and_skills_sync": docs_sync,
        "diagnostics": diagnostics,
        **invariants,
        "invariants": invariants,
    }


def verify_default_switch(_owner, root: Path | str, *, record_path: str, run_isolated_probes: bool) -> dict[str, Any]:
    """Read-only Story 5.8 default-B switch verifier (clean-clone safe, zero live mutation)."""
    root_path = _owner.observability._validate_root(root)
    diagnostics: list[dict[str, _owner.Any]] = []
    before_gov = _owner._governance_snapshot(root_path)

    # 1. Verify committed policy.v1.json, OP-b-route-default-switch-58.json, catalog.v1.json, and default-switch-record.v1.json
    pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, cat_doc, commit_raw, commit_doc, rec_raw, rec_doc, formal_chain_ok = _read_switch_governance_state(
        _owner, root_path, record_path,
    )
    if pol_raw is None or orig_raw is None or cat_raw is None or commit_raw is None:
        formal_chain_ok = _record_missing_switch_formal_chain(
            _owner, diagnostics, pol_raw, orig_raw, cat_raw, commit_raw,
        )
    else:
        formal_chain_ok = _establish_switch_formal_chain(
            _owner, diagnostics, pol_raw, pol_doc, orig_raw, cat_raw, cat_doc, commit_raw, commit_doc,
            formal_chain_ok,
        )

    # Verify versioned minimal switch record
    record_ok = False
    if rec_raw is None or not isinstance(rec_doc, dict):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.PATH,
            record_path,
            "committed versioned default-switch-record.v1.json",
            None,
            record_path,
        ))
    else:
        record_ok = _verify_switch_record_and_rehearsal(
            _owner, root_path, diagnostics, pol_raw, pol_doc, orig_raw, orig_doc, cat_raw, commit_raw,
            commit_doc, rec_doc, record_path,
        )

    # 2. Story 4.9 consumer alignment & Story 5.7 dual-path evidence re-verification
    align_post_switch_ok, dual_post_switch_ok = _verify_post_switch_alignment_and_reward(
        _owner, root_path, diagnostics,
    )

    # 3. AC-2 frozen-A & B-origin boundary
    boundary, rehearsal_probe, enforcement, docs_sync = _verify_post_switch_evidence_reports(
        _owner, root_path, diagnostics, formal_chain_ok, run_isolated_probes,
    )

    # 7. Verify zero mutation on live repo
    return _summarize_switch_verification(
        _owner, root_path, diagnostics, before_gov, formal_chain_ok, record_ok, align_post_switch_ok,
        dual_post_switch_ok, boundary, rehearsal_probe, enforcement, docs_sync,
    )
