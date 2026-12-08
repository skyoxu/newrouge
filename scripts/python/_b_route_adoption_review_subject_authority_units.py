"""Adoption review subject authority units."""

from __future__ import annotations


def _append_adoption_governance_units(_owner, state):
    state.group_a = []
    if not state.mat_auth_inline:
        state.group_a.append({
            'unit_id': 'mat_authority_refs',
            'section': 'material.authority_refs',
            'key': 'authority_refs',
            'check_ids': [],
            'fallback_check_id': 'authority_and_protection',
            'payload': _owner.deepcopy(state.mat['authority_refs']),
        })
    if not state.mat_lineage_inline:
        state.group_a.append({
            'unit_id': 'mat_lineage_refs',
            'section': 'material.lineage_refs',
            'key': 'lineage_refs',
            'check_ids': [],
            'fallback_check_id': 'authority_and_protection',
            'payload': _owner.deepcopy(state.mat['lineage_refs']),
        })
    if not state.scope_inline:
        state.group_a.append({
            'unit_id': 'scope_ids',
            'section': 'preview.scope_ids',
            'key': 'scope_ids',
            'check_ids': [],
            'fallback_check_id': 'authority_and_protection',
            'payload': _owner.deepcopy(state.preview['scope_ids']),
        })
    for idx, auth in enumerate(state.subject['authority_files']):
        state.group_a.append({
            'unit_id': f'auth_file:{idx:04d}',
            'section': 'authority_files',
            'key': auth['reference']['path'],
            'check_ids': [],
            'fallback_check_id': 'authority_and_protection',
            'payload': {
                'reference': _owner.deepcopy(auth['reference']),
                'raw_base64_sha256': _owner.codec.raw_digest(auth['raw_base64'].encode('ascii')),
                'text': auth['text'],
            },
        })
    state.group_a.append({
        'unit_id': 'governance:catalog_and_lineage',
        'section': 'governance.catalog_and_lineage',
        'key': 'catalog_and_lineage',
        'check_ids': [],
        'fallback_check_id': 'authority_and_protection',
        'payload': {
            'affected_catalog': _owner.deepcopy(state.subject['affected_catalog']),
            'related_record_paths': sorted(state.subject['related_records']),
        },
    })
    for rec_path in sorted(state.subject['related_records']):
        state.group_a.append({
            'unit_id': f'record:{rec_path}',
            'section': 'related_records',
            'key': rec_path,
            'check_ids': [],
            'fallback_check_id': 'authority_and_protection',
            'payload': _owner.deepcopy(state.subject['related_records'][rec_path]),
        })


def _append_adoption_protection_units(_owner, state):
    prot_tasks_by_id = {}
    for pt in (state.prot.get('tasks') or []):
        if isinstance(pt, dict) and 'task_id' in pt:
            prot_tasks_by_id[str(pt['task_id'])] = pt
    state.group_a.append({
        'unit_id': 'governance:task_joins',
        'section': 'governance.task_joins',
        'key': 'task_joins',
        'check_ids': [],
        'fallback_check_id': 'authority_and_protection',
        'payload': {
            'tasks_alignment': _owner.deepcopy(state.align['tasks']),
            'joined_task_count': len(state.subject['task_definitions']),
        },
    })
    for task_id in sorted(state.subject['task_definitions']):
        matched_prot = prot_tasks_by_id.get(str(task_id))
        if matched_prot is None:
            try:
                matched_prot = prot_tasks_by_id.get(str(int(task_id)))
            except (TypeError, ValueError):
                matched_prot = None
        task_payload = {'task_id': task_id, 'task_definition': _owner.deepcopy(state.subject['task_definitions'][task_id])}
        if matched_prot is not None:
            task_payload['protected_task'] = _owner.deepcopy(matched_prot)
        state.group_a.append({
            'unit_id': f'task:{task_id}',
            'section': 'task_definitions',
            'key': str(task_id),
            'check_ids': [],
            'fallback_check_id': 'authority_and_protection',
            'payload': task_payload,
        })
    state.group_a.append({
        'unit_id': 'protection:cumulative_and_limits',
        'section': 'protection.cumulative_and_limits',
        'key': 'cumulative_and_limits',
        'check_ids': [],
        'fallback_check_id': 'authority_and_protection',
        'payload': {
            'cumulative': _owner.deepcopy(state.prot.get('cumulative') or []),
            'verification_limits': _owner.deepcopy(state.prot.get('verification_limits') or []),
            'diagnostics': _owner.deepcopy(state.prot.get('diagnostics') or []),
        },
    })
    group_a_checks = [
        c for c in ('authority_and_protection', 'existing_task_join', 'historical_lineage', 'complete_affected_scope')
        if c in state.all_obligations_set
    ]
    if state.group_a and group_a_checks:
        state.group_a[-1]['check_ids'] = sorted(set(state.group_a[-1]['check_ids']) | set(group_a_checks))


def _append_adoption_alignment_units(_owner, state):
    state.group_b = []
    if not state.alloc_inline:
        state.group_b.append({
            'unit_id': 'allocations',
            'section': 'preview.allocations',
            'key': 'allocations',
            'check_ids': [],
            'fallback_check_id': 'identity_correspondence',
            'payload': _owner.deepcopy(state.allocations),
        })
    target_plan = next((t['after_payload'] for t in state.preview['targets'] if t['schema_version'] == _owner.codec.PLAN_SCHEMA), {})
    native_reqs_by_id = {
        r['requirement_id']: r for r in state.nc.get('requirements', [])
        if isinstance(r, dict) and 'requirement_id' in r
    }
    target_reqs_by_id = {
        r['requirement_id']: r for r in target_plan.get('requirements', [])
        if isinstance(r, dict) and 'requirement_id' in r
    }
    native_flows_by_id = {
        f['id']: f for f in (state.nc.get('definitions') or {}).get('flows', [])
        if isinstance(f, dict) and 'id' in f
    }
    target_flows_by_id = {
        f['id']: f for f in (target_plan.get('definitions') or {}).get('flows', [])
        if isinstance(f, dict) and 'id' in f
    }
    state.embedded_req_ids = set()
    for idx, row in enumerate(state.align['requirements']):
        cid = row['candidate_id']
        alloc_rid = state.allocations['requirements'].get(cid)
        state.embedded_req_ids.add(cid)
        state.group_b.append({
            'unit_id': f'align_req:{idx:04d}',
            'section': 'identity_alignment.requirements',
            'key': cid,
            'check_ids': [f'requirements:{cid}'],
            'fallback_check_id': 'identity_correspondence',
            'payload': {
                'alignment': _owner.deepcopy(row),
                'allocated_id': alloc_rid,
                'native_requirement': _owner.deepcopy(native_reqs_by_id.get(cid)),
                'projected_target_requirement': _owner.deepcopy(target_reqs_by_id.get(alloc_rid)),
            },
        })
    state.embedded_flow_ids = set()
    for idx, row in enumerate(state.align['flows']):
        cid = row['candidate_id']
        alloc_fid = state.allocations['flows'].get(cid)
        state.embedded_flow_ids.add(cid)
        state.group_b.append({
            'unit_id': f'align_flow:{idx:04d}',
            'section': 'identity_alignment.flows',
            'key': cid,
            'check_ids': [f'flows:{cid}'],
            'fallback_check_id': 'identity_correspondence',
            'payload': {
                'alignment': _owner.deepcopy(row),
                'allocated_id': alloc_fid,
                'native_flow': _owner.deepcopy(native_flows_by_id.get(cid)),
                'projected_target_flow': _owner.deepcopy(target_flows_by_id.get(alloc_fid)),
            },
        })
