"""Adoption review mechanical adoption."""

from __future__ import annotations


def machine_mode(_owner, subject):
    """A deliberately narrow, fully recomputable semantic preservation proof."""
    if (subject.get('producer') == 'compensation'
            or subject.get('schema_version') == _owner.ADOPTION_V2_SUBJECT):
        return None
    request, preview = subject['request'], subject['preview']
    alignment = request['material']['identity_alignment']
    targets = preview['targets']
    if (len(targets) != 1 or targets[0]['schema_version'] != _owner.codec.PLAN_SCHEMA
            or alignment['binding']['mode'] != 'none' or alignment['tasks']
            or preview['allocations']['binding_revision'] is not None or subject['task_definitions']):
        return None
    plan = targets[0]['after_payload']
    dependencies = subject['prepared']['inputs']['dependencies']['files']
    if any(dependencies.get(row['path']) != row['raw_digest']
           for row in request['material']['authority_refs'] + request['material']['lineage_refs']):
        return None
    candidate_review = request['review_ref']
    expected_proofs = [{'owner': 'planning_proof', 'ref': candidate_review['path'],
                        'files': [{'path': candidate_review['path'], 'raw_digest': candidate_review['raw_digest']}]}]
    if _owner.codec.canonical_digest(plan['adoption_proof_refs']) != _owner.codec.canonical_digest(expected_proofs):
        return None
    if alignment['plan']['mode'] == 'new' and all(row['mode'] == 'allocate' for row in alignment['flows']):
        for row in alignment['requirements']:
            if row['mode'] != 'allocate':
                if (row['mode'] != 'reuse' or row['candidate_id'] != row['stable_id']
                        or row['evidence_ref']['schema_version'] == _owner.codec.PLAN_SCHEMA
                        or row['evidence_ref']['path'] not in subject['prepared']['inputs']['dependencies']['files']):
                    return None
        return 'new_plan_exact_native_projection'
    if (alignment['plan']['mode'] == 'reuse'
            and all(row['mode'] == 'reuse' for family in ('requirements', 'flows') for row in alignment[family])):
        previous = subject['related_records'].get(alignment['plan']['plan_ref']['path'])
        if previous and all(_owner.codec.canonical_digest(previous[field]) == _owner.codec.canonical_digest(plan[field])
                            for field in _owner.SHARED):
            return 'same_plan_exact_semantic_fields'
    return None


def obligations(_owner, subject):
    if subject.get('producer') == 'compensation':
        return sorted(['original_raw_frozen_effects', 'current_before_and_later_edits',
            'existing_formal_semantic_sources', 'complete_old_current_new_scope',
            'task_status_acceptance_history', 'b_source_and_binding_retention',
            'cumulative_requirements_and_obligations', 'exact_pending_claim_relation',
            *['target:' + str(index) for index, _ in enumerate(subject['preview']['targets'])]])
    values = ['complete_native_scope', 'identity_correspondence', 'historical_lineage',
              'authority_and_protection', 'target_before_after', 'existing_task_join',
              'cumulative_preservation', 'complete_affected_scope']
    if subject.get('schema_version') == _owner.ADOPTION_V2_SUBJECT:
        values += ['original_origin_qualification', 'artifact_target_separation',
                   'target_source_equivalence', 'model_disclosure']
    values += ['target:' + str(index) for index, _ in enumerate(subject['preview']['targets'])]
    for family in ('requirements', 'flows'):
        values += [family + ':' + row['candidate_id']
                   for row in subject['request']['material']['identity_alignment'][family]]
    return sorted(values)
