"""Preflight intent import."""

from __future__ import annotations

def _intents(_owner, observations, source, epics, protection_input, inventory_path, candidate, changes):
    value = observations.json(source)
    _owner.shape(value, {"document_version", "scope_id", "inputs", "changes", "unresolved"}, source)
    if value["document_version"] != _owner.INTENTS_VERSION:
        _owner.fail(_owner.codec.ReasonCode.UNKNOWN_SCHEMA, source, _owner.INTENTS_VERSION, value["document_version"])
    scope = _owner.text(value["scope_id"], source)
    _owner.shape(value["inputs"], {"epics", "protection_input", "inventory", "targets"}, source)
    for key, expected in (("epics", epics), ("protection_input", protection_input), ("inventory", inventory_path)):
        if _owner._binding(value["inputs"][key], observations) != expected:
            _owner.fail(_owner.codec.ReasonCode.CONFLICT, source, expected, value["inputs"][key])
    targets = value["inputs"]["targets"]
    if type(targets) is not list:
        _owner.fail(_owner.codec.ReasonCode.INVALID_TYPE, source, "target bindings array", targets)
    seen = set()
    for binding in targets:
        target = _owner._binding(binding, observations, allow_missing=True)
        if target.casefold() in seen:
            _owner.fail(_owner.codec.ReasonCode.CONFLICT, source, "unique target bindings", target)
        seen.add(target.casefold())
    required = set(candidate) | set(_owner.inventory.TRIPLET.values())
    if seen != {item.casefold() for item in required}:
        _owner.fail(_owner.codec.ReasonCode.MAPPING_MISMATCH, source, sorted(required), sorted(seen))
    if type(value["changes"]) is not list or type(value["unresolved"]) is not list:
        _owner.fail(_owner.codec.ReasonCode.INVALID_TYPE, source, "changes/unresolved arrays", "invalid arrays")
    index = {(row["entity_type"], row["entity_id"]): row for row in changes}
    found, reviews, diagnostics = set(), [], []
    for intent in value["changes"]:
        _owner.shape(intent, {"scope_id", "entity_type", "entity_id", "operation", "before", "after",
                       "source_refs", "reason", "review_ref", "unresolved"}, source)
        if intent["scope_id"] != scope or intent["entity_type"] not in ("task", "file", "obligation"):
            _owner.fail(_owner.codec.ReasonCode.INVALID_REFERENCE, source, "same scope and task/file/obligation entity", intent)
        entity = intent["entity_id"]
        if intent["entity_type"] == "task":
            _owner.codec.validate_task_id(entity)
        else:
            _owner.text(entity, source)
        key = (intent["entity_type"], entity)
        if key in found or key not in index:
            _owner.fail(_owner.codec.ReasonCode.CONFLICT, source, "one declaration per actual entity", entity, entity)
        found.add(key)
        actual = index[key]
        if intent["operation"] not in ("reuse", "update", "new", "retire") or intent["operation"] != actual["operation"]:
            _owner.fail(_owner.codec.ReasonCode.CONFLICT, source, actual["operation"], intent["operation"], entity)
        for field in ("before", "after"):
            if not _owner.protection._same_json(intent[field], actual[field]):
                _owner.fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, source, actual[field], intent[field], entity)
        _owner.text(intent["reason"], source)
        if type(intent["source_refs"]) is not list or not intent["source_refs"] or type(intent["unresolved"]) is not list:
            _owner.fail(_owner.codec.ReasonCode.INVALID_REFERENCE, source, "nonempty sources and unresolved array", intent, entity)
        for reference in intent["source_refs"]:
            _owner.owned(reference, observations)
        _owner.owned(intent["review_ref"], observations)
        reviews.append({"entity_type": key[0], "entity_id": entity, "operation": intent["operation"],
            "reason": intent["reason"], "source_refs": intent["source_refs"], "review_ref": intent["review_ref"],
            "locator_and_digest_verified": True, "source_semantics_verified": False,
            "external_review_verified": False, "unresolved": intent["unresolved"]})
        if intent["unresolved"]:
            diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.SEMANTIC_ERROR, _owner.codec.Stage.BUNDLE,
                str(entity), "resolved external intent", intent["unresolved"], source).to_dict())
    mandatory = {key for key, row in index.items() if row["operation"] != "reuse"}
    # Candidate-supplied reuse must be declared; unaffected current Tasks need not.
    mandatory |= {key for key, row in index.items() if row["entity_type"] == "file"
                  or any(loc["path"] in candidate for loc in row["after"])}
    if not mandatory <= found:
        _owner.fail(_owner.codec.ReasonCode.MISSING_REQUIRED_FIELD, source, "declarations for every actual candidate change",
             sorted([str(key) for key in mandatory - found]))
    if value["unresolved"]:
        diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.SEMANTIC_ERROR, _owner.codec.Stage.BUNDLE,
            scope, "resolved external input", value["unresolved"], source).to_dict())
    return scope, reviews, diagnostics
