"""Native plan semantics."""

from __future__ import annotations

from _b_route_reward_no_task_adoption_native_plan_structure import _verify_reward_flow_graph_and_kind
from _b_route_reward_no_task_adoption_native_plan_structure import _verify_reward_parts_commands_states_and_branches
from _b_route_reward_no_task_adoption_native_retained_records import _read_native_retained_status
from _b_route_reward_no_task_adoption_native_retained_records import _verify_native_owner_files
from _b_route_reward_no_task_adoption_native_retained_records import _verify_original_native_workspaces
from pathlib import Path
from typing import Any


def _verify_reward_mapping_and_validation_targets(_owner, diagnostics, plan_rel, plan_doc, flow_obj, parts):
    plan_text = _owner.json.dumps(plan_doc, ensure_ascii=True)
    logical_flow_mapped = _owner.EXPECTED_LOGICAL_FLOW_KEY in plan_text
    if not logical_flow_mapped:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            f"1-to-1 mapping to existing flow '{_owner.EXPECTED_LOGICAL_FLOW_KEY}'",
            "missing",
            plan_rel,
        ))

    scene_covered = (
        _owner.EXPECTED_SCENE_PATH in str(flow_obj.get("entry_condition", ""))
        and _owner.EXPECTED_SCENE_PATH in _owner.json.dumps(parts, ensure_ascii=True)
    )
    if not scene_covered:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            f"standalone scene {_owner.EXPECTED_SCENE_PATH} covered in entry_condition and scene part",
            "missing",
            plan_rel,
        ))

    vtargets = " ".join(str(x) for x in (flow_obj.get("verification_targets") or []))
    human_v = flow_obj.get("human_verification") or {}
    verification_targets_ok = (
        "xUnit" in vtargets
        and "GdUnit4" in vtargets
        and "static" in vtargets.lower()
        and "manual:reward-visual-and-feel-signoff" in vtargets
        and isinstance(human_v, dict)
        and human_v.get("applicability") == "applicable"
    )
    if not verification_targets_ok:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            "verification_targets covering xUnit, GdUnit4, static inspection, and manual:reward-visual-and-feel-signoff",
            flow_obj.get("verification_targets"),
            plan_rel,
        ))
    return verification_targets_ok, scene_covered, logical_flow_mapped, plan_text


def _verify_no_prefreeze_or_task_allocation(_owner, diagnostics, plan_rel, plan_doc, defs, plan_text):
    no_task_preallocated = not _owner._contains_key_recursive(plan_doc, "task_id") and not _owner._contains_key_recursive(plan_doc, "task_ids")
    if not no_task_preallocated:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            "zero task_id/task_ids pre-allocated in Stage-3B adopted plan",
            "task_id_present_in_3b_plan",
            plan_rel,
        ))

    fake_interface_hits = _owner._scan_definitions_for_fake_interfaces(defs if isinstance(defs, dict) else {})
    fake_interface_used = len(fake_interface_hits) > 0
    if fake_interface_used:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            "zero *ForTest / Fake* / Mock* identifiers in adopted 3B definitions",
            fake_interface_hits,
            plan_rel,
        ))

    lower_text = plan_text.lower()
    draft_or_allow_unready_used = (
        "allow_unready_draft" in lower_text
        or "\"allow_unready\": true" in lower_text
        or "\"draft\": true" in lower_text
    )
    if draft_or_allow_unready_used:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            "draft_or_allow_unready_used == False",
            True,
            plan_rel,
        ))

    internal_names_prefrozen = (
        "without pre-freezing future internal" not in lower_text
        and "free of pre-frozen future internal" not in lower_text
    )
    if internal_names_prefrozen:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            "explicit anti-prefreeze guarantee for future internal C# class/method/node names",
            "missing_anti_prefreeze_guarantee",
            plan_rel,
        ))
    return no_task_preallocated, draft_or_allow_unready_used, fake_interface_used, fake_interface_hits, internal_names_prefrozen


