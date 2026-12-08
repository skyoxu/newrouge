"""Exit consumer alignment probe."""

from __future__ import annotations

from typing import Any


def _audit_exit_consumer_conditions(_owner, root_path, candidate_allow):
    align_report = _owner._audit_live_exit_consumer_alignment(
        root_path,
        probe_temp_contracts=candidate_allow,
    )
    if candidate_allow:
        real_align_diags = list(align_report.get("diagnostics") or [])
        consumer_alignment_ok = bool(align_report.get("ok") and len(real_align_diags) == 0)
    else:
        real_align_diags = [
            ad
            for ad in (align_report.get("diagnostics") or [])
            if not (
                isinstance(ad, dict)
                and ad.get("actual") == "skip_live_probes"
                and ad.get("entity_id") in {"probe:live_probes_skipped", "clean_clone_without_logs"}
            )
        ]
        ac1_ok = bool((align_report.get("consumer_matrix") or {}).get("ok"))
        ac2_doc_ok = bool(
            (((align_report.get("five_state_version_contract") or {}).get("migration_doc") or {}).get("ok"))
        )
        ac3_ok = bool((align_report.get("docs_skills_adr_alignment") or {}).get("ok"))
        ac4_rep = align_report.get("git_layout_and_codec_audit") or {}
        ac4_static_ok = bool(
            ac4_rep.get("formal_schemas_present")
            and ac4_rep.get("minimal_governance_files_present")
            and ac4_rep.get("logs_excluded_from_knowledge_search")
            and ac4_rep.get("zero_duplicate_codec_verified")
            and ac4_rep.get("generic_b_route_ready_without_reward_hacks")
        )
        consumer_alignment_ok = bool(
            ac1_ok and ac2_doc_ok and ac3_ok and ac4_static_ok and len(real_align_diags) == 0
        )
    return consumer_alignment_ok, align_report, real_align_diags


def _record_exit_consumer_audit(
    _owner, diagnostics, default_b_enabled, candidate_allow, consumer_alignment_ok, inflight_cache_key,
    align_report, real_align_diags,
):
    consumer_alignment_summary = {
        "checked": True,
        "ok": consumer_alignment_ok,
        "live_probes_executed": bool(candidate_allow),
        "status": "passed" if consumer_alignment_ok else "blocked",
        "total_consumers": (align_report.get("consumer_matrix") or {}).get("total_consumers"),
        "default_b_enabled": bool(default_b_enabled and consumer_alignment_ok),
        "diagnostic_count": len(real_align_diags),
    }
    added_align_diags: list[dict[str, _owner.Any]] = []
    if not consumer_alignment_ok:
        for ad in real_align_diags[:10]:
            added_align_diags.append(ad)
        if not real_align_diags:
            added_align_diags.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.BUNDLE,
                "story_4_9_consumer_alignment",
                "Story 4.9 consumer alignment ok=True",
                "blocked",
                "docs/workflows/b-route-consumer-alignment.md",
            ))
        diagnostics.extend(added_align_diags)
    if inflight_cache_key is not None:
        stored_align = _owner.deepcopy((
            consumer_alignment_ok,
            dict(consumer_alignment_summary),
            list(added_align_diags),
        ))
        with _owner._EXIT_GATE_CACHE_LOCK:
            if len(_owner._INFLIGHT_STATIC_ALIGN_CACHE) >= 32:
                _owner._INFLIGHT_STATIC_ALIGN_CACHE.clear()
            _owner._INFLIGHT_STATIC_ALIGN_CACHE[inflight_cache_key] = stored_align
    return consumer_alignment_summary
