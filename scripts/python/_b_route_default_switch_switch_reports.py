"""Switch reports."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _execute_commit_lifecycle(_owner, root: Path, operation_id: str, request: dict[str, Any]) -> dict[str, Any]:
    """Run prepare -> reserve -> apply -> verify -> publish through shared commit owner."""
    prep = _owner.prepare(root, operation_id=operation_id, request=request)
    resv = _owner.reserve(root, operation_id=operation_id)
    app = _owner.commit.execute(root, operation_id=operation_id, stage="apply")
    ver = _owner.commit.execute(root, operation_id=operation_id, stage="verify")
    pub = _owner.commit.execute(root, operation_id=operation_id, stage="publish")
    return {
        "prepare": prep,
        "reserve": resv,
        "apply": app,
        "verify": ver,
        "publish": pub,
    }


def _write_non_reserved_log_json(_owner, root: Path, log_rel: str, payload: dict[str, Any], *, overwrite: bool) -> Path:
    target, cleaned, root_path = _owner.observability.validate_reserved_log_write_path(
        root, log_rel, suffix=".json", field="rehearsal_log",
    )
    if _owner.alignment._is_alignment_reserved_report_path(cleaned):
        _owner._fail(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            "non-reserved logs/**/*.json path",
            cleaned,
            resume_ref=cleaned,
            stage=_owner.codec.Stage.PATH,
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    _owner.observability._check_ancestors_no_reparse(root_path, target)
    _owner.inventory.no_reparse(target)
    data = _owner.projection.serialized(payload)
    if overwrite:
        tmp = target.with_name(f".{target.name}.tmp")
        with tmp.open("wb") as handle:
            handle.write(data)
            handle.flush()
            _owner.os.fsync(handle.fileno())
        _owner.os.replace(tmp, target)
    else:
        if _owner.os.path.lexists(target):
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                "non-existing log path (no overwrite)",
                cleaned,
                resume_ref=cleaned,
                stage=_owner.codec.Stage.TARGET,
            )
        with target.open("xb") as handle:
            handle.write(data)
            handle.flush()
            _owner.os.fsync(handle.fileno())
    return target
