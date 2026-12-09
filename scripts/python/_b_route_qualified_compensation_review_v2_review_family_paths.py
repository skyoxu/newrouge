"""Review family paths."""

from __future__ import annotations

def selected(_owner, original):
    version=original.get('schema_version')
    req=original.get('frozen',{}).get('request',{})
    proof=req.get('host_review_ref',{}).get('schema_version')
    if version=='newrouge.b-route-adoption-operation.v2':
        _owner.need(req.get('schema_version')=='newrouge.b-route-adoption-request.v2'
             and proof in ('newrouge.b-route-adoption-review-proof.v2','newrouge.b-route-adoption-review-proof.v3'),'exact qualified original adoption family')
        _owner.original_host.family(original)
        return True
    if version=='newrouge.b-route-compensation-operation.v2':
        from _b_route_compensation_segmented_execution import PROOFS as SEGMENTED_PROOFS
        return proof in (_owner.PROOF,_owner.profiles.PUBLISHED.name('proof'),*SEGMENTED_PROOFS)
    return False


def support_names(_owner):
    return ['subject.json','w/prompt.txt','w/schema.json','request.txt','execution.json','w/output.json',
            'materials.json','roles.json','presentation.json','historical-auth.json']


def labels(_owner):
    return {'subject.json':'host:subject','w/prompt.txt':'host:prompt','w/schema.json':'host:schema',
        'request.txt':'host:request','execution.json':'host:execution','w/output.json':'host:output',
        'materials.json':'host:materials','roles.json':'host:roles','presentation.json':'host:presentation',
        'historical-auth.json':'host:historical_auth','review.json':'host:proof'}
