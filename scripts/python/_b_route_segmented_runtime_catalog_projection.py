"""Segmented runtime catalog projection."""

from __future__ import annotations


def _derived_catalog(_owner, obs, inputs, run_id, planner):
    """Conservative real-3A denominator without a newly invented source file.

    Where the original audit has no qualified dependency partition, the whole
    semantic domain is required rather than guessed separable. Large indivisible
    requests then block at the real renderer; no summary is called lossless.
    """
    core = _owner._core()
    business = {row['path']: row for row in inputs['evidence']}
    _owner.require(bool(business), 'complete_qualified_original_business_source_required')
    global_paths = {r['path'] for r in inputs['constraints'] if 'text' in r}
    declarations = []
    for name, row in business.items():
        _owner.role(name)
        data = obs.read(name)
        _owner.require(_owner.codec.raw_digest(data) == row['sha256'], 'original_business_raw')
        mid = 'source-' + _owner.hashlib.sha256(name.encode()).hexdigest()[:24]
        declarations.append({'material_id': mid, 'path': name, 'version': row['sha256'],
            'role': 'global' if name in global_paths else 'source', 'candidate_label': None, 'boundaries': [0, len(data)]})
    candidates = [{'label': chr(65 + n), 'candidate_id': 'candidate-' + str(n + 1), 'material_ids': []}
                  for n in range(_owner.PROFILE[planner][2])]
    manifest = core.freeze_manifest(obs.root, run_id=run_id, materials=declarations, candidates=candidates)
    all_ids = [s['segment_id'] for s in manifest['segments']]
    context_id = 'whole-qualified-original-context'
    obligations = [{'obligation_id': context_id, 'kind': 'preservation', 'segment_ids': all_ids, 'dependency_ids': []}]
    material = {m['material_id']: m for m in manifest['materials']}
    blocks = [b for b in inputs['global_proof']['ledger']['blocks'] if b['source_path'] in business]
    _owner.require(bool(blocks), 'actual_3a_ledger_denominator')
    for block in blocks:
        segments = [s['segment_id'] for s in manifest['segments'] if material[s['material_id']]['path'] == block['source_path']]
        _owner.require(bool(segments), 'original_block_not_in_frozen_source')
        obligations.append({'obligation_id': 'original-' + block['block_id'], 'kind': 'preservation',
            'segment_ids': segments, 'dependency_ids': [context_id]})
    for segment in manifest['segments']:
        obligations.append({'obligation_id': 'raw-span-' + segment['segment_id'], 'kind': 'preservation',
            'segment_ids': [segment['segment_id']], 'dependency_ids': [context_id]})
    return {'manifest': manifest, 'dimensions': ['source-fidelity', 'journey-coherence', 'handoff-integrity',
        'verification-feasibility', 'cumulative-impact'], 'obligations': obligations,
        'dependency_edges': sorted([[row['obligation_id'], context_id] for row in obligations[1:]]),
        'original_contract': None, 'original_ledger_blocks': _owner.deepcopy(blocks),
        'original_semantic_objects': _owner.deepcopy(inputs['global_proof']['proposals']),
        'planning_scope': _owner.deepcopy(inputs['contract']['scope']), 'partition_mode': 'whole-qualified-semantic-domain'}
