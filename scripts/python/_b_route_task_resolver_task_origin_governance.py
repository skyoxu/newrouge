"""Task resolver task origin governance."""

from __future__ import annotations

from typing import Any
import _b_route_task_resolver_task_origin_governed_route as _task_origin_governed_route


def _observe_task_governance_inputs(_owner, state):
    state.graph, state.unapplied_ops = _owner._inspect_pending(
        state.root_path,
        state.observations,
        state.validated_tid,
        pending_summary=state.result["pending_summary"],
        graph_bytes_holder=state.graph_bytes_holder,
    )

    # 3. Observe governance directory and triplet B-route traces (exclude static committed schemas/**).
    state.discovered = [
        p
        for p in state.observations.scan("docs/planning/b-route")
        if not p.casefold().startswith("docs/planning/b-route/schemas/")
    ]
    state.managed_traces = [p for p in state.discovered if _owner.records._managed_candidate(p)]
    for rel in state.discovered:
        state.observations.read(rel)
    state.gov_raw = {rel: state.observations.read(rel, optional=True) for rel in _owner.GOVERNANCE}
    state.global_b_traces, per_task_traces = _owner._scan_triplet_traces(state.docs)
    state.task_b_traces, state.task_na_labels = per_task_traces.get(state.validated_tid, ([], []))

    # 4. Check explicit_not_enabled_a (zero B traces + valid Accepted ADR-0040).
    state.has_any_b_trace = bool(state.discovered or state.graph["operations"] or state.global_b_traces)


def _classify_frozen_task_origin_governance(_owner, state):
    if not state.has_any_b_trace and all(raw is None for raw in state.gov_raw.values()):
        adr_ok, adr_diag = _owner._check_adr_0040_not_enabled(state.observations, entity_id=str(state.validated_tid))
        if not adr_ok:
            state.result["diagnostics"].append(adr_diag)
        else:
            state.result["route"] = "explicit_not_enabled_a"
            state.result["governance_state"] = "explicitly_not_enabled"
            state.result["authority_ref"] = _owner.ADR_0040
            state.result["frozen_a_boundary"] = {
                "verified": False,
                "allowed_a_operations": [],
                "a_write_allowed": True,
                "default_route": "A",
                "matched_frozen_refs": [],
                "source_scope_verified": False,
                "projection_verified": False,
            }
            state.result["ok"] = True
    elif any(raw is None for raw in state.gov_raw.values()):
        missing = [rel for rel, raw in state.gov_raw.items() if raw is None]
        for rel in missing:
            state.result["diagnostics"].append(
                _owner._diag(
                    _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                    stage=_owner.codec.Stage.BUNDLE,
                    entity_id=str(state.validated_tid),
                    expected={"path": rel, "value": "committed governance file required when B traces exist"},
                    actual=None,
                    resume_ref=rel,
                )
            )
        for rel in state.managed_traces:
            checked = _owner.records.validate_record(state.observations.read(rel), path=rel)
            if not checked.ok:
                diag = checked.diagnostic.to_dict()
                if diag.get("entity_id") is None:
                    diag["entity_id"] = str(state.validated_tid)
                state.result["diagnostics"].append(diag)
    else:
        _verify_committed_task_origin_governance(_owner, state)
        _index_committed_task_origin_governance(_owner, state)
        _task_origin_governed_route._collect_and_verify_task_origin_reverse_bindings(_owner, state)
        _task_origin_governed_route._resolve_committed_task_origin_route(_owner, state)


