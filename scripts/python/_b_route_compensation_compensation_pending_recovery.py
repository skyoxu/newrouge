"""Compensation pending recovery."""

from __future__ import annotations

from _b_route_compensation_compensation_recovery_ancestry import _admit_pending_compensation_ancestors
from _b_route_compensation_compensation_recovery_bundle import _verify_pending_compensation_reviewed_bundle


def authorize_pending_claims(_owner, root, operation_id, frozen, *, pending_operations):
    """Scoped recovery permission, never a terminal or inventory rewrite.

    An exact owned after-image can temporarily make the old catalog unreadable.
    Only this reviewed operation's intact before-view and real publication chain
    can retain its published ancestor/resolved claims while it finishes.
    """
    original, subject, inventory = _owner._authorized_claim(root, operation_id, frozen)
    allowed = {original['operation_id']}
    if all(type(row) is dict and row.get('operation_id') in (operation_id, original['operation_id'])
           for row in pending_operations):
        return frozenset(allowed)
    import _b_route_commit as commit
    current = next((row for row in inventory if row['operation_id'] == operation_id), None)
    if current is None:
        return frozenset(allowed)
    _owner.require(current['frozen'] == frozen, 'same persisted reviewed recovery owner', operation_id,
            _owner.codec.ReasonCode.INPUT_STALE)
    intent = commit.validate_local(root, current)
    if intent is None:
        return frozenset(allowed)
    # Read-only, under complete business scopes and outside metadata/WRITER.
    # Unknown owned bytes, source drift and unrelated catalog changes still fail.
    catalog_raw = _verify_pending_compensation_reviewed_bundle(
        _owner, subject, root, operation_id, frozen, current, intent, commit,
    )
    return _admit_pending_compensation_ancestors(
        _owner, original, inventory, root, frozen, allowed, commit, catalog_raw,
    )
