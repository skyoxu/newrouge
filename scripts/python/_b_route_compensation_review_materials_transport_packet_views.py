"""Transport packet views."""

from __future__ import annotations

def _shell(_owner, value, work):
    # Prepay the metadata sum itself, then the actual dictionary copy/hash work.
    work.spend(6 * len(value) + 4, phase='transport.shell.metadata')
    work.spend(sum(2 * len(key) + 1 for key in value) + len(value) + 8, phase='transport.shell.copy')
    return dict(value)


def _core_with_text(_owner, packet, document_index, text, work, metrics, buffers):
    import _b_route_compact_literal as compact
    measured = compact._json_preflight(packet, work)
    # Two logical graphs are conservative for the four copy-on-write shells.
    _owner._live(work, 'transport.core.shells', (*metrics, measured, measured), (*buffers, 4096))
    core = _owner._shell(packet, work)
    material = _owner._shell(packet['materials'], work)
    documents = packet['materials']['documents']
    work.spend(len(documents) + 8, phase='transport.core.documents')
    copied = list(documents)
    document = _owner._shell(documents[document_index], work)
    document['text'] = text
    copied[document_index] = document
    material['documents'] = copied
    core['materials'] = material
    return core


def _transport_envelope(_owner, packet, digest, work, metrics, buffers):
    views = _owner._select_view(packet, work, metrics, buffers)
    if views:
        placeholder = {'schema_version': _owner.PLACEHOLDER, 'view': 0}
        core = _owner._core_with_text(packet, views[0]['destination'][2], placeholder, work, metrics, buffers)
    else:
        core = packet
    _owner._live(work, 'transport.envelope.metadata', metrics, (*buffers, 4096))
    work.spend(256, phase='transport.envelope.metadata')
    return {'schema_version': _owner.TRANSPORT, 'original_packet_ordered_digest': digest,
            'packet_core': core, 'views': views}
