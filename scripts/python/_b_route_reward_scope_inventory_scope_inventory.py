"""Scope inventory."""

from __future__ import annotations

from _b_route_reward_scope_inventory_scope_committed_baseline_reads import _verify_requested_scope_baseline
from _b_route_reward_scope_inventory_scope_inventory_steps import _read_live_scope_inventory
from pathlib import Path
from typing import Any


def _read_and_validate_scope_proposals(
    _owner, root_resolved, diagnostics, baseline_rel, proposal_rel, proposal,
):
    norm_baseline_rel: str | None = None
    try:
        norm_baseline_rel = _owner.validate_rel_arg(baseline_rel, "baseline")
    except _owner.codec.CodecError as exc:
        diagnostics.append(exc.diagnostic.to_dict())

    if proposal_rel is not None:
        try:
            norm_prop = _owner.validate_rel_arg(proposal_rel, "proposal")
            allow_logs = norm_prop.startswith("logs/")
            raw_prop = _owner._safe_read_bytes(root_resolved, norm_prop, allow_logs=allow_logs)
            loaded_proposal = _owner.codec.strict_json_loads(raw_prop)
            _owner.validate_external_proposal(loaded_proposal, diagnostics)
        except _owner.codec.CodecError as exc:
            diagnostics.append(exc.diagnostic.to_dict())
        except UnicodeDecodeError as exc:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.INVALID_UTF8,
                _owner.codec.Stage.CONTENT,
                str(proposal_rel),
                "valid UTF-8 encoded proposal JSON file",
                str(exc)[:200],
                str(proposal_rel),
            ))
        except (OSError, ValueError) as exc:
            diagnostics.append(_owner._diag(
                _owner._classify_read_exc(exc),
                _owner.codec.Stage.PATH,
                str(proposal_rel),
                "readable proposal JSON file without reparse",
                str(exc)[:200],
                str(proposal_rel),
            ))
    if proposal is not None:
        _owner.validate_external_proposal(proposal, diagnostics)
    return norm_baseline_rel


def _assemble_reward_scope_report(
    _owner, diagnostics, git_live, source_set_audit, reuse_gap_map, replacement_boundary,
    scope_guardrails, pre_task_proof, adopted_3b_plan_hits, contract_reuse_audit, deterministic_baseline,
    committed_verification,
):
    ok = len(diagnostics) == 0
    return {
        "schema_version": _owner.SCHEMA_VERSION,
        "story_key": _owner.STORY_KEY_ID,
        "ok": ok,
        "status": "passed" if ok else "blocked",
        "reason_code": None if ok else diagnostics[0]["reason_code"],
        "captured_at": _owner.dt.datetime.now(_owner.dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "git_live": git_live,
        "content_digest": deterministic_baseline["content_digest"],
        "source_set_audit": source_set_audit,
        "reuse_gap_map": reuse_gap_map,
        "replacement_boundary": replacement_boundary,
        "scope_guardrails": scope_guardrails,
        "pre_task_proof": pre_task_proof,
        "adopted_3b_plan_hits": adopted_3b_plan_hits,
        "contract_reuse_audit": contract_reuse_audit,
        "committed_baseline_verification": committed_verification,
        "diagnostics": diagnostics,
        **_owner.INVARIANTS,
        "invariants": dict(_owner.INVARIANTS),
    }


def run_reward_scope_inventory(_owner, root: Path | str, *, verify_committed: bool, baseline_rel: str, proposal: dict[str, Any] | None, proposal_rel: str | None) -> dict[str, Any]:
    """Execute read-only Story 5.1 Reward scope, reuse, and pre-Task boundary inventory."""
    root_resolved = _owner.observability._validate_root(root)
    diagnostics: list[dict[str, _owner.Any]] = []

    norm_baseline_rel = _read_and_validate_scope_proposals(
        _owner, root_resolved, diagnostics, baseline_rel, proposal_rel, proposal,
    )

    git_live, post_adoption_ctx, source_set_audit, reuse_gap_map, replacement_boundary, scope_guardrails, pre_task_proof, adopted_3b_plan_hits, contract_reuse_audit, deterministic_baseline = _read_live_scope_inventory(
        _owner, root_resolved, diagnostics, norm_baseline_rel,
    )

    committed_verification = _verify_requested_scope_baseline(
        _owner, root_resolved, diagnostics, norm_baseline_rel, baseline_rel, post_adoption_ctx,
        deterministic_baseline, verify_committed,
    )

    return _assemble_reward_scope_report(
        _owner, diagnostics, git_live, source_set_audit, reuse_gap_map, replacement_boundary,
        scope_guardrails, pre_task_proof, adopted_3b_plan_hits, contract_reuse_audit,
        deterministic_baseline, committed_verification,
    )
