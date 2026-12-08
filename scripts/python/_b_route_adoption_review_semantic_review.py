"""Adoption review semantic review."""

from __future__ import annotations

from pathlib import Path


def verify_semantic(_owner, root, subject, *, packet, buffers):
    if subject.get('schema_version') in ('newrouge.b-route-qualified-compensation-review-subject.v2', 'newrouge.b-route-qualified-compensation-review-subject.v3'):
        return _owner._qualified_owner_v2().verify_semantic(root, subject, packet=packet, buffers=buffers)
    if subject.get('schema_version') == 'newrouge.b-route-qualified-compensation-review-subject.v1':
        return _owner._qualified_owner().verify_semantic(root, subject, packet=packet, buffers=buffers)
    if subject.get('schema_version') == _owner.ADOPTION_V2_SUBJECT:
        return _owner._origin_verify_semantic(root, subject)
    if subject.get('producer') != 'compensation':
        return _owner._legacy_verify_semantic(root, subject)
    from _planning_execution_binding import receipt_from, validate_execution
    packet = _owner.model_packet(root, subject) if packet is None else packet
    home = _owner.location(subject['operation_id'])
    buffers = _owner._support_buffers(root, subject['operation_id'], _owner.MATERIAL_MODE) if buffers is None else buffers
    _owner.require(set(buffers) == set(_owner.support_names(_owner.MATERIAL_MODE)), 'complete same-read review buffers', home)
    delivery = _owner._saved_material_delivery(buffers)
    artifacts = _owner.review_artifacts(root, subject, packet=packet, delivery=delivery)
    for name, expected in artifacts.items():
        _owner.require(buffers[name] == expected,
                'exact complete subject/materials/roles/wire artifact', home + '/' + name)
    execution = _owner.codec.strict_json_loads(buffers['execution.json'])
    workspace = _owner.path(root, home + '/w')
    allowed_cmds = _owner._allowed_runner_commands_for_workspace(workspace)
    matched_provider = next((prov for prov, cmd in allowed_cmds.items() if execution.get('command') == cmd), None)
    _owner.require(matched_provider is not None,
            'captured exact owner official runner command', execution.get('command'))
    output = buffers['w/output.json']
    receipt = receipt_from(execution)
    expected_model = _owner._expected_review_model(matched_provider, root)
    validate_execution(workspace, execution, receipt, expected_model, output,
        prompt=artifacts['request.txt'].decode('utf-8'), schema=_owner.verdict_schema(subject, root=root, packet=packet),
        require_runtime=True, expected_reasoning_effort='high')
    evidence = receipt['model_identity_evidence'][0]
    _owner.require(evidence['model_provider'] == matched_provider
            and evidence['thread_id'] not in subject['native_threads']
            and evidence['turn_id'] not in subject['native_turns'],
            'official fresh review independent of original producer/review threads and turns', evidence['thread_id'])
    _owner.check_verdict(subject, _owner.codec.strict_json_loads(output), root=root, packet=packet)
    return {'thread_id': evidence['thread_id'], 'turn_id': evidence['turn_id'],
        'protocol_digest': evidence['protocol_sha256'], 'runtime_configuration': {
            'model': evidence['model'], 'provider': evidence['model_provider'], 'reasoning_effort': 'high'},
        'provider_actual_model': 'unknown', 'physical_requests': 'unknown'}


def produce_proof(_owner, root, operation_id):
    """Replay before the metadata lease; caller binds returned support bytes."""
    route = _owner.codec.strict_json_loads(_owner.path(root, _owner.location(operation_id) + '/subject.json').read_bytes())
    if type(route) is dict and route.get('schema_version') in ('newrouge.b-route-qualified-compensation-review-subject.v2', 'newrouge.b-route-qualified-compensation-review-subject.v3'):
        return _owner._qualified_owner_v2().produce_proof(root, operation_id)
    if type(route) is dict and route.get('schema_version') == 'newrouge.b-route-qualified-compensation-review-subject.v1':
        return _owner._qualified_owner().produce_proof(root, operation_id)
    subject = _owner.read_subject(root, operation_id)
    mechanical = _owner.machine_mode(subject)
    material_mode = subject.get('producer') == 'compensation'
    is_seg = False
    if not material_mode and not mechanical:
        is_seg = _owner._is_saved_segmented_adoption(root, subject)
        if _owner.segmented_adoption_required(subject):
            _owner.require(is_seg,
                    'deterministic segmented adoption plan required for >70k subject',
                    _owner.location(operation_id) + '/segmented-plan.json')
    packet = _owner.model_packet(root, subject) if material_mode else None
    mode = _owner.MATERIAL_MODE if material_mode else ('machine' if mechanical else 'semantic')
    buffers = _owner._support_buffers(root, operation_id, mode) if material_mode else None
    evidence = {'rule': mechanical} if mechanical else _owner.verify_semantic(root, subject, packet=packet, buffers=buffers)
    home = _owner.location(operation_id)
    files = [{'path': home + '/' + name, 'schema_version': 'raw.bytes.v1',
              'raw_digest': _owner.codec.raw_digest(buffers[name] if buffers is not None else _owner.path(root, home + '/' + name).read_bytes())}
             for name in _owner.support_names(mode, subject=subject, segmented=is_seg)]
    value = {'schema_version': (_owner.COMPENSATION_PROOF if material_mode else
                  _owner.ADOPTION_V2_PROOF if subject['schema_version'] == _owner.ADOPTION_V2_SUBJECT else _owner.PROOF),
             'operation_id': operation_id, 'subject_digest': _owner.codec.canonical_digest(subject),
             'policy_identity': subject['policy_identity'], 'mode': mode, 'evidence': evidence, 'files': files}
    if material_mode:
        bindings = _owner.verdict_bindings(subject, root=root, packet=packet)
        value.update({key: bindings[key] for key in ('claim', 'materials_digest', 'roles_digest', 'presentation_digest')})
        value['request_raw_digest'] = _owner.codec.raw_digest(buffers['request.txt'])
    return value


