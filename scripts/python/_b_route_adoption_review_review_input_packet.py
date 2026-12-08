"""Adoption review review input packet."""

from __future__ import annotations


def model_packet(_owner, root, subject):
    if subject.get('schema_version') in ('newrouge.b-route-qualified-compensation-review-subject.v2', 'newrouge.b-route-qualified-compensation-review-subject.v3'):
        return _owner._qualified_owner_v2().model_packet(root, subject)
    if subject.get('schema_version') == 'newrouge.b-route-qualified-compensation-review-subject.v1':
        return _owner._qualified_owner().model_packet(root, subject)
    import _b_route_compensation_review_materials as materials
    _owner.require(root is not None and subject.get('producer') == 'compensation',
            'current compensation owner and original evidence repository', subject.get('operation_id'))
    with _owner._verification_graph():
        return materials.derive(subject, verify_review=lambda original:
            _owner.verified_historical_support(root, original), checks=_owner.obligations(subject))


def verdict_bindings(_owner, subject, *, root, packet):
    """Return identities only; this is never an approval or verdict producer."""
    if subject.get('schema_version') in ('newrouge.b-route-qualified-compensation-review-subject.v2', 'newrouge.b-route-qualified-compensation-review-subject.v3'):
        derived = _owner.model_packet(root, subject) if packet is None else packet
        return _owner._qualified_owner_v2().bindings(subject, derived)
    if subject.get('schema_version') == 'newrouge.b-route-qualified-compensation-review-subject.v1':
        derived = _owner.model_packet(root, subject) if packet is None else packet
        return _owner._qualified_owner().bindings(subject, derived)
    result = {'schema_version': (_owner.ADOPTION_V2_VERDICT if subject.get('schema_version') == _owner.ADOPTION_V2_SUBJECT else _owner.VERDICT),
              'subject_digest': _owner.codec.canonical_digest(subject)}
    if subject.get('producer') == 'compensation':
        import _b_route_compensation_review_materials as materials
        packet = _owner.model_packet(root, subject) if packet is None else materials.validate(packet)
        p = packet['presentation']
        _owner.require(p['full_subject_digest'] == result['subject_digest'], 'same complete host subject', subject['operation_id'])
        result.update(schema_version=_owner.COMPENSATION_VERDICT, claim=materials.CLAIM,
            materials_digest=p['materials_digest'], roles_digest=p['roles_digest'],
            presentation_digest=_owner.codec.canonical_digest(p))
    return result


def verdict_schema(_owner, subject, *, root, packet):
    if subject.get('schema_version') in ('newrouge.b-route-qualified-compensation-review-subject.v2', 'newrouge.b-route-qualified-compensation-review-subject.v3'):
        return _owner._qualified_owner_v2().verdict_schema(subject, root=root, packet=packet)
    if subject.get('schema_version') == 'newrouge.b-route-qualified-compensation-review-subject.v1':
        return _owner._qualified_owner().verdict_schema(subject, root=root, packet=packet)
    if subject.get('schema_version') == _owner.ADOPTION_V2_SUBJECT:
        return _owner._origin_verdict_schema(subject)
    if subject.get('producer') != 'compensation':
        return _owner._legacy_verdict_schema(subject)
    value = _owner._legacy_verdict_schema(subject)
    for name, identity in _owner.verdict_bindings(subject, root=root, packet=packet).items():
        value['properties'][name] = {'type': 'string', 'const': identity}
        if name not in value['required']:
            value['required'].append(name)
    return value


def check_verdict(_owner, subject, value, *, root, packet):
    if subject.get('schema_version') in ('newrouge.b-route-qualified-compensation-review-subject.v2', 'newrouge.b-route-qualified-compensation-review-subject.v3'):
        owner = _owner._qualified_owner_v2()
        return owner.check_verdict(subject, value, schema=owner.verdict_schema(subject, root=root, packet=packet))
    if subject.get('schema_version') == 'newrouge.b-route-qualified-compensation-review-subject.v1':
        owner = _owner._qualified_owner()
        return owner.check_verdict(subject, value, schema=owner.verdict_schema(subject, root=root, packet=packet))
    if subject.get('schema_version') == _owner.ADOPTION_V2_SUBJECT:
        return _owner._origin_check_verdict(subject, value)
    if subject.get('producer') != 'compensation':
        return _owner._legacy_check_verdict(subject, value)
    import jsonschema
    _owner.require(not list(jsonschema.Draft202012Validator(_owner.verdict_schema(subject, root=root, packet=packet)).iter_errors(value)),
            'closed versioned semantic-materials verdict', 'invalid verdict', _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED)
    # Reuse only the original denominator/findings accounting; the emitted
    # version/claim remains explicitly different from a full-raw v1 review.
    original = {name: _owner.deepcopy(value[name]) for name in _owner._legacy_verdict_schema(subject)['required']}
    original['schema_version'] = _owner.VERDICT
    _owner._legacy_check_verdict(subject, original)
