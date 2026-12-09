"""Adoption review legacy verify."""

from __future__ import annotations


def _legacy_verify_semantic(_owner, root, subject):
    if _owner._is_saved_segmented_adoption(root, subject):
        return _owner._verify_segmented_adoption_semantic(root, subject)
    from _planning_execution_binding import receipt_from, validate_execution
    home = _owner.location(subject['operation_id'])
    workspace = _owner.path(root, home + '/w')
    expected_prompt, schema = _owner._legacy_prompt(subject), _owner._legacy_verdict_schema(subject)
    _owner.require(_owner.path(root, home + '/w/prompt.txt').read_bytes() == expected_prompt.encode('utf-8')
            and _owner.path(root, home + '/w/schema.json').read_bytes() == _owner.raw(schema)
            and _owner.path(root, home + '/request.txt').read_bytes() == _owner._legacy_request_payload(subject).encode('utf-8'),
            'complete owner-fixed subject prompt and schema', home)
    execution = _owner.codec.strict_json_loads(_owner.path(root, home + '/execution.json').read_bytes())
    allowed_cmds = _owner._allowed_runner_commands_for_workspace(workspace)
    matched_provider = next((prov for prov, cmd in allowed_cmds.items() if execution.get('command') == cmd), None)
    _owner.require(matched_provider is not None,
            'captured exact owner official runner command', execution.get('command'))
    output = _owner.path(root, home + '/w/output.json').read_bytes()
    receipt = receipt_from(execution)
    # Direct App Server producers may capture this exact prompt. Existing isolated
    # runners wrap it; the owner reconstructs that wrapper rather than trusting it.
    actual_prompt = _owner._legacy_request_payload(subject)
    expected_model = _owner._expected_review_model(matched_provider, root)
    validate_execution(workspace, execution, receipt, expected_model, output, prompt=actual_prompt, schema=schema,
                       require_runtime=True, expected_reasoning_effort='high')
    evidence = receipt['model_identity_evidence'][0]
    _owner.require(evidence['model_provider'] == matched_provider
            and evidence['thread_id'] not in subject['native_threads']
            and evidence['turn_id'] not in subject['native_turns'],
            'official fresh review independent of candidate threads and turns',
            evidence['thread_id'])
    _owner._legacy_check_verdict(subject, _owner.codec.strict_json_loads(output))
    return {'thread_id': evidence['thread_id'], 'turn_id': evidence['turn_id'],
            'protocol_digest': evidence['protocol_sha256'], 'runtime_configuration':
                {'model': evidence['model'], 'provider': evidence['model_provider'], 'reasoning_effort': 'high'},
            'provider_actual_model': 'unknown', 'physical_requests': 'unknown'}


def support_names(_owner, mode, *, subject, segmented):
    if mode in ('qualified_public_private.v2','qualified_public_private.v3'):
        return _owner._qualified_owner_v2().support_names()
    if mode == 'qualified_public_private.v1':
        return _owner._qualified_owner().support_names()
    _owner.require(mode in ('machine', 'semantic', _owner.MATERIAL_MODE), 'known original review mode', mode)
    use_segmented = segmented if segmented is not None else (subject is not None and _owner.segmented_adoption_required(subject))
    if mode == 'semantic' and use_segmented:
        _owner.require(subject is not None, 'subject required for segmented support names', mode)
        return _owner.segmented_support_names(subject)
    return ['subject.json', 'w/prompt.txt', 'w/schema.json', 'request.txt'] + (
        ['execution.json', 'w/output.json'] if mode in ('semantic', _owner.MATERIAL_MODE) else []) + (
        ['materials.json', 'roles.json', 'presentation.json'] if mode == _owner.MATERIAL_MODE else [])


def runner_command(_owner, root, operation_id):
    """Review-only command description; this owner never executes it."""
    home = _owner.location(operation_id)
    workspace = _owner.path(root, home + '/w')
    return _owner._build_runner_command_for_workspace(workspace, _owner._selected_review_runner_script(root))


def _verification_graph(_owner):
    graph = _owner._VERIFY_GRAPH.get()
    token = None
    if graph is None:
        graph = {'active': set(), 'verified': {}}
        token = _owner._VERIFY_GRAPH.set(graph)
    try:
        yield graph
    finally:
        if token is not None:
            _owner._VERIFY_GRAPH.reset(token)


