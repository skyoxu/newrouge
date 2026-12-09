"""Review semantic authentication."""

from __future__ import annotations

def verify_semantic(_owner, root, subject, *, packet, buffers):
    with _owner.action():
        inputs=_owner._inputs(root,subject)
        if buffers is not None:
            _owner.need(set(buffers)==set(inputs.buffers) and all(buffers[k]==v for k,v in inputs.buffers.items()),
                 'actual same-read original qualified buffers')
        derived=_owner._complete(inputs)
        if packet is not None:
            _owner.need(type(packet) is _owner.materials.Derived and _owner.same(packet.packet,derived.packet)
                 and _owner.same(packet.auth,derived.auth),'same real rederived qualified packet/auth')
        return inputs.evidence


def _proof_shape(_owner, value):
    _owner.review.shape(value,('schema_version','operation_id','subject_digest','policy_identity','mode','evidence','files',
        'claim','materials_digest','roles_digest','presentation_digest','historical_auth_digest','request_raw_digest','delivery'),
        'closed qualified proof')
    _owner.need(value['schema_version']==_owner.PROOF and value['mode']==_owner.MODE and value['claim']==_owner.CLAIM
         and value['delivery']==_owner.DELIVERY,'explicit new proof/mode/claim/delivery')


def _auth_raw(_owner, derived, request, schema):
    # New private metadata is serialized under the actual original work/live
    # account. Full host subject/public support serialization otherwise retains
    # the established raw() format; no global host-RSS limit is invented here.
    import _b_route_compact_literal as compact
    import _b_route_compensation_review_materials as accounting
    metrics,buffers=derived.private_metrics()
    buffers.extend((2*len(request.encode('utf-8')),len(_owner.raw(schema))))
    text,metric=accounting._ordered(derived.auth,derived.work,metrics,buffers,'qualified.auth.storage')
    accounting._live(derived.work,'qualified.auth.storage.utf8',(*metrics,metric),(*buffers,2*metric[5]+1))
    derived.work.spend(2*metric[5]+1,phase='qualified.auth.storage.utf8')
    return (text+'\n').encode('utf-8')
