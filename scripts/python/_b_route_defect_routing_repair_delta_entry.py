"""Defect routing repair delta entry."""

from __future__ import annotations

from _b_route_defect_routing_repair_delta_state import RepairDeltaEvaluation
from pathlib import Path
from typing import Any
import _b_route_defect_routing_repair_candidate_create as _repair_candidate_create
import _b_route_defect_routing_repair_candidate_existing as _repair_candidate_existing
import _b_route_defect_routing_repair_delta_binding_inventory as _repair_delta_binding_inventory


def _load_repair_delta_task_authority(_owner, state):
    state.triplet_info = _owner._load_triplet_for_task(state.root_path, state.tid)
    master_tasks = (
        ((state.triplet_info["master_doc"] or {}).get("master") or {}).get("tasks") or []
        if isinstance(state.triplet_info.get("master_doc"), dict)
        else []
    )
    state.master_by_id: dict[int, dict[str, Any]] = {}
    for row in master_tasks:
        if isinstance(row, dict) and row.get("id") is not None:
            try:
                state.master_by_id[int(row["id"])] = row
            except (TypeError, ValueError):
                continue

    if state.obligations is None:
        state.obligations = _owner._collect_bound_obligations(state.root_path, state.tid, state.triplet_info, state.gate_res)

    state.known_flows = set(state.obligations.get("applicable_flow_ids") or [])


def _read_reviewed_repair_deltas(_owner, state):
    raw_deltas = state.delta_intents.get("deltas")
    if raw_deltas is None:
        raw_deltas = state.delta_intents.get("operations")
    if raw_deltas is None:
        raw_deltas = state.delta_intents.get("changes")
    state.deltas = list(raw_deltas or [])
    if not state.deltas:
        state.diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=state.entity_id,
                expected="nonempty deltas/operations/changes list in repair delta intents",
                actual={"deltas": []},
            )
        )

    state.synonymous_duplicates: list[dict[str, Any]] = []
    state.accepted_deltas: list[dict[str, Any]] = []
    state.affected_task_ids: set[int] = {state.tid}
    state.affected_flow_ids: set[str] = set()
    state.requires_reverification = False


def _validate_governed_repair_manifest_delta(_owner, state):
    if isinstance(state.delta_intents.get("manifest_delta"), dict):
        manifest_docs = state.obligations.get("manifest_docs") or {}
        base_mp = next(iter(manifest_docs.keys()), None)
        if base_mp and isinstance(manifest_docs.get(base_mp), dict):
            try:
                _owner.mvg_update.apply_delta(
                    manifest_docs[base_mp],
                    state.delta_intents["manifest_delta"],
                    root=state.root_path,
                    validate_final=False,
                )
            except Exception as exc:
                state.diagnostics.append(
                    _owner._diag(
                        _owner.codec.ReasonCode.CONFLICT,
                        stage=_owner.codec.Stage.CONTENT,
                        entity_id=state.entity_id,
                        expected={"cumulative_mvg_baseline_preserved": True, "return_stage": "5"},
                        actual={"error": str(exc), "manifest_path": base_mp, "return_stage": "5"},
                        resume_ref=base_mp,
                    )
                )


def _admit_single_repair_delta(_owner, state, idx, delta):
    if not isinstance(delta, dict):
        state.diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.INVALID_TYPE,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=state.entity_id,
                expected="object entry in deltas",
                actual={"index": idx, "type": type(delta).__name__},
            )
        )
        return
    action = str(delta.get("action") or "").strip().lower()
    if action not in _owner.task_preview.ALLOWED_ACTIONS:
        state.diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.INVALID_ENUM,
                stage=_owner.codec.Stage.CONTENT,
                entity_id=state.entity_id,
                expected=sorted(_owner.task_preview.ALLOWED_ACTIONS),
                actual={"index": idx, "action": action},
            )
        )
        return

    prop_flows = {str(x).strip() for x in (delta.get("flow_ids") or []) if str(x).strip()}
    prop_reqs = {str(x).strip() for x in (delta.get("requirement_ids") or []) if str(x).strip()}
    new_reqs = {str(x).strip() for x in (delta.get("new_requirement_ids") or []) if str(x).strip()}
    prop_parts = {str(x).strip() for x in (delta.get("part_kinds") or []) if str(x).strip()}
    prop_roles: set[str] = set()
    if isinstance(delta.get("roles"), list):
        prop_roles.update(str(x).strip() for x in delta["roles"] if str(x).strip())
    if str(delta.get("role") or "").strip():
        prop_roles.add(str(delta["role"]).strip())
    prop_role = sorted(prop_roles)[0] if prop_roles else ""
    prop_title = str(delta.get("title") or "").strip()
    prop_resps = [str(x).strip() for x in (delta.get("responsibilities") or []) if str(x).strip()]
    state.affected_flow_ids.update(prop_flows)

    if not _repair_candidate_create._validate_repair_candidate_scope(_owner, state, idx, delta, action, prop_flows):
        return

    if action == "create":
        _repair_candidate_create._accept_new_repair_delta(_owner,
            state, idx, delta, action, prop_title, prop_resps, prop_flows, prop_reqs,
            new_reqs, prop_parts, prop_roles, prop_role,
        )
    else:
        _repair_candidate_existing._accept_existing_repair_delta(_owner,
            state, idx, delta, action, prop_title, prop_resps, prop_flows, prop_reqs,
            new_reqs, prop_parts, prop_roles, prop_role,
        )


