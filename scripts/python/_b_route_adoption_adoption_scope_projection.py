"""Adoption adoption scope projection."""

from __future__ import annotations


def _resolve_adoption_resource_scopes(_owner, snapshot, request, allocations, expected_content, targets, resource_scopes):
    plan_ids = {allocations['plan_id']}
    task_ids = {int(value) for value in allocations['task_definitions']}
    explicit_paths = {request['review_ref']['path']}
    for kind in ('requirements', 'flows'):
        for row in request['material']['identity_alignment'][kind]:
            if row['mode'] == 'reuse':
                ref = row['evidence_ref']
                explicit_paths.add(ref['path'])
                value = snapshot.ref(ref)
                if isinstance(value, dict) and value.get('schema_version') == _owner.PLAN:
                    plan_ids.add(value['plan_id'])
    for key in ('plan_ref', 'binding_ref'):
        for alignment in (request['material']['identity_alignment']['plan'],
                          request['material']['identity_alignment']['binding']):
            if key in alignment:
                explicit_paths.add(alignment[key]['path'])
    def dependency_plans(value):
        if type(value) is dict:
            if value.get('schema_version') == _owner.PLAN and value.get('path') in _owner._current_plan_refs(snapshot):
                plan_ids.add(_owner.codec.validate_business_id(value['entity_id']))
            for child in value.values():
                dependency_plans(child)
        elif type(value) is list:
            for child in value:
                dependency_plans(child)
    dependency_plans(snapshot.handoff['proposal']['content'].get('selected_dependencies', []))
    definitions = expected_content['definitions']
    for family, kind in (('commands', 'command'), ('states', 'state')):
        for definition in definitions[family]:
            for owner in (snapshot.catalog or {}).get('definition_owners', []):
                if owner['kind'] == kind and owner['definition_id'] == definition['id']:
                    _owner.require(owner['plan_ref']['entity_id'] == allocations['plan_id'] and
                            owner['plan_ref']['path'] in snapshot.prepared['inputs']['dependencies']['files'],
                            'original independently reviewed current definition owner', definition['id'],
                            _owner.codec.ReasonCode.DUPLICATE_OWNER)
                    plan_ids.add(owner['plan_ref']['entity_id'])
    # Shared Task membership expands to current and new plan sets, transitively.
    for _ in range(len((snapshot.catalog or {}).get('task_index', [])) + 1):
        old = (set(plan_ids), set(task_ids))
        for row in (snapshot.catalog or {}).get('task_index', []):
            related = {ref['entity_id'] for ref in row['plan_refs']}
            if row['task_id'] in task_ids or related & plan_ids:
                task_ids.add(row['task_id']); plan_ids.update(related)
        if old == (plan_ids, task_ids):
            break
    protected_tasks = {row['task_id']: row['definition_digest'] for row in snapshot.protection['tasks']}
    for task_id in task_ids:
        _owner.require(task_id in snapshot.tasks and protected_tasks.get(task_id) == snapshot.tasks[task_id],
                'unchanged protected definition/history for every transitive Task scope', task_id,
                _owner.codec.ReasonCode.INPUT_STALE)
    scopes = list(resource_scopes(target_paths=[row['path'] for row in targets],
        plan_ids=plan_ids, requirement_ids=set(allocations['requirements']) | set(allocations['requirements'].values()),
        flow_ids=allocations['flows'].values(), task_ids=task_ids,
        command_ids=[row['id'] for row in definitions['commands']],
        state_ids=[row['id'] for row in definitions['states']]))
    # A revision replaces all already-published heads for its affected plans,
    # including old file-resource scopes. Freeze them before host review; the
    # commit owner must not invent extra publication scopes after reservation.
    scopes = sorted(set(scopes) | {head['scope_id'] for head in (snapshot.catalog or {}).get('scope_heads', [])
        if any(ref['entity_id'] in plan_ids for family in ('plan_refs', 'binding_refs') for ref in head[family])})
    prior_receipts = [head['receipt_ref'] for head in (snapshot.catalog or {}).get('scope_heads', [])
                      if head['scope_id'] in scopes]
    if prior_receipts:
        import _b_route_records as records
        originals = {name: snapshot.read(name) for name in sorted({ref['path'] for ref in prior_receipts})}
        before = records._Bundle(originals, None, _owner.CATALOG, None, None)
        for ref in prior_receipts:
            before.reference(ref)
            explicit_paths.add(ref['path'])
    authority = [{'path': path, 'schema_version': 'raw.bytes.v1', 'raw_digest': digest}
        for path, digest in sorted(snapshot.files.items())
        if digest is not None and path in snapshot.proof_paths | explicit_paths
        and path not in {t['path'] for t in targets}]
    return scopes, authority
