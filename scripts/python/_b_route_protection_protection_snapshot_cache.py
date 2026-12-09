"""Protection snapshot cache."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_snapshot_uncached(_owner, root: Path, path: str, data: bytes, data_dg: str, rules_dg: str, parent: str, artifact: Any, observed: dict[str, bytes], read_artifact: Any) -> tuple[dict, dict, dict[str, bytes]]:
    snapshot = _owner.codec.strict_json_loads(data)
    if type(snapshot) is not dict or snapshot.get("schema_version") != _owner.SCHEMA:
        _owner._fail(_owner.codec.ReasonCode.UNKNOWN_SCHEMA, path, _owner.SCHEMA,
              snapshot.get("schema_version") if type(snapshot) is dict else type(snapshot).__name__)
    if snapshot.get("content_codec") != _owner.codec.CODEC_VERSION or snapshot.get("projection_codec") != _owner.codec.PROJECTION_CODEC:
        _owner._fail(_owner.codec.ReasonCode.UNKNOWN_CODEC_VERSION, path, [_owner.codec.CODEC_VERSION, _owner.codec.PROJECTION_CODEC],
              [snapshot.get("content_codec"), snapshot.get("projection_codec")])
    if not _owner._same_json(snapshot.get("authorization"), _owner.AUTHORIZATION):
        _owner._fail(_owner.codec.ReasonCode.CONFLICT, path, _owner.AUTHORIZATION, snapshot.get("authorization"))
    expected = _owner._checked_digest(snapshot.get("snapshot_digest"), path)
    actual = _owner.codec.canonical_digest({key: value for key, value in snapshot.items() if key != "snapshot_digest"})
    if actual != expected:
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, path, expected, actual)
    inv_ref = snapshot.get("inventory")
    if type(inv_ref) is not dict or inv_ref.get("artifact") != "inventory.json":
        _owner._fail(_owner.codec.ReasonCode.INVALID_REFERENCE, path, "inventory.json artifact", inv_ref)
    inv_data = observed.get(artifact("inventory.json"))
    if inv_data is None:
        inv_data = read_artifact(artifact("inventory.json"))
    if _owner.codec.raw_digest(inv_data) != inv_ref.get("raw_digest"):
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, artifact("inventory.json"), inv_ref.get("raw_digest"), _owner.codec.raw_digest(inv_data))
    report = _owner.codec.strict_json_loads(inv_data)
    _owner._inventory_identity(report)
    if (inv_ref.get("content_identity") != report["content_identity"]
            or inv_ref.get("adoptable") is not (report.get("adoptable") is True)
            or not _owner._same_json(inv_ref.get("diagnostics"), report.get("diagnostics"))):
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, path, "original inventory metadata", "different snapshot metadata")
    original = _owner._inventory_rows(report)
    raw_files, observations, expected_list = _owner._verify_snapshot_raw_files(
        path, snapshot, original, artifact, read_artifact
    )
    triplet, tasks, cumulative, frozen = _owner._materials(report, raw_files)
    for field, actual_value in (("triplet", triplet), ("tasks", tasks), ("cumulative", cumulative), ("frozen_a", frozen)):
        if not _owner._same_json(snapshot.get(field), actual_value):
            _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, path, "raw-derived " + field, "different " + field)
    from _b_route_initial_legacy import summary, verify_live
    if not _owner._same_json(snapshot.get("legacy_manifest_requirement"), summary(report)):
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, path, "raw-derived initial legacy boundary", "different boundary summary")
    if snapshot.get("status_authority") != _owner.inventory.TRIPLET["master"]:
        _owner._fail(_owner.codec.ReasonCode.CONFLICT, path, _owner.inventory.TRIPLET["master"], snapshot.get("status_authority"))
    if snapshot.get("stable") is not True or not _owner._same_json(snapshot.get("diagnostics"), []):
        _owner._fail(_owner.codec.ReasonCode.FILE_CHANGED, path, "stable raw collection without capture errors", "invalid or unstable snapshot")
    if snapshot.get("capture_complete") is not (report.get("adoptable") is True):
        _owner._fail(_owner.codec.ReasonCode.CONFLICT, path, "capture completeness derived from inventory", snapshot.get("capture_complete"))
    allowed_extra = _owner._verify_snapshot_history(path, snapshot, raw_files)
    if set(observations) - set(original) - allowed_extra:
        _owner._fail(_owner.codec.ReasonCode.INVALID_REFERENCE, path, "only current and historical raw closure", "unexplained archived inputs")
    verify_live(root, report, exclude=parent)
    cpu_entry = (_owner.copy.deepcopy(snapshot), _owner.copy.deepcopy(report), tuple(expected_list))
    with _owner._PROTECTION_CACHE_LOCK:
        if len(_owner._SNAPSHOT_CPU_CACHE) >= 8:
            _owner._SNAPSHOT_CPU_CACHE.clear()
        _owner._SNAPSHOT_CPU_CACHE[(data_dg, _owner.codec.raw_digest(inv_data), rules_dg)] = cpu_entry
    return snapshot, report, raw_files


def _load_snapshot(_owner, root: Path, path: str, *, _readonly: bool, _observed_out: dict[str, bytes] | None) -> tuple[dict, dict, dict[str, bytes]]:
    import _b_route_commit as commit
    with commit.pass_cache_scope():
        data = _owner._read(root, path)
        observed = {path: data}
        def read_artifact(source: str) -> bytes:
            raw = _owner._read(root, source)
            if source in observed and observed[source] != raw:
                _owner._fail(_owner.codec.ReasonCode.FILE_CHANGED, source, _owner.codec.raw_digest(observed[source]), _owner.codec.raw_digest(raw))
            observed[source] = raw
            return raw

        parent = path.rsplit("/", 1)[0] if "/" in path else ""
        def artifact(name: str) -> str:
            return parent + "/" + name if parent else name

        data_dg = _owner.codec.raw_digest(data)
        rules_dg = _owner.codec.canonical_digest(_owner.inventory.rule_identity())
        cpu_hit = None
        with _owner._PROTECTION_CACHE_LOCK:
            cpu_keys = tuple(_owner._SNAPSHOT_CPU_CACHE)
        if any(k[0] == data_dg and k[2] == rules_dg for k in cpu_keys):
            inv_data_fast = read_artifact(artifact("inventory.json"))
            with _owner._PROTECTION_CACHE_LOCK:
                cpu_hit = _owner._SNAPSHOT_CPU_CACHE.get((data_dg, _owner.codec.raw_digest(inv_data_fast), rules_dg))

        if cpu_hit is not None:
            cached_snap, cached_rep, expected_artifacts = cpu_hit
            raw_files: dict[str, bytes] = {}
            for source, art_rel, exp_size, exp_dg in expected_artifacts:
                raw = read_artifact(artifact(art_rel))
                if len(raw) != exp_size or _owner.codec.raw_digest(raw) != exp_dg:
                    _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, source, exp_dg, _owner.codec.raw_digest(raw))
                raw_files[source] = raw
            from _b_route_initial_legacy import verify_live
            verify_live(root, cached_rep, exclude=parent)
            snapshot = cached_snap if _readonly else _owner.copy.deepcopy(cached_snap)
            report = cached_rep if _readonly else _owner.copy.deepcopy(cached_rep)
        else:
            snapshot, report, raw_files = _owner._verify_snapshot_uncached(
                root, path, data, data_dg, rules_dg, parent, artifact, observed, read_artifact
            )

    with commit.pass_cache_scope(fresh=True):
        for source, original_data in observed.items():
            current_data = _owner._read(root, source)
            if current_data != original_data:
                _owner._fail(_owner.codec.ReasonCode.FILE_CHANGED, source, _owner.codec.raw_digest(original_data), _owner.codec.raw_digest(current_data))
    if _observed_out is not None:
        _observed_out.update(observed)
    return snapshot, report, raw_files


def _verification_summary(_owner, snapshot_path: str, snapshot: dict | None) -> dict:
    result = {"ok": snapshot is not None, "claim": "protection_archive_integrity_only", "path": snapshot_path,
        "snapshot_digest": None, "diagnostics": [], "authorization": dict(_owner.AUTHORIZATION)}
    if snapshot is not None:
        result.update(snapshot_digest=snapshot["snapshot_digest"], capture_complete=snapshot["capture_complete"],
            unresolved_inventory_diagnostics=snapshot["inventory"]["diagnostics"],
            legacy_manifest_requirement=_owner.copy.deepcopy(snapshot["legacy_manifest_requirement"]),
            initial_live_boundary_checked=snapshot["legacy_manifest_requirement"]["state"] == "initially_absent")
    return result


def verify_protection(_owner, root: Path, snapshot_path: str) -> dict:
    """Rebuild from archived bytes, not from a snapshot's self-reported hashes."""
    result = _owner._verification_summary(snapshot_path)
    try:
        snapshot, _report, _raw = _owner._load_snapshot(_owner.Path(root).absolute(), snapshot_path)
        result = _owner._verification_summary(snapshot_path, snapshot)
    except _owner.codec.CodecError as error:
        result["diagnostics"].append(error.diagnostic.to_dict())
    except (KeyError, TypeError, ValueError, OSError) as error:
        result["diagnostics"].append(_owner._diagnostic(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, snapshot_path,
            "complete supported protection archive", type(error).__name__))
    return result
