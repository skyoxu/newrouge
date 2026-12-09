"""Review packet and bindings."""

from __future__ import annotations

def read_subject(_owner, root, operation_id):
    import _b_route_compensation_review_repair as repair
    value=(repair.read_subject(root,operation_id) if repair.selected(root,operation_id) else
        _owner.codec.strict_json_loads(_owner.review.path(root,_owner.review.location(operation_id)+'/subject.json').read_bytes()))
    _owner.review.shape(value,('schema_version','producer','operation_id','request','preview','policy_identity',
        'original_operation','original_effects','current_files','private_files','task_definitions','native_threads','native_turns'),
        'complete explicit factored qualified private subject')
    _owner.need(value['schema_version'] in (_owner.SUBJECT,_owner.profiles.PUBLISHED.name('subject')) and value['producer']=='compensation' and value['operation_id']==operation_id
         and value['policy_identity']==_owner.review.policy_identity(),'same installed qualified owner policy')
    _owner.journal.validate_operation_request(value['request']);_owner.journal._operation_schema(value['preview'],'Frozen')
    _owner.need(value['request']['operation_id']==operation_id and _owner.same(value['preview']['request'],value['request'])
         and (_owner.selected(value['original_operation']) or _owner.previous_owner.selected(value['original_operation']) or _owner.qualified_capture_hint(value)),
         'complete actual qualified subject/version binding')
    return value


def model_packet(_owner, root, subject, *, context):
    _owner.need(root is not None,'actual qualified evidence repository is mandatory')
    with _owner.action():
        derived=_owner.materials.derive(root,subject,checks=_owner.review.obligations(subject),context=context,
            work=context.work if context is not None else None)
        derived.freeze_auth()
        return derived


def bindings(_owner, subject, derived):
    _owner.need(type(derived) is _owner.materials.Derived and _owner.same(derived.subject,subject),'same actual qualified derivation')
    p=derived.packet['presentation']
    _owner.need(p['full_subject_digest']==_owner.codec.canonical_digest(subject)
         and p['policy_identity']==subject['policy_identity']
         and p['required_checks']==_owner.review.obligations(subject),
         'same complete private subject/policy/original denominator')
    return {'schema_version':_owner.profiles.subject(subject).name('verdict'),'subject_digest':_owner.codec.canonical_digest(subject),'claim':_owner.profiles.subject(subject).claim,
        'materials_digest':p['materials_digest'],'roles_digest':p['roles_digest'],
        'presentation_digest':_owner.codec.canonical_digest(p),'historical_auth_digest':p['historical_auth_digest']}


def _bindings_from_packet(_owner, subject, packet, *, work):
    _owner.materials.validate(packet,work=work)
    p=packet['presentation']
    _owner.need(p['full_subject_digest']==_owner.codec.canonical_digest(subject) and p['policy_identity']==subject['policy_identity']
         and p['required_checks']==_owner.review.obligations(subject),'exact private subject/policy/denominator')
    return {'schema_version':_owner.profiles.subject(subject).name('verdict'),'subject_digest':_owner.codec.canonical_digest(subject),'claim':_owner.profiles.subject(subject).claim,
        'materials_digest':p['materials_digest'],'roles_digest':p['roles_digest'],
        'presentation_digest':_owner.codec.canonical_digest(p),'historical_auth_digest':p['historical_auth_digest']}


def schema_from_bindings(_owner, subject, b):
    schema=_owner.review._legacy_verdict_schema(subject)
    for name,value in b.items():
        schema['properties'][name]={'type':'string','const':value}
        if name not in schema['required']:schema['required'].append(name)
    return schema
