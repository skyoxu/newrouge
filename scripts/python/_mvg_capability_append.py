"""Durable Capability-local MVG admission without a final model veto."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from _mvg_capability_append_engine import AppendCallbacks, CapabilityAppendRun
from _plan_mvg_runtime import _LiveModuleProxy
from _planning_skill_common import atomic_json, canonical_sha, load_json
from _mvg_requirement_routes import FIELD, memberships, pair_errors
from _mvg_requirement_accounting import (VERIFICATION, EVIDENCE, verification_rows, evidence_rows,
    key_errors, string_list, manifest_key_errors)

_M = _LiveModuleProxy()
_M.bind(globals())

PROOF_SCHEMA = "newrouge.mvg-capability-admission.v1"


class AppendBudgetExhausted(RuntimeError):
    """The complete candidate lineage exhausted its model-call budget."""


class RunBudgetExhausted(ValueError):
    """A frozen run budget ended; this is never a candidate finding."""


class SlicePauseRequested(RuntimeError):
    """Coordinator-requested clean inter-dispatch pause between bounded slices."""


def issue_key(issue: dict[str, Any]) -> str:
    return str(issue.get("code", "invalid")) + "@" + str(issue.get("path", ""))


def preservation_errors(base: dict[str, Any], revised: dict[str, Any]) -> list[dict[str, str]]:
    """Protect accepted coverage, tests and boundaries; allow shared-flow extension."""
    errors = []
    base_shape, revised_shape = key_errors(base) + manifest_key_errors(base), key_errors(revised) + manifest_key_errors(revised)
    if base_shape or revised_shape:
        return [{'code': code, 'path': 'requirement_accounting'} for code in base_shape + revised_shape]
    for family, prior, current in ((VERIFICATION, verification_rows(base), verification_rows(revised)),
                                   (EVIDENCE, evidence_rows(base), evidence_rows(revised))):
        for row in prior if isinstance(prior, list) else []:
            retained = isinstance(current, list) and row in current
            if family == VERIFICATION and isinstance(current, list):
                retained = string_list(row.get('evidence_ids', [])) and any(isinstance(new, dict)
                    and string_list(new.get('evidence_ids', []))
                    and all(new.get(key) == value for key, value in row.items() if key != 'evidence_ids')
                    and set(row.get('evidence_ids', [])) <= set(new.get('evidence_ids', [])) for new in current)
            if not retained:
                errors.append({'code': 'append_accepted_' + family + '_changed', 'path': family})
    current_routes = memberships(revised)
    if not isinstance(current_routes, list):
        current_routes = []
    for row in memberships(base):
        if row not in current_routes:
            errors.append({"code": "append_accepted_requirement_route_changed",
                           "path": f"{FIELD}:{row.get('requirement_id')}:{row.get('flow_id')}"})
    for family in ("coverage_table", "tests", "entrypoints"):
        rows = revised.get(family, [])
        for row in base.get(family, []):
            retained = row in rows
            if family == "entrypoints" and not retained:
                matching = next((new for new in rows if all(new.get(field) == row.get(field)
                    for field in ("owner_task", "path", "symbol"))), None)
                retained = matching is not None and all(
                    (isinstance(matching.get(field), list) and all(item in matching[field] for item in value))
                    if isinstance(value, list) else matching.get(field) == value
                    for field, value in row.items())
            if not retained:
                errors.append({"code": f"append_accepted_{family}_changed", "path": family})
    flows = {str(row.get("id")): row for row in revised.get("manifest_candidate", {}).get("flows", [])}
    for prior in base.get("manifest_candidate", {}).get("flows", []):
        row = flows.get(str(prior.get("id")))
        if row is None:
            errors.append({"code": "append_accepted_flow_removed", "path": str(prior.get("id"))})
            continue
        for key, value in prior.items():
            if isinstance(value, list):
                retained = isinstance(row.get(key), list) and all(item in row[key] for item in value)
                if key == "handoffs" and isinstance(row.get(key), list):
                    retained = all(any(all(
                        (isinstance(new.get(field), list) and all(test in new[field] for test in original))
                        if field == "test_ids" and isinstance(original, list) else new.get(field) == original
                        for field, original in handoff.items()) for new in row[key]) for handoff in value)
            else:
                retained = row.get(key) == value
            if not retained:
                errors.append({"code": "append_accepted_flow_weakened:" + key,
                               "path": str(prior.get("id"))})
    return errors


def merge_append(base: dict[str, Any], delta: dict[str, Any], scope: dict[str, Any] | None = None) -> dict[str, Any]:
    from plan_mvg import bind_planned_verification, merge_planning_segments
    errors = key_errors(base) + key_errors(delta) + manifest_key_errors(base)
    for key in ('flows', 'tests', 'entrypoints'):
        if key in delta and (not isinstance(delta[key], list) or any(not isinstance(row, dict) for row in delta[key])):
            errors.append('append_' + key + '_invalid')
    if errors:
        raise ValueError(';'.join(errors))
    if VERIFICATION in delta or EVIDENCE in delta:
        errors = key_errors(delta)
        if errors:
            raise ValueError(';'.join(errors))
        existing = {row.get('requirement_id') for row in verification_rows(base) if isinstance(row, dict)}
        for row in delta.get(VERIFICATION, []):
            rid = row.get('requirement_id') if isinstance(row, dict) else None
            if rid in existing or (scope and rid not in scope['new_requirement_ids']):
                errors.append('append_requirement_verification_outside_new_scope:' + str(rid))
        prior_evidence = {(row['requirement_id'], row['evidence_id']) for row in evidence_rows(base)}
        errors.extend('append_requirement_evidence_already_accepted:' + row['requirement_id'] + ':' + row['evidence_id']
                      for row in delta.get(EVIDENCE, []) if (row['requirement_id'], row['evidence_id']) in prior_evidence)
        if errors:
            raise ValueError(';'.join(errors))
    if FIELD in delta:
        errors = pair_errors(delta[FIELD])
        existing = {row.get("requirement_id") for row in base.get("coverage_table", []) if isinstance(row, dict)}
        errors += ["append_coverage_requirement_already_accepted:" + str(row.get("requirement_id"))
                   for row in delta.get("coverage_table", []) if isinstance(row, dict)
                   and row.get("requirement_id") in existing]
        if errors:
            raise ValueError(";".join(errors))
    result = merge_planning_segments(base, [delta])
    result["gaps"] = deepcopy(delta.get("gaps", []))
    result["notes"] = list(dict.fromkeys(base.get("notes", []) + delta.get("notes", [])))
    result["manifest_candidate"]["tests"] = deepcopy(result.get("tests", []))
    planned = [test for test in delta.get("tests", []) if str(test.get("id", "")).startswith("verify-")]
    if planned:
        binding = {"manifest_candidate": result["manifest_candidate"], "tests": planned}
        bind_planned_verification(binding, base.get("manifest_candidate", {}))
    if scope and "task_statuses" in scope:
        from _mvg_manifest import _dedicated_integration_owner_task_ids
        manifest = result["manifest_candidate"]
        flows = manifest.get("flows", [])
        excluded = _dedicated_integration_owner_task_ids(flows)
        blockers = sorted({tid for flow in flows for tid in flow.get("task_ids", [])
                           if tid not in excluded and scope["task_statuses"].get(str(tid), "") != "done"})
        manifest.setdefault("coverage", {})["blocking_task_ids"] = blockers
    return result


def run_capability_append(workspace: Path, *, scopes: list[dict[str, Any]], seed: dict[str, Any],
                          identity: str, propose: Any, machine: Any, semantic: Any,
                          final_machine: Any, invocation_limit: int = 64,
                          before_call: Any = None, checkpoint: Any = None,
                          repair_check: Any = None, merge: Any = None, preserve: Any = None,
                          replacement: Any = None, fail_execution_closed: bool = False,
                          resume_propose_attempt: Any = None, repairability: Any = None,
                          machine_repair_check: Any = None, prepare_repair_origin: Any = None) -> dict[str, Any]:
    """Admit each slice; retry one issue three times, then restart that slice."""
    callbacks = AppendCallbacks(
        propose=propose, machine=machine, semantic=semantic, final_machine=final_machine,
        before_call=before_call, checkpoint=checkpoint, repair_check=repair_check,
        merge=merge or merge_append, preserve=preserve or preservation_errors,
        replacement=replacement, resume_propose_attempt=resume_propose_attempt,
        repairability=repairability, machine_repair_check=machine_repair_check,
        prepare_repair_origin=prepare_repair_origin,
    )
    return CapabilityAppendRun(
        _M, workspace, scopes=scopes, seed=seed, identity=identity, callbacks=callbacks,
        invocation_limit=invocation_limit, fail_execution_closed=fail_execution_closed,
    ).run()
