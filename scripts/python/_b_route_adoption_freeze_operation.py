"""Adoption freeze operation."""

from __future__ import annotations

import _b_route_adoption_adoption_scope_projection as _adoption_scope_projection
import _b_route_adoption_adoption_target_payloads as _adoption_target_payloads


def build_frozen(_owner, snapshot, request, allocations):
    import _b_route_records as records
    from _b_route_adoption_projection import project_content
    from _b_route_operation_scope import resource_scopes
    expected_content = project_content(snapshot.handoff['proposal']['content'], allocations)
    templates, indexed_targets, plan_targets = _adoption_target_payloads._materialize_adopted_target_payloads(_owner,
        snapshot, request, allocations, expected_content, records,
    )
    targets = [indexed_targets[index] for index in range(len(templates))]
    seen_target_paths = set()
    for row in targets:
        folded = row['path'].casefold()
        _owner.require(folded not in seen_target_paths, 'distinct target paths', row['path'], _owner.codec.ReasonCode.CONFLICT)
        seen_target_paths.add(folded)
    _owner.require(plan_targets == 1, 'one exact adopted plan projection', plan_targets)
    _owner.validate_binding_targets(allocations, targets)
    if 'origin_profile' in request['material']:
        from _b_route_qualified_origin import check_bootstrap_targets
        check_bootstrap_targets(targets, allocations)
    scopes, authority = _adoption_scope_projection._resolve_adoption_resource_scopes(_owner,
        snapshot, request, allocations, expected_content, targets, resource_scopes,
    )
    return {'request': request, 'allocations': allocations, 'scope_ids': scopes,
            'authority_refs': authority, 'targets': targets}
