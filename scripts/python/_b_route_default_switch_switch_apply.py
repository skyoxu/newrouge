"""Switch apply."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_existing_switch_intent(_owner, root_path, operation_id, existing_ops):
    env = existing_ops[operation_id]
    env_meta = (env.get("frozen") or {}).get("switch_meta") or {}
    _owner._require(
        env.get("schema_version") == _owner.OPERATION_SCHEMA
        and (env.get("frozen") or {}).get("producer") == _owner.PRODUCER
        and env_meta.get("action") == "switch_default_to_b",
        {"schema_version": _owner.OPERATION_SCHEMA, "producer": _owner.PRODUCER, "action": "switch_default_to_b"},
        {
            "schema_version": env.get("schema_version"),
            "producer": (env.get("frozen") or {}).get("producer"),
            "action": env_meta.get("action"),
        },
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.journal._operation_ref(operation_id),
    )
    _owner._require(
        _owner.commit.terminal_valid(root_path, env),
        "terminal valid committed switch_default_to_b operation",
        env.get("state"),
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.journal._operation_ref(operation_id),
    )
    pol_raw, pol_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
    env_target = next(
        (t for t in ((env.get("frozen") or {}).get("targets") or []) if isinstance(t, dict) and t.get("path") == _owner.POLICY_PATH),
        None,
    )
    sb = (pol_doc or {}).get("switch_boundary") if isinstance(pol_doc, dict) else {}
    _owner._require(
        pol_raw is not None
        and isinstance(env_target, dict)
        and env_target.get("after_raw_digest") == _owner.codec.raw_digest(pol_raw)
        and sb.get("default_route") == "B"
        and sb.get("a_write_allowed") is True,
        "committed switch_default_to_b target matching live default-B policy",
        {
            "target_after_digest": None if not isinstance(env_target, dict) else env_target.get("after_raw_digest"),
            "live_policy_digest": None if pol_raw is None else _owner.codec.raw_digest(pol_raw),
            "default_route": sb.get("default_route"),
        },
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )
    return env, env_meta


def _resume_existing_switch_intent(_owner, root_path, operation_id, env, env_meta, write_record):
    pub = _owner.commit.execute(root_path, operation_id=operation_id, stage="publish")
    record_recovered = False
    if write_record and not (root_path / _owner.SWITCH_RECORD_PATH).exists():
        req_prereq = ((env.get("frozen") or {}).get("request") or {}).get("prerequisites") or {}
        record_doc = _owner.build_default_switch_record(
            root_path,
            operation_id=operation_id,
            rehearsal_binding_digest=env_meta["rehearsal_binding_digest"],
            rehearsal_log_path=req_prereq.get("rehearsal_receipt_ref"),
            rehearsal_log_raw_digest=req_prereq.get("rehearsal_receipt_digest"),
        )
        _owner._write_switch_record_under_boundary(root_path, operation_id=operation_id, record_doc=record_doc)
        record_recovered = True
    return {
        "ok": True,
        "status": "committed_noop",
        "operation_id": operation_id,
        "published": pub["published"],
        "noop": pub["noop"],
        "default_b_enabled": True,
        "switch_record_path": _owner.SWITCH_RECORD_PATH if (write_record and (root_path / _owner.SWITCH_RECORD_PATH).exists()) else None,
        "switch_record_recovered": record_recovered,
        **_owner.STATIC_INVARIANTS,
        "diagnostics": [],
    }


def _verify_existing_switch_publication(_owner, root_path, operation_id, commit_rel):
    commit_raw, commit_doc = _owner._read_json(root_path, commit_rel)
    assert commit_raw is not None
    vr = _owner.records.validate_record(commit_raw, path=commit_rel)
    _owner._require(
        vr.ok and isinstance(commit_doc, dict),
        "schema-valid commit receipt",
        None if vr.ok else vr.diagnostic.to_dict(),
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=commit_rel,
    )
    policy_target = next(
        (t for t in (commit_doc.get("targets") or []) if isinstance(t, dict) and t.get("path") == _owner.POLICY_PATH),
        None,
    )
    _owner._require(
        commit_doc.get("operation_id") == operation_id
        and _owner.TARGET_SCOPE in (commit_doc.get("scopes") or [])
        and isinstance(policy_target, dict),
        "policy:default switch_default_to_b commit receipt",
        {"operation_id": commit_doc.get("operation_id"), "scopes": commit_doc.get("scopes")},
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=commit_rel,
    )
    pol_raw, pol_doc = _owner._read_json(root_path, _owner.POLICY_PATH)
    cat_raw, cat_doc = _owner._read_json(root_path, _owner.CATALOG_PATH)
    sb = (pol_doc or {}).get("switch_boundary") if isinstance(pol_doc, dict) else {}
    pol_dg = _owner.codec.raw_digest(pol_raw) if pol_raw is not None else None
    commit_dg = _owner.codec.raw_digest(commit_raw)
    head_match = any(
        isinstance(sh, dict)
        and sh.get("scope_id") == _owner.TARGET_SCOPE
        and isinstance(sh.get("receipt_ref"), dict)
        and sh["receipt_ref"].get("path") == commit_rel
        and sh["receipt_ref"].get("digest") == commit_dg
        for sh in ((cat_doc or {}).get("scope_heads") or [])
    )
    _owner._require(
        pol_dg is not None
        and policy_target.get("after_digest") == pol_dg
        and sb.get("default_route") == "B"
        and sb.get("a_write_allowed") is True
        and list(sb.get("allowed_a_operations") or []) == list(_owner.ALLOWED_A_OPERATIONS)
        and ((cat_doc or {}).get("policy_ref") or {}).get("digest") == pol_dg
        and head_match,
        "committed clean-clone policy:default switch receipt matching live policy and catalog",
        {
            "policy_digest_match": policy_target.get("after_digest") == pol_dg,
            "default_route": sb.get("default_route"),
            "head_match": head_match,
        },
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=commit_rel,
    )
    return pol_doc, commit_doc


def _recover_existing_switch_record(_owner, root_path, operation_id, pol_doc, write_record, commit_doc):
    record_recovered = False
    if write_record and not (root_path / _owner.SWITCH_RECORD_PATH).exists():
        reh_path_rec, reh_dg_rec = _owner._extract_rehearsal_ref_from_commit(commit_doc)
        binding_dg = _owner.compute_rehearsal_binding_digest(
            pol_doc,
            target_scope=_owner.TARGET_SCOPE,
            contract_version=_owner.CONTRACT_VERSION,
        )
        record_doc = _owner.build_default_switch_record(
            root_path,
            operation_id=operation_id,
            rehearsal_binding_digest=binding_dg,
            rehearsal_log_path=reh_path_rec,
            rehearsal_log_raw_digest=reh_dg_rec,
        )
        _owner._write_switch_record_under_boundary(root_path, operation_id=operation_id, record_doc=record_doc)
        record_recovered = True
    return {
        "ok": True,
        "status": "committed_noop",
        "operation_id": operation_id,
        "published": True,
        "noop": True,
        "default_b_enabled": True,
        "switch_record_path": _owner.SWITCH_RECORD_PATH if (write_record and (root_path / _owner.SWITCH_RECORD_PATH).exists()) else None,
        "switch_record_recovered": record_recovered,
        **_owner.STATIC_INVARIANTS,
        "diagnostics": [],
    }


def _verify_switch_and_run_rehearsal(
    _owner, root_path, operation_id, include_alignment_probes, rehearsal_log_path,
):
    prereqs = _owner.check_prerequisites(root_path, include_alignment_probes=include_alignment_probes)
    _owner._require(
        prereqs["ok"],
        "all Story 5.8 prerequisites satisfied (4.9, 4.10, 5.7, zero pending, exact before digests)",
        prereqs["diagnostics"],
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )

    # AC-2: Frozen-A & B-origin boundary + candidate build
    _, current_policy = _owner._read_json(root_path, _owner.POLICY_PATH)
    candidate_policy = _owner.build_candidate_policy(
        root_path,
        current_policy_doc=current_policy,
        target_default_route="B",
        a_write_allowed=True,
    )
    boundary = _owner.verify_frozen_a_and_b_origin_boundary(root_path, candidate_policy=candidate_policy)
    _owner._require(
        boundary["ok"],
        "valid frozen-A and B-origin boundary",
        boundary["diagnostics"],
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )

    # AC-3: Bound isolated switch + compensation rehearsal before live apply
    rehearsal = _owner.run_isolated_rehearsal(
        root_path,
        operation_id=operation_id,
        candidate_policy=candidate_policy,
        rehearsal_log_path=rehearsal_log_path,
        overwrite_log=False,
    )
    _owner._require(
        rehearsal["ok"],
        "isolated switch and compensation rehearsal passed",
        rehearsal,
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    return prereqs, candidate_policy, rehearsal


def _apply_verified_switch_under_contract(
    _owner, root_path, operation_id, pointers_before, write_record, prereqs, include_alignment_probes,
    candidate_policy, rehearsal,
):
    live_check = _owner.check_prerequisites(root_path, include_alignment_probes=include_alignment_probes)
    _owner._require(
        live_check["ok"] is True and live_check["before_digests"] == prereqs["before_digests"],
        {"ok": True, "before_digests": prereqs["before_digests"]},
        {"ok": live_check["ok"], "before_digests": live_check["before_digests"], "diagnostics": live_check.get("diagnostics")},
        _owner.codec.ReasonCode.INPUT_STALE if live_check["before_digests"] != prereqs["before_digests"] else _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
        resume_ref=_owner.POLICY_PATH,
    )

    # AC-4: Governed live commit via shared journal / receipt / catalog-last
    req = _owner.build_switch_request(
        root_path,
        operation_id=operation_id,
        action="switch_default_to_b",
        candidate_policy=candidate_policy,
        rehearsal_receipt_ref=rehearsal.get("rehearsal_log_path"),
        rehearsal_receipt_digest=rehearsal.get("rehearsal_log_raw_digest"),
        consumer_alignment_ok=True,
        e2e_recovery_ready=True,
    )
    lifecycle = _owner._execute_commit_lifecycle(root_path, operation_id, req)

    record_written_path: str | None = None
    if write_record:
        record_doc = _owner.build_default_switch_record(
            root_path,
            operation_id=operation_id,
            rehearsal_binding_digest=rehearsal["rehearsal_binding_digest"],
            rehearsal_log_path=rehearsal.get("rehearsal_log_path"),
            rehearsal_log_raw_digest=rehearsal.get("rehearsal_log_raw_digest"),
        )
        _owner._write_switch_record_under_boundary(root_path, operation_id=operation_id, record_doc=record_doc)
        record_written_path = _owner.SWITCH_RECORD_PATH

    pointers_after = _owner._pointer_snapshot(root_path)
    _owner._require(
        pointers_before == pointers_after,
        "Knowledge publish pointers untouched by policy switch",
        {"before": pointers_before, "after": pointers_after},
        _owner.codec.ReasonCode.CONFLICT,
        entity_id=operation_id,
    )
    return lifecycle, record_written_path


def apply_default_switch(_owner, root: Path | str, *, operation_id: str, rehearsal_log_path: str | None, write_record: bool, include_alignment_probes: bool) -> dict[str, Any]:
    """AC-1..AC-4: Re-verify prereqs + boundary, run isolated rehearsal, and commit live switch."""
    root_path = _owner.observability._validate_root(root)
    _owner.codec.validate_business_id(operation_id)
    pointers_before = _owner._pointer_snapshot(root_path)

    # Idempotent short-circuit if already committed with exact policy_switch operation_id (journal or clean-clone receipt)
    existing_ops = {row["operation_id"]: row for row in _owner.journal.operation_inventory(root_path)}
    commit_rel = f"docs/planning/b-route/commits/{operation_id}.json"
    has_commit_receipt = (root_path / commit_rel).exists()

    if operation_id in existing_ops:
        env, env_meta = _verify_existing_switch_intent(_owner, root_path, operation_id, existing_ops)
        return _resume_existing_switch_intent(_owner, root_path, operation_id, env, env_meta, write_record)

    if has_commit_receipt:
        pol_doc, commit_doc = _verify_existing_switch_publication(_owner, root_path, operation_id, commit_rel)
        return _recover_existing_switch_record(
            _owner, root_path, operation_id, pol_doc, write_record, commit_doc,
        )

    # AC-1: Prerequisites
    prereqs, candidate_policy, rehearsal = _verify_switch_and_run_rehearsal(
        _owner, root_path, operation_id, include_alignment_probes, rehearsal_log_path,
    )

    # Re-verify live prerequisites and before digests immediately prior to live commit
    lifecycle, record_written_path = _apply_verified_switch_under_contract(
        _owner, root_path, operation_id, pointers_before, write_record, prereqs, include_alignment_probes,
        candidate_policy, rehearsal,
    )

    return {
        "ok": True,
        "status": "committed",
        "operation_id": operation_id,
        "published": lifecycle["publish"]["published"],
        "noop": lifecycle["publish"]["noop"],
        "policy_revision": candidate_policy["policy_revision"],
        "default_b_enabled": True,
        "rehearsal_binding_digest": rehearsal["rehearsal_binding_digest"],
        "rehearsal_log_path": rehearsal.get("rehearsal_log_path"),
        "switch_record_path": record_written_path,
        **_owner.STATIC_INVARIANTS,
        "diagnostics": [],
    }
