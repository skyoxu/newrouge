"""Compensation binding and observations."""

from __future__ import annotations

def _verify_selected_binding_and_current_observations(
    _owner, request, original, snapshot, bundle, plan_id, current_bindings,
):
    selected_binding_ref = request['selection']['binding_ref']
    _owner.require(bool(current_bindings) == (selected_binding_ref is not None),
            'retain all current B Task bindings and origins', selected_binding_ref)
    current_binding = selected_binding = None
    if current_bindings:
        current_binding = _owner._formal(snapshot, bundle, current_bindings[0])
        _owner.require(selected_binding_ref['entity_id'] == plan_id and selected_binding_ref['path'] in bundle.records,
                'existing same-plan formal binding selection', selected_binding_ref)
        selected_binding = _owner._proven_selection(bundle, selected_binding_ref)
        _owner.require({row['task_id'] for row in current_binding['task_mappings']}
                == {row['task_id'] for row in selected_binding['task_mappings']},
                'preserved current Task domain; use adoption for new Task handoff', selected_binding_ref['path'])
        # Status/Acceptance/history stay in the existing Task owner; mappings,
        # cumulative responsibilities and implementation obligations cannot drop.
        for field in ('task_mappings', 'implementation_objects', 'obligations', 'parts'):
            _owner.require(all(row in selected_binding[field] for row in current_binding[field]),
                    'retain every current B Task mapping/history/obligation', field)
        for field in set(current_binding) - {'binding_revision', 'plan_ref'}:
            if current_binding[field] != selected_binding[field]:
                old_binding = next((row['after_payload'] for row in original['frozen']['targets']
                                    if row['schema_version'] == _owner.adoption.BINDING), None)
                _owner.require(old_binding is not None and old_binding[field] == current_binding[field],
                        'preserve later binding edits', field, _owner.codec.ReasonCode.INPUT_STALE)
    # All observed formal records are exact byte sources, including historical
    # selection receipts. They are never overwritten by this producer.
    for name in bundle.bytes.observed:
        snapshot.read(name)
    for path, value in bundle.records.items():
        snapshot.committed.append((path, _owner.deepcopy(value)))
    for directory in ('plans', 'bindings', 'commits'):
        snapshot.tree(_owner.records.BASE + directory)
    old_raw = snapshot.read(_owner.journal._operation_ref(original['operation_id']))
    _owner.require(_owner.codec.strict_json_loads(old_raw) == original, 'same original raw operation', original['operation_id'])
    return selected_binding_ref, current_binding, selected_binding
