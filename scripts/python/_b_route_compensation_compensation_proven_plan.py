"""Compensation proven plan."""

from __future__ import annotations

def _verify_compensation_selected_plan(_owner, root, request, original, snapshot, bundle, catalog, plan_id):
    graph = _owner.journal.operation_state_graph(root)
    for operation in graph['operations']:
        if operation['operation_id'] not in graph['terminals']:
            continue
        receipt_path = _owner.records.BASE + 'commits/' + operation['operation_id'] + '.json'
        raw = _owner.codec.read_reference_bytes(root, receipt_path)
        _owner.require(raw == _owner.projection.serialized(graph['intents'][operation['operation_id']]['receipt']),
                'actual immutable historical publication receipt', receipt_path)
        bundle.load(receipt_path)
    bundle.expand()
    snapshot.catalog = _owner.deepcopy(catalog)
    current_refs = _owner._unique_refs([ref for head in bundle.semantic_frame['heads'] for ref in head['plan_refs']])
    binding_refs = _owner._unique_refs([ref for head in bundle.semantic_frame['heads'] for ref in head['binding_refs']])
    current_plans = [ref for ref in current_refs if ref['entity_id'] == plan_id]
    current_bindings = [ref for ref in binding_refs if ref['entity_id'] == plan_id]
    _owner.require(len(current_plans) == 1 and len(current_bindings) <= 1, 'one current revision per affected plan/binding', plan_id)
    current_ref = current_plans[0]
    current = _owner._formal(snapshot, bundle, current_ref)
    selected_ref = request['selection']['plan_ref']
    _owner.require(selected_ref['entity_id'] == plan_id and selected_ref['path'] in bundle.records,
            'same plan and actual current formal-chain selection', selected_ref['path'])
    selected = _owner._proven_selection(bundle, selected_ref)
    # A new receipt must seal the inherited source/proof locators itself.
    # Read and pin their actual original bytes; do not copy a caller's digest
    # or waive candidate source validation because the plan was once published.
    for child in _owner.records._walk(selected):
        if set(child) == {'owner', 'ref', 'files'}:
            for pin in child['files']:
                data = snapshot.read(pin['path'])
                _owner.require(_owner.codec.raw_digest(data) == pin['raw_digest'],
                        'actual unchanged inherited formal source/proof bytes', pin['path'], _owner.codec.ReasonCode.INPUT_STALE)
    old_plan = next((row['after_payload'] for row in original['frozen']['targets']
                     if row['schema_version'] == _owner.adoption.PLAN), None)
    _owner._preserve_plan(current, selected, old_plan)
    return current_refs, binding_refs, current_bindings, current_ref, current, selected_ref, selected
