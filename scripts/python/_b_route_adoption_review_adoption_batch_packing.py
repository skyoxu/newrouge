"""Adoption review adoption batch packing."""

from __future__ import annotations


def _find_adoption_batch_end(
    _owner, idx, scan, batch_ord, target_budget, best_end, group_end, max_checks_per_seg,
    _checks_for, _probe_span_bytes,
):
    if _probe_span_bytes(idx, scan, batch_ord) <= target_budget:
        best_end = scan
        step = 1
        while best_end + step <= group_end:
            cand_end = best_end + step
            if len(_checks_for(idx, cand_end)) > max_checks_per_seg:
                break
            if _probe_span_bytes(idx, cand_end, batch_ord) <= target_budget:
                best_end = cand_end
                step *= 2
            else:
                break
        lo = best_end + 1
        hi = min(group_end, best_end + step - 1)
        while lo <= hi:
            mid = (lo + hi) // 2
            if len(_checks_for(idx, mid)) <= max_checks_per_seg and _probe_span_bytes(idx, mid, batch_ord) <= target_budget:
                best_end = mid
                lo = mid + 1
            else:
                hi = mid - 1
    else:
        lo, hi = idx + 1, scan - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            if _probe_span_bytes(idx, mid, batch_ord) <= target_budget:
                best_end = mid
                lo = mid + 1
            else:
                hi = mid - 1
    return best_end


def _preserve_batch_owner_unit(
    _owner, units, idx, best_end, group_end, max_checks_per_seg, target_budget, batch_ord,
    _checks_for, _probe_span_bytes,
):
    if (
        best_end < group_end
        and units[best_end - 1].get('owner_unit_id') is not None
        and units[best_end - 1].get('owner_unit_id') == units[best_end].get('owner_unit_id')
    ):
        owner_id = units[best_end]['owner_unit_id']
        owner_start = best_end - 1
        while owner_start > idx and units[owner_start - 1].get('owner_unit_id') == owner_id:
            owner_start -= 1
        owner_end = best_end + 1
        while owner_end < group_end and units[owner_end].get('owner_unit_id') == owner_id:
            owner_end += 1
        if (
            owner_start > idx
            and len(_checks_for(owner_start, owner_end)) <= max_checks_per_seg
            and _probe_span_bytes(owner_start, owner_end, batch_ord + 1) <= target_budget
        ):
            best_end = owner_start
    return best_end


def _pack_review_batches(
    _owner, units, group_d_ctx_payload, group_d_ctx_raw_bytes, header_raw_bytes, unit_raw_bytes,
    unit_check_sets, max_checks_per_seg, target_budget, _checks_for, _clean_span_units,
    _probe_span_bytes,
):
    batches = []
    idx = 0
    total_units = len(units)
    while idx < total_units:
        cur_group = units[idx].get('group')
        group_end = idx + 1
        while group_end < total_units and units[group_end].get('group') == cur_group:
            group_end += 1
        best_end = idx + 1
        cur_checks = set(unit_check_sets[idx])
        extra_ctx_raw = (
            group_d_ctx_raw_bytes
            if group_d_ctx_payload is not None
            and cur_group == 'D'
            and not units[idx]['unit_id'].startswith('prepared:common_header')
            else 0
        )
        est_raw = header_raw_bytes + extra_ctx_raw + unit_raw_bytes[idx]
        scan = idx + 1
        while scan < group_end:
            cand_checks = cur_checks | unit_check_sets[scan]
            if len(cand_checks) > max_checks_per_seg:
                break
            u_raw = unit_raw_bytes[scan]
            if est_raw + u_raw > 48000:
                break
            est_raw += u_raw
            cur_checks = cand_checks
            scan += 1
        batch_ord = len(batches) + 1
        best_end = _find_adoption_batch_end(_owner,
            idx, scan, batch_ord, target_budget, best_end, group_end, max_checks_per_seg, _checks_for, _probe_span_bytes,
        )
        best_end = _preserve_batch_owner_unit(_owner,
            units, idx, best_end, group_end, max_checks_per_seg, target_budget, batch_ord, _checks_for, _probe_span_bytes,
        )
        seg_checks = sorted(_checks_for(idx, best_end))
        clean_units = _clean_span_units(idx, best_end, batch_ord)
        batches.append((clean_units, seg_checks))
        idx = best_end
    return batches


