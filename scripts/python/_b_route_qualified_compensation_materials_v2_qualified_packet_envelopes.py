"""Qualified packet envelopes."""

from __future__ import annotations

def _parse_qualified_packet_envelope(_owner, packet, work):
    profile = _owner.profiles.packet(packet)
    SUBJECT = profile.name('subject')
    MATERIALS = profile.name('materials')
    ROLES = profile.name('roles')
    PRESENTATION = profile.name('presentation')
    PACKET = profile.name('packet')
    FRAME = profile.name('frame')
    CLAIM = profile.claim
    AUTH = profile.name('historical-auth')
    work = _owner.compact._work(work)
    metric = _owner.compact._json_preflight(packet,work)
    work.spend(metric[0]+metric[1]+4*metric[5],phase='qualified.validate.complete')
    _owner.shape(packet,('schema_version','presentation','roles','materials'),'qualified packet')
    _owner.need(packet['schema_version'] == PACKET,'explicit qualified packet family')
    p,rs,ms = packet['presentation'],packet['roles'],packet['materials']
    _owner.shape(p,('schema_version','claim','full_subject_digest','policy_identity','required_checks',
        'materials_digest','roles_digest','historical_auth_digest'),'qualified presentation')
    _owner.shape(rs,('schema_version','full_subject_digest','files'),'qualified roles')
    _owner.shape(ms,('schema_version','full_subject_digest','frames','documents'),'qualified materials')
    _owner.need(p['schema_version']==PRESENTATION and p['claim']==CLAIM and rs['schema_version']==ROLES
         and ms['schema_version']==MATERIALS and p['full_subject_digest']==rs['full_subject_digest']==ms['full_subject_digest']
         and p['materials_digest']==_owner.codec.canonical_digest(ms) and p['roles_digest']==_owner.codec.canonical_digest(rs),
         'complete exact qualified packet identity')
    _owner.need(p['required_checks'] and p['required_checks']==sorted(set(p['required_checks'])),'original complete check denominator')
    documents = {}
    for node in ms['documents']:
        _owner.shape(node,('raw_digest','raw_bytes','text'),'complete semantic document')
        _owner.need(type(node['text']) is str and type(node['raw_bytes']) is int
             and node['raw_digest'] not in documents and len(node['text'].encode('utf-8'))==node['raw_bytes']
             and _owner.codec.raw_digest(node['text'].encode('utf-8'))==node['raw_digest'],'complete exact literal semantic bytes')
        documents[node['raw_digest']] = node
    return profile, SUBJECT, FRAME, p, rs, ms, documents
