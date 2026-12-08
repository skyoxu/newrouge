"""Defect routing contained inputs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _resolve_contained_path(
    _owner, root_path: Path, raw_path: str | Path, *, label: str, entity_id: str | None,
) -> tuple[Path | None, str | None, dict[str, Any] | None]:
    """Resolve a relative or absolute path strictly inside root_path with full reparse protection."""
    text = str(raw_path or "").strip()
    if not text:
        return None, None, None
    root_resolved = root_path.resolve()
    cand = Path(text)
    try:
        if cand.is_absolute():
            for ancestor in reversed((cand, *cand.parents)):
                _owner.inventory.no_reparse(ancestor)
            resolved = cand.resolve()
            rel = resolved.relative_to(root_resolved).as_posix()
            target = _owner.inventory.safe_input(root_resolved, rel, allow_logs=True)
        else:
            norm = _owner._norm_rel(text)
            target = _owner.inventory.safe_input(root_resolved, norm, allow_logs=True)
            rel = target.relative_to(root_resolved).as_posix()
        return target, rel, None
    except (_owner.codec.CodecError, ValueError, OSError) as exc:
        diag = _owner._diag(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            stage=_owner.codec.Stage.PATH,
            entity_id=entity_id,
            expected=f"safe contained path inside repository root for {label}",
            actual={"path": text, "error": f"{type(exc).__name__}: {exc}"},
            resume_ref=text,
        )
        return None, text, diag


def _safe_load_json_arg(
    _owner, root_path: Path, raw_arg: dict[str, Any] | str | Path | None, *, label: str,
    entity_id: str | None,
) -> tuple[dict[str, Any] | None, str | None, dict[str, Any] | None]:
    """Safely load an optional dict or repo-contained JSON file without writes."""
    if raw_arg is None:
        return None, None, None
    if isinstance(raw_arg, dict):
        return _owner.deepcopy(raw_arg), None, None
    text = str(raw_arg).strip()
    if not text:
        return None, None, None
    target, rel, path_err = _owner._resolve_contained_path(
        root_path, text, label=label, entity_id=entity_id
    )
    if path_err is not None or target is None:
        return None, rel, path_err
    if not _owner.os.path.lexists(target):
        diag = _owner._diag(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            stage=_owner.codec.Stage.PATH,
            entity_id=entity_id,
            expected=f"existing JSON file for {label}",
            actual={"path": rel, "exists": False},
            resume_ref=rel,
        )
        return None, rel, diag
    try:
        _owner.inventory.no_reparse(target)
        if not target.is_file():
            raise ValueError("not a regular file")
        parsed = _owner.codec.strict_json_loads(target.read_bytes())
        if not isinstance(parsed, dict):
            raise ValueError("JSON root must be an object")
        return parsed, rel, None
    except (_owner.codec.CodecError, OSError, ValueError) as exc:
        rc = exc.diagnostic.reason_code if isinstance(exc, _owner.codec.CodecError) else _owner.codec.ReasonCode.INVALID_JSON
        diag = _owner._diag(
            rc,
            stage=_owner.codec.Stage.DECODE,
            entity_id=entity_id,
            expected=f"valid JSON object for {label}",
            actual={"path": rel, "error": f"{type(exc).__name__}: {exc}"},
            resume_ref=rel,
        )
        return None, rel, diag


def _validate_fix_through(_owner, raw: str | None, entity_id: str | None) -> tuple[str, dict[str, Any] | None]:
    val = str(raw or "P1").strip().upper()
    if val not in _owner.VALID_FIX_THROUGH:
        diag = _owner._diag(
            _owner.codec.ReasonCode.INVALID_ENUM,
            stage=_owner.codec.Stage.CONTENT,
            entity_id=entity_id,
            expected={"fix_through": list(_owner.VALID_FIX_THROUGH), "min_must_fix_floor": "P1"},
            actual={"fix_through": val, "violates_p1_floor": val == "P0"},
            resume_ref="DELIVERY_PROFILE.md",
        )
        return val, diag
    return val, None
