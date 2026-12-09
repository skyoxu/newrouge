"""Observability jsonl rows."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _decode_observability_jsonl_rows(_owner, agg, text, rel, loc):
    all_lines = text.splitlines()
    if len(all_lines) > _owner.MAX_JSONL_LINES:
        agg.add_data_gap({
            "kind": "bounded_scan_truncated",
            "locator": rel,
            "reason_code": _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD.value,
            "detail": f"JSONL lines truncated at limit={_owner.MAX_JSONL_LINES} (total={len(all_lines)})",
            "limit": _owner.MAX_JSONL_LINES,
            "total_entries": len(all_lines),
        })

    rows: list[tuple[int, dict[str, Any]]] = []
    for line_no, raw_line in enumerate(all_lines[:_owner.MAX_JSONL_LINES], start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            parsed = _owner.codec.strict_json_loads(stripped)
        except _owner.codec.CodecError as err:
            d = err.diagnostic
            diag = _owner._make_diag(
                d.reason_code, d.stage, f"{rel}:{line_no}", d.expected, d.actual, rel,
                original_locator=loc,
            )
            agg.add_diagnostic(diag)
            agg.add_data_gap({"kind": "corrupt_jsonl_line", "locator": f"{rel}:{line_no}", "reason_code": diag["reason_code"], "detail": str(d.actual)})
            continue
        if not isinstance(parsed, dict):
            diag = _owner._make_diag(
                _owner.codec.ReasonCode.INVALID_TYPE, _owner.codec.Stage.DECODE, f"{rel}:{line_no}",
                "JSON object line", type(parsed).__name__, rel,
                original_locator=loc,
            )
            agg.add_diagnostic(diag)
            agg.add_data_gap({"kind": "corrupt_jsonl_line", "locator": f"{rel}:{line_no}", "reason_code": diag["reason_code"], "detail": type(parsed).__name__})
            continue
        if "schema_version" in parsed:
            sv = parsed.get("schema_version")
            if type(sv) is not str or sv not in _owner._KNOWN_SCHEMA_VERSIONS:
                diag = _owner._make_diag(
                    _owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.codec.Stage.SCHEMA, f"{rel}:{line_no}",
                    "known B-route or runtime schema_version", sv, rel,
                    original_locator=loc,
                    explicit_category="unknown_version",
                )
                agg.add_diagnostic(diag)
                agg.add_data_gap({"kind": "unknown_schema_version", "locator": f"{rel}:{line_no}", "reason_code": diag["reason_code"], "detail": str(sv)})
                continue
        rows.append((line_no, parsed))
    return rows


def _read_strict_jsonl(
    _owner,
    agg: _Aggregator,
    path: Path,
) -> tuple[list[tuple[int, dict[str, Any]]], str | None, str]:
    """Read a JSONL file strictly line-by-line; corrupt lines or unknown schema_version emit diagnostics & data_gaps."""
    root = agg.root
    rel = _owner._rel_posix(root, path)
    try:
        _owner._check_ancestors_no_reparse(root, path)
    except ValueError as exc:
        diag = _owner._make_diag(
            _owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, rel,
            "regular JSONL file and ancestors without symlink or reparse point", str(exc)[:200], rel,
            original_locator=_owner._locator(rel, None),
        )
        agg.add_diagnostic(diag)
        agg.add_data_gap({"kind": "unsafe_path", "locator": rel, "reason_code": diag["reason_code"], "detail": str(exc)[:200]})
        return [], None, rel
    if not _owner.os.path.lexists(path):
        return [], None, rel
    if not path.is_file():
        return [], None, rel
    try:
        raw = path.read_bytes()
    except OSError as exc:
        diag = _owner._make_diag(
            _owner.codec.ReasonCode.READ_ERROR, _owner.codec.Stage.PATH, rel,
            "readable JSONL events log", str(exc)[:200], rel,
            original_locator=_owner._locator(rel, None),
        )
        agg.add_diagnostic(diag)
        agg.add_data_gap({"kind": "read_error", "locator": rel, "reason_code": diag["reason_code"], "detail": str(exc)[:200]})
        return [], None, rel

    sha = _owner._sha256_bytes(raw)
    loc = _owner._locator(rel, sha)
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        diag = _owner._make_diag(
            _owner.codec.ReasonCode.INVALID_UTF8, _owner.codec.Stage.DECODE, rel,
            "UTF-8 JSONL file", str(exc)[:200], rel,
            original_locator=loc,
        )
        agg.add_diagnostic(diag)
        agg.add_data_gap({"kind": "corrupt_jsonl", "locator": rel, "reason_code": diag["reason_code"], "detail": "invalid UTF-8"})
        return [], sha, rel

    rows = _decode_observability_jsonl_rows(_owner, agg, text, rel, loc)
    return rows, sha, rel
