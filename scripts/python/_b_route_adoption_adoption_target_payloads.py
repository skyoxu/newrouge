"""Adoption adoption target payloads."""

from __future__ import annotations


def _materialize_adopted_target_payloads(_owner, snapshot, request, allocations, expected_content, records):
    plan_targets = 0
    templates = request['material']['target_templates']
    for template in templates:
        _owner._shape(template, ('path_template', 'schema_version', 'before_raw_digest', 'after_payload', 'verification_mode'), 'target')
    # Resolve the immutable plan before deriving any binding reference. The
    # original request order is retained in the resulting frozen target array.
    derived_plan_ref, indexed_targets = None, {}
    for index, template in sorted(enumerate(templates), key=lambda pair: pair[1]['schema_version'] != _owner.PLAN):
        path = _owner._target_path(template['path_template'], allocations)
        _owner.codec.validate_reference_path(path)
        _owner.require(path.startswith('docs/planning/b-route/'), 'formal planning record target only', path)
        payload = _owner._render(template['after_payload'], allocations, derived_plan_ref)
        result = records.validate_record(payload, path=path)
        if not result.ok:
            raise _owner.codec.CodecError(result.diagnostic)
        _owner.require(payload['schema_version'] == template['schema_version'] and
                template['verification_mode'] == 'immutable_bytes', 'immutable formal record payload', path)
        before = snapshot.read(path, optional=True)
        _owner.require((_owner.codec.raw_digest(before) if before is not None else None) == template['before_raw_digest'],
                template['before_raw_digest'], path, _owner.codec.ReasonCode.INPUT_STALE)
        if payload['schema_version'] in {_owner.PLAN, _owner.BINDING}:
            _owner.require(before is None, 'new immutable planning revision path', path, _owner.codec.ReasonCode.CONFLICT)
        if payload['schema_version'] == _owner.PLAN:
            plan_targets += 1
            _owner.require(payload['plan_id'] == allocations['plan_id'] and payload['revision'] == allocations['plan_revision'],
                    'host-allocated plan identity', path)
            for field in ('source_identity', 'requirements', 'definitions', 'logical_references',
                          'requirement_verification', 'requirement_route_memberships', 'requirement_evidence',
                          'evidence_source_refs', 'coverage_table', 'applicability'):
                _owner.require(_owner.codec.canonical_digest(payload[field]) == _owner.codec.canonical_digest(expected_content[field]),
                        'exact independently admitted candidate projection', field)
            native_ref = {'owner': 'planning_proof',
                'ref': request['material']['handoff_ref']['path'] + '#/proposal/content',
                'files': [{'path': request['material']['handoff_ref']['path'],
                           'raw_digest': request['material']['handoff_ref']['raw_digest']}]}
            _owner.require(_owner.codec.canonical_digest(payload.get('native_candidate_ref')) == _owner.codec.canonical_digest(native_ref),
                    'complete original admitted native candidate reference', path)
            previous = request['material']['identity_alignment']['plan'].get('plan_ref')
            _owner.require(payload['lineage']['previous_plan_ref'] is None if previous is None else
                    payload['lineage']['previous_plan_ref']['path'] == previous['path'],
                    'explicit immutable replan lineage', path)
            if previous is not None:
                verified = _owner.codec.verify_reference(snapshot.root, payload['lineage']['previous_plan_ref'])
                if not verified.ok:
                    raise _owner.codec.CodecError(verified.diagnostic)
            _owner.validate_lineage(payload, request['material']['identity_alignment'], allocations,
                             snapshot.ref(previous) if previous is not None else None)
            from _b_route_record_owners import resolve_owned_ref
            anchored = False
            for proof in payload['adoption_proof_refs']:
                resolve_owned_ref(proof, read_bytes=snapshot.read, contract_sources=lambda: {})
                if proof['ref'] == request['review_ref']['path']:
                    anchored = any(row['path'] == request['review_ref']['path'] and
                        row['raw_digest'] == request['review_ref']['raw_digest'] for row in proof['files'])
            _owner.require(anchored, 'actual selected independent admission in plan proof closure', path)
        if payload['schema_version'] == _owner.BINDING:
            _owner.require(payload['binding_revision'] == allocations['binding_revision'] and
                    payload['plan_ref']['entity_id'] == allocations['plan_id'], 'separate frozen binding revision', path)
            _owner.require(payload['plan_ref']['revision'] == allocations['plan_revision'],
                    'binding references its separately allocated plan revision', path)
            for mapping in payload['task_mappings']:
                task_id = _owner.codec.validate_task_id(mapping['task_id'])
                _owner.require(str(task_id) in allocations['task_definitions'],
                        'every binding Task explicitly joined and protected', task_id)
        raw = (_owner.json.dumps(payload, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
        target = {'path': path, 'schema_version': template['schema_version'],
            'before_raw_digest': template['before_raw_digest'], 'after_payload': payload,
            'after_raw_digest': _owner.codec.raw_digest(raw), 'verification_mode': template['verification_mode']}
        indexed_targets[index] = target
        if payload['schema_version'] == _owner.PLAN:
            derived_plan_ref = _owner.adopted_plan_ref(target)
    return templates, indexed_targets, plan_targets
