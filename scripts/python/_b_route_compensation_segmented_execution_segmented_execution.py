"""Segmented execution."""

from __future__ import annotations

from _b_route_compensation_segmented_execution_segmented_dispatch_loop import _execute_persisted_segmented_plan


def execute(_owner, root, operation_id, *, publication_only, derived, model_request_budget):
    """CLI quota is an operator ceiling, never proof of external paid authority."""
    subject=_owner.qualified.read_subject(root,operation_id)
    derived=_owner.qualified.model_packet(root,subject) if derived is None else derived
    home,plan,packet=_owner._saved(root,subject,work=derived.work,packet=derived.packet)
    _owner.verify_current_plan(root,derived)
    with _owner.coordinator_lock(_owner.review.path(root,home)):
        prefix=[];dispatch_attempts=0
        return _execute_persisted_segmented_plan(
            _owner, subject, root, operation_id, derived, home, plan, packet, prefix, dispatch_attempts,
            publication_only, model_request_budget,
        )
