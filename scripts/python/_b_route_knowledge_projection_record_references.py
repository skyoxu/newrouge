"""Knowledge projection record references."""

from __future__ import annotations

from typing import Any


def _resolve_ref(_owner, ctx: _Context, ref: Any, kind: str, owner: str, pointer: str) -> dict[str, Any] | None:
    locator = f"{owner}#{pointer}"
    if not isinstance(ref, dict) or type(ref.get("path")) is not str or type(ref.get("digest")) is not str:
        ctx.issue("blocked", _owner.codec.ReasonCode.INVALID_REFERENCE, _owner.codec.Stage.REFERENCE, owner,
                  f"typed {kind} reference with path and digest", type(ref).__name__, locator)
        return None
    path = ref["path"]
    try:
        _owner.inventory.canonical_path(path)
    except ValueError:
        path = None
    if path is None or not path.startswith(_owner.B_ROUTE_BASE) or not path.endswith(".json"):
        ctx.issue("blocked", _owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, owner,
                  f"canonical {_owner.B_ROUTE_BASE}**/*.json path", ref.get("path"), locator)
        return None
    if path in ctx.records:
        cached = ctx.records[path]
        return ctx.values.get(path) if cached["status"] == "valid" else None
    entity = _owner._id(ref.get("entity_id"))
    entry = {"path": path, "kind": kind, "status": "blocked", "digest": None, "schema_validated": False,
             "entity_id": entity, "revision": ref.get("revision"), "referenced_by": locator}
    ctx.records[path] = entry
    raw = ctx.reader.read(path)
    if raw is None:
        ctx.issue("blocked", _owner.codec.ReasonCode.FILE_NOT_FOUND, _owner.codec.Stage.REFERENCE, entity or path,
                  "referenced record present in bound snapshot", None, path)
        return None
    entry["digest"] = _owner._sha256(raw)
    value = _owner._strict_parse(ctx, raw, path)
    if value is _owner._CORRUPT:
        return None
    mode = ref.get("verification_mode", "raw")
    try:
        actual = _owner.codec.raw_digest(raw) if mode == "raw" else _owner.codec.canonical_digest(value)
    except _owner.codec.CodecError as err:
        ctx.issue("blocked", err.diagnostic.reason_code, _owner.codec.Stage.CONTENT, path, ref["digest"], None, path)
        return None
    if actual != ref["digest"]:
        ctx.issue("blocked", _owner.codec.ReasonCode.DIGEST_MISMATCH, _owner.codec.Stage.CONTENT, entity or path,
                  ref["digest"], actual, path)
        return None
    expected_schema = _owner.RECORD_SCHEMAS[kind]
    if not isinstance(value, dict) or value.get("schema_version") != expected_schema \
            or ref.get("schema_version", expected_schema) != expected_schema:
        ctx.issue("blocked", _owner.codec.ReasonCode.UNKNOWN_SCHEMA, _owner.codec.Stage.SCHEMA, path, expected_schema,
                  value.get("schema_version") if isinstance(value, dict) else type(value).__name__, path)
        return None
    if not _owner._validate_record(ctx, raw, path, entity):
        return None
    entry["schema_validated"] = True
    entry["status"] = "valid"
    ctx.values[path] = value
    return value
