"""Transport shape."""

from __future__ import annotations

def _transport_shape(_owner, envelope, work):
    import _b_route_compact_literal as compact
    work.spend(128, phase='transport.shape')
    _owner.require(type(envelope) is dict and tuple(envelope) ==
            ('schema_version', 'original_packet_ordered_digest', 'packet_core', 'views'),
            'closed ordered transport fields', 'unknown/missing/reordered fields')
    _owner.require(envelope['schema_version'] == _owner.TRANSPORT, _owner.TRANSPORT, envelope['schema_version'])
    digest = envelope['original_packet_ordered_digest']
    _owner.require(type(digest) is str and len(digest) == 71, 'complete ordered packet digest', digest)
    work.spend(2 * len(digest) + 8, phase='transport.shape.digest')
    _owner.require(compact._FULL_SHA256.fullmatch(digest) is not None, 'complete ordered packet digest', digest)
    core, views = envelope['packet_core'], envelope['views']
    _owner.require(type(core) is dict and type(views) is list and len(views) <= 1,
            'one complete core and zero/one views', 'invalid cardinality')
    _owner.shape(core, ('schema_version', 'presentation', 'roles', 'materials'), 'transport core')
    _owner.require(core['schema_version'] == _owner.PACKET, _owner.PACKET, core['schema_version'])
    for view in views:
        _owner.require(type(view) is dict and tuple(view) == ('kind', 'source', 'destination'),
                'closed ordered view fields', 'unknown/missing/reordered fields')
        _owner.require(view['kind'] == _owner.VIEW_KIND, _owner.VIEW_KIND, view['kind'])
        source, destination = view['source'], view['destination']
        _owner.require(type(source) is list and len(source) == 5 and source[:2] == ['materials', 'frames']
                and type(source[2]) is int and source[2] >= 0
                and source[3:] == ['semantic_fields', 'original_operation'], 'fixed internal operation path', source)
        _owner.require(type(destination) is list and len(destination) == 4 and destination[:2] == ['materials', 'documents']
                and type(destination[2]) is int and destination[2] >= 0 and destination[3] == 'text',
                'fixed internal text destination', destination)
        pairs = _owner._source_relations(core, work)
        work.spend(12 * len(pairs) + 8, phase='transport.shape.relation_filter')
        matches = [(i, j, operation, document) for i, j, operation, document in pairs
                   if (i, j) == (source[2], destination[2])]
        _owner.require(len(matches) == 1, 'one exact owner-bound visible source/destination', (source, destination))
        marker = matches[0][3].get('text')
        _owner.require(type(marker) is dict and tuple(marker) == ('schema_version', 'view')
                and marker['schema_version'] == _owner.PLACEHOLDER and type(marker['view']) is int and marker['view'] == 0,
                'exact versioned placeholder for view zero', marker)
    return core, views
