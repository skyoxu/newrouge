"""Segmented selection."""

from __future__ import annotations

def need(_owner, ok, expected, actual):
    _owner.review.require(ok,expected,actual)


def selected(_owner, root, operation_id):
    return _owner.review.path(root,_owner.review.location(operation_id)+'/'+_owner.MARKER).exists()


def _spec(_owner, derived):
    """Original owner partition boundary, never a CLI or model-supplied graph.

    Use the proved same-plan closure family where applicable. Other business
    graphs retain the complete closure rather than arbitrary byte slices.
    """
    _owner.need(type(derived) is _owner.materials.Derived and _owner.PUBLISHED is __import__(
        '_b_route_compensation_review_profiles').subject(derived.subject),'genuine published-history source')
    from _b_route_compensation_partition import build as preserving_partition
    partition=preserving_partition(derived)
    if partition is not None:return partition
    return [{'node_id':'complete-context','dependencies':[],
        'check_ids':_owner.review.obligations(derived.subject),'source_paths':['/'],
        'base_prompt':_owner.materials.render_segment_input(derived)}]


def _plan(_owner, subject, packet, spec):
    _owner.need(type(spec) is list and spec,'finite original owner node sequence')
    nodes=[];seen=set();checks=[]
    for ordinal,row in enumerate(spec):
        _owner.review.shape(row,('node_id','dependencies','check_ids','source_paths','base_prompt'),'owner closure')
        name=row['node_id']
        _owner.need(type(name) is str and name and name not in seen,'unique original node identity')
        _owner.need(type(row['dependencies']) is list and len(set(row['dependencies']))==len(row['dependencies'])
            and set(row['dependencies'])<=seen,'fixed preceding dependency closure')
        _owner.need(row['check_ids'] and row['check_ids']==sorted(set(row['check_ids']))
            and row['source_paths'] and all(type(p) is str and p.startswith('/') for p in row['source_paths']),
            'complete typed owner checks and original source ranges')
        checks.extend(row['check_ids']);seen.add(name)
        nodes.append({k:_owner.deepcopy(row[k]) for k in ('node_id','dependencies','check_ids','source_paths')}
                     | {'ordinal':ordinal,'base_prompt_digest':_owner.codec.raw_digest(row['base_prompt'].encode('utf-8'))})
    _owner.need(sorted(checks)==_owner.review.obligations(subject) and len(checks)==len(set(checks)),
         'exact original complete check denominator; no caller coverage grant')
    core={'schema_version':_owner.PLAN,'operation_id':subject['operation_id'],
        'subject_digest':_owner.codec.canonical_digest(subject),'source_policy':subject['policy_identity'],
        'presentation_digest':_owner.codec.canonical_digest(packet['presentation']),
        'nodes':nodes,'orchestrator':'deterministic-cli','output_reserve':_owner.RESERVE,
        'timeout_sec':_owner.TIMEOUT,'history_claim':_owner.PUBLISHED.claim,'execution_claim':_owner.CLAIM}
    return {**core,'plan_digest':_owner.codec.canonical_digest(core)}
