"""Adoption review subject native units."""

from __future__ import annotations


def _append_adoption_native_definition_units(_owner, state, val):
    for sub_k in sorted(val):
        sub_v = val[sub_k]
        if sub_k == 'flows' and type(sub_v) is list:
            unaligned_flows = [
                (idx, item) for idx, item in enumerate(sub_v)
                if not (isinstance(item, dict) and item.get('id') in state.embedded_flow_ids)
            ]
            for idx, item in unaligned_flows:
                state.group_b.append({
                    'unit_id': f'native:defs:flows:{idx:04d}',
                    'section': 'native_content.definitions.flows',
                    'key': str(idx),
                    'check_ids': [],
                    'fallback_check_id': 'complete_native_scope',
                    'payload': _owner.deepcopy(item),
                })
        elif type(sub_v) is list and sub_v:
            for idx, item in enumerate(sub_v):
                state.group_b.append({
                    'unit_id': f'native:defs:{sub_k}:{idx:04d}',
                    'section': f'native_content.definitions.{sub_k}',
                    'key': str(idx),
                    'check_ids': [],
                    'fallback_check_id': 'complete_native_scope',
                    'payload': _owner.deepcopy(item),
                })
        else:
            state.group_b.append({
                'unit_id': f'native:defs:{sub_k}',
                'section': f'native_content.definitions.{sub_k}',
                'key': sub_k,
                'check_ids': [],
                'fallback_check_id': 'complete_native_scope',
                'payload': _owner.deepcopy(sub_v),
            })


def _append_unaligned_adoption_native_content(_owner, state):
    for field in _owner.SHARED:
        val = state.nc[field]
        if field == 'requirements' and type(val) is list:
            unaligned_reqs = [
                (idx, item) for idx, item in enumerate(val)
                if not (isinstance(item, dict) and item.get('requirement_id') in state.embedded_req_ids)
            ]
            for idx, item in unaligned_reqs:
                state.group_b.append({
                    'unit_id': f'native:requirements:{idx:04d}',
                    'section': 'native_content.requirements',
                    'key': str(idx),
                    'check_ids': [],
                    'fallback_check_id': 'complete_native_scope',
                    'payload': _owner.deepcopy(item),
                })
        elif field == 'definitions' and type(val) is dict:
            _append_adoption_native_definition_units(_owner, state, val)
        elif type(val) is list:
            if not val:
                state.group_b.append({
                    'unit_id': f'native:{field}:empty',
                    'section': f'native_content.{field}',
                    'key': 'empty',
                    'check_ids': [],
                    'fallback_check_id': 'complete_native_scope',
                    'payload': [],
                })
            for idx, item in enumerate(val):
                state.group_b.append({
                    'unit_id': f'native:{field}:{idx:04d}',
                    'section': f'native_content.{field}',
                    'key': str(idx),
                    'check_ids': [],
                    'fallback_check_id': 'complete_native_scope',
                    'payload': _owner.deepcopy(item),
                })
        else:
            state.group_b.append({
                'unit_id': f'native:{field}',
                'section': f'native_content.{field}',
                'key': field,
                'check_ids': [],
                'fallback_check_id': 'complete_native_scope',
                'payload': _owner.deepcopy(val),
            })
    group_b_checks = [
        c for c in ('complete_native_scope', 'identity_correspondence')
        if c in state.all_obligations_set
    ]
    if state.group_b and group_b_checks:
        state.group_b[-1]['check_ids'] = sorted(set(state.group_b[-1]['check_ids']) | set(group_b_checks))
