"""Task resolver frozen a snapshot evidence."""

from __future__ import annotations


def _verify_frozen_a_task_projection(_owner, state, snap_path, snapshot):
    if snapshot.get("capture_complete") is not True:
        _owner._fail(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected={"capture_complete": True, "route_required": "B"},
            actual={"capture_complete": snapshot.get("capture_complete"), "route_required": "B"},
            resume_ref=snap_path,
        )
    snap_tasks = {row["task_id"]: row for row in snapshot["tasks"]}
    snap_candidates = {row["task_id"]: row for row in snapshot["frozen_a"]["candidates"]}
    snap_raw_index = {row["path"]: row for row in snapshot["raw_files"]}

    if state.task_id not in snap_tasks or state.task_id not in snap_candidates:
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected={"task_id_in_frozen_snapshot": True, "route_required": "B"},
            actual={"task_id": state.task_id, "snapshot": snap_path, "route_required": "B"},
            resume_ref=snap_path,
        )

    frozen_task_entry = snap_tasks[state.task_id]
    frozen_candidate = snap_candidates[state.task_id]
    blocking_reasons = frozen_candidate.get("blocking_reasons")
    if type(blocking_reasons) is not list or "historical_evidence_not_proven" in blocking_reasons:
        _owner._fail(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected={"historical_evidence_proven": True, "route_required": "B"},
            actual={"blocking_reasons": blocking_reasons, "route_required": "B"},
            resume_ref=snap_path,
        )
    frozen_def_digest = frozen_task_entry["definition_digest"]
    if frozen_candidate.get("definition_digest") != frozen_def_digest:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected=frozen_def_digest,
            actual=frozen_candidate.get("definition_digest"),
            resume_ref=snap_path,
        )
    state.verified_digests.add(frozen_def_digest)
    if len(state.verified_digests) > 1:
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="consistent frozen definition digest across policy.frozen_a_refs snapshots",
            actual=sorted(state.verified_digests),
            resume_ref=_owner.POLICY_PATH,
        )

    if state.live_task_def_digest != frozen_def_digest:
        _owner._fail(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected={"frozen_definition_digest": frozen_def_digest, "route_required": "B"},
            actual={"live_definition_digest": state.live_task_def_digest, "route_required": "B"},
            resume_ref=_owner.TRIPLET["master"],
        )
    return frozen_candidate, snap_raw_index


def _verify_frozen_a_snapshot_sources(_owner, state, frozen_candidate, snap_raw_index, snap_path):
    source_scope = frozen_candidate.get("source_scope")
    if type(source_scope) is not dict:
        _owner._fail(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="complete frozen source_scope in snapshot candidate",
            actual=source_scope,
            resume_ref=snap_path,
        )
    source_set = source_scope.get("source_set")
    if type(source_set) is not dict or type(source_set.get("path")) is not str or not source_set["path"].strip():
        _owner._fail(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected={"source_set": "object with canonical path", "route_required": "B"},
            actual={"source_set": source_set, "route_required": "B"},
            resume_ref=snap_path,
        )
    ss_path = source_set["path"]
    expected_ss_digest = source_set.get("raw_digest")
    if expected_ss_digest is not None:
        _owner.protection._checked_digest(expected_ss_digest, ss_path)
    live_ss = state.observations.read(ss_path, optional=True)
    actual_ss_digest = _owner.codec.raw_digest(live_ss) if live_ss is not None else None
    if actual_ss_digest != expected_ss_digest:
        _owner._fail(
            _owner.codec.ReasonCode.INPUT_STALE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected={"path": ss_path, "raw_digest": expected_ss_digest, "route_required": "B"},
            actual={"path": ss_path, "raw_digest": actual_ss_digest, "route_required": "B"},
            resume_ref=ss_path,
        )

    task_sources = source_scope.get("task_source_references")
    if type(task_sources) is not list or not task_sources:
        _owner._fail(
            _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
            stage=_owner.codec.Stage.BUNDLE,
            entity_id=str(state.task_id),
            expected="nonempty proven task_source_references in frozen source_scope",
            actual={"task_source_references": task_sources, "route_required": "B"},
            resume_ref=snap_path,
        )
    for sref in task_sources:
        if type(sref) is not dict or sref.get("state") != "present" or type(sref.get("path")) is not str:
            _owner._fail(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected="present frozen task source reference",
                actual=sref,
                resume_ref=snap_path,
            )
        src_path = sref["path"]
        archived_row = snap_raw_index.get(src_path)
        if archived_row is None or not archived_row.get("exists") or not archived_row.get("raw_digest"):
            _owner._fail(
                _owner.codec.ReasonCode.IDENTITY_UNPROVABLE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected="archived raw digest for frozen task source",
                actual=src_path,
                resume_ref=snap_path,
            )
        live_src = state.observations.read(src_path)
        actual_src_digest = _owner.codec.raw_digest(live_src)
        if actual_src_digest != archived_row["raw_digest"]:
            _owner._fail(
                _owner.codec.ReasonCode.INPUT_STALE,
                stage=_owner.codec.Stage.BUNDLE,
                entity_id=str(state.task_id),
                expected={"path": src_path, "raw_digest": archived_row["raw_digest"], "route_required": "B"},
                actual={"path": src_path, "raw_digest": actual_src_digest, "route_required": "B"},
                resume_ref=src_path,
            )


def _verify_frozen_a_candidate_snapshots(_owner, state):
    state.verified_digests: set[str] = set()
    for snap_path, snapshot in state.snapshots:
        frozen_candidate, snap_raw_index = _verify_frozen_a_task_projection(_owner, state, snap_path, snapshot)
        _verify_frozen_a_snapshot_sources(_owner, state, frozen_candidate, snap_raw_index, snap_path)
