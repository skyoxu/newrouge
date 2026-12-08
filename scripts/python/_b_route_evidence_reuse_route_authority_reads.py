"""Evidence reuse route authority reads."""

from __future__ import annotations


def _read_reused_requirement_plan(_owner, execution_root, pref):
    if not isinstance(pref, dict) or not isinstance(pref.get("path"), str):
        return None
    try:
        ppath = _owner.safe_path(execution_root, pref["path"])
    except ValueError:
        return None
    if not ppath.is_file() or ppath.is_symlink():
        return None
    try:
        _owner.inventory.no_reparse(ppath)
        pdoc = _owner.codec.strict_json_loads(ppath.read_bytes())
    except (OSError, ValueError, _owner.codec.CodecError):
        return None
    if not isinstance(pdoc, dict):
        return None
    return pdoc
