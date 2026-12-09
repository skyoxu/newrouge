"""Exit unmet conditions."""

from __future__ import annotations

from typing import Any


def _describe_exit_task_and_authority_blockers(
    _owner, authority_missing_or_corrupt, active_pending_ops, unresolved_legacy_journals, frozen_inv,
    governed_migrated_to_b, completed_with_proven_exit_closure, active_a_blocking_exit,
    unknown_or_unproven,
):
    active_a_count = len(active_a_blocking_exit)
    unknown_count = len(unknown_or_unproven)
    migrated_count = len(governed_migrated_to_b)
    closure_count = len(completed_with_proven_exit_closure)
    pending_count = len(active_pending_ops) + len(unresolved_legacy_journals)

    unmet_conditions: list[dict[str, _owner.Any]] = []
    if authority_missing_or_corrupt:
        unmet_conditions.append({
            "condition": "authoritative_records_valid_and_consistent",
            "owning_scope": "policy:default",
            "next_governance_entrypoint": "b-route-a-exit-gate",
            "reason_code": _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value,
        })
    if not frozen_inv["valid"]:
        unmet_conditions.append({
            "condition": "frozen_a_refs_snapshot_valid",
            "owning_scope": "policy:default",
            "next_governance_entrypoint": "b-route-sources",
            "reason_code": _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value,
        })
    if active_a_count > 0:
        unmet_conditions.append({
            "condition": "zero_active_a_blocking_exit",
            "count": active_a_count,
            "owning_task_ids": [r["task_id"] for r in active_a_blocking_exit],
            "next_governance_entrypoint": "b-route-task-compile",
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
        })
    if unknown_count > 0:
        unmet_conditions.append({
            "condition": "zero_unknown_or_unproven_legacy_tasks",
            "count": unknown_count,
            "owning_task_ids": [r["task_id"] for r in unknown_or_unproven],
            "next_governance_entrypoint": "b-route-sources",
            "reason_code": _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value,
        })
    unresolved_legacy_journal_ids = [
        str(lr.get("run_id") or lr.get("journal_path"))
        for lr in unresolved_legacy_journals
    ]
    return active_a_count, unknown_count, migrated_count, closure_count, pending_count, unmet_conditions, unresolved_legacy_journal_ids


def _describe_exit_operational_blockers(
    _owner, pending_state_unknown, active_pending_ops, default_b_enabled, recovery_check,
    consumer_alignment_summary, consumer_alignment_ok, pending_count, unmet_conditions,
    unresolved_legacy_journal_ids,
):
    if pending_count > 0 or pending_state_unknown:
        unmet_conditions.append({
            "condition": "zero_unresolved_pending_operations",
            "count": pending_count,
            "pending_operation_ids": [op["operation_id"] for op in active_pending_ops],
            "unresolved_legacy_journal_ids": unresolved_legacy_journal_ids,
            "next_governance_entrypoint": "b-route-adoption",
            "reason_code": _owner.codec.ReasonCode.PENDING.value if not pending_state_unknown else _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value,
        })
    if not default_b_enabled:
        unmet_conditions.append({
            "condition": "default_b_enabled_from_story_5_8",
            "owning_scope": "policy:default",
            "next_governance_entrypoint": "b-route-default-switch",
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
        })
    if not recovery_check["ok"]:
        unmet_conditions.append({
            "condition": "recovery_and_migration_counterexample_proofs_valid",
            "issues": recovery_check["issues"],
            "next_governance_entrypoint": "b-route-e2e-matrix",
            "reason_code": _owner.codec.ReasonCode.IDENTITY_UNPROVABLE.value,
        })
    if consumer_alignment_summary["checked"] and not consumer_alignment_ok:
        unmet_conditions.append({
            "condition": "story_4_9_consumer_and_doc_alignment_ok",
            "owning_scope": "policy:default",
            "next_governance_entrypoint": "b-route-consumer-alignment",
            "reason_code": _owner.codec.ReasonCode.CONFLICT.value,
        })
