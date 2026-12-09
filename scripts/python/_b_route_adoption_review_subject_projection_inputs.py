"""Adoption review subject projection inputs."""

from __future__ import annotations


def _observe_segmented_subject_inputs(_owner, state):
    state.req = state.subject['request']
    state.mat = state.req['material']
    state.align = state.mat['identity_alignment']
    state.preview = state.subject['preview']
    state.allocations = state.preview['allocations']
    state.prepared = state.subject['prepared']
    state.prep_inputs = state.prepared['inputs']
    state.dep_files = state.prep_inputs['dependencies']['files']
    state.preview_auth_refs = state.preview['authority_refs']
    state.preview_auth_inline = len(_owner.text(state.preview_auth_refs).encode('utf-8')) <= 3000
    state.mat_auth_inline = len(_owner.text(state.mat['authority_refs']).encode('utf-8')) <= 3000
    state.mat_lineage_inline = len(_owner.text(state.mat['lineage_refs']).encode('utf-8')) <= 3000
    state.alloc_inline = len(_owner.text(state.allocations).encode('utf-8')) <= 4000
    state.scope_inline = len(_owner.text(state.preview['scope_ids']).encode('utf-8')) <= 3000
    state.templates = state.mat['target_templates']
    state.before_files = state.subject['target_before_files']
    state.targets_overview_rows = [
        {
            'target_index': i,
            'path': t['path'],
            'path_template': state.templates[i]['path_template'] if i < len(state.templates) else None,
            'schema_version': t['schema_version'],
            'before_raw_digest': t['before_raw_digest'],
            'prior_file_absent': (state.before_files[i]['text'] is None if i < len(state.before_files) else True),
            'after_digest': _owner.codec.canonical_digest(t['after_payload']),
        }
        for i, t in enumerate(state.preview['targets'])
    ]
    state.targets_overview_inline = len(_owner.text(state.targets_overview_rows).encode('utf-8')) <= 4000
    state.prot = state.subject['protection'] if type(state.subject.get('protection')) is dict else {}


def _summarize_subject_protection_and_sources(_owner, state):
    frozen_a = state.prot.get('frozen_a') if type(state.prot.get('frozen_a')) is dict else {}
    state.protection_summary = {
        'schema_version': state.prot.get('schema_version'),
        'snapshot_digest': state.prot.get('snapshot_digest'),
        'status_authority': state.prot.get('status_authority'),
        'stable': state.prot.get('stable'),
        'capture_complete': state.prot.get('capture_complete'),
        'authorization': _owner.deepcopy(state.prot.get('authorization')),
        'legacy_manifest_requirement': _owner.deepcopy(state.prot.get('legacy_manifest_requirement')),
        'protected_task_count': len(state.prot.get('tasks') or []),
        'joined_task_ids': sorted(state.subject['task_definitions']),
        'cumulative_manifest_count': len(state.prot.get('cumulative') or []),
        'frozen_a_summary': {
            'task_set': _owner.deepcopy(frozen_a.get('task_set')),
            'candidate_count': frozen_a.get('candidate_count'),
            'classification_authorized': frozen_a.get('classification_authorized'),
            'candidates_digest': _owner.codec.canonical_digest(frozen_a.get('candidates') or []),
        },
        'host_verified_archive_digests': {
            'inventory_digest': _owner.codec.canonical_digest(state.prot.get('inventory')),
            'raw_files_digest': _owner.codec.canonical_digest(state.prot.get('raw_files')),
            'triplet_digest': _owner.codec.canonical_digest(state.prot.get('triplet')),
            'tasks_digest': _owner.codec.canonical_digest(state.prot.get('tasks') or []),
        },
    }
    state.governance_state_summary = {
        'affected_catalog_present': state.subject['affected_catalog'] is not None,
        'related_record_paths': sorted(state.subject['related_records']),
        'joined_task_ids': sorted(state.subject['task_definitions']),
        'native_provenance': {
            'handoff_ref': _owner.deepcopy(state.mat['handoff_ref']),
            'selected_admission_ref': _owner.deepcopy(state.req['review_ref']),
            'host_replayed_isolated_threads_count': len(state.subject['native_threads']),
            'host_replayed_isolated_turns_count': len(state.subject['native_turns']),
            'threads_digest': _owner.codec.canonical_digest(state.subject['native_threads']),
            'turns_digest': _owner.codec.canonical_digest(state.subject['native_turns']),
        },
    }


