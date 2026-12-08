"""Segmented workflow workflow primitives."""

from __future__ import annotations

from pathlib import Path


def _require(_owner, condition, field):
    if not condition:
        raise _owner.SegmentedBlocked("segmented_workflow_blocked:" + field)


def _keys(_owner, value, keys, field):
    _owner._require(type(value) is dict and set(value) == set(keys.split()), field + ".shape")


def _strings(_owner, value, field, *, empty):
    _owner._require(type(value) is list and (empty or bool(value))
             and all(type(x) is str and bool(x.strip()) for x in value)
             and len(set(value)) == len(value), field)
    return value


def _raw(_owner, data):
    return "sha256:" + _owner.hashlib.sha256(data).hexdigest()


def _same(_owner, left, right):
    return _owner.codec.canonical_digest(left) == _owner.codec.canonical_digest(right)


def _digest(_owner, value, key):
    return _owner.codec.canonical_digest({k: v for k, v in value.items() if k != key})


def _safe(_owner, root, value):
    _owner.inventory.canonical_path(value, allow_logs=True)
    parts = value.casefold().split("/")
    forbidden = {".git", ".codex", ".gemini", ".aws", ".ssh", "sessions", "archived_sessions", "credentials", "auth",
                 "auth.json", "oauth_creds.json", "google_accounts.json", "credentials.json", "credentials.toml", "id_rsa", "id_ed25519"}
    _owner._require(not any(p in forbidden or p.startswith(".env") for p in parts)
             and parts[-1] not in {"auth.json", "oauth_creds.json", "google_accounts.json", "credentials.json", "credentials.toml", "id_rsa", "id_ed25519"},
             "reference.sensitive_role")
    path = _owner.sources.checked_path(Path(root).resolve(), value)
    _owner.inventory.no_reparse(path)
    return path


def _read(_owner, root, value):
    path = _owner._safe(root, value)
    _owner._require(path.is_file() and path.stat().st_nlink == 1, "reference.regular_single_link")
    return path.read_bytes()


def _ref(_owner, root, reference):
    _owner._keys(reference, "path schema_version raw_digest", "reference")
    _owner._require(type(reference["schema_version"]) is str and reference["schema_version"], "reference.schema")
    raw = _owner._read(root, reference["path"])
    _owner._require(_owner._raw(raw) == reference["raw_digest"], "reference.raw_digest")
    value = _owner.codec.strict_json_loads(raw)
    _owner._require(type(value) is dict and value.get("schema_version") == reference["schema_version"], "reference.schema")
    return value, raw
