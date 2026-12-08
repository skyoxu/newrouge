"""Stage5 obligations published binding."""

from __future__ import annotations


def _load_published_binding(_owner, plan_id, pre_sync_overrides, root, scope_id, snapshot):
    catalog_raw = snapshot.read(_owner.records.CATALOG_PATH)
    policy_raw = snapshot.read(_owner.records.BASE + "policy.v1.json")
    origins_raw = snapshot.read(_owner.records.BASE + "task-origins.v1.json")
    assert catalog_raw is not None and policy_raw is not None and origins_raw is not None
    catalog = _owner.codec.strict_json_loads(catalog_raw)
    origins = _owner.codec.strict_json_loads(origins_raw)
    triplet = _owner.ch4_binding._load_triplet(snapshot)

    _owner.records.published_bundle(
        root,
        catalog_raw=catalog_raw,
        scope_ids=[scope_id],
        task_join=triplet["join"],
        extra_candidates=pre_sync_overrides,
    )

    scope_head = next((h for h in catalog["scope_heads"] if h["scope_id"] == scope_id), None)
    _owner._require(
        scope_head is not None,
        f"published scope_head for {scope_id}",
        scope_id,
        _owner.codec.ReasonCode.UNPUBLISHED,
        entity_id=plan_id,
        resume_ref=_owner.records.CATALOG_PATH,
        return_stage="3B",
    )
    assert scope_head is not None

    prior_binding_ref = next((ref for ref in scope_head["binding_refs"] if ref["entity_id"] == plan_id), None)
    plan_ref = next((ref for ref in scope_head["plan_refs"] if ref["entity_id"] == plan_id), None)
    if plan_ref is None and prior_binding_ref is not None:
        plan_ref = next(
            (ref for h in catalog["scope_heads"] for ref in h["plan_refs"] if ref["entity_id"] == plan_id),
            None,
        )
    _owner._require(
        plan_ref is not None,
        f"committed 3B plan_ref for {plan_id} in {scope_id}",
        plan_id,
        _owner.codec.ReasonCode.UNPUBLISHED,
        entity_id=plan_id,
        resume_ref=_owner.records.CATALOG_PATH,
        return_stage="3B",
    )
    _owner._require(
        prior_binding_ref is not None,
        f"committed stage=4|5 binding_ref for {plan_id} in {scope_id}",
        plan_id,
        _owner.codec.ReasonCode.UNPUBLISHED,
        entity_id=plan_id,
        resume_ref=_owner.records.CATALOG_PATH,
        return_stage="4",
    )
    assert plan_ref is not None and prior_binding_ref is not None

    plan_raw = snapshot.read(plan_ref["path"])
    prior_binding_raw = snapshot.read(prior_binding_ref["path"])
    assert plan_raw is not None and prior_binding_raw is not None
    plan = _owner.codec.strict_json_loads(plan_raw)
    prior_binding = _owner.codec.strict_json_loads(prior_binding_raw)

    # Never skip Stage 4: require committed stage="4"|"5" binding!
    _owner._require(
        prior_binding.get("stage") in ("4", "5"),
        "committed Stage-4 or Stage-5 binding before Stage-5 obligations binding",
        {"plan_id": plan_id, "prior_stage": prior_binding.get("stage")},
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=plan_id,
        resume_ref=prior_binding_ref["path"],
        return_stage="4",
    )
    # Validate Stage-4 foundation directly from formal plan + prior_binding.
    _owner.ch4_binding.extract_stage4_semantics(plan, prior_binding)
    return (
        catalog, catalog_raw, origins, origins_raw, plan, plan_ref, prior_binding, prior_binding_ref,
        triplet,
    )