def _summarize_native_admission(
    _owner, start_len, diagnostics, flow_ids, part_kinds, command_ids, state_ids, branch_kinds,
    verification_targets_ok, scene_covered, single_flow_exact, logical_flow_mapped, no_task_preallocated,
    draft_or_allow_unready_used, fake_interface_used, fake_interface_hits, internal_names_prefrozen,
    graph_valid, graph_node_count, graph_loop_count, log_retention_mode, retained_3b_summary,
):
    return {
        "ok": len(diagnostics) == start_len,
        "log_retention_mode": log_retention_mode,
        "flow_ids": flow_ids,
        "single_flow_exact": single_flow_exact,
        "logical_flow_mapped": logical_flow_mapped,
        "graph_valid": graph_valid,
        "graph_node_count": graph_node_count,
        "graph_loop_count": graph_loop_count,
        "four_parts_covered": part_kinds,
        "command_ids": command_ids,
        "state_ids": state_ids,
        "branch_kinds": branch_kinds,
        "standalone_scene_covered": scene_covered,
        "verification_targets_ok": verification_targets_ok,
        "no_task_preallocated": no_task_preallocated,
        "draft_or_allow_unready_used": draft_or_allow_unready_used,
        "fake_interface_used": fake_interface_used,
        "fake_interface_hits": fake_interface_hits,
        "internal_names_prefrozen": internal_names_prefrozen,
        "retained_3b_logs": retained_3b_summary,
    }


def _scan_definitions_for_fake_interfaces(_owner, defs: dict[str, Any]) -> list[str]:
    """Scan adopted 3B definition identifiers and references for *ForTest / Fake* / Mock* tokens."""
    hits: list[str] = []

    def _walk_ids(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("id", "definition_id", "capability_id", "node_id", "flow_id") and type(v) is str:
                    if _owner._FAKE_ID_RE.search(v):
                        hits.append(f"{k}:{v}")
                else:
                    _walk_ids(v)
        elif isinstance(node, list):
            for item in node:
                _walk_ids(item)

    _walk_ids(defs)
    return sorted(set(hits))


def _verify_ac2_native_3b_semantic_admission(_owner, root: Path, plan_doc: dict[str, Any] | None, plan_id: str, diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    start_len = len(diagnostics)
    plan_rel = f"docs/planning/b-route/plans/{plan_id}/1.json"

    flow_ids: list[str] = []
    part_kinds: list[str] = []
    command_ids: list[str] = []
    state_ids: list[str] = []
    branch_kinds: list[str] = []
    verification_targets_ok = False
    scene_covered = False
    single_flow_exact = False
    logical_flow_mapped = False
    no_task_preallocated = False
    draft_or_allow_unready_used = False
    fake_interface_used = False
    fake_interface_hits: list[str] = []
    internal_names_prefrozen = False
    graph_valid = False
    graph_node_count = 0
    graph_loop_count = 0

    if isinstance(plan_doc, dict):
        flow_ids, command_ids, state_ids, single_flow_exact, graph_valid, graph_node_count, graph_loop_count, defs, states, flow_obj = _verify_reward_flow_graph_and_kind(
            _owner, diagnostics, plan_rel, plan_id, plan_doc,
        )

        part_kinds, branch_kinds, parts = _verify_reward_parts_commands_states_and_branches(
            _owner, diagnostics, plan_rel, command_ids, state_ids, states, flow_obj,
        )

        verification_targets_ok, scene_covered, logical_flow_mapped, plan_text = _verify_reward_mapping_and_validation_targets(
            _owner, diagnostics, plan_rel, plan_doc, flow_obj, parts,
        )

        no_task_preallocated, draft_or_allow_unready_used, fake_interface_used, fake_interface_hits, internal_names_prefrozen = _verify_no_prefreeze_or_task_allocation(
            _owner, diagnostics, plan_rel, plan_doc, defs, plan_text,
        )

    # Optional retained 3B logs verification
    handoff_dg, admit_dg, retained_3b_present, log_retention_mode, retained_3b_summary = _read_native_retained_status(
        _owner, diagnostics, root,
    )
    if retained_3b_present and isinstance(plan_doc, dict):
        _verify_native_owner_files(_owner, diagnostics, plan_rel, plan_doc, handoff_dg, admit_dg)

        _verify_original_native_workspaces(_owner, diagnostics, root, retained_3b_summary)

    return _summarize_native_admission(
        _owner, start_len, diagnostics, flow_ids, part_kinds, command_ids, state_ids, branch_kinds,
        verification_targets_ok, scene_covered, single_flow_exact, logical_flow_mapped,
        no_task_preallocated, draft_or_allow_unready_used, fake_interface_used, fake_interface_hits,
        internal_names_prefrozen, graph_valid, graph_node_count, graph_loop_count, log_retention_mode,
        retained_3b_summary,
    )
