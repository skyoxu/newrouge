"""Protection snapshot validation."""

from __future__ import annotations

from typing import Any


def _verify_snapshot_raw_files(_owner, path: str, snapshot: dict, original: dict[str, dict], artifact: Any, read_artifact: Any) -> tuple[dict[str, bytes], dict[str, dict], list[tuple[str, str, int, str]]]:
    raw_files: dict[str, bytes] = {}
    observations: dict[str, dict] = {}
    expected_list: list[tuple[str, str, int, str]] = []
    if type(snapshot.get("raw_files")) is not list:
        _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, path, "complete raw archive index", snapshot.get("raw_files"))
    for row in snapshot["raw_files"]:
        if type(row) is not dict:
            _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, path, "raw archive observation", row)
        source = row.get("path")
        try:
            _owner.inventory.canonical_path(source, allow_logs=True)
        except ValueError:
            _owner._fail(_owner.codec.ReasonCode.UNSAFE_PATH, str(source), "original canonical path", source)
        if source.casefold() in {key.casefold() for key in observations}:
            _owner._fail(_owner.codec.ReasonCode.CONFLICT, source, "unique archived original paths", source)
        observations[source] = row
        if row.get("exists") is False:
            if any(row.get(field) is not None for field in ("raw_digest", "canonical_digest", "size_bytes", "artifact")):
                _owner._fail(_owner.codec.ReasonCode.INVALID_REFERENCE, source, "no fabricated identity for missing bytes", row)
            continue
        if row.get("exists") is not True:
            _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, source, "boolean exists", row.get("exists"))
        digest = _owner._checked_digest(row.get("raw_digest"), source)
        if row.get("artifact") != "raw/" + digest[7:] + ".bin":
            _owner._fail(_owner.codec.ReasonCode.UNSAFE_PATH, source, "content-addressed raw archive path", row.get("artifact"))
        raw = read_artifact(artifact(row["artifact"]))
        if _owner.codec.raw_digest(raw) != digest or not _owner._same_json(len(raw), row.get("size_bytes")):
            _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, source, digest, _owner.codec.raw_digest(raw))
        canonical = None
        if source.endswith(".json"):
            try:
                canonical = _owner.codec.canonical_digest(_owner.codec.strict_json_loads(raw))
            except _owner.codec.CodecError:
                pass
        if canonical != row.get("canonical_digest"):
            _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, source, row.get("canonical_digest"), canonical)
        raw_files[source] = raw
        expected_list.append((source, row["artifact"], len(raw), digest))
    if not set(original) <= set(observations):
        _owner._fail(_owner.codec.ReasonCode.MISSING_REQUIRED_FIELD, path, "full original inventory archive index", sorted(set(original) - set(observations)))
    for source, row in original.items():
        archived = observations[source]
        if (archived["exists"] is not row["exists"] or archived.get("raw_digest") != row["raw_sha256"]
                or not _owner._same_json(archived.get("roles"), row.get("roles"))):
            _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, source, row, archived)
    return raw_files, observations, expected_list


def _verify_snapshot_history(_owner, path: str, snapshot: dict, raw_files: dict[str, bytes]) -> set[str]:
    history = snapshot.get("historical_inventory")
    if history is None:
        return set()
    if type(history) is not dict or history.get("current_proof") is not False:
        _owner._fail(_owner.codec.ReasonCode.INVALID_REFERENCE, path, "historical backlink without current proof", history)
    source = history.get("path")
    if source not in raw_files or _owner.codec.raw_digest(raw_files[source]) != history.get("raw_digest"):
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, source, "archived historical report", "missing or mismatched report")
    previous = _owner.codec.strict_json_loads(raw_files[source])
    _owner._inventory_identity(previous)
    if (history.get("integrity_verified") is not True
            or history.get("content_identity") != previous["content_identity"]
            or history.get("original_adoptable") is not previous["adoptable"]
            or not _owner._same_json(history.get("original_diagnostics"), previous["diagnostics"])
            or not _owner._same_json(history.get("diagnostics"), [])):
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, source, "historical metadata rebuilt from archived report", "different historical metadata")
    allowed_extra = set(_owner._inventory_rows(previous)) | {source}
    comparisons = history.get("input_comparison")
    if type(comparisons) is not list or len(comparisons) != len(previous["inputs"]):
        _owner._fail(_owner.codec.ReasonCode.MISSING_REQUIRED_FIELD, source, "complete historical input comparison", "incomplete comparison")
    previous_rows = _owner._inventory_rows(previous)
    seen: set[str] = set()
    for item in comparisons:
        original_path = item.get("path") if type(item) is dict else None
        if original_path not in previous_rows or original_path in seen:
            _owner._fail(_owner.codec.ReasonCode.INVALID_REFERENCE, source, "unique historical input comparison", original_path)
        seen.add(original_path)
        archived_raw = raw_files.get(original_path)
        current_digest = _owner.codec.raw_digest(archived_raw) if archived_raw is not None else None
        expected_digest = previous_rows[original_path]["raw_sha256"]
        expected_state = "missing-or-unreadable" if archived_raw is None else ("unchanged" if current_digest == expected_digest else "changed")
        if (item.get("expected_raw_digest") != expected_digest or item.get("current_raw_digest") != current_digest
                or item.get("state") != expected_state):
            _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, source, "raw-derived historical difference", item)
    return allowed_extra
