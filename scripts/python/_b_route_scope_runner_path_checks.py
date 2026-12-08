"""Scope runner path checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _now(_owner) -> str:
    return _owner.datetime.now(_owner.timezone.utc).isoformat()


def _write_json(_owner, path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_owner.json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _check_ancestors_no_reparse(_owner, path: Path) -> Path:
    abs_path = path.absolute()
    for ancestor in reversed((abs_path, *abs_path.parents)):
        _owner.inventory.no_reparse(ancestor)
    return abs_path


def _check_no_reparse_chain(_owner, root: Path, target: Path) -> None:
    root_abs = _owner._check_ancestors_no_reparse(root)
    target_abs = target.absolute()
    try:
        rel_parts = target_abs.relative_to(root_abs).parts
    except ValueError as exc:
        raise ValueError(f"Path escapes repository: {target}") from exc
    current = root_abs
    for part in rel_parts:
        current = current / part
        if _owner.os.path.lexists(current):
            _owner.inventory.no_reparse(current)
    # Defense-in-depth containment check only AFTER every ancestor and component passed no_reparse.
    if not target_abs.resolve(strict=False).is_relative_to(root_abs.resolve(strict=False)):
        raise ValueError(f"Path resolves outside repository: {target}")


def _normalize_repo_rel(_owner, root: Path, raw: str, *, allow_logs: bool) -> tuple[Path, str]:
    """Validate repo-relative POSIX path via .absolute() + no_reparse + inventory.safe_input BEFORE resolve()."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Expected non-empty repository-relative path")
    root_abs = _owner._check_ancestors_no_reparse(root)
    raw_s = raw.strip()
    cand = Path(raw_s)
    if cand.is_absolute():
        cand_abs = _owner._check_ancestors_no_reparse(cand)
        try:
            rel_posix = cand_abs.relative_to(root_abs).as_posix()
        except ValueError:
            # Handle case-only drive-letter mismatch on Windows after both chains passed no_reparse.
            root_res = root_abs.resolve()
            cand_res = cand_abs.resolve(strict=False)
            if not cand_res.is_relative_to(root_res):
                raise ValueError(f"Path resolves outside repository: {raw}")
            rel_posix = cand_res.relative_to(root_res).as_posix()
        cleaned = rel_posix
    else:
        cleaned = raw_s.replace("\\", "/")
        while cleaned.startswith("./"):
            cleaned = cleaned.removeprefix("./")
    if not cleaned:
        raise ValueError("Expected non-empty repository-relative path")
    target = _owner.inventory.safe_input(root_abs, cleaned, allow_logs=allow_logs)
    _owner._check_no_reparse_chain(root_abs, target)
    return target, cleaned
