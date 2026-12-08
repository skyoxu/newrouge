"""Input set b route catalog."""

from __future__ import annotations

from typing import Any


def _read_governed_input_catalog(_owner, observations, items, extra_adr_refs):
    policy_raw = observations.read(_owner.resolver.POLICY_PATH)
    catalog_raw = observations.read(_owner.resolver.CATALOG_PATH)
    origins_raw = observations.read(_owner.resolver.ORIGINS_PATH)
    policy = _owner.codec.strict_json_loads(policy_raw)
    catalog = _owner.codec.strict_json_loads(catalog_raw)
    origins = _owner.codec.strict_json_loads(origins_raw)

    # Policy projection item (return_stage="5").
    policy_proj = {
        "policy_id": policy["policy_id"],
        "policy_revision": policy["policy_revision"],
        "switch_boundary": policy["switch_boundary"],
        "frozen_a_refs": policy["frozen_a_refs"],
    }
    items[("policy", _owner.resolver.POLICY_PATH)] = _owner._make_item(
        category="policy",
        locator=_owner.resolver.POLICY_PATH,
        raw_digest=_owner.codec.raw_digest(policy_raw),
        normalization_mode="policy_projection",
        codec_version=_owner.codec.CODEC_VERSION,
        normalized_digest=_owner.codec.canonical_digest(policy_proj),
        return_stage="5",
        details={"policy_id": policy["policy_id"], "policy_revision": policy["policy_revision"]},
    )
    for auth_ref in policy["switch_boundary"]["authority_refs"]:
        if auth_ref["owner"] == "adr":
            extra_adr_refs.append(auth_ref["ref"])
    return catalog, origins, origins_raw


def _read_committed_applicable_bindings(_owner, origin, observations, task_id, entity_id):
    committed_plan_refs_by_id: dict[str, dict[str, Any]] = {}
    all_plan_refs: dict[str, dict[str, Any]] = {}
    for pref in origin["plan_refs"]:
        committed_plan_refs_by_id[pref["entity_id"]] = pref
        all_plan_refs[pref["entity_id"]] = pref
    for rdef in origin["resolved_definitions"]:
        pref = rdef["plan_ref"]
        all_plan_refs.setdefault(pref["entity_id"], pref)

    effective_bindings: dict[str, tuple[dict[str, Any], bytes, dict[str, Any], dict[str, Any], bool]] = {}
    for bref in origin["binding_refs"]:
        braw = observations.read(bref["path"])
        bdoc = _owner.resolver._load_formal_json(observations, bref)
        mapping = next(
            (m for m in bdoc["task_mappings"] if m["task_id"] == task_id),
            None,
        )
        if mapping is None:
            _owner._fail(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=entity_id,
                expected="task_mapping for queried task_id in active binding",
                actual=bref["path"],
                resume_ref=bref["path"],
            )
        effective_bindings[bdoc["plan_id"]] = (bref, braw, bdoc, mapping, True)
    return committed_plan_refs_by_id, all_plan_refs, effective_bindings


def _select_effective_task_bindings(
    _owner,
    candidate_binding,
    candidate_overlay,
    origin,
    observations,
    task_id,
    task_join,
    catalog,
    committed_plan_refs_by_id,
    all_plan_refs,
    effective_bindings,
    result,
):
    uses_cand = False
    cand_doc_active: dict[str, Any] | None = None
    cand_ref_active: dict[str, Any] | None = None
    if candidate_binding is not None:
        pre_loaded_plans = {
            pid: _owner.resolver._load_formal_json(observations, pref)
            for pid, pref in sorted(all_plan_refs.items())
        }
        cand_rel, cand_raw, cand_ref, cand_doc, cand_mapping = _owner._validate_and_load_candidate_binding(
            observations=observations,
            candidate_binding_path=candidate_binding,
            task_id=task_id,
            committed_plan_refs_by_id=committed_plan_refs_by_id,
            loaded_plans=pre_loaded_plans,
            catalog=catalog,
            task_join=task_join,
            candidate_overlay=candidate_overlay,
        )
        effective_bindings[cand_doc["plan_id"]] = (cand_ref, cand_raw, cand_doc, cand_mapping, False)
        uses_cand = True
        cand_doc_active = cand_doc
        cand_ref_active = cand_ref
        result["uses_candidate_binding"] = True
        result["candidate_binding"] = {
            "path": cand_rel,
            "plan_id": cand_doc["plan_id"],
            "binding_revision": cand_doc["binding_revision"],
            "stage": cand_doc["stage"],
            "raw_digest": _owner.codec.raw_digest(cand_raw),
            "committed": False,
        }
        (
            effective_resolved_definitions,
            effective_dispositions,
            effective_flow_closure,
            effective_requirements,
            owning_scope_ids,
        ) = _owner._recompute_task_closure_for_effective_bindings(
            observations=observations,
            catalog=catalog,
            task_id=task_id,
            effective_bindings=effective_bindings,
            all_plan_refs=all_plan_refs,
        )
    else:
        effective_resolved_definitions = _owner.deepcopy(origin["resolved_definitions"])
        effective_dispositions = _owner.deepcopy(origin["dispositions"])
        effective_flow_closure = list(origin["applicable_flow_closure"])
        effective_requirements = list(origin["applicable_requirements"])
        owning_scope_ids = set(origin["applicable_scope_ids"])
    return (
        uses_cand, cand_doc_active, cand_ref_active, effective_resolved_definitions,
        effective_dispositions, effective_flow_closure, effective_requirements, owning_scope_ids,
    )
