"""Adoption review adoption review frames."""

from __future__ import annotations


def _build_segmented_adoption_manifest(_owner, batches, subject_digest, subject, all_obligations):
    seg_count = len(batches)
    _owner.require(1 <= seg_count <= 999, 'between 1 and 999 deterministic adoption review segments', seg_count,
            _owner.codec.ReasonCode.INVALID_ARGUMENT)
    plan_manifest = {
        'schema_version': _owner.SEGMENTED_ADOPTION_PLAN,
        'delivery': _owner.SEGMENTED_ADOPTION_DELIVERY,
        'operation_id': subject['operation_id'],
        'subject_digest': subject_digest,
        'policy_identity': subject['policy_identity'],
        'obligations': all_obligations,
        'segment_count': seg_count,
        'segments_meta': [
            {
                'segment_id': f'{i + 1:03d}',
                'ordinal': i + 1,
                'unit_ids': [u['unit_id'] for u in b_units],
                'unit_digests': [_owner.codec.canonical_digest(u) for u in b_units],
                'required_checks': b_checks,
            }
            for i, (b_units, b_checks) in enumerate(batches)
        ],
    }
    plan_digest = _owner.codec.canonical_digest(plan_manifest)
    plan_record = {**plan_manifest, 'plan_digest': plan_digest}
    return plan_digest, plan_record, seg_count


def _build_segmented_adoption_frames(
    _owner, batches, all_obligations, seg_count, plan_digest, header, subject_digest,
    configured_input_limit, measure_request,
):
    segments = []
    covered_checks = set()
    max_tokens = configured_input_limit() - _owner.SEGMENTED_RESERVED_OUTPUT_TOKENS
    for i, (b_units, b_checks) in enumerate(batches):
        seg_id = f'{i + 1:03d}'
        covered_checks.update(b_checks)
        envelope = {
            'delivery': _owner.SEGMENTED_ADOPTION_DELIVERY,
            'segment_id': seg_id,
            'segment_ordinal': i + 1,
            'segment_count': seg_count,
            'plan_digest': plan_digest,
            'required_checks': b_checks,
            'segment_sections': sorted({u['section'] for u in b_units}),
            'header': header,
            'units': b_units,
        }
        seg_prompt = _owner._segmented_prompt(envelope)
        seg_schema = _owner._segmented_verdict_schema(subject_digest, plan_digest, seg_id, b_checks)
        req_text = _owner._runner_frame(seg_prompt, seg_schema, schema_name='s.json')
        req_bytes = req_text.encode('utf-8')
        _owner.require(len(req_bytes) <= _owner.SEGMENTED_MAX_TURN_BYTES,
                {'maximum_segment_request_bytes': _owner.SEGMENTED_MAX_TURN_BYTES},
                {'segment_id': seg_id, 'actual_bytes': len(req_bytes)},
                _owner.codec.ReasonCode.INVALID_ARGUMENT)
        try:
            measure_request(req_text, max_bytes=_owner.SEGMENTED_MAX_TURN_BYTES, max_input_tokens=max_tokens)
        except ValueError as err:
            _owner.require(False, 'segment within 70k byte and 96k context budget', str(err),
                    _owner.codec.ReasonCode.INVALID_ARGUMENT)
        segments.append({
            'segment_id': seg_id,
            'ordinal': i + 1,
            'required_checks': b_checks,
            'prompt_bytes': seg_prompt.encode('utf-8'),
            'schema': seg_schema,
            'schema_bytes': _owner.raw(seg_schema),
            'request_text': req_text,
            'request_bytes': req_bytes,
        })
    _owner.require(covered_checks == set(all_obligations),
            'complete obligation coverage across adoption review segments', sorted(covered_checks))
    return segments
