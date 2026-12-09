"""Validate change authority, source review, impact and regression plans."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_change_plan(m, root: Path, payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if payload.get("schema_version") != m.CHANGE_PLAN_SCHEMA:
        errors.append("invalid_schema")
    source_identity = payload.get("source_identity")
    if not isinstance(source_identity, dict) or not str(source_identity.get("source_revision") or "").strip():
        errors.append("missing_source_identity")
    manifest_path = root / "logs/ci/task-generation/source-manifest.v1.json"
    if manifest_path.is_file() and isinstance(source_identity, dict):
        manifest = m._load(manifest_path)
        if source_identity.get("source_revision") != manifest.get("source_revision"):
            errors.append("stale_source_identity")
    rows = payload.get("changes")
    if not isinstance(rows, list) or not rows:
        errors.append("missing_changes")
        return errors
    mapped_requirements = {
        str(value) for change in rows if isinstance(change, dict)
        for value in (change.get("requirement_ids") or [])
    }
    task_index = m._task_index(root)
    known_tasks = set(task_index)
    task_rows = m._task_rows(root)
    active_requirements = m._active_requirements(root)
    requirements_by_block = m._requirements_by_block(root)
    baseline_ref = str(payload.get("baseline_manifest") or "")
    baseline_path = (root / baseline_ref).resolve() if baseline_ref else None
    baseline_root = (root / "docs/testing/mvg").resolve()
    if baseline_path is not None and (not baseline_path.is_file() or baseline_path.parent != baseline_root):
        errors.append("invalid_baseline_manifest")
        baseline_path = None
    if baseline_path is None and any(baseline_root.glob("*.json")):
        errors.append("missing_baseline_manifest")

    _validate_source_reviews(m, root, payload, active_requirements, requirements_by_block, mapped_requirements, errors)
    _validate_changes(m, rows, task_index, known_tasks, task_rows, active_requirements, baseline_path, errors)
    return errors


def _validate_source_reviews(m, root, payload, active_requirements, requirements_by_block, mapped_requirements, errors):
    ledger_path = root / "logs/ci/task-generation/source-blocks.v1.json"
    if ledger_path.is_file():
        ledger = m._load(ledger_path)
        expected_blocks = set((ledger.get("delta") or {}).get("added", [])) | set((ledger.get("delta") or {}).get("changed", []))
        blocks = {str(block.get("block_id")): block for block in ledger.get("blocks", []) if isinstance(block, dict)}
        reviews = payload.get("source_block_reviews")
        reviewed_ids: set[str] = set()
        if expected_blocks and not isinstance(reviews, list):
            errors.append("missing_source_block_reviews")
        for review in reviews if isinstance(reviews, list) else []:
            if not isinstance(review, dict):
                errors.append("invalid_source_block_review")
                continue
            block_id = str(review.get("block_id") or "")
            if block_id in reviewed_ids or block_id not in expected_blocks:
                errors.append(f"invalid_source_block_review:{block_id}")
                continue
            reviewed_ids.add(block_id)
            if review.get("content_hash") != (blocks.get(block_id) or {}).get("content_hash"):
                errors.append(f"stale_source_block_review:{block_id}")
            disposition = review.get("disposition")
            if disposition not in {"requirement", "context"} or not str(review.get("reason") or "").strip():
                errors.append(f"unresolved_source_block_review:{block_id}")
            declared = set(map(str, review.get("requirement_ids") or []))
            grounded = requirements_by_block.get(block_id, set()) & active_requirements
            if disposition == "requirement" and (not declared or not declared <= grounded):
                errors.append(f"unmapped_source_block_review:{block_id}")
            if disposition == "requirement" and declared - mapped_requirements:
                errors.append(f"unassigned_source_block_requirements:{block_id}")
            if disposition == "context" and grounded:
                errors.append(f"source_block_review_conflicts_with_requirements:{block_id}")
            if disposition == "context" and (blocks.get(block_id) or {}).get("requirement_like_hint"):
                if not str(review.get("non_delivery_rationale") or "").strip():
                    errors.append(f"requirement_like_context_needs_review:{block_id}")
        if expected_blocks - reviewed_ids:
            errors.append("unreviewed_source_blocks:" + ",".join(sorted(expected_blocks - reviewed_ids)))



def _validate_changes(m, rows, task_index, known_tasks, task_rows, active_requirements, baseline_path, errors):
    seen: set[str] = set()

    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"change_{index}:not_object")
            continue
        change_id, action, target, owner = _validate_change_identity(
            m, row, index, seen, task_index, known_tasks, active_requirements, errors,
        )
        impact = row.get("impact")
        impacted = _validate_impact(m, impact, action, change_id, target, owner, task_index, task_rows, errors)
        _validate_verification(m, row, action, change_id, impact, impacted, baseline_path, task_index, errors)


def _validate_change_identity(m, row, index, seen, task_index, known_tasks, active_requirements, errors):
    change_id = str(row.get("change_id") or "").strip()
    if not change_id or change_id in seen:
        errors.append(f"change_{index}:invalid_change_id")
    seen.add(change_id)
    action = str(row.get("action") or "").strip().lower()
    if action not in m.ACTIONS:
        errors.append(f"{change_id or index}:invalid_action")
    reason = str(row.get("reason") or "").strip()
    if not reason:
        errors.append(f"{change_id or index}:missing_reason")
    target = str(row.get("target_task_id") or "").strip()
    owner = str(row.get("owner_task_id") or "").strip()
    if action == "new":
        if not target:
            errors.append(f"{change_id}:new_missing_target_task")
    elif action != "unresolved" and target and target not in known_tasks:
        errors.append(f"{change_id}:unknown_target_task:{target}")
    if action in {"extend", "replace", "retire"} and not owner:
        errors.append(f"{change_id}:missing_owner_task")
    if owner and owner not in known_tasks and owner != target:
        errors.append(f"{change_id}:unknown_owner_task:{owner}")
    target_status = str((task_index.get(target) or {}).get("status") or "").strip().lower()
    if action in {"extend", "replace"} and target_status == "done":
        if m._canonical_task_id(task_index, owner) == m._canonical_task_id(task_index, target) and row.get("reopen_task") is not True:
            errors.append(f"{change_id}:done_target_requires_change_owner_or_explicit_reopen")
    requirement_ids = [str(value) for value in row.get("requirement_ids", []) if str(value).strip()]
    if active_requirements:
        stale = sorted(set(requirement_ids) - active_requirements)
        if stale:
            errors.append(f"{change_id}:inactive_requirement:{','.join(stale)}")
    return change_id, action, target, owner



def _validate_impact(m, impact, action, change_id, target, owner, task_index, task_rows, errors):
    if not isinstance(impact, dict):
        errors.append(f"{change_id}:missing_impact")
    else:
        impacted = {m._canonical_task_id(task_index, value) for value in impact.get("tasks", [])} if isinstance(impact.get("tasks"), list) else set()
        expected_tasks = {m._canonical_task_id(task_index, value) for value in (target, owner) if value}
        missing_tasks = sorted(expected_tasks - impacted)
        if missing_tasks and action != "unresolved":
            errors.append(f"{change_id}:impact_missing_tasks:{','.join(missing_tasks)}")
        old_contracts = {
            ref for task in task_rows if target and target in {str(task.get("id")), str(task.get("taskmaster_id"))}
            for ref in (task.get("contractRefs") or [])
        }
        owner_contracts = {
            ref for task in task_rows if owner and owner in {str(task.get("id")), str(task.get("taskmaster_id"))}
            for ref in (task.get("contractRefs") or [])
        }
        shared_contracts = old_contracts & owner_contracts if target != owner else set()
        declared_contracts = set(impact.get("contracts") or []) if isinstance(impact.get("contracts"), list) else set()
        missing_contracts = sorted(shared_contracts - declared_contracts)
        if missing_contracts:
            errors.append(f"{change_id}:impact_missing_shared_contracts:{','.join(missing_contracts)}")
        affected_contracts = declared_contracts | shared_contracts
        consumers = {
            m._canonical_task_id(task_index, task.get("id"))
            for task in task_rows
            if set(task.get("contractRefs") or []) & affected_contracts
        }
        missing_consumers = sorted(consumers - impacted)
        if missing_consumers:
            errors.append(f"{change_id}:impact_missing_contract_consumers:{','.join(missing_consumers)}")
        return impacted
    return set()



def _validate_verification(m, row, action, change_id, impact, impacted, baseline_path, task_index, errors):
    verification = row.get("verification")
    if not isinstance(verification, dict):
        errors.append(f"{change_id}:missing_verification")
    elif action != "unresolved":
        has_evidence_plan = any(
            isinstance(verification.get(key), list) and verification.get(key)
            for key in ("required_regressions", "planned_tests", "manual_obligations")
        )
        if not has_evidence_plan:
            errors.append(f"{change_id}:missing_verification_plan")
        if isinstance(impact, dict) and action != "unresolved":
            required_tests = m._required_old_regressions(baseline_path, impacted, task_index)
            actual_tests = set(map(str, verification.get("required_regressions") or []))
            missing_tests = sorted(required_tests - actual_tests)
            if missing_tests:
                errors.append(f"{change_id}:missing_old_regressions:{','.join(missing_tests)}")
    if action == "unresolved" and not str(row.get("blocked_reason") or "").strip():
        errors.append(f"{change_id}:unresolved_without_block_reason")
