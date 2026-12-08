"""Task resolver frozen a snapshot read."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _load_frozen_a_snapshot(
    _owner, root: Path, observations: preflight.Observations, snapshot_path: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Verify a Story 1.5 protection snapshot and record all its archive bytes in Observations."""
    snap_raw = observations.read(snapshot_path)
    snap_dg = _owner.codec.raw_digest(snap_raw)
    parent = snapshot_path.rsplit("/", 1)[0] + "/" if "/" in snapshot_path else ""
    report_raw = observations.read(parent + "report.json", optional=True)
    report_dg = _owner.codec.raw_digest(report_raw) if report_raw is not None else None

    with _owner._FROZEN_CACHE_LOCK:
        snapshot_items = tuple(_owner._VERIFIED_SNAPSHOT_BY_DIGEST.items())
    if any(k[0] == snapshot_path and k[1] == snap_dg and k[3] == report_dg for k, _v in snapshot_items):
        inv_raw_opt = observations.read(parent + "inventory.json", optional=True)
        if inv_raw_opt is not None:
            inv_dg_opt = _owner.codec.raw_digest(inv_raw_opt)
            matching = next(
                (
                    (k, v) for k, v in snapshot_items
                    if k[0] == snapshot_path and k[1] == snap_dg and k[2] == inv_dg_opt and k[3] == report_dg
                ),
                None,
            )
            if matching is not None:
                cached_snap = matching[1][0]
                artifact_digests: list[tuple[str, str]] = []
                all_present = True
                for row in cached_snap["raw_files"]:
                    if row.get("exists") is True and row.get("artifact"):
                        art_raw_opt = observations.read(parent + row["artifact"], optional=True)
                        if art_raw_opt is None:
                            all_present = False
                            break
                        artifact_digests.append((row["artifact"], _owner.codec.raw_digest(art_raw_opt)))
                if all_present:
                    cache_key = (snapshot_path, snap_dg, inv_dg_opt, report_dg, tuple(artifact_digests))
                    with _owner._FROZEN_CACHE_LOCK:
                        cached_verified = _owner._VERIFIED_SNAPSHOT_BY_DIGEST.get(cache_key)
                    if cached_verified is not None:
                        # Public boundary: never hand out the shared cached objects.
                        return _owner.deepcopy(cached_verified[0]), _owner.deepcopy(cached_verified[1])

    obs_from_snap: dict[str, bytes] = {}
    snapshot, report, _raw_files = _owner.protection._load_snapshot(
        root, snapshot_path, _readonly=True, _observed_out=obs_from_snap
    )
    observations.merge_verified(obs_from_snap)
    inv_raw = obs_from_snap.get(parent + "inventory.json")
    if inv_raw is None:
        inv_raw = observations.read(parent + "inventory.json")
    inv_dg = _owner.codec.raw_digest(inv_raw)
    report_raw2 = observations.read(parent + "report.json", optional=True)
    report_dg2 = _owner.codec.raw_digest(report_raw2) if report_raw2 is not None else None
    verified_digests: list[tuple[str, str]] = []
    for row in snapshot["raw_files"]:
        if row.get("exists") is True and row.get("artifact"):
            art_rel = parent + row["artifact"]
            art_raw = obs_from_snap.get(art_rel)
            if art_raw is None:
                art_raw = observations.read(art_rel)
            verified_digests.append((row["artifact"], _owner.codec.raw_digest(art_raw)))
    cache_key = (snapshot_path, snap_dg, inv_dg, report_dg2, tuple(verified_digests))
    stored_verified = (_owner.deepcopy(snapshot), _owner.deepcopy(report))
    with _owner._FROZEN_CACHE_LOCK:
        if cache_key not in _owner._VERIFIED_SNAPSHOT_BY_DIGEST and len(_owner._VERIFIED_SNAPSHOT_BY_DIGEST) >= _owner._FROZEN_CACHE_MAX:
            _owner._VERIFIED_SNAPSHOT_BY_DIGEST.pop(next(iter(_owner._VERIFIED_SNAPSHOT_BY_DIGEST)), None)
        _owner._VERIFIED_SNAPSHOT_BY_DIGEST[cache_key] = stored_verified
    # The protection owner returned shared read-only objects; hand out copies.
    return _owner.deepcopy(snapshot), _owner.deepcopy(report)


def _parse_task_scope(_owner, observations: preflight.Observations, scope_path: str) -> set[int]:
    raw = observations.read(scope_path)
    scope_doc = _owner.codec.strict_json_loads(raw)
    if (
        type(scope_doc) is not dict
        or scope_doc.get("schema_version") != "chapter3.task-scope.v1"
        or scope_doc.get("mode") != "reconcile-existing-only"
    ):
        _owner._fail(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            stage=_owner.codec.Stage.SCHEMA,
            expected="chapter3.task-scope.v1 with mode=reconcile-existing-only",
            actual=scope_doc.get("schema_version") if type(scope_doc) is dict else type(scope_doc).__name__,
            resume_ref=scope_path,
        )
    if scope_doc.get("master_path") not in (None, _owner.TRIPLET["master"]):
        _owner._fail(
            _owner.codec.ReasonCode.MAPPING_MISMATCH,
            stage=_owner.codec.Stage.SCHEMA,
            expected=_owner.TRIPLET["master"],
            actual=scope_doc.get("master_path"),
            resume_ref=scope_path,
        )
    try:
        return _owner.chapter3_task_scope.allowed_ids(scope_doc)
    except (KeyError, TypeError, ValueError) as error:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            stage=_owner.codec.Stage.SCHEMA,
            expected="valid chapter3-task-scope.json allowed_numeric_task_ids",
            actual=str(error),
            resume_ref=scope_path,
        )
    return set()
