"""Dual diagnostics and paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _diag(_owner, code: codec.ReasonCode, stage: codec.Stage, entity_id: Any, expected: Any, actual: Any, resume_ref: str | None) -> dict[str, Any]:
    return _owner.codec.Diagnostic(code, stage, entity_id, expected, actual, resume_ref).to_dict()


def _is_nonempty_str(_owner, val: Any) -> bool:
    return type(val) is str and bool(val.strip())


def _is_strict_hex64(_owner, val: Any) -> bool:
    return type(val) is str and (_owner._HEX64_RE.fullmatch(val) is not None or _owner._SHA256_RE.fullmatch(val) is not None)


def _strip_hash_anchor(_owner, rel: str) -> str:
    return rel.split("#", 1)[0].replace("\\", "/")


def _check_path_ancestors_no_reparse(_owner, path: Path) -> None:
    cur = path.absolute()
    chain: list[_owner.Path] = []
    while True:
        chain.append(cur)
        if cur.parent == cur:
            break
        cur = cur.parent
    for node in reversed(chain):
        if _owner.os.path.lexists(node):
            _owner.inventory.no_reparse(node)


def _resolve_optional_log_json(_owner, root: Path, rel: str, arg_name: str, diagnostics: list[dict[str, Any]]) -> tuple[str, dict[str, Any] | None]:
    try:
        norm, _ = _owner.reward_continue._validate_optional_report_path(
            root,
            rel,
            arg_name,
            allowed_suffixes=(".json",),
        )
    except _owner.codec.CodecError as exc:
        d = exc.diagnostic.to_dict()
        if d.get("entity_id") is None:
            d["entity_id"] = str(rel)
        if d.get("resume_ref") is None:
            d["resume_ref"] = str(rel)
        diagnostics.append(d)
        return str(rel), None
    except (OSError, ValueError) as exc:
        diagnostics.append(_owner._diag(
            _owner.reward_core._classify_read_exc(exc),
            _owner.codec.Stage.PATH,
            str(rel),
            "readable non-reparse logs/**/*.json report",
            str(exc)[:200],
            str(rel),
        ))
        return str(rel), None
    parsed = _owner.reward_core._safe_read_json(root, norm, diagnostics, allow_logs=True)
    if parsed is not None and type(parsed) is not dict:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.SCHEMA,
            norm,
            "JSON object",
            type(parsed).__name__,
            norm,
        ))
        return norm, None
    return norm, parsed


def _normalize_report_path_to_rel(_owner, root: Path, raw_path: Any, diagnostics: list[dict[str, Any]], entity_id: str, *, receipt_dir_rel: str | None) -> str | None:
    if not _owner._is_nonempty_str(raw_path):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            entity_id,
            "nonempty safe path under logs/**",
            raw_path,
            entity_id,
        ))
        return None
    text = str(raw_path).strip()
    try:
        candidate = _owner.Path(text)
        if candidate.is_absolute():
            if ".." in candidate.parts:
                raise ValueError(f"parent traversal not allowed: {text}")
            _owner._check_path_ancestors_no_reparse(candidate)
            rel_posix = candidate.resolve(strict=False).relative_to(root.resolve()).as_posix()
        else:
            norm = text.replace("\\", "/")
            if norm.startswith("/") or any(part == ".." for part in norm.split("/")):
                raise ValueError(f"unsafe relative report path: {text}")
            while norm.startswith("./"):
                norm = norm.removeprefix("./")
            if not norm.startswith("logs/") and receipt_dir_rel:
                norm = f"{receipt_dir_rel.rstrip('/')}/{norm}"
            rel_posix = norm
        if not rel_posix.startswith("logs/"):
            raise ValueError(f"report path escapes logs/**: {rel_posix}")
        target = _owner.reward_core._safe_path(root, rel_posix, allow_logs=True)
        resolved_rel = target.resolve(strict=False).relative_to(root.resolve()).as_posix()
        if not resolved_rel.startswith("logs/"):
            raise ValueError(f"resolved report path escapes logs/**: {resolved_rel}")
        return resolved_rel
    except (OSError, ValueError, _owner.codec.CodecError) as exc:
        if isinstance(exc, _owner.codec.CodecError):
            d = exc.diagnostic.to_dict()
            if d.get("entity_id") is None:
                d["entity_id"] = entity_id
            diagnostics.append(d)
        else:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                _owner.codec.Stage.PATH,
                entity_id,
                "contained non-reparse report path under logs/**",
                str(exc)[:200],
                text,
            ))
        return None
