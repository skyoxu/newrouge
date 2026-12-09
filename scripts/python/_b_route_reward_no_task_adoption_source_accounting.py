"""Source accounting."""

from __future__ import annotations

from _b_route_reward_no_task_adoption_retained_source_logs import _read_retained_source_and_accounting_evidence
from _b_route_reward_no_task_adoption_retained_source_logs import _verify_retained_accounting_record
from _b_route_reward_no_task_adoption_retained_source_logs import _verify_retained_source_audit_and_verdict
from _b_route_reward_no_task_adoption_source_authority import _verify_prior_task_and_committed_authority
from _b_route_reward_no_task_adoption_source_plan_coverage import _check_source_coverage_denominators
from _b_route_reward_no_task_adoption_source_plan_coverage import _verify_requirements_and_non_task_dispositions
from _b_route_reward_no_task_adoption_source_plan_coverage import _verify_reward_plan_source_binding
from pathlib import Path
from typing import Any


def _read_legacy_and_reward_source_sets(_owner, diagnostics, root):
    ch3_doc, ch3_dg, _ = _owner._safe_read_json(root, _owner.CUMULATIVE_SOURCE_SET_PATH, diagnostics)
    rw_doc, rw_dg, _ = _owner._safe_read_json(root, _owner.REWARD_SOURCE_SET_PATH, diagnostics)

    cumulative_preserved = False
    reward_source_set_valid = False
    if isinstance(ch3_doc, dict):
        active_ch3 = set(ch3_doc.get("active_sources") or [])
        retired_ch3 = {
            row.get("path") for row in (ch3_doc.get("retirements") or []) if isinstance(row, dict)
        }
        cumulative_preserved = (
            _owner.BASELINE_GDD_PATH in active_ch3
            and _owner.INCREMENTAL_GDD_PATH in active_ch3
            and set(_owner.EXPECTED_RETIREMENTS).issubset(retired_ch3)
        )
        if not cumulative_preserved:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                _owner.CUMULATIVE_SOURCE_SET_PATH,
                {"active_sources_include": [_owner.BASELINE_GDD_PATH, _owner.INCREMENTAL_GDD_PATH],
                 "retirements_include": list(_owner.EXPECTED_RETIREMENTS)},
                {"active_sources": sorted(active_ch3), "retirements": sorted(p for p in retired_ch3 if p)},
                _owner.CUMULATIVE_SOURCE_SET_PATH,
            ))

    if isinstance(rw_doc, dict):
        active_rw = set(rw_doc.get("active_sources") or [])
        retired_rw = {
            row.get("path") for row in (rw_doc.get("retirements") or []) if isinstance(row, dict)
        }
        reward_source_set_valid = (
            _owner.INCREMENTAL_GDD_PATH in active_rw
            and set(_owner.EXPECTED_RETIREMENTS).issubset(retired_rw)
        )
        if not reward_source_set_valid:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                _owner.REWARD_SOURCE_SET_PATH,
                {"active_sources_include": [_owner.INCREMENTAL_GDD_PATH],
                 "retirements_include": list(_owner.EXPECTED_RETIREMENTS)},
                {"active_sources": sorted(active_rw), "retirements": sorted(p for p in retired_rw if p)},
                _owner.REWARD_SOURCE_SET_PATH,
            ))
    return ch3_dg, rw_dg, cumulative_preserved, reward_source_set_valid


def _recompute_reward_source_accounting(_owner, diagnostics, root):
    recomputed_manifest_digest: str | None = None
    recomputed_block_ids: set[str] = set()
    try:
        obs_src = _owner.route_sources.Observations(root)
        ns = _owner.argparse.Namespace(source_set=_owner.REWARD_SOURCE_SET_PATH, declaration=None, previous=None)
        src_set_obj, _decl, patterns, retired = _owner.route_sources.effective(obs_src, ns)
        prev_ledger, prior_sources = _owner.route_sources.previous_context(obs_src, ns, src_set_obj, retired)
        manifest_re, ledger_re = _owner.build_source_ledger.build_ledger(
            obs_src.root,
            patterns,
            "add",
            True,
            prev_ledger,
            retired,
            text_reader=obs_src.reader,
            previous_sources=prior_sources,
        )
        raw_m_sha = str(manifest_re.get("manifest_sha256") or "")
        recomputed_manifest_digest = (
            raw_m_sha if raw_m_sha.startswith("sha256:") else f"sha256:{raw_m_sha}"
        )
        recomputed_block_ids = {
            str(b.get("block_id"))
            for b in (ledger_re.get("blocks") or [])
            if isinstance(b, dict) and type(b.get("block_id")) is str
        }
        if len(recomputed_block_ids) != 14:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                _owner.INCREMENTAL_GDD_PATH,
                "14 recomputed source blocks from b-route-reward-source-set.json",
                len(recomputed_block_ids),
                _owner.INCREMENTAL_GDD_PATH,
            ))
    except (_owner.codec.CodecError, ValueError, OSError) as exc:
        diagnostics.append(_owner._diag(
            _owner._classify_read_exc(exc) if not isinstance(exc, _owner.codec.CodecError) else exc.diagnostic.reason_code,
            _owner.codec.Stage.CONTENT,
            _owner.REWARD_SOURCE_SET_PATH,
            "recomputable source manifest and 14 source blocks",
            str(exc)[:200],
            _owner.REWARD_SOURCE_SET_PATH,
        ))
    return recomputed_manifest_digest, recomputed_block_ids


