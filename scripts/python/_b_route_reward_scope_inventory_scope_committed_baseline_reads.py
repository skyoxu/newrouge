"""Scope committed baseline reads."""

from __future__ import annotations

from _b_route_reward_scope_inventory_scope_post_adoption_contract import _record_scope_post_adoption_parity
from _b_route_reward_scope_inventory_scope_post_adoption_contract import _verify_scope_evolved_contract
from typing import Any


def _decode_scope_committed_baseline(_owner, root_resolved, norm_baseline_rel, committed_verification):
    raw_base = _owner._safe_read_bytes(root_resolved, norm_baseline_rel, allow_logs=False)
    committed_doc = _owner.codec.strict_json_loads(raw_base)
    if type(committed_doc) is not dict:
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.CONTENT,
            norm_baseline_rel,
            "committed baseline JSON object",
            type(committed_doc).__name__,
            norm_baseline_rel,
        ))
    committed_dg = committed_doc.get("content_digest")
    committed_verification["committed_content_digest"] = committed_dg
    body_copy = {k: v for k, v in committed_doc.items() if k != "content_digest"}
    recomputed_committed_dg = _owner.codec.canonical_digest(body_copy)
    self_integrity_ok = committed_dg == recomputed_committed_dg
    return committed_doc, committed_dg, recomputed_committed_dg, self_integrity_ok


def _verify_requested_scope_baseline(
    _owner, root_resolved, diagnostics, norm_baseline_rel, baseline_rel, post_adoption_ctx,
    deterministic_baseline, verify_committed,
):
    committed_verification: dict[str, _owner.Any] = {
        "requested": bool(verify_committed),
        "baseline_path": norm_baseline_rel if norm_baseline_rel is not None else baseline_rel,
        "matched": None,
        "live_content_digest": deterministic_baseline["content_digest"],
        "committed_content_digest": None,
    }
    if verify_committed:
        if norm_baseline_rel is None:
            committed_verification["matched"] = False
        else:
            try:
                committed_doc, committed_dg, recomputed_committed_dg, self_integrity_ok = _decode_scope_committed_baseline(
                    _owner, root_resolved, norm_baseline_rel, committed_verification,
                )
                if not post_adoption_ctx["active"]:
                    _verify_scope_exact_baseline(
                        _owner, diagnostics, norm_baseline_rel, deterministic_baseline,
                        committed_verification, committed_doc, committed_dg, self_integrity_ok,
                    )
                else:
                    has_governed_tasks, evolved_paths, drifted_paths, extra_live_paths, strict_gap_keys, base_gap, live_gap = _index_scope_post_adoption_paths(
                        _owner, post_adoption_ctx, deterministic_baseline, committed_doc,
                    )
                    expected_tests_ok, mapped_tests_ok, guardrails_ok, invariants_ok = _verify_scope_evolved_contract(
                        _owner, deterministic_baseline, committed_doc, has_governed_tasks, base_gap,
                        live_gap,
                    )
                    _record_scope_post_adoption_parity(
                        _owner, diagnostics, norm_baseline_rel, deterministic_baseline,
                        committed_verification, committed_doc, committed_dg, recomputed_committed_dg,
                        self_integrity_ok, evolved_paths, drifted_paths, extra_live_paths,
                        strict_gap_keys, base_gap, live_gap, expected_tests_ok, mapped_tests_ok,
                        guardrails_ok, invariants_ok,
                    )
            except _owner.codec.CodecError as exc:
                committed_verification["matched"] = False
                diagnostics.append(exc.diagnostic.to_dict())
            except UnicodeDecodeError as exc:
                committed_verification["matched"] = False
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.INVALID_UTF8,
                    _owner.codec.Stage.CONTENT,
                    norm_baseline_rel,
                    "valid UTF-8 encoded committed baseline JSON",
                    str(exc)[:200],
                    norm_baseline_rel,
                ))
            except (OSError, ValueError) as exc:
                committed_verification["matched"] = False
                diagnostics.append(_owner._diag(
                    _owner._classify_read_exc(exc),
                    _owner.codec.Stage.PATH,
                    norm_baseline_rel,
                    "existing committed docs/planning/b-route/reward-scope-baseline.v1.json",
                    str(exc)[:200],
                    norm_baseline_rel,
                ))
    return committed_verification


def _verify_scope_exact_baseline(
    _owner, diagnostics, norm_baseline_rel, deterministic_baseline, committed_verification,
    committed_doc, committed_dg, self_integrity_ok,
):
    exact_match = (
        self_integrity_ok
        and committed_dg == deterministic_baseline["content_digest"]
        and committed_doc == deterministic_baseline
    )
    committed_verification["matched"] = exact_match
    if not exact_match:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.DIGEST_MISMATCH,
            _owner.codec.Stage.CONTENT,
            norm_baseline_rel,
            deterministic_baseline["content_digest"],
            committed_dg,
            norm_baseline_rel,
        ))


def _index_scope_post_adoption_paths(_owner, post_adoption_ctx, deterministic_baseline, committed_doc):
    governed_ids = post_adoption_ctx.get("governed_b_task_ids", [])
    has_governed_tasks = bool(governed_ids)
    evolved_paths: list[str] = []
    drifted_paths: list[str] = []
    base_digests = {
        item["path"]: item["normalized_digest"]
        for item in (committed_doc.get("reuse_gap_map") or {}).get("tracked_file_digests", [])
        if isinstance(item, dict) and isinstance(item.get("path"), str)
    }
    live_digests = {
        item["path"]: item["normalized_digest"]
        for item in deterministic_baseline["reuse_gap_map"].get("tracked_file_digests", [])
    }
    for rel_p, base_d in sorted(base_digests.items()):
        live_d = live_digests.get(rel_p)
        if live_d == base_d:
            continue
        allowed_evolution = has_governed_tasks and rel_p.startswith(_owner.POST_ADOPTION_EVOLVABLE_PREFIXES)
        if allowed_evolution:
            evolved_paths.append(rel_p)
        else:
            drifted_paths.append(rel_p)
    extra_live_paths = sorted(set(live_digests) - set(base_digests))
    strict_gap_keys = (
        "target_flow_id",
        "critical_manifest_contains_target_flow",
        "pilot_manifest_flow_ids",
        "requirement_ids",
        "capability_refs",
        "flow_task_ids",
        "flow_handoffs",
        "inspection_reference_tasks",
    )
    base_gap = committed_doc.get("reuse_gap_map") or {}
    live_gap = deterministic_baseline["reuse_gap_map"]
    return has_governed_tasks, evolved_paths, drifted_paths, extra_live_paths, strict_gap_keys, base_gap, live_gap
