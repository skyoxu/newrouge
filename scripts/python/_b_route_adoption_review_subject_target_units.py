"""Adoption review subject target units."""

from __future__ import annotations


def _append_adoption_frozen_target_units(_owner, state):
    state.group_c = []
    for idx, target in enumerate(state.preview['targets']):
        bef = state.before_files[idx]
        before_obj = {
            'path': bef['path'],
            'prior_file_absent': bef['text'] is None,
            'raw_base64_sha256': (_owner.codec.raw_digest(bef['raw_base64'].encode('ascii'))
                                  if bef['raw_base64'] is not None else None),
            'text': bef['text'],
        }
        cids = [f'target:{idx}']
        if idx == len(state.preview['targets']) - 1 and 'target_before_after' in state.all_obligations_set:
            cids.append('target_before_after')
        state.group_c.append({
            'unit_id': f'target:{idx:04d}',
            'section': 'preview.targets',
            'key': target['path'],
            'check_ids': cids,
            'fallback_check_id': 'target_before_after',
            'payload': {
                'target_index': idx,
                'target': _owner.deepcopy(target),
                'before_file': before_obj,
                'template_path': state.templates[idx]['path_template'] if idx < len(state.templates) else None,
                'template_digest': _owner.codec.canonical_digest(state.templates[idx]) if idx < len(state.templates) else None,
            },
        })


def _append_adoption_prepared_input_units(_owner, state, decompose_inputs):
    state.group_d = []
    if type(state.prep_inputs) is dict and 'contract' in state.prep_inputs and 'global_proof' in state.prep_inputs:
        prep_common, prep_units, prep_host_frames = decompose_inputs(state.prep_inputs)
        transcript_kinds = (
            'gp_extraction_header',
            'gp_extraction_item',
            'gp_comparison_header',
            'gp_comparison_item',
            'gp_candidate_header',
            'gp_candidate_item',
        )
        transcript_units = [u for u in prep_units if u.get('unit_kind') in transcript_kinds]
        proj_inline = len(_owner.text(state.adopted_req_projection).encode('utf-8')) <= 14000
        state.group_d.append({
            'unit_id': 'prepared:common_header',
            'section': 'prepared.common_header',
            'key': 'common_header',
            'check_ids': [],
            'fallback_check_id': 'cumulative_preservation',
            'payload': {
                'common_header': prep_common,
                'host_frame_digests': {k: _owner.codec.canonical_digest(v) for k, v in sorted(prep_host_frames.items())},
                'host_verified_3a_transcript_digests': {
                    f"{u.get('unit_kind')}:{i:04d}": _owner.codec.canonical_digest(u)
                    for i, u in enumerate(transcript_units)
                },
                'adopted_req_projection': state.adopted_req_projection if proj_inline else None,
                'adopted_req_projection_digest': _owner.codec.canonical_digest(state.adopted_req_projection),
            },
        })
        if not proj_inline:
            for p_idx, proj_row in enumerate(state.adopted_req_projection):
                state.group_d.append({
                    'unit_id': f'prepared:adopted_req:{p_idx:04d}',
                    'section': 'prepared.adopted_req_projection',
                    'key': proj_row['candidate_id'],
                    'check_ids': [],
                    'fallback_check_id': 'cumulative_preservation',
                    'payload': proj_row,
                })
        for idx, p_unit in enumerate(prep_units):
            if p_unit.get('unit_kind') == 'dependency_files_slice' or p_unit.get('unit_kind') in transcript_kinds:
                continue
            uk = p_unit.get('unit_kind', 'unit')
            state.group_d.append({
                'unit_id': f'prepared:unit:{idx:04d}',
                'section': f'prepared.{uk}',
                'key': f'{uk}:{idx:04d}',
                'check_ids': [],
                'fallback_check_id': 'cumulative_preservation',
                'payload': _owner.deepcopy(p_unit),
            })
    else:
        state.group_d.append({
            'unit_id': 'prepared:inputs',
            'section': 'prepared.inputs',
            'key': 'inputs',
            'check_ids': [],
            'fallback_check_id': 'cumulative_preservation',
            'payload': _owner.deepcopy(state.prep_inputs),
        })
    if state.group_d and 'cumulative_preservation' in state.all_obligations_set:
        state.group_d[-1]['check_ids'] = sorted(set(state.group_d[-1]['check_ids']) | {'cumulative_preservation'})


def _pack_adoption_subject_units(_owner, state):
    raw_units = [
        *({**u, 'group': 'A'} for u in state.group_a),
        *({**u, 'group': 'B'} for u in state.group_b),
        *({**u, 'group': 'C'} for u in state.group_c),
        *({**u, 'group': 'D'} for u in state.group_d),
    ]
    units = []
    for unit in raw_units:
        check_ids = list(unit.get('check_ids', []))
        fallback_check_id = unit['fallback_check_id']
        unit_group = unit['group']
        owner_unit_id = unit['unit_id']
        base_unit = {k: v for k, v in unit.items() if k not in ('check_ids', 'fallback_check_id', 'group', 'owner_unit_id')}
        split_parts = _owner._split_oversized_unit(base_unit, max_raw_bytes=22000)
        for part_idx, part in enumerate(split_parts):
            part['check_ids'] = check_ids if part_idx == len(split_parts) - 1 else []
            part['fallback_check_id'] = fallback_check_id
            part['group'] = unit_group
            part['owner_unit_id'] = owner_unit_id
            units.append(part)
    return state.header, units
