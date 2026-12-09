"""Report validation and write."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def validate_closeout_report_path(_owner, root: Path | str, report_rel: Any) -> tuple[Path, str, Path]:
    """Validate optional --report path strictly under non-reserved logs/**/*.json without overwrite."""
    target, cleaned, root_path = _owner.observability.validate_reserved_log_write_path(
        root, report_rel, suffix=".json", field="report",
    )
    if _owner._is_closeout_reserved_report_path(cleaned):
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            "path outside reserved operational and producer log directories",
            cleaned,
            entity_id="report",
            resume_ref=cleaned,
            stage=_owner.codec.Stage.PATH,
        )
    if _owner.os.path.lexists(target):
        _owner._fail(
            _owner.codec.ReasonCode.CONFLICT,
            "non-existing report path (no overwrite)",
            cleaned,
            entity_id="report",
            resume_ref=cleaned,
            stage=_owner.codec.Stage.TARGET,
        )
    return target, cleaned, root_path


def write_closeout_report(_owner, root: Path | str, report_rel: str, payload: dict[str, Any]) -> Path:
    """Write optional --report strictly under non-reserved logs/**/*.json with exclusive xb + no_reparse."""
    target, cleaned, root_path = _owner.validate_closeout_report_path(root, report_rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        _owner.observability._check_ancestors_no_reparse(root_path, target)
        _owner.inventory.no_reparse(target)
    except ValueError as exc:
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            "report parent and target without symlink or reparse point",
            str(exc)[:200],
            entity_id="report",
            resume_ref=cleaned,
            stage=_owner.codec.Stage.PATH,
        )
    out = _owner.deepcopy(payload)
    out["report_path"] = cleaned
    data = (_owner.json.dumps(out, ensure_ascii=True, allow_nan=False, indent=2, sort_keys=False) + "\n").encode("utf-8")
    try:
        with open(target, "xb") as handle:
            handle.write(data)
            handle.flush()
            _owner.os.fsync(handle.fileno())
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
