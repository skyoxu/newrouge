"""Construct and replace existing task master and task view records."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _merge_refs(m, values: list[Any]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in values:
        value = str(item).strip()
        if value and value not in seen:
            seen.add(value)
            out.append(value)
    return out


def _acceptance(m, candidate: dict[str, Any], test_refs: list[str]) -> list[str]:
    refs = " ".join(test_refs) if test_refs else "docs/gdd/ui-gdd-flow.md"
    screen_group = str(candidate.get("screen_group") or "Chapter 7 UI slice")
    ui_entry = str(candidate.get("ui_entry") or "UI surface")
    player_action = str(candidate.get("player_action") or "the player action").strip()
    system_response = str(candidate.get("system_response") or "the expected system response").strip()
    empty_state = str(candidate.get("empty_state") or "the documented empty state").strip()
    failure_state = str(candidate.get("failure_state") or "the documented failure state").strip()
    completion_result = str(candidate.get("completion_result") or "the documented completion result").strip()
    artifact_targets = m._merge_refs(list(candidate.get("validation_artifact_targets") or []))
    requirement_ids = m._merge_refs(list(candidate.get("requirement_ids") or []))
    scope_ids = [int(item) for item in candidate.get("scope_task_ids") or [] if isinstance(item, int)]
    scope_refs = str(candidate.get("scope_task_refs") or ", ".join(f"T{item:02d}" for item in scope_ids)).strip()
    has_xunit = any(ref.startswith("Game.Core.Tests/") for ref in test_refs)
    has_gdunit = any(ref.startswith("Tests.Godot/") for ref in test_refs)
    framework_clause = "applicable GdUnit and xUnit evidence"
    if has_xunit and has_gdunit:
        framework_clause = "both referenced GdUnit and xUnit suites"
    elif has_xunit:
        framework_clause = "the referenced xUnit suite and an explicit GdUnit N/A record when no GdUnit case applies"
    elif has_gdunit:
        framework_clause = "the referenced GdUnit suite and an explicit xUnit N/A record when no xUnit case applies"
    artifact_clause = (
        f" and must produce validation evidence at {', '.join(artifact_targets)}"
        if artifact_targets
        else ""
    )
    acceptance = [
        f"{screen_group} is implemented as a concrete Chapter 7 UI wiring slice using {ui_entry}, and the player action is visible end-to-end: {player_action}. Refs: {refs}",
        f"{screen_group} selects or creates the suggested standalone surfaces from docs/gdd/ui-gdd-flow.candidates.json before implementation is accepted. Refs: {refs}",
        f"{screen_group} renders the candidate system response from runtime events: {system_response}. Refs: {refs}",
        f"{screen_group} exposes the candidate empty-state rules without relying on logs-only evidence: {empty_state}. Refs: {refs}",
        f"{screen_group} exposes the candidate failure-state rules without relying on logs-only evidence: {failure_state}. Refs: {refs}",
        f"{screen_group} satisfies the completion result, keeps deterministic domain state behind existing contracts, adds no unrelated gameplay behavior{artifact_clause}: {completion_result}. Refs: {refs}",
    ]
    failure_lower = failure_state.lower()
    if "paused or stopped" in failure_lower and "state remains unchanged" not in failure_lower:
        acceptance.append(
            f"{screen_group} must assert that when _Process/_PhysicsProcess updates are paused or stopped, cycle progression does not advance and runtime phase/timer state remains unchanged. Refs: {refs}"
        )
    if requirement_ids:
        acceptance.append(
            f"{screen_group} acceptance must explicitly map every listed Requirement ID ({', '.join(requirement_ids)}) to concrete behavior, test evidence, or artifact evidence; missing any Requirement ID mapping fails acceptance. Refs: {refs}"
        )
    if scope_refs:
        acceptance.append(
            f"{screen_group} acceptance must explicitly map implementation and verification evidence to each scope item ({scope_refs}); missing any scope mapping fails acceptance, and out-of-scope gameplay changes do not count toward completion. Refs: {refs}"
        )
    acceptance.append(
        f"{screen_group} validation must include {framework_clause}, and Chapter 7 artifact evidence must record auditable pass/fail outcomes for each framework; when one framework has no applicable case, acceptance must explicitly record that framework as N/A with rationale instead of omitting it. Refs: {refs}"
    )
    return acceptance


def _master_task(
    m,
    task_id: int,
    candidate: dict[str, Any],
    *,
    ui_candidates_path: Path,
    overlay_index: str,
    profile: dict[str, Any],
) -> dict[str, Any]:
    screen_group = str(candidate.get("screen_group") or f"Chapter 7 Slice {task_id}")
    bucket = str(candidate.get("bucket") or "ui")
    test_refs = m._merge_refs(list(candidate.get("test_refs") or []))
    requirement_ids = m._merge_refs(list(candidate.get("requirement_ids") or []))
    artifact_targets = m._merge_refs(list(candidate.get("validation_artifact_targets") or []))
    standalone_surfaces = m._merge_refs(list(candidate.get("suggested_standalone_surfaces") or []))
    scope_ids = [int(item) for item in candidate.get("scope_task_ids") or [] if isinstance(item, int)]
    contract_boundary = str(candidate.get("contract_boundary") or "keeps deterministic domain state behind existing contracts, adds no unrelated gameplay behavior").strip()
    priority = m.priority_for_bucket(profile, bucket)
    details = "\n".join(
        [
            f"Chapter7 Candidate: {screen_group}",
            f"Source: {m._normalize_rel_path(ui_candidates_path)}",
            f"Scope: {candidate.get('scope_task_refs') or ', '.join(f'T{item:02d}' for item in scope_ids)}",
            f"UI entry: {candidate.get('ui_entry') or 'TBD'}",
            f"Candidate type: {candidate.get('candidate_type') or 'task-shaped UI wiring spec'}",
            f"Suggested standalone surfaces: {', '.join(standalone_surfaces) if standalone_surfaces else 'n/a'}",
            f"Player action: {candidate.get('player_action') or 'TBD'}",
            f"System response: {candidate.get('system_response') or 'TBD'}",
            f"Empty state: {candidate.get('empty_state') or 'TBD'}",
            f"Failure state: {candidate.get('failure_state') or 'TBD'}",
            f"Completion result: {candidate.get('completion_result') or 'TBD'}",
            f"Contract boundary: {contract_boundary}",
            f"Requirement IDs: {', '.join(requirement_ids) if requirement_ids else 'n/a'}",
            f"Validation artifact targets: {', '.join(artifact_targets) if artifact_targets else 'n/a'}",
        ]
    )
    return {
        "id": task_id,
        "title": f"Wire UI: {screen_group}",
        "description": f"Create the Chapter 7 UI wiring slice for {screen_group} from docs/gdd/ui-gdd-flow.candidates.json.",
        "details": details,
        "testStrategy": "Validate the UI slice with the referenced GdUnit/xUnit tests and Chapter 7 artifact evidence.",
        "priority": priority,
        "dependencies": scope_ids,
        "status": "pending",
        "subtasks": [],
        "overlay": overlay_index,
        "adrRefs": [],
        "archRefs": [],
    }


def _view_task(
    m,
    *,
    prefix: str,
    task_id: int,
    candidate: dict[str, Any],
    owner: str,
    story_id: str,
    source_label: str,
    repo_label: str,
    overlay_refs: list[str],
    ui_candidates_path: Path,
    profile: dict[str, Any],
) -> dict[str, Any]:
    screen_group = str(candidate.get("screen_group") or f"Chapter 7 Slice {task_id}")
    bucket = str(candidate.get("bucket") or "ui")
    test_refs = m._merge_refs(list(candidate.get("test_refs") or []))
    contract_refs = m._merge_refs(list(candidate.get("contract_refs") or []))
    scope_ids = [int(item) for item in candidate.get("scope_task_ids") or [] if isinstance(item, int)]
    depends_on = [m.view_id_for_prefix(profile, prefix, item) for item in scope_ids]
    priority = m.view_priority_for_bucket(profile, bucket)
    creation = m.task_creation_config(profile)
    return {
        "id": m.view_id_for_prefix(profile, prefix, task_id),
        "story_id": story_id,
        "owner": owner,
        "depends_on": depends_on,
        "taskmaster_exported": prefix == "GM",
        "taskmaster_id": task_id,
        "title": f"Wire UI: {screen_group}",
        "description": f"Create the Chapter 7 UI wiring slice for {screen_group} from docs/gdd/ui-gdd-flow.candidates.json.",
        "status": "pending",
        "priority": priority,
        "layer": m.layer_for_bucket(profile, bucket),
        "adr_refs": list(creation.get("adr_refs") or []),
        "chapter_refs": list(creation.get("chapter_refs") or []),
        "overlay_refs": overlay_refs,
        "labels": [source_label, repo_label, *(list(creation.get("base_labels") or [])), bucket],
        "test_refs": test_refs,
        "acceptance": m._acceptance(candidate, test_refs),
        "contractRefs": contract_refs,
        "ui_wiring_candidate": {
            "source": m._normalize_rel_path(ui_candidates_path),
            "screen_group": screen_group,
            "scope_task_ids": scope_ids,
            "ui_entry": candidate.get("ui_entry") or "",
        },
    }


def _replace_task_by_id(m, tasks: list[dict[str, Any]], task_id: int, replacement: dict[str, Any]) -> bool:
    for index, item in enumerate(tasks):
        if isinstance(item, dict) and item.get("id") == task_id:
            current_status = item.get("status")
            if current_status:
                replacement["status"] = current_status
            tasks[index] = replacement
            return True
    return False


def _replace_view_task_by_taskmaster_id(m, tasks: list[dict[str, Any]], task_id: int, replacement: dict[str, Any]) -> bool:
    for index, item in enumerate(tasks):
        if isinstance(item, dict) and item.get("taskmaster_id") == task_id:
            current_status = item.get("status")
            if current_status:
                replacement["status"] = current_status
            tasks[index] = replacement
            return True
    return False
