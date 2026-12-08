"""Multiview restore."""

from __future__ import annotations

def _mv_restore_transport_data(_owner, envelope, work, metrics, buffers):
    import _b_route_compact_literal as compact
    envelope_metric = compact._json_preflight(envelope, work)
    core, views = _owner._mv_transport_shape(envelope, work, (*metrics, envelope_metric), buffers)
    restore_meta = _owner._mv_metadata(work, len(views), (*metrics, envelope_metric), buffers, 'multiview.restore.live')
    replacements, retained_text_bound = [], 0
    for view in views:
        i, j = view['source'][2], view['destination'][2]
        source = core['materials']['frames'][i]['semantic_fields']['original_operation']
        text, raw, bound = _owner._json2(source, work, (*metrics, envelope_metric, restore_meta),
                                 (*buffers, retained_text_bound))
        document = core['materials']['documents'][j]
        _owner.require(type(document.get('raw_bytes')) is int and len(raw) == document['raw_bytes'],
                'exact restored document byte count', document.get('raw_bytes'))
        work.spend(len(raw) + 8, phase='multiview.restore.raw_digest')
        _owner.require(_owner.codec.raw_digest(raw) == document.get('raw_digest'), 'exact restored document raw digest', j)
        work.spend(32, phase='multiview.restore.cache_metadata')
        _owner._live(work, 'multiview.restore.text_cache', (*metrics, envelope_metric, restore_meta),
              (*buffers, retained_text_bound, 6 * bound + 2, len(raw)))
        retained_text_bound += 6 * bound + 2
        replacements.append((j, text))
        del raw
    packet = _owner._mv_core_with_texts(core, replacements, work, (*metrics, envelope_metric, restore_meta),
             (*buffers, retained_text_bound)) if views else core
    _owner.validate(packet)
    return packet, envelope_metric


def _mv_read_transport(_owner, envelope, work, buffers):
    packet, envelope_metric = _owner._mv_restore_transport_data(envelope, work, buffers=buffers)
    ordered, measured = _owner._ordered(packet, work, (envelope_metric,), buffers, 'transport.restore.ordered')
    actual = _owner._ordered_digest(ordered, measured[5], work, (envelope_metric, measured), (*buffers, measured[5]))
    _owner.require(actual == envelope['original_packet_ordered_digest'], 'complete ordered original packet digest', actual)
    del ordered
    expected = _owner._mv_select_views(packet, work, (envelope_metric, measured), buffers)
    # Charge the complete nested view-list comparison rather than only length.
    work.spend(512 * (len(expected) + len(envelope['views'])) + 8, phase='multiview.canonical_plan.compare')
    _owner.require(expected == envelope['views'], 'complete canonical owner-derived multiview plan', envelope['views'])
    return packet