def _segmented_support_role(_owner, rel_name):
    if rel_name == 'segmented-plan.json':
        return 'host:segmented_plan'
    parts = rel_name.split('/')
    if len(parts) == 3 and parts[0] == 's' and len(parts[1]) == 3 and parts[1].isdigit():
        if parts[2] == 'req.txt':
            return 'host:request'
        if parts[2] == 'exec.json':
            return 'host:execution'
    if len(parts) == 4 and parts[0] == 's' and len(parts[1]) == 3 and parts[1].isdigit() and parts[2] == 'w':
        if parts[3] == 'p.txt':
            return 'host:prompt'
        if parts[3] == 's.json':
            return 'host:schema'
        if parts[3] == 'o.json':
            return 'host:output'
    return None


def verified_historical_support(_owner, root, original):
    """Replay the original saved owner; never reinterpret old raw as new wire."""
    from _b_route_compensation_segmented_execution import PROOFS as SEGMENTED_PROOFS
    if original['frozen']['request'].get('host_review_ref',{}).get('schema_version') in SEGMENTED_PROOFS:
        handle=_owner._qualified_owner_v2().history(root,original,profile=_owner.profiles.PUBLISHED)
        return {'subject':handle.subject(),'files':handle.files(),'roles':handle.roles()}
    if (original.get('schema_version') == 'newrouge.b-route-adoption-operation.v2'
            and original['frozen']['request'].get('host_review_ref', {}).get('schema_version') == 'newrouge.b-route-adoption-review-proof.v3'):
        handle = _owner._qualified_owner_v2().history(root, original)
        return {'subject': handle.subject(), 'files': handle.files(), 'roles': handle.roles()}
    if original['frozen']['request'].get('host_review_ref', {}).get('schema_version') in ('newrouge.b-route-qualified-compensation-review-proof.v2', 'newrouge.b-route-qualified-compensation-review-proof.v3'):
        handle = _owner._qualified_owner_v2().history(root, original)
        return {'subject': handle.subject(), 'files': handle.files(), 'roles': handle.roles()}
    if original['frozen']['request'].get('host_review_ref', {}).get('schema_version') == 'newrouge.b-route-qualified-compensation-review-proof.v1':
        handle = _owner._qualified_owner().history(root, original)
        return {'subject': handle.subject(), 'files': handle.files(), 'roles': handle.roles()}
    import _planning_apply_journal as journal
    _owner.require(journal.read_operation(root, operation_id=original['operation_id']) == original,
            'exact original operation/index identity', original['operation_id'])
    subject, refs = _owner.verify_saved(root, original['frozen']['request'])
    expected = _owner.deepcopy(subject['preview'])
    expected['request'] = original['frozen']['request']
    expected['authority_refs'] = sorted([*expected['authority_refs'], *refs], key=lambda row: row['path'])
    _owner.require(_owner.codec.canonical_digest(expected) == original['frozen_digest'],
            'original fully replayed review/frozen binding', original['operation_id'])
    home = _owner.location(original['operation_id'])
    labels = {'subject.json': 'host:subject', 'w/prompt.txt': 'host:prompt', 'request.txt': 'host:request',
        'w/schema.json': 'host:schema', 'execution.json': 'host:execution', 'w/output.json': 'host:output',
        'review.json': 'host:proof', 'materials.json': 'host:materials', 'roles.json': 'host:roles',
        'presentation.json': 'host:presentation'}
    files, roles = {}, {}
    for ref in refs:
        _owner.require(ref['path'].startswith(home + '/'), 'original owner support namespace', ref['path'])
        name = ref['path'][len(home) + 1:]
        role = labels.get(name) or _owner._segmented_support_role(name)
        _owner.require(role is not None, 'known owner-declared support role', name)
        data = _owner.path(root, ref['path']).read_bytes()
        _owner.require(_owner.codec.raw_digest(data) == ref['raw_digest'], ref['raw_digest'], ref['path'])
        files[ref['path']], roles[ref['path']] = data, role
    return {'subject': subject, 'files': files, 'roles': roles}
