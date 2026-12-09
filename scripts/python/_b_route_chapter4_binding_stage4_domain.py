"""Chapter4 binding stage4 domain."""

from __future__ import annotations


def _refine_stage4_commands(
    _owner,
    request,
    cmd_defs,
    plan_ref,
    mapping_by_tid,
    command_ids_refined,
    _add_obj,
    _validate_dual_state,
):
    for cmd in request.get("commands") or []:
        cid = cmd["id"]
        _owner._require(
            cid in cmd_defs,
            "command declared in committed 3B plan definitions.commands",
            cid,
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            entity_id=cid,
            resume_ref=plan_ref["path"],
            return_stage="3B",
        )
        _owner._require(
            bool(cmd["preconditions"]) and bool(cmd["postconditions"]) and bool(cmd["invariants"]),
            "nonempty preconditions, postconditions, and invariants on production command",
            cid,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=cid,
            return_stage="4",
        )
        # integration_only_owner cannot invent new runtime APIs when no producer task owns the command.
        resp_tids = list(cmd["responsible_task_ids"])
        if resp_tids and all(t in mapping_by_tid for t in resp_tids):
            all_integration_only = all(
                set(mapping_by_tid[t]["roles"]) == {"integration_only_owner"} for t in resp_tids
            )
            if all_integration_only and cmd["availability"] == "planned":
                _owner._fail(
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    "integration_only_owner must not invent new runtime API (requires producer task or existing API)",
                    {"command_id": cid, "responsible_task_ids": resp_tids},
                    entity_id=cid,
                    return_stage="3B",
                )
        command_ids_refined.add(cid)
        _add_obj(
            _validate_dual_state(
                obj_id=cid,
                kind="command",
                item=cmd,
                lifecycle_payload={
                    "kind": "command",
                    "owner": cmd["owner"],
                    "preconditions": list(cmd["preconditions"]),
                    "postconditions": list(cmd["postconditions"]),
                    "invariants": list(cmd["invariants"]),
                    "contract_ref": cmd.get("contract_ref"),
                    "handoff": cmd.get("handoff") or f"command:{cid}->{cmd['owner']}",
                },
            )
        )


def _refine_stage4_states(
    _owner,
    request,
    state_defs,
    plan_ref,
    state_single_owners,
    state_ids_refined,
    _add_obj,
    _validate_dual_state,
):
    for st in request.get("read_only_states") or []:
        sid = st["id"]
        _owner._require(
            sid in state_defs,
            "state declared in committed 3B plan definitions.states",
            sid,
            _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
            entity_id=sid,
            resume_ref=plan_ref["path"],
            return_stage="3B",
        )
        owner = st["single_owner"]
        if sid in state_single_owners:
            _owner._require(
                state_single_owners[sid] == owner,
                f"single unique owner {state_single_owners[sid]} for state {sid}",
                owner,
                _owner.codec.ReasonCode.DUPLICATE_OWNER,
                entity_id=sid,
                return_stage="3B",
            )
        state_single_owners[sid] = owner
        _owner._require(
            bool(st["read_only_views"]),
            "nonempty read_only_views on read-only state",
            sid,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=sid,
            return_stage="4",
        )
        forbidden_writers = sorted(set(st.get("forbidden_direct_writers") or ["adapter", "ui"]))
        _owner._require(
            owner.strip() and owner.strip().casefold() not in {w.casefold() for w in forbidden_writers},
            f"non-empty authoritative single_owner outside forbidden_direct_writers for state {sid}",
            owner,
            _owner.codec.ReasonCode.SEMANTIC_ERROR,
            entity_id=sid,
            return_stage="4",
        )
        state_ids_refined.add(sid)
        _add_obj(
            _validate_dual_state(
                obj_id=sid,
                kind="read_only_state",
                item=st,
                lifecycle_payload={
                    "kind": "read_only_state",
                    "single_owner": owner,
                    "read_only_views": list(st["read_only_views"]),
                    "forbidden_direct_writers": forbidden_writers,
                    "contract_ref": st.get("contract_ref"),
                    "handoff": st.get("handoff") or f"readonly:{sid}@{owner}",
                },
            )
        )
