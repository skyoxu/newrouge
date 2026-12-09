"""Compensation current bundle."""

from __future__ import annotations

def _read_compensation_selection_bundle(_owner, root, request, review_profile):
    root = _owner.Path(root).absolute()
    _owner.journal.validate_operation_request(request)
    _owner.require(_owner.is_request(request), _owner.REQUEST, request.get('schema_version'))
    inventory = _owner.journal.operation_inventory(root)
    original = next((row for row in inventory if row['operation_id'] == request['compensates']['operation_id']), None)
    _owner.require(original is not None and _owner.relation_for(original) == request['compensates']
            and request['operation_id'] != original['operation_id'], 'new ID bound to exact original claim', request['compensates'])
    snapshot = _owner.adoption.Snapshot(root)
    snapshot.review_profile = review_profile
    snapshot.compensation_threads, snapshot.compensation_turns = _owner._original_review(snapshot, original,profile=review_profile)
    task_join = _owner.adoption._task_context(snapshot)
    catalog_raw = snapshot.read(_owner.records.CATALOG_PATH)
    bundle = _owner.records._PublishedBundle({_owner.records.CATALOG_PATH: catalog_raw}, root, _owner.records.CATALOG_PATH, None, task_join)
    catalog = bundle.load(_owner.records.CATALOG_PATH)
    plan_id = original['frozen']['allocations']['plan_id']
    seeds = [head['scope_id'] for head in catalog['scope_heads']
             if any(ref['entity_id'] == plan_id for ref in head['plan_refs'] + head['binding_refs'])]
    _owner.require(seeds, 'existing formally published plan for compensation; use original adoption otherwise', plan_id)
    bundle.select(catalog, seeds)
    bundle.expand()
    bundle.relationships(catalog)
    bundle.bytes.stable()
    return root, inventory, original, snapshot, catalog_raw, bundle, catalog, plan_id
