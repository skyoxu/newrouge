"""Completion verdict safe evidence paths."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _check_no_reparse_chain(_owner, target: Path, root: Path, rel: str) -> None:
    try:
        root_res = root.resolve()
        cur = target
        chain: list[Path] = []
        while True:
            chain.append(cur)
            if cur == root_res or cur.parent == cur:
                break
            cur = cur.parent
        for part in reversed(chain):
            if _owner.os.path.lexists(part):
                _owner.inventory.no_reparse(part)
    except ValueError as exc:
        raise _owner._err(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            rel,
            "path without reparse ancestors or leaf",
            str(exc),
            rel,
        ) from exc


def _normalize_repo_path(_owner, root: Path, raw: Any, *, label: str, allow_logs: bool) -> tuple[Path, str]:
    if type(raw) is not str or not raw.strip():
        raise _owner._err(
            _owner.codec.ReasonCode.INVALID_ARGUMENT,
            _owner.codec.Stage.PATH,
            None,
            f"nonempty repository-relative path for {label}",
            raw,
            None,
        )
    try:
        resolved = _owner.inventory.safe_input(root, raw, allow_logs=allow_logs).resolve()
    except ValueError as exc:
        raise _owner._err(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            raw,
            f"safe repository-relative POSIX path for {label}",
            str(exc),
            raw,
        ) from exc
    root_res = root.resolve()
    if not resolved.is_relative_to(root_res):
        raise _owner._err(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            raw,
            f"path inside repository root for {label}",
            raw,
            raw,
        )
    rel = resolved.relative_to(root_res).as_posix()
    _owner._check_no_reparse_chain(resolved, root_res, rel)
    return resolved, rel


def _resolve_contained_run_file(
    _owner, root: Path, run_dir: Path, raw_ref: Any, *, label: str, entity_id: str | None,
    resume_ref: str | None,
) -> Path:
    if type(raw_ref) is not str or not raw_ref.strip():
        raise _owner._err(
            _owner.codec.ReasonCode.MISSING_REQUIRED_FIELD,
            _owner.codec.Stage.CONTENT,
            entity_id,
            f"nonempty path inside run_dir for {label}",
            raw_ref,
            resume_ref,
        )
    root_res = root.resolve()
    run_dir_res = run_dir.resolve()
    lp = Path(raw_ref)
    if not lp.is_absolute():
        try:
            lp = _owner.inventory.safe_input(root_res, raw_ref, allow_logs=True)
        except ValueError as exc:
            raise _owner._err(
                _owner.codec.ReasonCode.UNSAFE_PATH,
                _owner.codec.Stage.PATH,
                entity_id or raw_ref,
                f"safe path inside run_dir for {label}",
                str(exc),
                resume_ref,
            ) from exc
    _owner._check_no_reparse_chain(lp, root_res, str(raw_ref))
    lp_res = lp.resolve()
    if not lp_res.is_relative_to(root_res) or run_dir_res not in lp_res.parents:
        raise _owner._err(
            _owner.codec.ReasonCode.UNSAFE_PATH,
            _owner.codec.Stage.PATH,
            entity_id or raw_ref,
            f"file strictly inside owning run directory for {label}",
            raw_ref,
            resume_ref,
        )
    if not lp_res.is_file():
        raise _owner._err(
            _owner.codec.ReasonCode.FILE_NOT_FOUND,
            _owner.codec.Stage.PATH,
            entity_id or raw_ref,
            f"existing file inside run_dir for {label}",
            raw_ref,
            resume_ref,
        )
    return lp_res
