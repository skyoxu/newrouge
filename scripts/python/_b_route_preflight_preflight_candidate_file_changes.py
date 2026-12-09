"""Preflight candidate file changes."""

from __future__ import annotations

def _collect_preflight_candidate_file_changes(
    _owner, observations, candidate, before_docs, after_docs, changes, diagnostics,
):
    for source, raw in sorted(candidate.items()):
        if source in _owner.inventory.TRIPLET.values():
            continue
        current = observations.read(source, optional=True)
        def decode(data):
            return _owner.codec.strict_json_loads(data) if source.endswith(".json") else data.decode("utf-8", errors="strict")
        category = "manifest" if source.startswith("docs/testing/mvg/") else "object" if _owner.records._managed_candidate(source) else "source"
        if category == "manifest" or source == _owner.inventory.SOURCE_SET:
            native = decode(raw)
            expected_schema = "newrouge.mvg-integration.v1" if category == "manifest" else "chapter3.source-set.v1"
            if type(native) is not dict or native.get("schema_version") != expected_schema:
                _owner.fail(_owner.codec.ReasonCode.UNKNOWN_SCHEMA, source, expected_schema,
                     native.get("schema_version") if type(native) is dict else type(native).__name__)
        if category == "object" and current is not None and not _owner.protection._same_json(decode(current), decode(raw)):
            old_schema, old_id, old_revision = _owner.codec._record_identity(decode(current))
            new_schema, new_id, new_revision = _owner.codec._record_identity(decode(raw))
            immutable = source.startswith(tuple(_owner.records.BASE + kind + "/" for kind in ("plans", "bindings", "commits")))
            if immutable or old_schema != new_schema or old_id != new_id or new_revision <= old_revision:
                diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.BUNDLE, str(old_id),
                    {"value": "immutable revisions; mutable governance retains identity and advances revision", "path": source,
                     "revision": old_revision}, {"immutable": immutable, "entity_id": new_id, "revision": new_revision}, source).to_dict())
        changes.append(_owner._change("file", source, decode(current) if current is not None else None, decode(raw),
            _owner._file_locator(source, current), _owner._file_locator(source, raw), category))
        if category == "manifest":
            before_manifest, after_manifest = decode(current) if current is not None else {}, decode(raw)
            if type(after_manifest) is not dict:
                _owner.fail(_owner.codec.ReasonCode.INVALID_TYPE, source, "manifest object", type(after_manifest).__name__)
            for section in ("flows", "tests"):
                indexed = []
                for document in (before_manifest, after_manifest):
                    values = document.get(section, [])
                    if type(values) is not list or any(type(item) is not dict or type(item.get("id")) is not str
                            or not item["id"] for item in values):
                        _owner.fail(_owner.codec.ReasonCode.INVALID_TYPE, source, "manifest rows with explicit string IDs", section)
                    if len({item["id"] for item in values}) != len(values):
                        _owner.fail(_owner.codec.ReasonCode.CONFLICT, source, "unique cumulative obligation IDs", section)
                    indexed.append({item["id"]: (index, item) for index, item in enumerate(values)})
                left_rows, right_rows = indexed
                for entity in sorted(set(left_rows) | set(right_rows)):
                    left, right = left_rows.get(entity), right_rows.get(entity)
                    if left and right and _owner.protection._same_json(left[1], right[1]):
                        continue
                    def locator(row, data):
                        return [] if row is None else [{"path": source, "json_pointer": "/" + section + "/" + str(row[0]),
                            "raw_digest": _owner.codec.raw_digest(data)}]
                    changes.append(_owner._change("obligation", source + "#/" + section + "/" + entity,
                        left[1] if left else None, right[1] if right else None,
                        locator(left, current), locator(right, raw), "cumulative-" + section))
        if source == _owner.inventory.SOURCE_SET and current is not None:
            before_sources, after_sources = decode(current), decode(raw)
            removed = sorted(set(before_sources.get("active_sources", [])) - set(after_sources.get("active_sources", [])))
            if removed:
                diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.SEMANTIC_ERROR, _owner.codec.Stage.BUNDLE,
                    source, "independent source-backed source retirement review", removed, source).to_dict())
    return changes, diagnostics, before_docs, after_docs
