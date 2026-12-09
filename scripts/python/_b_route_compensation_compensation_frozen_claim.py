"""Compensation frozen claim."""

from __future__ import annotations

def _seal_compensation_preview(
    _owner, request, inventory, original, snapshot, catalog_raw, bundle, plan_id, current_refs,
    binding_refs, selected_ref, selected_binding_ref, proposed, targets, scope_ids, task_docs, task_raw,
):
    excluded = {row['path'] for row in targets} | set(_owner.adoption.TRIPLET.values())
    authority = [{'path': name, 'schema_version': 'raw.bytes.v1', 'raw_digest': digest}
        for name, digest in sorted(snapshot.files.items()) if digest is not None and name not in excluded]
    frozen = {'producer': 'compensation', 'request': _owner.deepcopy(request), 'allocations': proposed,
        'scope_ids': scope_ids, 'authority_refs': authority, 'targets': targets,
        'compensation': {'relation': _owner.deepcopy(request['compensates']), 'current_catalog_digest': _owner.codec.raw_digest(catalog_raw),
            'current_frame_digest': _owner.codec.canonical_digest(bundle.semantic_frame),
            'old_scope_ids': original['frozen']['scope_ids'], 'current_scope_ids': bundle.selected_scopes,
            'source_plan_ref': selected_ref, 'source_binding_ref': selected_binding_ref,
            'retained_plan_refs': [ref for ref in current_refs if ref['entity_id'] != plan_id],
            'retained_binding_refs': [ref for ref in binding_refs if ref['entity_id'] != plan_id],
            'task_document_digests': task_docs, 'task_raw_digests': task_raw}}
    _owner.validate_relation(frozen, inventory)
    snapshot.verify()
    return snapshot, frozen
