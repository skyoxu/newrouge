"""Task resolver frozen a reference inventory."""

from __future__ import annotations

from typing import Any


def _load_frozen_a_protection_input(_owner, state, doc, ref_path, owner, ref):
    definition = doc.get("definition")
    if type(definition) is not dict:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=str(state.task_id),
            expected="definition object in protection-input document",
            actual=type(definition).__name__,
            resume_ref=ref_path,
        )
    if (
        definition.get("projection_codec") != _owner.codec.PROJECTION_CODEC
        or definition.get("content_codec") != _owner.codec.CODEC_VERSION
        or definition.get("mutable_allowlist") != ["Task.status", "Task.subtasks[].status"]
    ):
        _owner._fail(
            _owner.codec.ReasonCode.UNKNOWN_CODEC_VERSION,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=str(state.task_id),
            expected="Story 1.5 exact definition projection",
            actual=definition,
            resume_ref=ref_path,
        )
    if not _owner.protection._same_json(doc.get("authorization"), _owner.protection.AUTHORIZATION):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected=_owner.protection.AUTHORIZATION,
            actual=doc.get("authorization"),
            resume_ref=ref_path,
        )
    for opt_key in (
        "inventory_ref",
        "task_definitions_ref",
        "triplet_definition_ref",
        "raw_archive_index_ref",
        "frozen_a_candidates_ref",
        "historical_inventory_ref",
    ):
        if opt_key in doc:
            _owner.preflight.owned(doc[opt_key], state.observations)
    snap_ref = doc.get("snapshot_ref")
    if type(snap_ref) is not dict:
        _owner._fail(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=str(state.task_id),
            expected="snapshot_ref in protection-input document",
            actual=None,
            resume_ref=ref_path,
        )
    _owner.preflight.owned(snap_ref, state.observations)
    snap_path = snap_ref["ref"].partition("#")[0]
    snapshot, _report = _owner._load_frozen_a_snapshot(state.root, state.observations, snap_path)
    state.snapshots.append((snap_path, snapshot))
    state.matched_refs.append({"owner": owner, "ref": ref["ref"], "kind": "protection_input"})


def _observe_frozen_a_authority_references(_owner, state):
    state.snapshots: list[tuple[str, dict[str, Any]]] = []
    state.task_scopes: list[tuple[str, set[int]]] = []
    state.matched_refs: list[dict[str, Any]] = []

    for ref in state.frozen_a_refs:
        owner = ref["owner"]
        if owner not in ("frozen_a_inventory", "authority"):
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_REFERENCE,
                stage=_owner.codec.Stage.REFERENCE,
                entity_id=str(state.task_id),
                expected="policy.frozen_a_refs owner in (frozen_a_inventory, authority)",
                actual=owner,
                resume_ref=_owner.POLICY_PATH,
            )
        _owner.preflight.owned(ref, state.observations)
        ref_path = ref["ref"].partition("#")[0]
        if owner == "authority" and not ref_path.endswith(".json"):
            state.matched_refs.append({"owner": owner, "ref": ref["ref"], "kind": "authority"})
            continue
        ref_raw = state.observations.read(ref_path)
        doc = _owner._parse_frozen_json_cached(ref_raw)
        if type(doc) is not dict:
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_TYPE,
                stage=_owner.codec.Stage.SCHEMA,
                entity_id=str(state.task_id),
                expected="frozen-A JSON object",
                actual=type(doc).__name__,
                resume_ref=ref_path,
            )
        if doc.get("schema_version") == _owner.protection.SCHEMA:
            snapshot, _report = _owner._load_frozen_a_snapshot(state.root, state.observations, ref_path)
            state.snapshots.append((ref_path, snapshot))
            state.matched_refs.append({"owner": owner, "ref": ref["ref"], "kind": "protection_snapshot"})
        elif doc.get("document_version") == _owner.preflight.PROTECTION_VERSION:
            _load_frozen_a_protection_input(_owner, state, doc, ref_path, owner, ref)
        elif doc.get("schema_version") == "chapter3.task-scope.v1":
            ids = _owner._parse_task_scope(state.observations, ref_path)
            state.task_scopes.append((ref_path, ids))
            state.matched_refs.append({"owner": owner, "ref": ref["ref"], "kind": "chapter3_task_scope"})
        else:
            _owner._fail(
                _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
                stage=_owner.codec.Stage.SCHEMA,
                entity_id=str(state.task_id),
                expected="Story 1.5 protection snapshot/input or chapter3.task-scope.v1",
                actual=doc.get("schema_version") or doc.get("document_version"),
                resume_ref=ref_path,
            )


def _verify_frozen_a_task_scope(_owner, state):
    if state.observations.read(_owner.CHAPTER3_TASK_SCOPE, optional=True) is not None:
        if not any(p == _owner.CHAPTER3_TASK_SCOPE for p, _ in state.task_scopes):
            state.task_scopes.append((_owner.CHAPTER3_TASK_SCOPE, _owner._parse_task_scope(state.observations, _owner.CHAPTER3_TASK_SCOPE)))

    if not state.snapshots:
        _owner._fail(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="at least one readable Story 1.5 protection snapshot in policy.frozen_a_refs",
            actual={"matched_refs": state.matched_refs, "route_required": "B"},
            resume_ref=_owner.POLICY_PATH,
        )

    # 5. Check frozen Task ID against every chapter3-task-scope.json boundary.
    for scope_path, allowed_task_ids in state.task_scopes:
        if state.task_id not in allowed_task_ids:
            _owner._fail(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected={"task_id_in_frozen_scope": True, "route_required": "B"},
                actual={"task_id": state.task_id, "scope_path": scope_path, "route_required": "B"},
                resume_ref=scope_path,
            )
