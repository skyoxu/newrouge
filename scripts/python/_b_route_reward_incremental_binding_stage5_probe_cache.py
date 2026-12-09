"""Stage5 probe cache."""

from __future__ import annotations

def _fingerprint_readiness_fixture_inputs(_owner, active_b_rel, plan_id, root):
    probe_key_parts = [plan_id, active_b_rel]
    for krel in (
        f"docs/planning/b-route/plans/{plan_id}/1.json",
        active_b_rel,
        _owner.OVERLAY_CONTRACTS_PATH,
        _owner.OVERLAY_SLICE_PATH,
    ):
        try:
            probe_key_parts.append(_owner.codec.raw_digest(_owner._safe_read_bytes(root, krel, allow_logs=False)))
        except (OSError, ValueError):
            probe_key_parts.append("missing")
    for trel in (_owner.TASKS_MASTER_PATH, _owner.TASKS_BACK_PATH, _owner.TASKS_GAMEPLAY_PATH):
        try:
            probe_key_parts.append(_owner.records.task_document_digest(trel, _owner._safe_read_bytes(root, trel, allow_logs=False)))
        except (OSError, ValueError, _owner.codec.CodecError):
            probe_key_parts.append("missing")
    probe_cache_key = _owner.hashlib.sha256("|".join(probe_key_parts).encode("utf-8")).hexdigest()
    return probe_cache_key


def _read_cached_stage5_contract_result(_owner, diagnostics, old_done_covers_false_all, probe_cache_key):
    cached_probes, cached_old_done_false = _owner._CACHED_AC4_PROBE_OUT[probe_cache_key]
    probes = _owner.copy.deepcopy(cached_probes)
    if not cached_old_done_false:
        old_done_covers_false_all = False
    if not all((probes.get(k) or {}).get("ok") is True for k in (
        "positive_clean_clone_planned_and_non_done_gate",
        "negative_stale_binding_or_overlay_drift_blocked",
        "negative_missing_stage5_binding_blocked",
        "negative_unknown_requirement_binding_blocked",
    )):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "ac4_contract_probes",
            "positive clean-clone gate pass and all negative missing/stale/unknown binding probes blocked",
            probes,
            None,
        ))
    return old_done_covers_false_all, probes


def _record_stage5_contract_outcomes(
    _owner, diagnostics, probes, probe_cache_key, probe_old_done_false, pos_ok, stale_blocked,
    missing_blocked, unknown_blocked,
):
    if pos_ok and stale_blocked and missing_blocked and unknown_blocked:
        _owner._CACHED_AC4_PROBE_OUT[probe_cache_key] = (_owner.copy.deepcopy(probes), probe_old_done_false)
    else:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.BUNDLE,
            "ac4_contract_probes",
            "positive clean-clone gate pass and all negative missing/stale/unknown binding probes blocked",
            probes,
            None,
        ))
