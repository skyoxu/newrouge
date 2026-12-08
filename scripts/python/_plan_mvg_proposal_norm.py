"""Proposal normalization, skeletons, and legacy restricted patch helpers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def normalize_dotnet_selectors(root: Path, proposal: dict[str, Any]) -> int:
    """Repair deterministic selector syntax when the referenced file has one class."""
    changed = 0
    manifest = proposal.get("manifest_candidate") or {}
    test_groups = []
    if isinstance(manifest, dict):
        test_groups.append(manifest.get("tests", []))
    # Capability append proposals carry newly generated tests at the proposal
    # root; normalize those with the same deterministic rule as manifest tests.
    test_groups.append(proposal.get("tests", []))
    seen = set()
    for tests in test_groups:
      for test in tests if isinstance(tests, list) else []:
        marker = id(test)
        if marker in seen:
            continue
        seen.add(marker)
        if not isinstance(test, dict) or test.get("kind") != "dotnet":
            continue
        selector = str(test.get("selector") or "")
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]+", selector):
            continue
        paths = [str(test.get("path") or "")]
        paths.extend(str(value) for value in test.get("test_refs", []) if str(value).strip())
        classes: set[str] = set()
        for path in paths:
            try:
                target = pm.repo_path(root, path)
            except ValueError:
                continue
            if target.is_file():
                classes.update(re.findall(r"\bclass\s+([A-Za-z_][A-Za-z0-9_]*)\b", target.read_text(encoding="utf-8")))
        # dotnet test accepts filter expressions, but the MVG manifest deliberately
        # stores only the declared class name.  Reduce a FullyQualifiedName~Class
        # expression (and the older wildcard form) only when the referenced
        # evidence makes the result deterministic.
        tail = re.search(r"([A-Za-z_][A-Za-z0-9_]*)$", selector)
        tail_name = tail.group(1) if tail else ""
        matching = []
        if tail_name in classes and ("~" in selector or selector != tail_name):
            matching = [tail_name]
        elif "*" in selector:
            pattern = selector.replace("*", "")
            matching = sorted(name for name in classes if name.startswith(pattern))
        elif len(classes) == 1 and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]+", selector):
            matching = sorted(classes)
        if len(matching) != 1:
            continue
        test["selector"] = matching[0]
        changed += 1
    return changed


def normalize_proposal_format(proposal: dict[str, Any]) -> int:
    """Apply only lossless formatting repairs before semantic validation.

    This never invents IDs or routes. It normalizes legacy scalar encodings and
    derives the required-flow ordering from the proposal's own flow list.
    """
    changed = 0
    manifest = proposal.get("manifest_candidate")
    if not isinstance(manifest, dict):
        return changed
    flows = manifest.get("flows")
    if not isinstance(flows, list):
        return changed
    for flow in flows:
        if not isinstance(flow, dict):
            continue
        task_ids = flow.get("task_ids")
        if isinstance(task_ids, list):
            converted = []
            for value in task_ids:
                if isinstance(value, str) and value.isdigit():
                    converted.append(int(value))
                    changed += 1
                else:
                    converted.append(value)
            flow["task_ids"] = converted
        test_ids = flow.get("test_ids")
        if isinstance(test_ids, str) and test_ids.strip():
            flow["test_ids"] = [test_ids.strip()]
            changed += 1
        for handoff in flow.get("handoffs", []) if isinstance(flow.get("handoffs"), list) else []:
            if not isinstance(handoff, dict):
                continue
            for key in ("producer_task", "consumer_task", "owner_task"):
                value = handoff.get(key)
                if isinstance(value, str) and value.isdigit():
                    handoff[key] = int(value)
                    changed += 1
    for test in manifest.get("tests", []) if isinstance(manifest.get("tests"), list) else []:
        if not isinstance(test, dict):
            continue
        value = test.get("min_tests")
        if isinstance(value, str) and value.isdigit():
            test["min_tests"] = int(value)
            changed += 1
    coverage = manifest.get("coverage")
    if isinstance(coverage, dict):
        blockers = coverage.get("blocking_task_ids")
        if isinstance(blockers, list):
            converted_blockers = []
            for value in blockers:
                if isinstance(value, str) and value.isdigit():
                    converted_blockers.append(int(value))
                    changed += 1
                else:
                    converted_blockers.append(value)
            coverage["blocking_task_ids"] = converted_blockers
        required = [str(flow.get("id")) for flow in flows
                    if isinstance(flow, dict) and str(flow.get("id") or "").strip()]
        if coverage.get("required_flow_ids") != required:
            coverage["required_flow_ids"] = required
            changed += 1
    return changed


def _list_field(row: dict[str, Any], key: str) -> list[Any]:
    """Return a task-view list field without treating explicit null as iterable."""
    value = row.get(key)
    return value if isinstance(value, list) else []


def build_coverage_skeleton(semantics: dict[str, Any], task_views: list[dict[str, Any]],
                            allowed_requirement_ids: set[str] | None = None) -> list[dict[str, Any]]:
    """Create non-droppable Requirement rows before semantic flow planning."""
    task_by_requirement: dict[str, tuple[int | None, str | None]] = {}
    for row in task_views:
        try:
            task_id = int(row.get("taskmaster_id"))
        except (TypeError, ValueError):
            continue
        capability_refs = [str(value) for value in pm._list_field(row, "capability_refs") if str(value).strip()]
        requirement_values = (row.get("semantic_refs")
                              if isinstance(row.get("semantic_refs"), list)
                              else pm._list_field(row, "requirement_ids"))
        for requirement_id in requirement_values:
            task_by_requirement.setdefault(str(requirement_id), (task_id, capability_refs[0] if capability_refs else None))
    result = []
    for requirement in semantics.get("requirements", []):
        if (not isinstance(requirement, dict)
                or requirement.get("delivery_relevant", True) is not True
                or requirement.get("status", "active") != "active"):
            continue
        requirement_id = str(requirement.get("requirement_id") or "").strip()
        if allowed_requirement_ids is not None and requirement_id not in allowed_requirement_ids:
            continue
        task_id, capability_ref = task_by_requirement.get(requirement_id, (None, None))
        result.append({"requirement_id": requirement_id, "disposition": "flow",
            "flow_id": None, "capability_ref": capability_ref, "task_id": task_id,
            "rationale": "Pending LLM journey assignment; Requirement retained in coverage ledger."})
    return result


def build_entrypoint_skeleton(task_ids: list[int]) -> list[dict[str, Any]]:
    """Reserve an empty section: task identity cannot establish a runtime API.

    Entrypoints are populated after Capability journeys identify real system
    boundaries. Evidence-only task owners must never acquire invented APIs.
    """
    return []


def correction_prompt(errors: list[str]) -> str:
    return ("Return a JSON patch only, not a replacement proposal. Allowed arrays are: "
            "coverage_additions, flow_updates, handoff_updates, entrypoint_additions. "
            "Do not remove or rewrite valid existing data. Preserve all IDs and Requirement rows. "
            "For selector errors, update the existing manifest test object in-place using the exact C# class "
            "declared by that test's path; the selector must be a class name and never contain *, a method "
            "filter, or a wildcard. Fix only these validator errors:\n- " + "\n- ".join(str(value) for value in errors))


def is_restricted_patch(value: dict[str, Any]) -> bool:
    return (bool(value)
            and set(value).issubset(pm.RESTRICTED_PATCH_KEYS | pm.PATCH_IDENTITY_KEYS)
            and any(key in value for key in pm.RESTRICTED_PATCH_KEYS))


def validate_restricted_patch_identity(value: dict[str, Any], state: dict[str, Any]) -> list[str]:
    errors = []
    if value.get("schema_version") not in (None, pm.PROPOSAL_SCHEMA):
        errors.append("restricted_patch_schema_mismatch")
    if value.get("analysis_identity_sha256") not in (None, state.get("analysis_identity_sha256")):
        errors.append("restricted_patch_analysis_identity_mismatch")
    return errors


def apply_restricted_patch(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Merge only additive/update patch fields while preserving the valid proposal."""
    result = json.loads(json.dumps(base))
    coverage = result.setdefault("coverage_table", [])
    existing_requirements = {str(row.get("requirement_id")) for row in coverage if isinstance(row, dict)}
    coverage.extend(row for row in (patch.get("coverage_additions") or [])
                    if isinstance(row, dict) and str(row.get("requirement_id")) not in existing_requirements)
    manifest = result.setdefault("manifest_candidate", {})
    flows = {str(row.get("id")): row for row in manifest.get("flows", []) if isinstance(row, dict)}
    for update in (patch.get("flow_updates") or []):
        row = flows.get(str(update.get("id")))
        if row:
            row.update({key: value for key, value in update.items() if key != "id"})
    handoffs = {(str(flow.get("id")), str(handoff.get("contract_ref"))): handoff
                for flow in manifest.get("flows", []) if isinstance(flow, dict)
                for handoff in flow.get("handoffs", []) if isinstance(handoff, dict)}
    for update in (patch.get("handoff_updates") or []):
        key = (str(update.get("flow_id")), str(update.get("contract_ref")))
        if key in handoffs:
            handoffs[key].update({key: value for key, value in update.items() if key not in {"flow_id"}})
    existing = {str(row.get("owner_task")) for row in result.setdefault("entrypoints", []) if isinstance(row, dict)}
    result["entrypoints"].extend(row for row in (patch.get("entrypoint_additions") or [])
                                  if str(row.get("owner_task")) not in existing)
    return result

EXPORTS = ('normalize_dotnet_selectors', 'normalize_proposal_format', '_list_field', 'build_coverage_skeleton', 'build_entrypoint_skeleton', 'correction_prompt', 'is_restricted_patch', 'validate_restricted_patch_identity', 'apply_restricted_patch',)
