"""Native plan structure."""

from __future__ import annotations

def _verify_reward_flow_graph_and_kind(_owner, diagnostics, plan_rel, plan_id, plan_doc):
    defs = plan_doc.get("definitions") or {}
    flows = defs.get("flows") or []
    commands = defs.get("commands") or []
    states = defs.get("states") or []

    flow_ids = [f.get("id") for f in flows if isinstance(f, dict) and type(f.get("id")) is str]
    command_ids = [c.get("id") for c in commands if isinstance(c, dict) and type(c.get("id")) is str]
    state_ids = [s.get("id") for s in states if isinstance(s, dict) and type(s.get("id")) is str]

    single_flow_exact = (
        len(flows) == 1
        and flow_ids == [_owner.EXPECTED_FLOW_ID if plan_id == _owner.DEFAULT_PLAN_ID else flow_ids[0]]
    )
    if not single_flow_exact:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            f"exact single Flow {_owner.EXPECTED_FLOW_ID} (zero synonymous second Reward Flow)",
            flow_ids,
            plan_rel,
        ))

    flow_obj = flows[0] if flows and isinstance(flows[0], dict) else {}
    graph_obj = flow_obj.get("graph") if isinstance(flow_obj.get("graph"), dict) else {}
    g_nodes = graph_obj.get("nodes")
    g_loops = graph_obj.get("loops") if "loops" in graph_obj else flow_obj.get("loops", [])
    graph_node_count = len(g_nodes) if isinstance(g_nodes, list) else 0
    graph_loop_count = len(g_loops) if isinstance(g_loops, list) else -1
    graph_valid = isinstance(g_nodes, list) and len(g_nodes) >= 1 and isinstance(g_loops, list)
    if not graph_valid:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            "flow.graph with nonempty nodes list and valid loops list",
            {"nodes": type(g_nodes).__name__, "loops": type(g_loops).__name__},
            plan_rel,
        ))
    return flow_ids, command_ids, state_ids, single_flow_exact, graph_valid, graph_node_count, graph_loop_count, defs, states, flow_obj


def _verify_reward_parts_commands_states_and_branches(
    _owner, diagnostics, plan_rel, command_ids, state_ids, states, flow_obj,
):
    parts = flow_obj.get("parts") or []
    part_kinds = [
        p.get("kind") for p in parts
        if isinstance(p, dict) and p.get("applicability") == "applicable" and type(p.get("kind")) is str
    ]
    missing_parts = [k for k in _owner.REQUIRED_FOUR_PART_KINDS if k not in part_kinds]
    if missing_parts:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            list(_owner.REQUIRED_FOUR_PART_KINDS),
            part_kinds,
            plan_rel,
        ))

    missing_cmds = [c for c in _owner.REQUIRED_COMMAND_IDS if c not in command_ids]
    if missing_cmds:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            list(_owner.REQUIRED_COMMAND_IDS),
            command_ids,
            plan_rel,
        ))

    has_readonly_state = any(
        isinstance(s, dict)
        and "immutable" in str(s.get("responsibility", "")).lower()
        and "read-only" in str(s.get("responsibility", "")).lower()
        for s in states
    )
    if not has_readonly_state:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            "immutable read-only presentation snapshot state definition",
            state_ids,
            plan_rel,
        ))

    branches = flow_obj.get("branches") or []
    branch_kinds = [
        b.get("kind") for b in branches
        if isinstance(b, dict) and b.get("applicability") == "applicable" and type(b.get("kind")) is str
    ]
    missing_branches = [k for k in _owner.REQUIRED_BRANCH_KINDS if k not in branch_kinds]
    if missing_branches:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            plan_rel,
            list(_owner.REQUIRED_BRANCH_KINDS),
            branch_kinds,
            plan_rel,
        ))
    return part_kinds, branch_kinds, parts
