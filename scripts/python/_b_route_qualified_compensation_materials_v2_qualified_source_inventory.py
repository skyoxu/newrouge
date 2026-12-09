"""Qualified source inventory."""

from __future__ import annotations

def _current_source_set_uses(_owner, frames, preview, formal, raw_files, spend):
    """Join owner-verified semantic identity to current captured authority.

    Inputs here are already derived inside the real history action. These DATA
    observations alone never authenticate a caller or mint a history handle.
    Historical content is not substituted for the current literal document.
    """
    from _b_route_adoption_review import location
    scopes = set(preview['scope_ids'])
    receipts = set()
    for head in formal[_owner.records.CATALOG_PATH]['scope_heads']:
        spend(16, 'source_set_scope')
        if head['scope_id'] in scopes:
            receipts.add(head['receipt_ref']['path'])
    current = {row['path']: row['raw_digest'] for row in preview['authority_refs']}
    result = []
    for frame in frames.values():
        spend(16, 'source_set_owner')
        if (frame['subject_schema'] != _owner.ADOPTION_SUBJECTS[1]
                or frame['semantic_fields']['schema_version'] != _owner.public.PUBLICS[1]):
            continue
        source = frame['semantic_fields']['review_scope']['source_set']
        name = source['path']
        if name not in current:
            continue
        matched = []
        for receipt_name in sorted(receipts):
            receipt = formal[receipt_name]
            if receipt['schema_version'] != 'newrouge.b-route-commit.v1':
                continue
            for pin in receipt['authority']:
                spend(16, 'source_set_current_authority')
                if pin['path'] == name and pin['after_digest'] == current[name]:
                    matched.append(receipt_name)
        if not matched:
            continue
        _owner.need(name in raw_files, 'complete current owner-bound SourceSet bytes', name)
        spend(len(raw_files[name]) + 16, 'source_set_current_bytes')
        _owner.need(_owner.codec.raw_digest(raw_files[name]) == current[name],
             'same current receipt, preview and captured SourceSet bytes', name)
        # The original owner supplies the semantic identity. The selected
        # current receipt supplies this frame's bytes, which may be newer.
        original_ref = location(frame['operation_id']) + '/subject.json#/registered_source_set'
        result.extend((name, frame['subject_schema'], original_ref, receipt_name)
                      for receipt_name in matched)
    return result
