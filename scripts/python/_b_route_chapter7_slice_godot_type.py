"""Check compatible Godot and script-class types."""

from __future__ import annotations


def _is_godot_type_compatible(
    m,
    actual_type: str,
    expected_type: str,
    *,
    node_script_class: tuple[str, str | None] | None,
    script_class_bases: dict[str, str] | None,
) -> bool:
    """Check whether actual_type (or attached C# script subclass) is compatible with expected_type in Godot."""
    a = str(actual_type or "").strip().split(".")[-1]
    e = str(expected_type or "").strip().split(".")[-1]
    if not a or not e:
        return True
    if e == "Node":
        return True
    if a == e:
        return True

    parent_map = dict(m._GODOT_TYPE_PARENT)
    if script_class_bases:
        for cname, base in script_class_bases.items():
            if cname and base:
                parent_map[cname] = base.split(".")[-1]

    def _inherits(start: str, target: str) -> bool:
        if start == target:
            return True
        cur = start
        visited: set[str] = set()
        while cur in parent_map and cur not in visited:
            visited.add(cur)
            cur = parent_map[cur]
            if cur == target:
                return True
        return False

    if _inherits(a, e):
        return True
    if node_script_class is not None:
        cls_name, base_type = node_script_class
        if cls_name and _inherits(cls_name, e):
            return True
        if base_type and _inherits(base_type.split(".")[-1], e):
            return True
    return False
