"""Semantic packet validation."""

from __future__ import annotations

def validate(_owner, packet):
    """Closed auxiliary packet; caller also compares to owner derivation."""
    _owner.shape(packet, ('schema_version', 'presentation', 'roles', 'materials'), 'review packet')
    _owner.require(packet['schema_version'] == _owner.PACKET, _owner.PACKET, packet['schema_version'])
    p, roles, material = packet['presentation'], packet['roles'], packet['materials']
    _owner.shape(p, ('schema_version', 'claim', 'full_subject_digest', 'materials_digest', 'roles_digest',
              'policy_identity', 'required_checks'), 'presentation')
    _owner.shape(roles, ('schema_version', 'full_subject_digest', 'files'), 'roles')
    _owner.shape(material, ('schema_version', 'full_subject_digest', 'frames', 'documents'), 'materials')
    _owner.require(p['schema_version'] == _owner.PRESENTATION and p['claim'] == _owner.CLAIM and roles['schema_version'] == _owner.ROLES
            and material['schema_version'] == _owner.MATERIALS, 'closed material/presentation versions', p['schema_version'])
    _owner.require(p['full_subject_digest'] == roles['full_subject_digest'] == material['full_subject_digest']
            and p['materials_digest'] == _owner.codec.canonical_digest(material)
            and p['roles_digest'] == _owner.codec.canonical_digest(roles), 'complete material and roles identities', p)
    _owner.require(p['required_checks'] == sorted(set(p['required_checks'])) and p['required_checks'],
            'complete distinct semantic denominator', p['required_checks'])
    documents = {}
    for node in material['documents']:
        _owner.shape(node, ('raw_digest', 'raw_bytes', 'text'), 'semantic document')
        _owner.require(type(node['text']) is str and type(node['raw_bytes']) is int
                and node['raw_digest'] not in documents and len(node['text'].encode('utf-8')) == node['raw_bytes']
                and _owner.codec.raw_digest(node['text'].encode('utf-8')) == node['raw_digest'], 'exact semantic bytes', node)
        documents[node['raw_digest']] = node
    frames, flattened, used = {}, [], set()
    for frame in material['frames']:
        _owner.shape(frame, ('subject_digest', 'operation_id', 'subject_schema', 'semantic_fields', 'previous_subject', 'files'), 'semantic frame')
        _owner.require(frame['subject_digest'] not in frames and frame['subject_schema'] in (_owner.COMP_SUBJECT, _owner.OLD_SUBJECT),
                'unique known semantic frame', frame['subject_digest'])
        frames[frame['subject_digest']] = frame
        paths = set()
        for row in frame['files']:
            _owner.shape(row, ('subject_digest', 'path', 'raw_digest', 'raw_bytes', 'roles', 'document_ref', 'semantic_frame_ref', 'owner_uses'), 'file role')
            _owner.codec.validate_reference_path(row['path'])
            _owner.require(row['subject_digest'] == frame['subject_digest'] and row['path'].casefold() not in paths
                    and row['roles'] == sorted(set(row['roles'])) and row['roles']
                    and set(row['roles']) <= _owner.HOST_ROLES | _owner.SEMANTIC_ROLES,
                    'complete unaliased known role collection', row['path'])
            paths.add(row['path'].casefold())
            _owner.require(type(row['owner_uses']) is list and row['owner_uses'], 'actual owner provenance', row['path'])
            for use in row['owner_uses']:
                _owner.shape(use, ('role', 'owner', 'ref', 'source', 'subject_digest'), 'owner provenance')
                _owner.require(use['role'] in _owner.HOST_ROLES | _owner.SEMANTIC_ROLES
                        and all(type(use[name]) is str and use[name] for name in ('owner', 'ref', 'source', 'subject_digest')),
                        'known owner role and exact original reference', row['path'])
            _owner.require({use['role'] for use in row['owner_uses']} == set(row['roles']),
                    'complete role/provenance correspondence', row['path'])
            semantic = bool(set(row['roles']) & _owner.SEMANTIC_ROLES)
            _owner.require(semantic == (row['document_ref'] is not None), 'semantic role takes precedence', row['path'])
            if semantic:
                _owner.require(row['document_ref'] in documents and row['document_ref'] == row['raw_digest']
                        and documents[row['document_ref']]['raw_bytes'] == row['raw_bytes'], 'complete semantic node', row['path'])
                used.add(row['document_ref'])
            flattened.append(row)
    _owner.require(material['full_subject_digest'] in frames and used == set(documents),
            'one self-contained reachable document collection', material['full_subject_digest'])
    _owner.require(all(use['subject_digest'] in frames for row in flattened for use in row['owner_uses']),
            'owner provenance references complete historical frames', 'unknown frame')
    _owner.require(sorted(flattened, key=lambda row: (row['subject_digest'], row['path'])) == roles['files'],
            'exact complete roles/frame reverse mapping', 'role mismatch')
    reached, active = set(), set()
    def walk(identity):
        _owner.require(identity in frames and identity not in active, 'known acyclic history frame', identity)
        if identity in reached:
            return
        active.add(identity)
        previous = frames[identity]['previous_subject']
        if previous is not None:
            walk(previous)
        for row in frames[identity]['files']:
            _owner.require(row['semantic_frame_ref'] is None or row['semantic_frame_ref'] == previous,
                    'original subject semantic frame binding', row['path'])
        active.remove(identity)
        reached.add(identity)
    walk(material['full_subject_digest'])
    _owner.require(reached == set(frames), 'no omitted or unrelated history frames', sorted(set(frames) - reached))
    return packet
