"""Input set frozen legacy inputs."""

from __future__ import annotations


def _observe_frozen_candidate_sources(_owner, observations, root_path, snap_path, task_id, items):
    observations.read(snap_path)
    obs_from_snap: dict[str, bytes] = {}
    snapshot, _rep, _raws = _owner.protection._load_snapshot(
        root_path, snap_path, _readonly=True, _observed_out=obs_from_snap
    )
    observations.merge_verified(obs_from_snap)
    parent = snap_path.rsplit("/", 1)[0] + "/" if "/" in snap_path else ""
    if (parent + "inventory.json") not in obs_from_snap:
        observations.read(parent + "inventory.json")
    observations.read(parent + "report.json", optional=True)
    for raw_row in snapshot["raw_files"]:
        if raw_row.get("exists") is True and raw_row.get("artifact"):
            art_rel = parent + raw_row["artifact"]
            if art_rel not in obs_from_snap:
                observations.read(art_rel)
    cand = next(
        (c for c in snapshot["frozen_a"]["candidates"] if c["task_id"] == task_id),
        None,
    )
    if cand is not None:
        s_scope = cand.get("source_scope", {})
        ss = s_scope.get("source_set", {})
        if type(ss) is dict and ss.get("path"):
            ss_raw = observations.read(ss["path"], optional=True)
            if ss_raw is not None:
                ss_dg = _owner.codec.raw_digest(ss_raw)
                items[("source", ss["path"])] = _owner._make_item(
                    category="source",
                    locator=ss["path"],
                    raw_digest=ss_dg,
                    normalization_mode="raw_bytes",
                    codec_version=_owner.codec.CODEC_VERSION,
                    normalized_digest=ss_dg,
                    return_stage="3A",
                    details={"path": ss["path"]},
                )
        for sref in s_scope.get("task_source_references", []):
            if type(sref) is dict and sref.get("path"):
                s_raw = observations.read(sref["path"])
                s_dg = _owner.codec.raw_digest(s_raw)
                items[("source", sref["path"])] = _owner._make_item(
                    category="source",
                    locator=sref["path"],
                    raw_digest=s_dg,
                    normalization_mode="raw_bytes",
                    codec_version=_owner.codec.CODEC_VERSION,
                    normalized_digest=s_dg,
                    return_stage="3A",
                    details={"path": sref["path"]},
                )


def _observe_legacy_frozen_refs(_owner, root_path, task_id, observations, policy, items, sealed_log_paths, entity_id):
    for fref in policy["frozen_a_refs"]:
        _owner._observe_owned_ref_items(
            fref,
            observations=observations,
            sealed_digests={},
            allow_sealed_logs=False,
            category="frozen_a",
            return_stage="3B",
            committed=True,
            items=items,
            sealed_log_paths=sealed_log_paths,
            entity_id=entity_id,
        )
        ref_path = fref["ref"].partition("#")[0]
        if ref_path.endswith(".json"):
            fdoc = _owner.codec.strict_json_loads(observations.read(ref_path))
            snap_path = None
            if type(fdoc) is dict and fdoc.get("schema_version") == _owner.protection.SCHEMA:
                snap_path = ref_path
            elif type(fdoc) is dict and fdoc.get("document_version") == _owner.preflight.PROTECTION_VERSION:
                snap_ref = fdoc.get("snapshot_ref")
                if type(snap_ref) is dict:
                    snap_path = snap_ref["ref"].partition("#")[0]
            if snap_path is not None:
                _observe_frozen_candidate_sources(_owner, observations, root_path, snap_path, task_id, items)


def _observe_frozen_a_inputs(
    _owner,
    root_path,
    task_id,
    observations,
    items,
    sealed_log_paths,
    entity_id,
    scope_ids_set,
    transitive_deps,
):
    policy_raw = observations.read(_owner.resolver.POLICY_PATH)
    policy = _owner.codec.strict_json_loads(policy_raw)
    origins_raw = observations.read(_owner.resolver.ORIGINS_PATH, optional=True)
    if origins_raw is not None:
        origins_doc = _owner.codec.strict_json_loads(origins_raw)
        if type(origins_doc) is dict:
            for lref in origins_doc.get("frozen_legacy_refs", []):
                _owner.preflight.owned(lref, observations)
    observations.read(_owner.resolver.CHAPTER3_TASK_SCOPE, optional=True)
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
    _observe_legacy_frozen_refs(_owner, root_path, task_id, observations, policy, items, sealed_log_paths, entity_id)
    scope_ids_set.update(_owner.op_scope.resource_scopes(task_ids=sorted({task_id, *transitive_deps})))


def _observe_not_enabled_a_inputs(_owner, observations, items, scope_ids_set, task_id, transitive_deps):
    adr_raw = observations.read(_owner.resolver.ADR_0040)
    adr_dg = _owner.codec.raw_digest(adr_raw)
    items[("authority", _owner.resolver.ADR_0040)] = _owner._make_item(
        category="authority",
        locator=_owner.resolver.ADR_0040,
        raw_digest=adr_dg,
        normalization_mode="raw_bytes",
        codec_version=_owner.codec.CODEC_VERSION,
        normalized_digest=adr_dg,
        return_stage="5",
        details={"path": _owner.resolver.ADR_0040},
    )
    scope_ids_set.update(_owner.op_scope.resource_scopes(task_ids=sorted({task_id, *transitive_deps})))
