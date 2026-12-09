"""Chapter4 binding stage4 plan."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _check_stage4_state_ownership(_owner, plan, plan_id, plan_ref, state_defs, catalog_state_owners):
    flow_state_owners: dict[str, set[tuple[str, int]]] = {}
    for flow in plan["definitions"]["flows"]:
        for so in flow.get("state_owners") or []:
            if so.get("kind") == "state":
                flow_state_owners.setdefault(so["definition_id"], set()).add(
                    (so["owner_plan_id"], so["owner_revision"])
                )
    for sid, owner_pairs in flow_state_owners.items():
        _owner._require(
            len(owner_pairs) == 1,
            f"unique 3B flow.state_owners entry for state {sid}",
            sorted(owner_pairs),
            _owner.codec.ReasonCode.DUPLICATE_OWNER,
            entity_id=sid,
            resume_ref=plan_ref["path"],
            return_stage="3B",
        )
        owner_pid, owner_rev = next(iter(owner_pairs))
        cat_owner = catalog_state_owners.get(sid)
        _owner._require(
            cat_owner is not None
            and cat_owner["plan_ref"]["entity_id"] == owner_pid
            and cat_owner["plan_ref"]["revision"] == owner_rev,
            "3B flow.state_owners aligned with catalog.definition_owners",
            {"state_id": sid, "flow_owner": [owner_pid, owner_rev], "catalog_owner": cat_owner},
            _owner.codec.ReasonCode.CONFLICT,
            entity_id=sid,
            resume_ref=plan_ref["path"],
            return_stage="3B",
        )
    for sid in state_defs:
        cat_owner = catalog_state_owners.get(sid)
        _owner._require(
            cat_owner is not None and cat_owner["plan_ref"]["entity_id"] == plan_id,
            f"catalog.definition_owners state owner matching plan {plan_id}",
            cat_owner,
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            entity_id=sid,
            resume_ref=_owner.records.CATALOG_PATH,
            return_stage="3B",
        )
        if plan["definitions"]["flows"]:
            _owner._require(
                sid in flow_state_owners and (plan_id, plan["revision"]) in flow_state_owners[sid],
                f"3B flow.state_owners declaring state {sid} owned by {plan_id}@{plan['revision']}",
                sorted(flow_state_owners.get(sid, set())),
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=sid,
                resume_ref=plan_ref["path"],
                return_stage="3B",
            )


def _preserve_stage4_task_mappings(_owner, prior_binding, request, plan_id, plan_ref, req_ids_in_plan, req_verif_by_id):
    prior_mappings = _owner.deepcopy(prior_binding["task_mappings"])
    _owner._require(
        bool(prior_mappings),
        "nonempty prior 3C/4 task_mappings",
        prior_binding["binding_revision"],
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=plan_id,
        return_stage="3C",
    )
    conserved_task_ids = sorted(row["task_id"] for row in prior_mappings)
    conserved_task_set = set(conserved_task_ids)
    if "task_ids" in request and request["task_ids"] is not None:
        req_tids = sorted(set(request["task_ids"]))
        _owner._require(
            req_tids == conserved_task_ids,
            conserved_task_ids,
            req_tids,
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            entity_id=plan_id,
            return_stage="3C",
        )

    mapping_by_tid = {row["task_id"]: row for row in prior_mappings}

    # Check no mapped requirement is source_gap (3A attribution).
    for row in prior_mappings:
        for rid in row["requirement_ids"]:
            _owner._require(
                rid in req_ids_in_plan,
                "requirement declared in committed 3B plan",
                rid,
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                entity_id=rid,
                resume_ref=plan_ref["path"],
                return_stage="3A",
            )
            verif = req_verif_by_id.get(rid)
            _owner._require(
                verif is not None and verif["disposition"] != "source_gap",
                "resolved non-source_gap requirement disposition",
                verif["disposition"] if verif else None,
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                entity_id=rid,
                resume_ref=plan_ref["path"],
                return_stage="3A",
            )
    return mapping_by_tid, conserved_task_ids, conserved_task_set


def _check_stage4_definition_coverage(
    _owner,
    plan_id,
    plan_ref,
    cmd_defs,
    state_defs,
    impl_objects,
    command_ids_refined,
    state_ids_refined,
):
    all_cmd_ids_refined = command_ids_refined | {obj["id"] for obj in impl_objects if obj["kind"] == "command"}
    missing_cmds = sorted(set(cmd_defs) - all_cmd_ids_refined)
    _owner._require(
        not missing_cmds,
        "all 3B plan definitions.commands covered by Stage-4 commands",
        {"missing_commands": missing_cmds},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=missing_cmds[0] if missing_cmds else plan_id,
        resume_ref=plan_ref["path"],
        return_stage="4",
    )
    all_state_ids_refined = state_ids_refined | {obj["id"] for obj in impl_objects if obj["kind"] == "read_only_state"}
    missing_states = sorted(set(state_defs) - all_state_ids_refined)
    _owner._require(
        not missing_states,
        "all 3B plan definitions.states covered by Stage-4 read_only_states",
        {"missing_states": missing_states},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=missing_states[0] if missing_states else plan_id,
        resume_ref=plan_ref["path"],
        return_stage="4",
    )
    return all_cmd_ids_refined, all_state_ids_refined


def _collect_stage4_definitions(_owner, plan, catalog):
    plan_id = plan["plan_id"]
    req_ids_in_plan = {row["requirement_id"] for row in plan["requirements"]}
    req_verif_by_id = {row["requirement_id"]: row for row in plan["requirement_verification"]}
    cmd_defs = {row["id"]: row for row in plan["definitions"]["commands"]}
    state_defs = {row["id"]: row for row in plan["definitions"]["states"]}
    flow_owners = {
        row["definition_id"]: row
        for row in catalog["definition_owners"]
        if row["kind"] == "flow"
    }
    catalog_cmd_owners = {
        row["definition_id"]: row
        for row in catalog["definition_owners"]
        if row["kind"] == "command"
    }
    catalog_state_owners = {
        row["definition_id"]: row
        for row in catalog["definition_owners"]
        if row["kind"] == "state"
    }
    return plan_id, req_ids_in_plan, req_verif_by_id, cmd_defs, state_defs, flow_owners, catalog_cmd_owners, catalog_state_owners


def _check_source_alignment(_owner, root: Path, plan: dict[str, Any], prior_binding: dict[str, Any] | None) -> None:
    """Verify 3A source_identity and reject source_gap dispositions on plan requirements."""
    src = plan["source_identity"]
    for ref_key in ("manifest_ref", "ledger_ref"):
        owned = src[ref_key]
        for frow in owned["files"]:
            rel = frow["path"]
            if rel.startswith("logs/"):
                continue
            raw = _owner._read_bytes(root, rel, optional=True)
            _owner._require(
                raw is not None and _owner.codec.raw_digest(raw) == frow["raw_digest"],
                frow["raw_digest"],
                _owner.codec.raw_digest(raw) if raw is not None else None,
                _owner.codec.ReasonCode.INPUT_STALE,
                entity_id=plan["plan_id"],
                resume_ref=rel,
                return_stage="3A",
            )
            if ref_key == "manifest_ref" and rel.endswith(".json"):
                manifest_doc = _owner.codec.strict_json_loads(raw)
                if type(manifest_doc) is dict and isinstance(manifest_doc.get("sources"), list):
                    for srow in manifest_doc["sources"]:
                        if (
                            type(srow) is dict
                            and isinstance(srow.get("path"), str)
                            and isinstance(srow.get("sha256"), str)
                        ):
                            s_rel = srow["path"]
                            if s_rel.startswith("logs/"):
                                continue
                            s_raw = _owner._read_bytes(root, s_rel, optional=True)
                            if s_raw is not None:
                                _owner._require(
                                    _owner.codec.raw_digest(s_raw) == srow["sha256"],
                                    srow["sha256"],
                                    _owner.codec.raw_digest(s_raw),
                                    _owner.codec.ReasonCode.INPUT_STALE,
                                    entity_id=plan["plan_id"],
                                    resume_ref=s_rel,
                                    return_stage="3A",
                                )
    if prior_binding is not None:
        req_verif = {row["requirement_id"]: row for row in plan["requirement_verification"]}
        for mapping in prior_binding.get("task_mappings", []):
            for rid in mapping.get("requirement_ids", []):
                verif = req_verif.get(rid)
                _owner._require(
                    verif is not None and verif.get("disposition") != "source_gap",
                    "resolved non-source_gap requirement disposition before Chapter 4",
                    verif.get("disposition") if verif is not None else None,
                    _owner.codec.ReasonCode.SEMANTIC_ERROR,
                    entity_id=rid,
                    resume_ref=_owner.records.BASE + f"plans/{plan['plan_id']}/{plan['revision']}.json",
                    return_stage="3A",
                )
