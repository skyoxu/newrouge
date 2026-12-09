"""Exit consumer alignment state."""

from __future__ import annotations

from _b_route_a_exit_gate_exit_consumer_alignment_probe import _audit_exit_consumer_conditions
from _b_route_a_exit_gate_exit_consumer_alignment_probe import _record_exit_consumer_audit


def _may_probe_exit_live_consumer_contracts(
    _owner, authority_missing_or_corrupt, inflight_before_candidates, pending_state_unknown,
    active_pending_ops, unresolved_legacy_journals, frozen_inv, active_a_blocking_exit,
    unknown_or_unproven, default_b_enabled, recovery_check, reconsume_stale,
):
    candidate_allow = (
        not authority_missing_or_corrupt
        and not reconsume_stale
        and inflight_before_candidates is None
        and frozen_inv["valid"]
        and not pending_state_unknown
        and len(active_a_blocking_exit) == 0
        and len(unknown_or_unproven) == 0
        and (len(active_pending_ops) + len(unresolved_legacy_journals)) == 0
        and default_b_enabled
        and recovery_check["ok"]
    )
    return candidate_allow


def _read_exit_consumer_alignment(
    _owner, diagnostics, authority_missing_or_corrupt, pol_dg, cat_dg, orig_dg, inflight_before_candidates,
    root_path, default_b_enabled, reconsume_stale, candidate_allow,
):
    if authority_missing_or_corrupt or reconsume_stale:
        consumer_alignment_summary = {
            "checked": False,
            "ok": False,
            "live_probes_executed": False,
            "reason": "short_circuited_after_authority_corruption_or_stale_reconsume",
        }
        consumer_alignment_ok = False
    else:
        inflight_cache_key = (
            (str(root_path.resolve()), pol_dg, cat_dg, orig_dg)
            if (inflight_before_candidates is not None and not candidate_allow)
            else None
        )
        inflight_entry = None
        if inflight_cache_key is not None:
            with _owner._EXIT_GATE_CACHE_LOCK:
                inflight_entry = _owner._INFLIGHT_STATIC_ALIGN_CACHE.get(inflight_cache_key)
        if inflight_entry is not None:
            consumer_alignment_ok, consumer_alignment_summary, cached_align_diags = _owner.deepcopy(inflight_entry)
            diagnostics.extend(cached_align_diags)
        else:
            try:
                consumer_alignment_ok, align_report, real_align_diags = _audit_exit_consumer_conditions(
                    _owner, root_path, candidate_allow,
                )
                consumer_alignment_summary = _record_exit_consumer_audit(
                    _owner, diagnostics, default_b_enabled, candidate_allow, consumer_alignment_ok,
                    inflight_cache_key, align_report, real_align_diags,
                )
            except (_owner.codec.CodecError, OSError, ValueError) as exc:
                consumer_alignment_ok = False
                consumer_alignment_summary = {
                    "checked": True,
                    "ok": False,
                    "error": str(exc)[:200],
                }
                diagnostics.append(
                    exc.diagnostic.to_dict()
                    if isinstance(exc, _owner.codec.CodecError)
                    else _owner._diag(
                        _owner.codec.ReasonCode.CONFLICT,
                        _owner.codec.Stage.BUNDLE,
                        "story_4_9_consumer_alignment",
                        "readable Story 4.9 consumer alignment audit",
                        str(exc)[:200],
                        "docs/workflows/b-route-consumer-alignment.md",
                    )
                )
    return consumer_alignment_summary, consumer_alignment_ok