def _derive_adoption_batch_inputs(_owner, subject, header, units, all_obligations_set, all_obligations):
    subject_digest = header['subject_digest']
    placeholder_plan_digest = 'sha256:' + ('0' * 64)
    target_budget = _owner.SEGMENTED_MAX_TURN_BYTES - 1800
    max_checks_per_seg = 40

    adopted_req_projection = _owner._build_adopted_req_projection(subject)
    group_d_ctx_payload = (
        {
            'adopted_req_projection': adopted_req_projection,
            'adopted_req_projection_digest': _owner.codec.canonical_digest(adopted_req_projection),
        }
        if adopted_req_projection and len(_owner.text(adopted_req_projection).encode('utf-8')) <= 16000
        else None
    )
    group_d_ctx_raw_bytes = len(_owner.text(group_d_ctx_payload).encode('utf-8')) if group_d_ctx_payload is not None else 0
    strip_keys = ('check_ids', 'fallback_check_id', 'group', 'owner_unit_id')

    header_raw_bytes = len(_owner.text(header).encode('utf-8'))
    unit_raw_bytes = [len(_owner.text(u).encode('utf-8')) for u in units]
    unit_check_sets = [set(u.get('check_ids', [])) for u in units]

    def _checks_for(start_i, end_i):
        merged = set()
        for k in range(start_i, end_i):
            merged |= unit_check_sets[k]
        if not merged:
            fb = units[start_i].get('fallback_check_id')
            merged.add(fb if fb in all_obligations_set else all_obligations[0])
        return merged

    def _clean_span_units(start_i, end_i, batch_ord):
        slice_u = units[start_i:end_i]
        clean_u = [{k: v for k, v in u.items() if k not in strip_keys} for u in slice_u]
        if (
            group_d_ctx_payload is not None
            and slice_u
            and slice_u[0].get('group') == 'D'
            and not any(u['unit_id'].startswith('prepared:common_header') for u in slice_u)
        ):
            ctx_unit = {
                'unit_id': f'prepared:adopted_req_context:b{batch_ord:03d}',
                'section': 'prepared.adopted_req_projection',
                'key': 'adopted_req_projection',
                'payload': _owner.deepcopy(group_d_ctx_payload),
            }
            clean_u = [ctx_unit, *clean_u]
        return clean_u

    def _probe_span_bytes(start_i, end_i, batch_ord):
        seg_c = sorted(_checks_for(start_i, end_i))
        clean_u = _clean_span_units(start_i, end_i, batch_ord)
        env = {
            'delivery': _owner.SEGMENTED_ADOPTION_DELIVERY,
            'segment_id': '000',
            'segment_ordinal': batch_ord,
            'segment_count': 999,
            'plan_digest': placeholder_plan_digest,
            'required_checks': seg_c,
            'segment_sections': sorted({u['section'] for u in clean_u}),
            'header': header,
            'units': clean_u,
        }
        s_prompt = _owner._segmented_prompt(env)
        s_schema = _owner._segmented_verdict_schema(subject_digest, placeholder_plan_digest, '000', seg_c)
        return len(_owner._runner_frame(s_prompt, s_schema, schema_name='s.json').encode('utf-8'))

    batches = _pack_review_batches(_owner,
        units, group_d_ctx_payload, group_d_ctx_raw_bytes, header_raw_bytes, unit_raw_bytes, unit_check_sets,
        max_checks_per_seg, target_budget, _checks_for, _clean_span_units, _probe_span_bytes,
    )
    return subject_digest, batches
