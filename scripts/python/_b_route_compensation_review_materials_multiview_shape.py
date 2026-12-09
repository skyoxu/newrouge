"""Multiview shape."""

from __future__ import annotations

def _mv_transport_shape(_owner, envelope, work, metrics, buffers):
    import _b_route_compact_literal as compact
    work.spend(128, phase='multiview.shape')
    _owner.require(type(envelope) is dict and tuple(envelope) ==
            ('schema_version', 'original_packet_ordered_digest', 'packet_core', 'views'),
            'closed ordered multiview transport fields', 'unknown/missing/reordered fields')
    _owner.require(envelope['schema_version'] == _owner.MULTIVIEW_TRANSPORT,
            _owner.MULTIVIEW_TRANSPORT, envelope['schema_version'])
    digest = envelope['original_packet_ordered_digest']
    _owner.require(type(digest) is str and len(digest) == 71, 'complete ordered packet digest', digest)
    work.spend(2 * len(digest) + 8, phase='multiview.shape.digest')
    _owner.require(compact._FULL_SHA256.fullmatch(digest) is not None, 'complete ordered packet digest', digest)
    core, views = envelope['packet_core'], envelope['views']
    _owner.shape(core, ('schema_version', 'presentation', 'roles', 'materials'), 'multiview core')
    _owner.require(core['schema_version'] == _owner.PACKET, _owner.PACKET, core['schema_version'])
    _owner.require(type(views) is list and type(core['materials']) is dict
            and type(core['materials'].get('frames')) is list
            and type(core['materials'].get('documents')) is list,
            'complete frame/document arrays and view list', 'invalid shape')
    frames, documents = core['materials']['frames'], core['materials']['documents']
    _owner.require(len(views) <= len(frames) and len(views) <= len(documents),
            'bounded distinct original-operation views', len(views))
    relation_metric = _owner._mv_relation_reservation(core, work, metrics, buffers, 'multiview.shape.relations')
    pairs = _owner._source_relations(core, work)
    _owner._mv_metadata(work, len(pairs) + len(views), (*metrics, relation_metric), buffers, 'multiview.shape.live')
    work.spend(32 + 32 * (len(pairs) + len(views)), phase='multiview.shape.index')
    by_pair = {(i, j): (source, document) for i, j, source, document in pairs}
    destinations = set()
    for ordinal, view in enumerate(views):
        work.spend(256, phase='multiview.shape.view')
        _owner.require(type(view) is dict and tuple(view) == ('kind', 'source', 'destination'),
                'closed ordered view fields', 'unknown/missing/reordered fields')
        _owner.require(view['kind'] == _owner.VIEW_KIND, _owner.VIEW_KIND, view['kind'])
        source, destination = view['source'], view['destination']
        _owner.require(type(source) is list and len(source) == 5 and source[:2] == ['materials', 'frames']
                and type(source[2]) is int and 0 <= source[2] < len(frames)
                and source[3:] == ['semantic_fields', 'original_operation'],
                'fixed internal whole-operation path', source)
        _owner.require(type(destination) is list and len(destination) == 4
                and destination[:2] == ['materials', 'documents']
                and type(destination[2]) is int and 0 <= destination[2] < len(documents)
                and destination[3] == 'text' and destination[2] not in destinations,
                'distinct fixed internal text destination', destination)
        pair = (source[2], destination[2])
        _owner.require(pair in by_pair, 'same original owner-bound source and document', pair)
        marker = by_pair[pair][1].get('text')
        _owner.require(type(marker) is dict and tuple(marker) == ('schema_version', 'view')
                and marker['schema_version'] == _owner.MULTIVIEW_PLACEHOLDER
                and type(marker['view']) is int and marker['view'] == ordinal,
                'exact versioned ordinal placeholder', marker)
        destinations.add(destination[2])
    return core, views
