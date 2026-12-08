"""Segmented runtime source contracts."""

from __future__ import annotations


def _block_span(_owner, block, original):
    text = original.decode('utf-8', errors='strict')
    if 'source_char_start' in block or 'source_char_end_exclusive' in block:
        start, end = block.get('source_char_start'), block.get('source_char_end_exclusive')
        _owner.require(type(start) is int and type(end) is int and 0 <= start < end <= len(text), 'original_block_character_span')
        return len(text[:start].encode('utf-8')), len(text[:end].encode('utf-8'))
    first, last = block['line_start'], block['line_end']
    lines = text.splitlines(keepends=True)
    _owner.require(type(first) is int and type(last) is int and 1 <= first <= last <= len(lines), 'original_block_line_span')
    return len(''.join(lines[:first - 1]).encode('utf-8')), len(''.join(lines[:last]).encode('utf-8'))


def _turns(_owner, audit_files):
    """Only original 3A validation observations, before caller contexts are read."""
    turns = set()
    for name, data in audit_files.items():
        if data is None or not name.startswith('logs/ci/') or not name.endswith('/receipt.json'):
            continue
        base = name[:-len('receipt.json')]
        if base + 'execution.json' not in audit_files or base + 'workspace/output.json' not in audit_files:
            continue
        receipt = _owner.codec.strict_json_loads(data)
        if receipt.get('schema_version') != 'newrouge.isolated-model-runner-receipt.v1':
            continue
        evidence = receipt.get('model_identity_evidence')
        _owner.require(type(evidence) is list and bool(evidence), 'actual_3a_turn_evidence')
        for row in evidence:
            _owner.require(type(row) is dict and all(type(row.get(k)) is str and bool(row[k]) for k in ('thread_id', 'turn_id')),
                'unknown_3a_thread_or_turn')
            turns.add((row['thread_id'], row['turn_id']))
    _owner.require(bool(turns), 'original_3a_thread_identity_unavailable')
    return [{'thread_id': thread, 'turn_id': turn} for thread, turn in sorted(turns)]


def _catalog(_owner, obs, inputs, catalog_ref, run_id, planner):
    core = _owner._core()
    data, catalog = _owner.read_ref(obs, catalog_ref)
    _owner.require(catalog_ref['schema_version'] == _owner.CATALOG, 'source_contract_version')
    _owner.closed(catalog, ('schema_version', 'planner', 'scope', 'materials', 'candidates', 'dimensions',
        'obligations', 'dependency_edges', 'final_required_segments'), 'closed_original_source_contract')
    _owner.require(catalog['schema_version'] == _owner.CATALOG and catalog['planner'] == planner
        and catalog['scope'] == inputs['contract']['scope'], 'source_contract_scope')
    audited = {row['path']: row['raw_digest'] for row in inputs['source_inventory']}
    _owner.require(audited.get(catalog_ref['path']) == _owner.codec.raw_digest(data), 'source_contract_must_be_actual_independently_audited_original')
    business = {row['path']: row for row in inputs['evidence']}
    _owner.require(catalog_ref['path'] in business, 'source_contract_in_actual_scope')
    declarations = _owner.deepcopy(catalog['materials'])
    _owner.require(type(declarations) is list and all(type(row) is dict for row in declarations), 'material_declarations')
    _owner.require({row.get('path') for row in declarations} == set(business) - {catalog_ref['path']}
        and len(declarations) == len(business) - 1, 'complete_original_business_material_domain')
    globals_ = {row['path'] for row in inputs['constraints'] if 'text' in row}
    for row in declarations:
        _owner.role(row['path'])
        _owner.require(row['path'] not in globals_ or row['role'] == 'global', 'original_constraints_are_indivisible_globals')
    _owner.require(all(c['material_ids'] == [] for c in catalog['candidates'])
        and len(catalog['candidates']) == _owner.PROFILE[planner][2], 'fresh_candidate_ids_before_generation')
    own_id = 'segmented-source-contract'
    _owner.require(all(row.get('material_id') != own_id for row in declarations), 'reserved_source_contract_material_id')
    declarations.append({'material_id': own_id, 'path': catalog_ref['path'], 'version': _owner.CATALOG,
        'role': 'global', 'candidate_label': None, 'boundaries': [0, len(data)]})
    manifest = core.freeze_manifest(obs.root, run_id=run_id, materials=declarations,
        candidates=catalog['candidates'], final_required_segments=[*catalog['final_required_segments'], own_id + '.0'])
    # Preserve the real 3A ledger independently of extraction/model self-report.
    # Every original source block contributes an owner-derived preservation
    # obligation for each overlapping complete raw segment. This does not claim
    # that those spans alone settle cross-segment semantic relationships.
    obligations = _owner.deepcopy(catalog['obligations'])
    existing = {row['obligation_id'] for row in obligations}
    materials = {m['material_id']: m for m in manifest['materials']}
    blocks = [b for b in inputs['global_proof']['ledger']['blocks'] if b['source_path'] in business]
    for block in blocks:
        original = obs.read(block['source_path'])
        _owner.require(_owner.codec.raw_digest(original) == business[block['source_path']]['sha256'], 'actual_original_block_source')
        lo, hi = _owner._block_span(block, original)
        pieces = [s for s in manifest['segments'] if materials[s['material_id']]['path'] == block['source_path']
                  and s['start'] < hi and s['end'] > lo]
        _owner.require(bool(pieces), 'complete_block_segment_coverage')
        for segment in pieces:
            oid = 'original-block-' + _owner.hashlib.sha256((block['block_id'] + ':' + segment['segment_id']).encode()).hexdigest()
            _owner.require(oid not in existing, 'source_obligation_collision')
            obligations.append({'obligation_id': oid, 'kind': 'preservation', 'segment_ids': [segment['segment_id']], 'dependency_ids': []})
            existing.add(oid)
    _owner.require(bool(blocks), 'qualified_original_semantic_ledger_required')
    return {'manifest': manifest, 'dimensions': _owner.deepcopy(catalog['dimensions']), 'obligations': obligations,
        'dependency_edges': sorted(_owner.deepcopy(catalog['dependency_edges'])), 'original_contract': catalog,
        'original_ledger_blocks': _owner.deepcopy(blocks), 'planning_scope': _owner.deepcopy(inputs['contract']['scope'])}