def _build_bound_adoption_header(_owner, state):
    state.nc = state.subject['native_content']
    state.adopted_req_projection = _owner._build_adopted_req_projection(state.subject)
    state.adopted_req_summary_inline = len(_owner.text(state.adopted_req_projection).encode('utf-8')) <= 6000
    state.header = {
        'schema_version': _owner.SEGMENTED_ADOPTION_HEADER,
        'operation_id': state.subject['operation_id'],
        'subject_digest': _owner.codec.canonical_digest(state.subject),
        'policy_identity': state.subject['policy_identity'],
        'request_summary': {
            'schema_version': state.req['schema_version'],
            'operation_id': state.req['operation_id'],
            'planner': state.mat['planner'],
            'run_id': state.mat['run_id'],
            'handoff_ref': _owner.deepcopy(state.mat['handoff_ref']),
            'protection_ref': _owner.deepcopy(state.mat['protection_ref']),
            'review_ref': _owner.deepcopy(state.req['review_ref']),
            'authority_refs': _owner.deepcopy(state.mat['authority_refs']) if state.mat_auth_inline else None,
            'authority_refs_digest': _owner.codec.canonical_digest(state.mat['authority_refs']),
            'lineage_refs': _owner.deepcopy(state.mat['lineage_refs']) if state.mat_lineage_inline else None,
            'lineage_refs_digest': _owner.codec.canonical_digest(state.mat['lineage_refs']),
            'plan_alignment': _owner.deepcopy(state.align['plan']),
            'binding_alignment': _owner.deepcopy(state.align['binding']),
            'tasks_alignment': _owner.deepcopy(state.align['tasks']),
        },
        'allocations': _owner.deepcopy(state.allocations) if state.alloc_inline else None,
        'allocations_digest': _owner.codec.canonical_digest(state.allocations),
        'scope_ids': _owner.deepcopy(state.preview['scope_ids']) if state.scope_inline else None,
        'scope_ids_digest': _owner.codec.canonical_digest(state.preview['scope_ids']),
        'preview_authority_refs': _owner.deepcopy(state.preview_auth_refs) if state.preview_auth_inline else None,
        'preview_authority_refs_digest': _owner.codec.canonical_digest(state.preview_auth_refs),
        'prepared_binding': {
            'schema_version': state.prepared.get('schema_version'),
            'input_stage': state.prepared.get('input_stage'),
            'input_identity': state.prepared.get('input_identity'),
            'contract_ref': state.prep_inputs.get('contract_ref') if type(state.prep_inputs) is dict else None,
            'source_inventory': _owner.deepcopy(state.prep_inputs.get('source_inventory')) if type(state.prep_inputs) is dict else None,
            'dependencies_files_digest': _owner.codec.canonical_digest(state.dep_files),
        },
        'targets_overview': state.targets_overview_rows if state.targets_overview_inline else None,
        'targets_overview_digest': _owner.codec.canonical_digest(state.targets_overview_rows),
        'adopted_requirements_summary': state.adopted_req_projection if state.adopted_req_summary_inline else None,
        'adopted_requirements_summary_digest': _owner.codec.canonical_digest(state.adopted_req_projection),
        'protection_summary': state.protection_summary,
        'governance_state_summary': state.governance_state_summary,
        'host_verified_digests': {
            'native_content_digest': _owner.codec.canonical_digest(state.subject['native_content']),
            'preview_digest': _owner.codec.canonical_digest(state.preview),
            'protection_digest': _owner.codec.canonical_digest(state.subject['protection']),
            'native_threads_count': len(state.subject['native_threads']),
            'native_turns_count': len(state.subject['native_turns']),
            'native_capture_digest': (_owner.codec.canonical_digest(state.subject['native_capture'])
                                      if 'native_capture' in state.subject else None),
        },
    }
    state.all_obligations_set = set(_owner.obligations(state.subject))
