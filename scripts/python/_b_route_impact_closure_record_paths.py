"""Governed impact closure record paths."""

from __future__ import annotations

from typing import Any


def _classify_path(_owner, rel: str) -> str:
    lower = rel.lower()
    if rel.startswith("Game.Core/Contracts/"):
        return "contract"
    if lower.endswith(_owner.SCENE_SUFFIXES):
        return "scene_resource"
    if rel.startswith(_owner.TEST_INFRA_PREFIXES):
        return "test_infra"
    if rel.startswith("Game.Godot/"):
        return "adapter"
    return "path"


def _try_path(_owner, value: Any) -> str | None:
    if type(value) is not str or not value.strip():
        return None
    try:
        return _owner._normalize_rel(value)
    except _owner.codec.CodecError:
        return None


def _owned_paths(_owner, ref: Any) -> tuple[list[str], bool]:
    """Return OwnedRef ``files[].path`` entries and whether every entry validated."""
    if type(ref) is not dict:
        return [], False
    items = ref.get("files")
    if type(items) is not list or not items:
        return [], False
    paths, valid = [], True
    for item in items:
        path = _owner._try_path(item.get("path")) if type(item) is dict else None
        if path:
            paths.append(path)
        else:
            valid = False
    return paths, valid


def _walk_paths(_owner, value: Any) -> Iterable[str]:
    if type(value) is dict:
        for key, child in value.items():
            if key == "path":
                path = _owner._try_path(child)
                if path:
                    yield path
            else:
                yield from _owner._walk_paths(child)
    elif type(value) is list:
        for child in value:
            yield from _owner._walk_paths(child)


def _strip_volatile(_owner, value: Any) -> Any:
    if type(value) is dict:
        return {k: _owner._strip_volatile(v) for k, v in value.items() if k not in _owner.TASK_VOLATILE_FIELDS}
    if type(value) is list:
        return [_owner._strip_volatile(v) for v in value]
    return value


def _str_ids(_owner, values: Any) -> list[str]:
    return [v for v in (values or []) if type(v) is str and v.strip()] if type(values) is list else []


def _task_ids(_owner, values: Any) -> list[str]:
    result = []
    for value in values or [] if type(values) is list else []:
        if type(value) is int and type(value) is not bool and value > 0:
            result.append(str(value))
        elif type(value) is str and _owner.TASK_ID_RE.fullmatch(value.strip()):
            result.append(value.strip())
    return result


def _tag_payload(_owner, text: Any, prefix: str, others: Iterable[str]) -> dict[str, Any]:
    """Parse a ``<plain> | <prefix>{json}`` responsibility tag (Stage-4/5 binding metadata)."""
    if type(text) is not str:
        return {}
    marker = " | " + prefix
    index = text.find(marker)
    if index >= 0:
        start = index + len(marker)
    elif text.startswith(prefix):
        start = len(prefix)
    else:
        return {}
    end = len(text)
    for other in others:
        position = text.find(" | " + other, start)
        if position >= 0:
            end = min(end, position)
    try:
        parsed = _owner.codec.strict_json_loads(text[start:end].strip())
    except _owner.codec.CodecError:
        return {"__malformed__": True}
    return parsed if type(parsed) is dict else {"__malformed__": True}


def _meta_ids(_owner, meta: dict[str, Any], suffix: str) -> list[str]:
    result: list[str] = []
    for key in sorted(meta):
        if key.endswith(suffix):
            result.extend(v for v in _owner._str_ids(meta[key]) if v not in result)
    return result
