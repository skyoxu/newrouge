"""Input set manifest inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _decouple_manifest_blocker_status(_owner, doc, entity_id, manifest_rel, master_tasks):
    coverage = doc.get("coverage")
    declared_blockers: list[int] = []
    if type(coverage) is dict and "blocking_task_ids" in coverage:
        raw_blockers = coverage["blocking_task_ids"]
        if type(raw_blockers) is not list or any(type(item) is not int or item < 1 for item in raw_blockers):
            _owner._fail(
                _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
                stage=_owner.codec.Stage.SCHEMA,
                entity_id=entity_id,
                expected="list of positive integer Task IDs in coverage.blocking_task_ids",
                actual=raw_blockers,
                resume_ref=manifest_rel,
            )
        if len(raw_blockers) != len(set(raw_blockers)):
            _owner._fail(
                _owner.codec.ReasonCode.MAPPING_MISMATCH,
                stage=_owner.codec.Stage.SCHEMA,
                entity_id=entity_id,
                expected="unique Task IDs in coverage.blocking_task_ids",
                actual=raw_blockers,
                resume_ref=manifest_rel,
            )
        declared_blockers = list(raw_blockers)

    # Synthesize a status-decoupled tasks.json view for native _mvg_manifest.validate_manifest
    # so advancing a sibling Flow Task's live status to "done" never invalidates the manifest,
    # while preserving exact Task existence, dedicated-owner, and non-scoped blocker checks.
    blocker_set = set(declared_blockers)
    decoupled_master = {
        "master": {
            "tasks": [
                {
                    "id": tid,
                    "status": "pending" if tid in blocker_set else "done",
                }
                for tid in sorted(master_tasks)
            ]
        }
    }
    decoupled_tasks_bytes = _owner._json_raw_bytes(decoupled_master)
    return decoupled_tasks_bytes


def _validate_mvg_manifest_decoupled(
    _owner,
    *,
    root: Path,
    manifest_rel: str,
    manifest_raw: bytes,
    observations: preflight.Observations,
    master_tasks: dict[int, dict[str, Any]],
    entity_id: str,
    candidate_overlay: dict[str, bytes] | None,
) -> tuple[dict[str, Any], str]:
    """Validate MVG manifest structure, flows, tests, files, and Task existence decoupled from live Task status."""
    doc = _owner.codec.strict_json_loads(manifest_raw)
    if type(doc) is not dict:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=entity_id,
            expected="MVG manifest JSON object",
            actual=type(doc).__name__,
            resume_ref=manifest_rel,
        )
    decoupled_tasks_bytes = _decouple_manifest_blocker_status(_owner, doc, entity_id, manifest_rel, master_tasks)

    def _observed_read(rel_path: str) -> bytes | None:
        norm = _owner.preflight.path(rel_path)
        if norm == _owner.resolver.TRIPLET["master"]:
            return decoupled_tasks_bytes
        if candidate_overlay and norm in candidate_overlay:
            return candidate_overlay[norm]
        return observations.read(norm, optional=True)

    errors = _owner.mvg_manifest.validate_manifest(root, doc, executable=False, read_bytes=_observed_read)
    if errors:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=entity_id,
            expected="valid MVG integration manifest (schema/flows/tests/files/tasks)",
            actual={"manifest_path": manifest_rel, "errors": errors},
            resume_ref=manifest_rel,
        )

    m_sha = _owner.mvg_manifest.manifest_sha256(manifest_raw)
    return doc, m_sha
