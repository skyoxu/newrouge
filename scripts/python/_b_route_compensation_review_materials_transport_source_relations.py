"""Transport source relations."""

from __future__ import annotations

def _source_relations(_owner, packet, work):
    """Owner-derived fixed internal pairs; a digest only locates the raw node."""
    import _b_route_compact_literal as compact
    _owner.require(type(packet) is dict and packet.get('schema_version') == _owner.PACKET, _owner.PACKET, 'transport core')
    material = packet.get('materials')
    _owner.require(type(material) is dict, 'complete material object', type(material).__name__)
    frames, documents = material.get('frames'), material.get('documents')
    _owner.require(type(frames) is list and type(documents) is list, 'complete frame/document arrays', 'missing arrays')
    work.spend(16 + 8 * len(documents) + 8 * len(frames), phase='transport.relations.metadata')
    by_digest, pairs, seen = {}, [], set()
    for index, document in enumerate(documents):
        _owner.require(type(document) is dict, 'complete document node', index)
        identity = document.get('raw_digest')
        _owner.require(type(identity) is str and len(identity) == 71, 'complete raw digest', identity)
        work.spend(4 * len(identity) + 16, phase='transport.relations.digest')
        _owner.require(compact._FULL_SHA256.fullmatch(identity) is not None and identity not in by_digest,
                'unique complete raw document identity', identity)
        by_digest[identity] = (index, document)
    for index, frame in enumerate(frames):
        work.spend(16, phase='transport.relations.frame')
        if type(frame) is not dict or frame.get('subject_schema') != _owner.COMP_SUBJECT:
            continue
        fields = frame.get('semantic_fields')
        if type(fields) is not dict:
            continue
        operation, request = fields.get('original_operation'), fields.get('request')
        if type(operation) is not dict or type(request) is not dict:
            continue
        relation = request.get('compensates')
        if type(relation) is not dict or relation.get('operation_id') != operation.get('operation_id'):
            continue
        version, operation_id = operation.get('schema_version'), operation.get('operation_id')
        if version not in ('newrouge.b-route-adoption-operation.v1', 'newrouge.b-route-compensation-operation.v2'):
            continue
        _owner.require(type(operation_id) is str, 'original operation ID', operation_id)
        work.spend(4 * len(operation_id) + 64, phase='transport.relations.operation_path')
        path = _owner.journal._operation_ref(operation_id)
        entries = frame.get('files')
        _owner.require(type(entries) is list, 'complete owner file entries', index)
        work.spend(8 * len(entries), phase='transport.relations.files')
        for entry in entries:
            work.spend(4 * len(path) + 256, phase='transport.relations.owner')
            if (type(entry) is not dict or entry.get('path') != path
                    or type(entry.get('roles')) is not list):
                continue
            work.spend(8 * len(entry['roles']) + 8, phase='transport.relations.roles')
            if 'semantic:original_operation' not in entry['roles']:
                continue
            uses = entry.get('owner_uses')
            _owner.require(type(uses) is list, 'complete original-owner provenance', path)
            legitimate = False
            for use in uses:
                work.spend(4 * len(path) + 256, phase='transport.relations.provenance')
                if (type(use) is dict and use.get('role') == 'semantic:original_operation'
                        and use.get('owner') == version and use.get('ref') == path and use.get('source') == path
                        and use.get('subject_digest') == frame.get('subject_digest')):
                    legitimate = True
            identity = entry.get('document_ref')
            _owner.require(type(identity) is str and len(identity) == 71, 'original document reference', identity)
            work.spend(2 * len(identity) + 16, phase='transport.relations.lookup')
            if not legitimate or identity not in by_digest or entry.get('raw_digest') != identity:
                continue
            document_index, document = by_digest[identity]
            _owner.require(entry.get('raw_bytes') == document.get('raw_bytes'), 'same exact owned document', path)
            key = (index, document_index)
            work.spend(16, phase='transport.relations.pair')
            _owner.require(key not in seen, 'one original owner relation per source/destination', key)
            seen.add(key)
            pairs.append((index, document_index, operation, document))
    return pairs


def _view_row(_owner, frame_index, document_index, work):
    work.spend(128, phase='transport.view.metadata')
    return {'kind': _owner.VIEW_KIND,
        'source': ['materials', 'frames', frame_index, 'semantic_fields', 'original_operation'],
        'destination': ['materials', 'documents', document_index, 'text']}


def _select_view(_owner, packet, work, metrics, buffers):
    import _b_route_compact_literal as compact
    pairs = _owner._source_relations(packet, work)
    work.spend(8 + 6 * len(pairs) * (len(pairs).bit_length() + 1), phase='transport.view.order')
    ranked = []
    for frame_index, document_index, source, document in pairs:
        text = document.get('text')
        _owner.require(type(text) is str, 'original text before view derivation', document_index)
        size = compact._utf8_size(text, work)
        work.spend(8, phase='transport.view.rank')
        ranked.append((-size, frame_index, document_index, source, text))
    ranked.sort(key=lambda row: row[:3])
    for _size, frame_index, document_index, source, text in ranked:
        if _owner._json2_equals(source, text, work, metrics, buffers):
            return [_owner._view_row(frame_index, document_index, work)]
    return []
