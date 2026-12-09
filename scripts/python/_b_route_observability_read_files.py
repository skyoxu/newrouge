"""Observability read files."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _safe_children(
    _owner,
    directory: Path,
    agg: _Aggregator,
    *,
    dirs_only: bool,
    files_only: bool,
    limit: int,
    sort_by_mtime_desc: bool,
) -> list[Path]:
    """Bounded one-level directory listing with ancestor + child reparse-point checks (never rglob)."""
    root = agg.root
    try:
        _owner._check_ancestors_no_reparse(root, directory)
    except ValueError as exc:
        rel = _owner._rel_posix(root, directory)
        diag = _owner._make_diag(
            _owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, rel,
            "directory and ancestors without symlink or reparse point", str(exc)[:200], rel,
            original_locator=_owner._locator(rel, None),
        )
        agg.add_diagnostic(diag)
        agg.add_data_gap({"kind": "unsafe_path", "locator": rel, "reason_code": diag["reason_code"], "detail": str(exc)[:200]})
        return []
    if not _owner.os.path.lexists(directory):
        return []
    if not directory.is_dir():
        return []
    entries: list[tuple[int, str, Path]] = []
    try:
        with _owner.os.scandir(directory) as it:
            for entry in it:
                child = Path(entry.path)
                try:
                    _owner.inventory.no_reparse(child)
                except ValueError as exc:
                    rel = _owner._rel_posix(root, child)
                    diag = _owner._make_diag(
                        _owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, rel,
                        "entry without symlink or reparse point", str(exc)[:200], rel,
                        original_locator=_owner._locator(rel, None),
                    )
                    agg.add_diagnostic(diag)
                    agg.add_data_gap({"kind": "unsafe_path", "locator": rel, "reason_code": diag["reason_code"], "detail": str(exc)[:200]})
                    continue
                is_dir = child.is_dir()
                if dirs_only and not is_dir:
                    continue
                if files_only and is_dir:
                    continue
                try:
                    mtime_ns = child.lstat().st_mtime_ns
                except OSError:
                    mtime_ns = 0
                entries.append((mtime_ns, entry.name, child))
    except OSError as exc:
        rel = _owner._rel_posix(root, directory)
        diag = _owner._make_diag(
            _owner.codec.ReasonCode.READ_ERROR, _owner.codec.Stage.PATH, rel,
            "readable log directory", str(exc)[:200], rel,
            original_locator=_owner._locator(rel, None),
        )
        agg.add_diagnostic(diag)
        agg.add_data_gap({"kind": "unreadable_directory", "locator": rel, "reason_code": diag["reason_code"], "detail": str(exc)[:200]})
        return []
    if sort_by_mtime_desc:
        entries.sort(key=lambda row: (row[0], row[1]), reverse=True)
    else:
        entries.sort(key=lambda row: row[1], reverse=True)
    if len(entries) > limit:
        rel = _owner._rel_posix(root, directory)
        agg.add_data_gap({
            "kind": "bounded_scan_truncated",
            "locator": rel,
            "reason_code": _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD.value,
            "detail": f"directory listing truncated at limit={limit} (total={len(entries)})",
            "limit": limit,
            "total_entries": len(entries),
        })
    return [row[2] for row in entries[:limit]]


def _read_strict_json(
    _owner,
    agg: _Aggregator,
    path: Path,
    *,
    validate_schema_version: bool,
) -> tuple[dict[str, Any] | None, str | None, str]:
    """Read and strict-decode a JSON object file; emit deduplicated diagnostics on reparse/corruption/unknown schema."""
    root = agg.root
    rel = _owner._rel_posix(root, path)
    try:
        _owner._check_ancestors_no_reparse(root, path)
    except ValueError as exc:
        diag = _owner._make_diag(
            _owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, rel,
            "regular JSON file and ancestors without symlink or reparse point", str(exc)[:200], rel,
            original_locator=_owner._locator(rel, None),
        )
        agg.add_diagnostic(diag)
        agg.add_data_gap({"kind": "unsafe_path", "locator": rel, "reason_code": diag["reason_code"], "detail": str(exc)[:200]})
        return None, None, rel
    if not _owner.os.path.lexists(path):
        return None, None, rel
    if not path.is_file():
        return None, None, rel
    try:
        raw = path.read_bytes()
    except OSError as exc:
        diag = _owner._make_diag(
            _owner.codec.ReasonCode.READ_ERROR, _owner.codec.Stage.PATH, rel,
            "readable JSON artifact", str(exc)[:200], rel,
            original_locator=_owner._locator(rel, None),
        )
        agg.add_diagnostic(diag)
        agg.add_data_gap({"kind": "read_error", "locator": rel, "reason_code": diag["reason_code"], "detail": str(exc)[:200]})
        return None, None, rel

    sha = _owner._sha256_bytes(raw)
    loc = _owner._locator(rel, sha)
    try:
        data = _owner.codec.strict_json_loads(raw)
    except _owner.codec.CodecError as err:
        d = err.diagnostic
        diag = _owner._make_diag(
            d.reason_code, d.stage, rel, d.expected, d.actual, rel,
            original_locator=loc,
        )
        agg.add_diagnostic(diag)
        agg.add_data_gap({"kind": "corrupt_json", "locator": rel, "reason_code": diag["reason_code"], "detail": str(d.actual)})
        return None, sha, rel

    if not isinstance(data, dict):
        diag = _owner._make_diag(
            _owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.CONTENT, rel,
            "JSON object artifact", type(data).__name__, rel,
            original_locator=loc,
        )
        agg.add_diagnostic(diag)
        agg.add_data_gap({"kind": "corrupt_json", "locator": rel, "reason_code": diag["reason_code"], "detail": type(data).__name__})
        return None, sha, rel

    if validate_schema_version and "schema_version" in data:
        sv = data.get("schema_version")
        if type(sv) is not str or sv not in _owner._KNOWN_SCHEMA_VERSIONS:
            diag = _owner._make_diag(
                _owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.codec.Stage.SCHEMA, rel,
                "known B-route or runtime schema_version", sv, rel,
                original_locator=loc,
                explicit_category="unknown_version",
            )
            agg.add_diagnostic(diag)
            agg.add_data_gap({"kind": "unknown_schema_version", "locator": rel, "reason_code": diag["reason_code"], "detail": str(sv)})
    return data, sha, rel