def seal(_owner, root, operation_id, value):
    """Commit the already verified proof under its caller's complete scopes."""
    _owner.require(type(value) is dict and type(value.get('schema_version')) is str,
            'closed proof object with schema_version', type(value).__name__, _owner.codec.ReasonCode.INVALID_TYPE)
    from _b_route_compensation_segmented_execution import PROOFS as SEGMENTED_PROOFS
    if value['schema_version'] in SEGMENTED_PROOFS:return _owner._qualified_owner_v2().seal(root,operation_id,value)
    if value['schema_version'] in ('newrouge.b-route-qualified-compensation-review-proof.v2', 'newrouge.b-route-qualified-compensation-review-proof.v3'):
        return _owner._qualified_owner_v2().seal(root, operation_id, value)
    if value['schema_version'] == 'newrouge.b-route-qualified-compensation-review-proof.v1':
        return _owner._qualified_owner().seal(root, operation_id, value)
    fields = ('schema_version', 'operation_id', 'subject_digest', 'policy_identity', 'mode', 'evidence', 'files')
    _owner.require(value['schema_version'] in (_owner.PROOF, _owner.ADOPTION_V2_PROOF, _owner.COMPENSATION_PROOF), 'known proof version', value['schema_version'])
    if value['schema_version'] == _owner.COMPENSATION_PROOF:
        fields += ('claim', 'materials_digest', 'roles_digest', 'presentation_digest', 'request_raw_digest')
    _owner.shape(value, fields, 'closed original or materials proof')
    _owner.require(value['operation_id'] == operation_id and value['policy_identity'] == _owner.policy_identity(),
            'same operation and current review policy', operation_id)
    if value['schema_version'] == _owner.COMPENSATION_PROOF:
        _owner.require(value['mode'] == _owner.MATERIAL_MODE, 'explicit semantic-materials proof claim', value['mode'])
    elif value['schema_version'] == _owner.ADOPTION_V2_PROOF:
        _owner.require(value['mode'] == 'semantic', 'qualified-origin v2 requires independent semantic execution', value['mode'])
    else:
        _owner.require(value['mode'] in ('machine', 'semantic'), 'original v1 review modes', value['mode'])
    home = _owner.location(operation_id)
    _owner.write_once(root, home + '/review.json', _owner.raw(value))
    return {'path': home + '/review.json', 'schema_version': value['schema_version'], 'raw_digest': _owner.codec.raw_digest(_owner.raw(value))}


def verify_saved(_owner, root, request):
    """One action-local acyclic graph; cached proofs still recheck all raw pins."""
    key = (str(Path(root).absolute()), request['operation_id'], _owner.codec.canonical_digest(request))
    with _owner._verification_graph() as graph:
        _owner.require(key not in graph['active'], 'acyclic original review provenance', request['operation_id'])
        if key in graph['verified']:
            subject, refs = graph['verified'][key]
            _owner.require(subject['policy_identity'] == _owner.policy_identity(), 'same current review policy', request['operation_id'])
            for ref in refs:
                _owner.require(_owner.codec.raw_digest(_owner.path(root, ref['path']).read_bytes()) == ref['raw_digest'],
                        ref['raw_digest'], ref['path'])
            return _owner.deepcopy(subject), _owner.deepcopy(refs)
        graph['active'].add(key)
        try:
            result = _owner._verify_saved(root, request)
            graph['verified'][key] = _owner.deepcopy(result)
            return result
        finally:
            graph['active'].remove(key)


