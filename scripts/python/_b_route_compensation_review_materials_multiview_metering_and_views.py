"""Multiview metering and views."""

from __future__ import annotations

def _mv_metadata(_owner, work, count, metrics, buffers, phase):
    """Pre-reserve bounded new refs/maps/rows/COW metadata, not a heap claim."""
    import _b_route_compact_literal as compact
    work.spend(32, phase=phase)
    # Fixed closed row shapes: 8KiB/128 nodes per actual relation exceeds the
    # two rank/map/row sets, two fixed paths, marker and COW document shell.
    extra = compact._metric(8192 * (count + 1), 128 * (count + 1), 8, phase=phase)
    _owner._live(work, phase, (*metrics, extra), buffers)
    return extra


def _mv_relation_reservation(_owner, packet, work, metrics, buffers, phase):
    """Reserve the full relation index BEFORE the original helper allocates.

    D/F/E are actual current array lengths, never eligible-pair counts or wire
    witnesses. Existing owner metrics already retain the full referenced graph;
    this bound covers new dict/set/list/tuple/int/path and UTF8 metadata only.
    """
    import _b_route_compact_literal as compact
    work.spend(64, phase=phase)
    _owner.require(type(packet) is dict and type(packet.get('materials')) is dict,
            'complete actual material graph for relation preflight', 'invalid material')
    material = packet['materials']
    documents, frames = material.get('documents'), material.get('frames')
    _owner.require(type(documents) is list and type(frames) is list,
            'actual document/frame arrays for relation preflight', 'invalid arrays')
    entries, operation_chars = 0, 0
    for frame in frames:
        work.spend(64, phase='multiview.relations.dimensions')
        _owner.require(type(frame) is dict and type(frame.get('files')) is list,
                'actual frame file array for relation preflight', 'invalid frame/files')
        entries += len(frame['files'])
        fields = frame.get('semantic_fields')
        operation = fields.get('original_operation') if type(fields) is dict else None
        identity = operation.get('operation_id') if type(operation) is dict else None
        if type(identity) is str:
            operation_chars += len(identity)
    count = len(documents) + len(frames) + entries + 1
    work.spend(32, phase='multiview.relations.bound')
    # Per actual D/F/E item: >= digest-key ref, enumerate int, by_digest tuple
    # and dict slot, pair tuple/list ref, seen tuple/set slot, and fixed digest
    # path strings. 8*L conservatively retains all operation-id UTF8 temporaries
    # together although the original helper only uses them sequentially.
    reserved = compact._metric(1024 * count + 8 * operation_chars, 64 * count, 8, phase=phase)
    _owner._live(work, phase, (*metrics, reserved), buffers)
    return reserved


def _mv_select_views(_owner, packet, work, metrics, buffers):
    import _b_route_compact_literal as compact
    relation_metric = _owner._mv_relation_reservation(packet, work, metrics, buffers, 'multiview.plan.relations')
    pairs = _owner._source_relations(packet, work)
    metadata_metric = _owner._mv_metadata(work, len(pairs), (*metrics, relation_metric), buffers, 'multiview.plan.live')
    work.spend(16 + 12 * len(pairs) * (len(pairs).bit_length() + 1), phase='multiview.plan.order')
    ranked = []
    for i, j, source, document in pairs:
        text = document.get('text')
        _owner.require(type(text) is str, 'complete original text before view derivation', j)
        size = compact._utf8_size(text, work)
        work.spend(24, phase='multiview.plan.rank')
        ranked.append((-size, i, j, source, text))
    ranked.sort(key=lambda row: row[:3])
    views, destinations = [], set()
    for _size, i, j, source, text in ranked:
        work.spend(24, phase='multiview.plan.destination')
        if j in destinations:
            continue
        if _owner._json2_equals(source, text, work, (*metrics, relation_metric, metadata_metric), buffers):
            views.append(_owner._view_row(i, j, work))
            destinations.add(j)
    return views


def _mv_core_with_texts(_owner, packet, replacements, work, metrics, buffers):
    """One ordered COW batch. Retained new text/marker allocations are prepaid."""
    import _b_route_compact_literal as compact
    measured = compact._json_preflight(packet, work)
    _owner._mv_metadata(work, len(replacements), (*metrics, measured, measured), buffers, 'multiview.core.live')
    work.spend(32 + 24 * len(replacements), phase='multiview.core.replacement_map')
    by_index = {}
    documents = packet['materials']['documents']
    for index, text in replacements:
        _owner.require(type(index) is int and 0 <= index < len(documents) and index not in by_index,
                'distinct exact destination index', index)
        by_index[index] = text
    core = _owner._shell(packet, work)
    material = _owner._shell(packet['materials'], work)
    work.spend(len(documents) + 8, phase='multiview.core.documents')
    copied = list(documents)
    for index, text in by_index.items():
        work.spend(16, phase='multiview.core.replace')
        document = _owner._shell(documents[index], work)
        document['text'] = text
        copied[index] = document
    material['documents'] = copied
    core['materials'] = material
    return core


def _mv_transport_envelope(_owner, packet, digest, work, metrics, buffers):
    views = _owner._mv_select_views(packet, work, metrics, buffers)
    _owner._mv_metadata(work, len(views), metrics, buffers, 'multiview.envelope.live')
    replacements = []
    for ordinal, view in enumerate(views):
        work.spend(128, phase='multiview.placeholder')
        marker = {'schema_version': _owner.MULTIVIEW_PLACEHOLDER, 'view': ordinal}
        replacements.append((view['destination'][2], marker))
    core = _owner._mv_core_with_texts(packet, replacements, work, metrics,
                               (*buffers, 8192 * (len(views) + 1))) if views else packet
    work.spend(256, phase='multiview.envelope.metadata')
    return {'schema_version': _owner.MULTIVIEW_TRANSPORT, 'original_packet_ordered_digest': digest,
            'packet_core': core, 'views': views}