def _verify_committed_task_origin_governance(_owner, state):
    state.policy_raw = state.gov_raw[_owner.POLICY_PATH]
    state.catalog_raw = state.gov_raw[_owner.CATALOG_PATH]
    state.origins_raw = state.gov_raw[_owner.ORIGINS_PATH]
    try:
        _pol_peek = _owner.codec.strict_json_loads(state.policy_raw)
        if isinstance(_pol_peek, dict) and isinstance(_pol_peek.get("switch_boundary"), dict):
            _dr = _pol_peek["switch_boundary"].get("default_route")
            if _dr in ("A", "B"):
                state.policy_default_route = _dr
    except _owner.codec.CodecError:
        pass
    for rel in state.managed_traces:
        checked = _owner.records.validate_record(state.observations.read(rel), path=rel)
        if not checked.ok:
            raise _owner.codec.CodecError(checked.diagnostic)

    state.policy = _owner.codec.strict_json_loads(state.policy_raw)
    state.catalog = _owner.codec.strict_json_loads(state.catalog_raw)
    state.origins = _owner.codec.strict_json_loads(state.origins_raw)

    for auth_ref in state.policy["switch_boundary"]["authority_refs"]:
        _owner._observe_non_log_owned_ref(auth_ref, state.observations)

    if state.catalog["scope_heads"]:
        pub_info = _owner.records.published_bundle(
            state.root_path,
            catalog_raw=state.catalog_raw,
            scope_ids=None,
            task_join=state.task_join,
            _protection=True,
            extra_candidates=_owner.commit._READ_PRESYNC_BYTES.get(),
        )
        for formal_path in pub_info["formal_paths"]:
            state.observations.read(formal_path)
    else:
        if state.catalog["definition_owners"] or state.catalog["task_index"] or state.origins["tasks"]:
            _owner._fail(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.validated_tid),
                expected="empty definition_owners/task_index/origins.tasks when scope_heads is empty",
                actual={
                    "definition_owners": len(state.catalog["definition_owners"]),
                    "task_index": len(state.catalog["task_index"]),
                    "origins_tasks": len(state.origins["tasks"]),
                },
                resume_ref=_owner.CATALOG_PATH,
            )
        checked_bundle = _owner.records.validate_bundle(
            {
                _owner.CATALOG_PATH: state.catalog_raw,
                _owner.POLICY_PATH: state.policy_raw,
                _owner.ORIGINS_PATH: state.origins_raw,
            },
            root=state.root_path,
            task_join=state.task_join,
        )
        if not checked_bundle.ok:
            raise _owner.codec.CodecError(checked_bundle.diagnostic)


def _index_committed_task_origin_governance(_owner, state):
    state.result["governance_state"] = "committed_b"
    state.result["policy_ref"] = _owner.deepcopy(state.catalog["policy_ref"])
    state.result["catalog_ref"] = {
        "path": _owner.CATALOG_PATH,
        "revision": state.catalog["revision"],
        "raw_digest": _owner.codec.raw_digest(state.catalog_raw),
    }
    state.result["origins_ref"] = _owner.deepcopy(state.catalog["origins_ref"])

    # Reject duplicate keys in catalog.definition_owners, origins.tasks, and catalog.task_index.
    seen_owner_keys: set[tuple[str, str]] = set()
    for row in state.catalog["definition_owners"]:
        okey = (row["kind"], row["definition_id"])
        if okey in seen_owner_keys:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.validated_tid),
                expected="unique (kind, definition_id) in catalog.definition_owners",
                actual=list(okey),
                resume_ref=_owner.CATALOG_PATH,
            )
        seen_owner_keys.add(okey)

    state.origins_by_tid: dict[int, dict[str, Any]] = {}
    for row in state.origins["tasks"]:
        rtid = row["task_id"]
        if rtid in state.origins_by_tid:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(rtid),
                expected="unique task_id in origins.tasks",
                actual=rtid,
                resume_ref=_owner.ORIGINS_PATH,
            )
        state.origins_by_tid[rtid] = row

    state.catalog_by_tid: dict[int, dict[str, Any]] = {}
    for row in state.catalog["task_index"]:
        rtid = row["task_id"]
        if rtid in state.catalog_by_tid:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(rtid),
                expected="unique task_id in catalog.task_index",
                actual=rtid,
                resume_ref=_owner.CATALOG_PATH,
            )
        state.catalog_by_tid[rtid] = row