def _format_repair_delta_governance(_owner, state):
    state.invalidated_tasks: set[int] = set(state.affected_task_ids) if (state.accepted_deltas or state.delta_intents.get("source_or_definition_changed")) else set()
    for mid, mrow in state.master_by_id.items():
        deps = set()
        for raw_dep in mrow.get("dependencies") or []:
            try:
                deps.add(int(raw_dep))
            except (TypeError, ValueError):
                pass
        if deps & state.invalidated_tasks:
            state.invalidated_tasks.add(mid)
        bmeta = state.binding_task_map.get(mid, {})
        if state.affected_flow_ids and (set(bmeta.get("flow_ids") or set()) & state.affected_flow_ids):
            state.invalidated_tasks.add(mid)

    invalidated_bindings = sorted(set(state.all_binding_paths)) if state.invalidated_tasks else []
    plan_id_hint = str(state.delta_intents.get("plan_id") or "<plan-id>")
    scope_id_hint = str(state.delta_intents.get("scope_id") or "<scope-id>")
    audit_ref_hint = str(state.delta_intents.get("audit_ref") or "<audit-ref>")
    handoff_cmds = [
        f"py -3 -B scripts/python/dev_cli.py b-route-task-preview --plan-id {plan_id_hint} --scope-id {scope_id_hint} --audit-ref {audit_ref_hint} --root .",
        "py -3 -B scripts/python/dev_cli.py b-route-task-compile --stage prepare --operation-id <op-id> --request <request.json> --root .",
    ]
    if state.invalidated_tasks:
        handoff_cmds.append(
            f"py -3 -B scripts/python/dev_cli.py b-route-chapter5-readiness --stage reconcile --task-id {state.tid} --root ."
        )

    return {
        "ok": len(state.diagnostics) == 0,
        "task_triplet_written": False,
        "permanent_task_ids_allocated": False,
        "old_done_covers_new_obligations": False,
        "requires_chapter6_reverification": state.requires_reverification,
        "preserves_mature_ids_and_done_history": len(state.diagnostics) == 0,
        "synonymous_duplicates_blocked": state.synonymous_duplicates,
        "accepted_deltas": state.accepted_deltas,
        "invalidated_bindings": invalidated_bindings,
        "invalidated_readiness_tasks": sorted(state.invalidated_tasks),
        "governance_handoff_commands": handoff_cmds,
        "diagnostics": state.diagnostics,
        **_owner.INVARIANT_FLAGS,
    }


def validate_repair_task_delta(
    _owner, root: Path | str, task_id: Any, delta_intents: dict[str, Any], *,
    gate_res: dict[str, Any] | None, obligations: dict[str, Any] | None,
) -> dict[str, Any]:
    """Validate a business-view repair task delta under Story 3.1/3.2 governance without writing tasks.json."""
    root_path = Path(root).resolve()
    tid = _owner.ch6_gate.parse_strict_task_id(task_id)
    entity_id = str(tid)
    diagnostics: list[dict[str, Any]] = []

    if not isinstance(delta_intents, dict):
        diag = _owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=entity_id,
            expected="JSON object for repair delta intents",
            actual=type(delta_intents).__name__,
        )
        return {
            "ok": False,
            "task_triplet_written": False,
            "permanent_task_ids_allocated": False,
            "old_done_covers_new_obligations": False,
            "requires_chapter6_reverification": True,
            "synonymous_duplicates_blocked": [],
            "accepted_deltas": [],
            "invalidated_bindings": [],
            "invalidated_readiness_tasks": [],
            "governance_handoff_commands": [],
            "diagnostics": [diag],
            **_owner.INVARIANT_FLAGS,
        }

    # Forbid direct triplet writes or permanent ID allocation outside Story 3.2 compile.
    if delta_intents.get("direct_triplet_write") is True or delta_intents.get("allocate_permanent_id") is True:
        diagnostics.append(
            _owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected={"direct_triplet_write": False, "allocate_permanent_id": False, "return_stage": "3C"},
                actual={
                    "direct_triplet_write": bool(delta_intents.get("direct_triplet_write")),
                    "allocate_permanent_id": bool(delta_intents.get("allocate_permanent_id")),
                    "return_stage": "3C",
                },
                resume_ref=_owner.task_resolver.TRIPLET["master"],
            )
        )

    state = RepairDeltaEvaluation(root_path, tid, delta_intents, gate_res, obligations, entity_id, diagnostics)
    _load_repair_delta_task_authority(_owner, state)
    _repair_delta_binding_inventory._load_repair_delta_binding_index(_owner, state)
    _repair_delta_binding_inventory._load_repair_existing_task_index(_owner, state)
    _read_reviewed_repair_deltas(_owner, state)
    _validate_governed_repair_manifest_delta(_owner, state)
    for idx, delta in enumerate(state.deltas):
        _admit_single_repair_delta(_owner, state, idx, delta)

    return _format_repair_delta_governance(_owner, state)