def _summarize_source_accounting(
    _owner, start_len, diagnostics, ch3_dg, rw_dg, cumulative_preserved, reward_source_set_valid,
    recomputed_manifest_digest, recomputed_block_ids, source_manifest_digest, requirement_ids,
    source_block_ids, non_task_sinks, prior_req_ids, unresolved_dispositions, pre_created_count,
    committed_authority_verified, log_retention_mode, retained_3a_summary,
):
    return {
        "ok": len(diagnostics) == start_len,
        "log_retention_mode": log_retention_mode,
        "cumulative_source_set_preserved": cumulative_preserved,
        "reward_source_set_valid": reward_source_set_valid,
        "chapter3_source_set_digest": ch3_dg,
        "reward_source_set_digest": rw_dg,
        "source_manifest_digest": source_manifest_digest,
        "recomputed_source_manifest_digest": recomputed_manifest_digest,
        "recomputed_source_block_count": len(recomputed_block_ids),
        "requirement_count": len(requirement_ids),
        "requirement_ids": requirement_ids,
        "unique_source_block_count": len(set(source_block_ids)),
        "prior_requirement_ids": sorted(prior_req_ids),
        "non_task_sinks": sorted(non_task_sinks),
        "committed_authority_files_verified": committed_authority_verified,
        "accounted_gaps_marked_satisfied": len(unresolved_dispositions) > 0,
        "truncated_by_initial_flow_or_task_refs": len(recomputed_block_ids) != 14,
        "pre_created_task_or_readiness_count": pre_created_count,
        "retained_3a_logs": retained_3a_summary,
    }


def _verify_ac1_source_accounting_and_audit(_owner, root: Path, plan_doc: dict[str, Any] | None, commit_doc: dict[str, Any] | None, plan_id: str, strict_pre_3c: bool, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)

    ch3_dg, rw_dg, cumulative_preserved, reward_source_set_valid = _read_legacy_and_reward_source_sets(
        _owner, diagnostics, root,
    )

    # Recompute source manifest & 14 source blocks directly from live/clean-clone source files
    recomputed_manifest_digest, recomputed_block_ids = _recompute_reward_source_accounting(
        _owner, diagnostics, root,
    )

    source_manifest_digest = None
    requirement_ids: list[str] = []
    source_block_ids: list[str] = []
    non_task_sinks: set[str] = set()
    prior_req_ids: set[str] = set()
    unresolved_dispositions: list[str] = []
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"

    if isinstance(plan_doc, dict):
        source_manifest_digest = _verify_reward_plan_source_binding(
            _owner, diagnostics, root, recomputed_manifest_digest, source_manifest_digest, plan_rel, plan_id,
            plan_doc,
        )

        _verify_requirements_and_non_task_dispositions(
            _owner, diagnostics, requirement_ids, source_block_ids, non_task_sinks, prior_req_ids, plan_rel,
            plan_doc,
        )

        _check_source_coverage_denominators(
            _owner, diagnostics, recomputed_block_ids, requirement_ids, source_block_ids, non_task_sinks,
            unresolved_dispositions, plan_rel, plan_doc,
        )

    (pre_created_count, committed_authority_verified) = _verify_prior_task_and_committed_authority(
        _owner, diagnostics, root, plan_rel, plan_doc, commit_doc, strict_pre_3c,
    )

    # Optional retained 3A logs verification (verified strictly when present, skipped cleanly in clean-clone)
    acc_doc, acc_dg, aud_doc, aud_dg, ver_doc, ver_dg, retained_logs_present, log_retention_mode, retained_3a_summary = _read_retained_source_and_accounting_evidence(
        _owner, diagnostics, root,
    )
    if retained_logs_present:
        _verify_retained_accounting_record(_owner, diagnostics, acc_doc, acc_dg, retained_3a_summary)

        _verify_retained_source_audit_and_verdict(
            _owner, diagnostics, aud_doc, aud_dg, ver_doc, ver_dg, retained_3a_summary,
        )

    return _summarize_source_accounting(
        _owner, start_len, diagnostics, ch3_dg, rw_dg, cumulative_preserved, reward_source_set_valid,
        recomputed_manifest_digest, recomputed_block_ids, source_manifest_digest, requirement_ids,
        source_block_ids, non_task_sinks, prior_req_ids, unresolved_dispositions, pre_created_count,
        committed_authority_verified, log_retention_mode, retained_3a_summary,
    )
