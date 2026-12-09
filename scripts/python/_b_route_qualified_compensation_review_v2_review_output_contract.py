"""Review output contract."""

from __future__ import annotations

def verdict_schema(_owner, subject, *, root, packet):
    d=_owner.model_packet(root,subject) if packet is None else packet
    return _owner.schema_from_bindings(subject,_owner.bindings(subject,d))


def check_verdict(_owner, subject, value, *, schema):
    import jsonschema
    _owner.need(not list(jsonschema.Draft202012Validator(schema).iter_errors(value)),'strict new qualified verdict schema')
    legacy={k:_owner.deepcopy(value[k]) for k in _owner.review._legacy_verdict_schema(subject)['required']}
    legacy['schema_version']=_owner.review.VERDICT
    _owner.review._legacy_check_verdict(subject,legacy)


def prompt(_owner, subject, *, root, packet, delivery):
    _owner.need(delivery in (None,_owner.profiles.subject(subject).name('delivery')),'exact qualified delivery family; no legacy fallback')
    d=_owner.model_packet(root,subject) if packet is None else packet
    return _owner.materials.render(d)


def artifacts(_owner, root, subject, *, packet, delivery):
    _owner.need(delivery in (None,_owner.profiles.subject(subject).name('delivery')),'qualified delivery only')
    d=_owner.model_packet(root,subject) if packet is None else packet
    schema=_owner.verdict_schema(subject,root=root,packet=d)
    text=_owner.prompt(subject,root=root,packet=d,delivery=_owner.profiles.subject(subject).name('delivery'))
    request=_owner.review._runner_frame(text,schema)
    from _capability_input_integrity import CODEX_MAX_TURN_BYTES,configured_input_limit,measure_request
    # This is headroom within the unchanged total input policy, not a provider
    # output-max assertion and not permission for extra requests/output clipping.
    try:
        measure_request(request,max_bytes=CODEX_MAX_TURN_BYTES,
            max_input_tokens=min(70000,configured_input_limit()),reserved_tokens=_owner.OUTPUT_RESERVE_TOKENS)
    except ValueError as error:
        _owner.review.require(False,'complete qualified materials within byte/token budget',
            str(error),_owner.codec.ReasonCode.INVALID_ARGUMENT)
    auth_bytes=_owner._auth_raw(d,request,schema)
    values={'subject.json':_owner.raw(subject),'w/prompt.txt':text.encode('utf-8'),'w/schema.json':_owner.raw(schema),
        'request.txt':request.encode('utf-8'),'materials.json':_owner.raw(d.packet['materials']),
        'roles.json':_owner.raw(d.packet['roles']),'presentation.json':_owner.raw(d.packet['presentation']),
        'historical-auth.json':auth_bytes}
    return values
