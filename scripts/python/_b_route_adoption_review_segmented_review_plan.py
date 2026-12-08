"""Adoption review segmented review plan."""

from __future__ import annotations

import _b_route_adoption_review_adoption_batch_packing as _adoption_batch_packing
import _b_route_adoption_review_adoption_review_frames as _adoption_review_frames


def build_segmented_adoption_plan(_owner, subject):
    from _capability_input_integrity import configured_input_limit, measure_request
    cache_key = (subject.get('operation_id'), _owner.codec.canonical_digest(subject), configured_input_limit())
    with _owner._POLICY_OBS_LOCK:
        cached_plan = _owner._SEGMENTED_ADOPTION_PLAN_CACHE.get(cache_key)
    if cached_plan is not None:
        return _owner.deepcopy(cached_plan)
    header, units = _owner._decompose_adoption_subject(subject)
    all_obligations = _owner.obligations(subject)
    all_obligations_set = set(all_obligations)
    assigned_checks = set().union(*(u.get('check_ids', []) for u in units)) if units else set()
    unassigned_checks = [c for c in all_obligations if c not in assigned_checks]
    if unassigned_checks and units:
        units[0]['check_ids'] = sorted(set(units[0]['check_ids']) | set(unassigned_checks))
    subject_digest, batches = _adoption_batch_packing._derive_adoption_batch_inputs(_owner,
        subject, header, units, all_obligations_set, all_obligations,
    )
    plan_digest, plan_record, seg_count = _adoption_review_frames._build_segmented_adoption_manifest(_owner,
        batches, subject_digest, subject, all_obligations,
    )
    segments = _adoption_review_frames._build_segmented_adoption_frames(_owner,
        batches, all_obligations, seg_count, plan_digest, header, subject_digest, configured_input_limit, measure_request,
    )
    result = {'plan_record': plan_record, 'plan_digest': plan_digest, 'segments': segments}
    stored_plan = _owner.deepcopy(result)
    with _owner._POLICY_OBS_LOCK:
        if cache_key in _owner._SEGMENTED_ADOPTION_PLAN_CACHE:
            _owner._SEGMENTED_ADOPTION_PLAN_CACHE.pop(cache_key, None)
        elif len(_owner._SEGMENTED_ADOPTION_PLAN_CACHE) >= 3:
            _owner._SEGMENTED_ADOPTION_PLAN_CACHE.pop(next(iter(_owner._SEGMENTED_ADOPTION_PLAN_CACHE)), None)
        _owner._SEGMENTED_ADOPTION_PLAN_CACHE[cache_key] = stored_plan
    return result
