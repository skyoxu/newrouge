"""Evidence reuse path authority."""

from __future__ import annotations

from pathlib import Path


def _now(_owner) -> str:
    return _owner.datetime.now(_owner.timezone.utc).isoformat()


def _sha256_file(_owner, path: Path) -> str:
    h = _owner.hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _check_ancestors_no_reparse(_owner, path: Path, stop_at: Path | None) -> None:
    cur = path.absolute()
    boundary = stop_at.resolve() if stop_at is not None else None
    chain: list[Path] = []
    while True:
        chain.append(cur)
        if boundary is not None and cur == boundary:
            break
        if cur.parent == cur:
            break
        cur = cur.parent
    for node in reversed(chain):
        if _owner.os.path.lexists(node):
            _owner.inventory.no_reparse(node)


def _normalize_repo_rel(_owner, root: Path, raw_path: str | Path, *, allow_logs: bool) -> tuple[Path, str]:
    text = str(raw_path or "").strip()
    if not text:
        raise ValueError("Empty path is not allowed")
    norm_text = text.replace("\\", "/")
    root_res = root.resolve()
    cand_raw = Path(text)
    if cand_raw.is_absolute():
        _owner._check_ancestors_no_reparse(cand_raw)
        resolved = cand_raw.resolve()
        try:
            rel_posix = resolved.relative_to(root_res).as_posix()
        except ValueError as exc:
            raise ValueError(f"Path escapes repository root: {text}") from exc
    else:
        rel_posix = norm_text
        while rel_posix.startswith("./"):
            rel_posix = rel_posix.removeprefix("./")
    safe = _owner.inventory.safe_input(root_res, rel_posix, allow_logs=allow_logs)
    _owner._check_ancestors_no_reparse(safe, stop_at=root_res)
    if _owner.os.path.lexists(safe):
        _owner.inventory.no_reparse(safe)
    resolved_rel = safe.resolve().relative_to(root_res).as_posix()
    return safe, resolved_rel


def _is_benign_engine_metadata(_owner, rel_posix: str) -> bool:
    """Return True for Godot 4.5 / GdUnit4 regenerable cache metadata files."""
    if _owner._is_regenerable_gdunit_import(rel_posix):
        return True
    low = rel_posix.lower()
    return low.endswith(".gd.uid") or low.endswith(".cs.uid")


def _is_allowed_tests_godot_junction(_owner, root_res: Path, child_rel: str, child_path: Path) -> bool:
    """Allow ONLY Tests.Godot/Game.Godot when it is a directory junction to <root>/Game.Godot."""
    if child_rel != "Tests.Godot/Game.Godot":
        return False
    try:
        info = child_path.lstat()
    except OSError:
        return False
    is_reparse = _owner.stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & 0x400)
    if not is_reparse or not child_path.is_dir():
        return False
    expected_target = root_res / "Game.Godot"
    if not expected_target.is_dir():
        return False
    try:
        _owner.inventory.no_reparse(expected_target)
        return child_path.resolve() == expected_target.resolve()
    except (OSError, ValueError):
        return False