def _verify_saved(_owner, root, request):
    ref = request.get('host_review_ref')
    _owner.require(type(ref) is dict, 'owned host adoption review reference', 'missing host_review_ref',
            _owner.codec.ReasonCode.DEPENDENCY_UNAVAILABLE)
    _owner.shape(ref, ('path', 'schema_version', 'raw_digest'), 'host review reference')
    from _b_route_compensation_segmented_execution import PROOFS as SEGMENTED_PROOFS,verify_saved_private
    if ref['schema_version'] in SEGMENTED_PROOFS:
        _owner.require(request.get('schema_version')=='newrouge.b-route-compensation-request.v2'
            and request.get('producer')=='compensation','exact segmented compensation request family',request.get('schema_version'))
        saved,_derived=verify_saved_private(root,request)
        return _owner.deepcopy(saved.subject),_owner.deepcopy(saved.refs)
    if ref['schema_version'] in ('newrouge.b-route-qualified-compensation-review-proof.v2', 'newrouge.b-route-qualified-compensation-review-proof.v3'):
        _owner.require(request.get('schema_version') == 'newrouge.b-route-compensation-request.v2'
                and request.get('producer') == 'compensation', 'exact qualified compensation request family', request.get('schema_version'))
        return _owner._qualified_owner_v2().verify_saved(root, request)
    if ref['schema_version'] == 'newrouge.b-route-qualified-compensation-review-proof.v1':
        _owner.require(request.get('schema_version') == 'newrouge.b-route-compensation-request.v2'
                and request.get('producer') == 'compensation', 'exact qualified compensation request family', request.get('schema_version'))
        return _owner._qualified_owner().verify_saved(root, request)
    home = _owner.location(request['operation_id'])
    origin_review = request.get('schema_version') == 'newrouge.b-route-adoption-request.v2'
    permitted = ((_owner.ADOPTION_V2_PROOF,) if origin_review else
                 (_owner.PROOF, _owner.COMPENSATION_PROOF) if request.get('producer') == 'compensation' else (_owner.PROOF,))
    _owner.require(ref['path'] == home + '/review.json' and ref['schema_version'] in permitted,
            'original operation-owned review path', ref['path'])
    data = _owner.path(root, ref['path']).read_bytes()
    _owner.require(_owner.codec.raw_digest(data) == ref['raw_digest'], ref['raw_digest'], ref['path'])
    value = _owner.codec.strict_json_loads(data)
    fields = ('schema_version', 'operation_id', 'subject_digest', 'policy_identity', 'mode', 'evidence', 'files')
    new_version = ref['schema_version'] == _owner.COMPENSATION_PROOF
    if new_version:
        fields += ('claim', 'materials_digest', 'roles_digest', 'presentation_digest', 'request_raw_digest')
    _owner.shape(value, fields, 'versioned host review')
    subject = _owner.read_subject(root, request['operation_id'])
    _owner.require(value['schema_version'] == ref['schema_version'] and value['operation_id'] == request['operation_id']
            and value['subject_digest'] == _owner.codec.canonical_digest(subject)
            and value['policy_identity'] == subject['policy_identity']
            and _owner.codec.canonical_digest(_owner.request_body(request)) == _owner.codec.canonical_digest(subject['request']),
            'complete request and current review subject binding', request['operation_id'])
    mechanical = _owner.machine_mode(subject)
    _owner.require(value['mode'] == (_owner.MATERIAL_MODE if new_version else ('machine' if mechanical else 'semantic')),
            'recomputed versioned review mode', value['mode'])
    is_seg = False
    if new_version:
        _owner.require(subject.get('producer') == 'compensation', 'explicit compensation materials producer', subject['operation_id'])
        packet = _owner.model_packet(root, subject)
        bindings = _owner.verdict_bindings(subject, root=root, packet=packet)
        buffers = _owner._support_buffers(root, request['operation_id'], _owner.MATERIAL_MODE)
        _owner.require(all(value[name] == bindings[name] for name in
                    ('claim', 'materials_digest', 'roles_digest', 'presentation_digest'))
                and value['request_raw_digest'] == _owner.codec.raw_digest(buffers['request.txt']),
                'full subject/materials/roles and exact actual request binding', subject['operation_id'])
        expected_evidence = _owner.verify_semantic(root, subject, packet=packet, buffers=buffers)
    elif origin_review:
        _owner.require(subject['schema_version'] == _owner.ADOPTION_V2_SUBJECT, 'same qualified-origin subject/proof family', subject['schema_version'])
        expected_evidence = _owner.verify_semantic(root, subject)
    else:
        # v1 always replays its original complete raw request/schema. Never
        # interpret a legacy proof as approval of the new semantic packet.
        is_seg = (not mechanical and _owner._is_saved_segmented_adoption(root, subject))
        expected_evidence = {'rule': mechanical} if mechanical else _owner._legacy_verify_semantic(root, subject)
    _owner.require(_owner.codec.canonical_digest(expected_evidence) == _owner.codec.canonical_digest(value['evidence']),
            'replayed original review evidence', value['evidence'])
    expected_files = [{'path': home + '/' + name, 'schema_version': 'raw.bytes.v1',
                       'raw_digest': _owner.codec.raw_digest(buffers[name] if new_version else _owner.path(root, home + '/' + name).read_bytes())}
                      for name in _owner.support_names(value['mode'], subject=subject, segmented=is_seg)]
    _owner.require(_owner.codec.canonical_digest(expected_files) == _owner.codec.canonical_digest(value['files']),
            'complete unchanged review support files', home)
    return subject, [ref, *expected_files]


def _qualified_owner(_owner):
    import _b_route_qualified_compensation_review as owner
    return owner


def _qualified_owner_v2(_owner):
    import _b_route_qualified_compensation_review_v2 as owner
    return owner
