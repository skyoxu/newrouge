"""Report write."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def write_alignment_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write an optional alignment audit report strictly under non-reserved logs/**/*.json without overwrite."""
    target, cleaned, root_path = _owner.validate_alignment_report_path(root, report_rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        _owner.observability._check_ancestors_no_reparse(root_path, target)
        _owner.inventory.no_reparse(target)
    except ValueError as exc:
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            "report",
            "report parent and target without symlink or reparse point",
            str(exc)[:200],
            cleaned,
        )) from exc
    payload["report_path"] = cleaned
    data = (_owner.json.dumps(payload, ensure_ascii=True, allow_nan=False, indent=2, sort_keys=False) + "\n").encode("utf-8")
    try:
        with open(target, "xb") as handle:
            handle.write(data)
    except FileExistsError as exc:
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.TARGET,
            "report",
            "non-existing report path (no overwrite)",
            cleaned,
            cleaned,
        )) from exc
    except OSError as exc:
        raise _owner.codec.CodecError(_owner.codec.Diagnostic(
            _owner.codec.ReasonCode.READ_ERROR,
            _owner.codec.Stage.TARGET,
            "report",
            "writable non-reserved report path",
            str(exc)[:200],
            cleaned,
        )) from exc
    return target
