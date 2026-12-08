"""Segmented runtime source capture."""

from __future__ import annotations

from pathlib import Path


def capture_source(_owner, root, *, run_id, planner, planning_contract, semantic_catalog_ref):
    """Actual full host qualification; no monolithic final-input measurement."""
    root = Path(root).absolute()
    _owner._configured_store(root)
    _owner.require(planner in _owner.PROFILE, 'planner')
    _owner.codec.validate_business_id(run_id)
    _owner.require(run_id not in {'c4', 'm4'}, 'no_old_run_retrofit')
    _owner.role(planning_contract)
    semantic_catalog_ref = _owner.reference(semantic_catalog_ref) if semantic_catalog_ref is not None else None
    obs = _owner.sources.Observations(root)
    # Obtain the original receipt observation domain before contexts are read.
    contract = _owner.planning.read_contract(obs, planning_contract)
    for row in contract['constraints'] + contract['contexts']:
        _owner.role(row['path'])
    _owner.role(contract['audit_ref'])
    original_owner = _owner._preserved_owner(root, contract)
    if original_owner is None:
        from _b_route_source_audit import verify_current_proof
        verify_current_proof(obs, contract['audit_ref'], scope_id=contract['scope']['scope_id'])
        upstream_turns = _owner._turns(dict(obs.files))
        inputs = _owner.planning.assemble(obs, planning_contract)
        verifier = {'root': str(Path(_owner.__file__).absolute().parents[2]), 'commit': None, 'mode': 'current-source-owner'}
    else:
        assembled, verifier = _owner._original_assemble(root, planning_contract, original_owner)
        inputs = assembled['inputs']
        upstream_turns = _owner._turns({p: _owner.base64.b64decode(b, validate=True) if b is not None else None
                                 for p, b in assembled['audit_files'].items()})
        for name, encoded in assembled['files'].items():
            _owner.role(name)
            expected = _owner.base64.b64decode(encoded, validate=True) if encoded is not None else None
            _owner.require(obs.read(name, optional=expected is None) == expected, 'original_owner_complete_observation_changed')
        for watch in assembled['globs']:
            _owner.require(obs.watch(watch['patterns']) == watch['result'], 'original_owner_complete_membership_changed')
    domain = (_owner._catalog(obs, inputs, semantic_catalog_ref, run_id, planner) if semantic_catalog_ref is not None
              else _owner._derived_catalog(obs, inputs, run_id, planner))
    _owner.require(inputs['global_proof']['identity'].get('expected_reasoning_effort') == 'high', 'original_qualified_3a_high_evidence_required')
    source_identity = {'schema_version': _owner.SOURCE, 'planning_contract_ref': planning_contract,
        'semantic_catalog_ref': semantic_catalog_ref, 'scope': _owner.deepcopy(inputs['contract']['scope']),
        'source_catalog': domain, 'upstream_turns': upstream_turns,
        'audit_verifier_source': verifier, 'dependencies': _owner.deepcopy(inputs['dependencies'])}
    frozen = {'schema_version': _owner.HOST, 'inputs': inputs}
    frozen['input_identity'] = _owner.codec.canonical_digest(frozen)
    result = {'frozen': frozen, 'source_identity': source_identity,
        'run_id': run_id, 'planner': planner, 'policy_identity': _owner.policy_identity(), 'domain': domain}
    token = _owner._SourceCapture(_owner._SEAL)
    _owner._SOURCES[token] = {'root': root, 'data': _owner.wire(result), 'files': tuple(obs.files.items()),
        'globs': _owner.wire([[list(p), v] for p, v in obs.globs.items()]), 'policy': _owner.wire(result['policy_identity'])}
    _owner.verify_candidate_context(root, token)
    return token


def verify_candidate_context(_owner, root, token):
    _owner.require(type(token) is _owner._SourceCapture and token._seal is _owner._SEAL and token._root == Path(root).absolute(), 'original_source_capture_required')
    _owner.require(token._policy == _owner.policy_identity(), 'current_source_policy_changed')
    obs = _owner.sources.Observations(token._root)
    for name, before in token._files.items():
        _owner.role(name)
        _owner.require(obs.read(name, optional=before is None) == before, 'current_original_raw_or_absence_changed')
    for patterns, before in token._globs:
        _owner.require(obs.watch(patterns) == before, 'current_original_membership_changed')
    verifier = token['source_identity']['audit_verifier_source']
    if verifier.get('mode') == 'current-source-owner':
        rules = _owner.planning.rules_identity(token._root)
    else:
        rules, now = _owner._original_assemble(token._root, token['source_identity']['planning_contract_ref'], Path(verifier['root']), mode='rules')
        _owner.require(now == verifier, 'original_verifier_source_identity_changed')
    _owner.require(rules == token['frozen']['inputs']['dependencies']['rules'], 'original_planning_source_rules_changed')


def _validate_plan_source(_owner, plan, source):
    _owner._core().validate_plan(plan)
    domain = source['domain']
    _owner.require(plan['run_id'] == source['run_id'] and plan['planner'] == source['planner']
        and all(_owner.codec.canonical_digest(plan[key]) == _owner.codec.canonical_digest(domain[key])
                for key in ('manifest', 'dimensions', 'obligations', 'dependency_edges')),
        'plan_must_use_complete_actual_owner_source_domain')
    if plan['candidate_contract'] is not None:
        _owner.require(plan['candidate_contract']['source_input_identity'] == source['frozen']['input_identity'],
            'candidate_contract_must_bind_actual_host_input')


def _homes(_owner, root, planner, run_id):
    _owner.require(planner in _owner.PROFILE, 'planner')
    _owner.codec.validate_business_id(run_id)
    prefix = 'mvg' if planner == 'mvg' else 'capability'
    return _owner.path(root, 'logs/ci/' + prefix + '-planning/' + run_id, missing=True)
