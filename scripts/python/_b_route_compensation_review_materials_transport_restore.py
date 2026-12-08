"""Transport restore."""

from __future__ import annotations

def _restore_transport_data(_owner, envelope, work, metrics, buffers):
    """Restore/validate Packet1; both callers separately prove its ordered identity."""
    import _b_route_compact_literal as compact
    envelope_metric = compact._json_preflight(envelope, work)
    core, views = _owner._transport_shape(envelope, work)
    if views:
        view = views[0]
        i, j = view['source'][2], view['destination'][2]
        source = core['materials']['frames'][i]['semantic_fields']['original_operation']
        text, raw, bound = _owner._json2(source, work, (*metrics, envelope_metric), buffers)
        document = core['materials']['documents'][j]
        _owner.require(type(document.get('raw_bytes')) is int and len(raw) == document['raw_bytes'],
                'exact restored document byte count', document.get('raw_bytes'))
        work.spend(len(raw) + 8, phase='transport.restore.raw_digest')
        _owner.require(_owner.codec.raw_digest(raw) == document.get('raw_digest'), 'exact restored raw document digest', j)
        packet = _owner._core_with_text(core, j, text, work, (*metrics, envelope_metric), (*buffers, len(raw), 6 * bound + 2))
    else:
        packet = core
    _owner.validate(packet)
    return packet, envelope_metric


def _read_transport(_owner, envelope, work, buffers):
    packet, envelope_metric = _owner._restore_transport_data(envelope, work, buffers=buffers)
    ordered, measured = _owner._ordered(packet, work, (envelope_metric,), buffers, 'transport.restore.ordered')
    actual = _owner._ordered_digest(ordered, measured[5], work, (envelope_metric, measured), (*buffers, measured[5]))
    _owner.require(actual == envelope['original_packet_ordered_digest'], 'complete ordered original packet digest', actual)
    del ordered
    # The private reconstructed packet has not escaped. Plan derivation is
    # mandatory even after compact's separate complete canonical D/E check.
    expected = _owner._select_view(packet, work, (envelope_metric, measured), buffers)
    _owner.require(expected == envelope['views'], 'canonical owner-derived view plan', envelope['views'])
    # Shape has fixed metadata key order/types. Restoration changed only the
    # exact placeholder slot; applying this same canonical plan is its inverse.
    return packet
