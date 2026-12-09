"""Preflight changes."""

from __future__ import annotations

from _b_route_preflight_preflight_candidate_file_changes import _collect_preflight_candidate_file_changes


def _collect_preflight_task_entity_changes(_owner, old, new, changes, diagnostics):
    for task_id in sorted(set(old) | set(new)):
        left, right = old.get(task_id), new.get(task_id)
        row = _owner._change("task", task_id, left["definition"] if left else None, right["definition"] if right else None,
                      left["locators"] if left else [], right["locators"] if right else [], "task")
        row["before_state"] = left["state"] if left else None
        row["after_state"] = right["state"] if right else None
        changes.append(row)
        if left is not None and not _owner._state_preserved(left["state"], right["state"] if right else None):
            diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.BUNDLE, str(task_id),
                {"value": "preserved mature identity and every current Task/subtask status", "state": left["state"]},
                right["state"] if right else "mature Task removed", _owner.inventory.TRIPLET["master"]).to_dict())
        if left and right:
            for name in _owner.inventory.TRIPLET:
                a, b = left["definition"][name], right["definition"][name]
                # Business IDs and joins remain stable for every mature row.
                for original in a:
                    target = next((item for item in b if item["id"] == original["id"]), None)
                    if target is None:
                        diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.MAPPING_MISMATCH, _owner.codec.Stage.BUNDLE,
                            str(task_id), original["id"], "mature business identity removed", _owner.inventory.TRIPLET[name]).to_dict())
                        continue
                    for field in ("history", "history_refs", "evidence_refs"):
                        if field in original:
                            old_value, new_value = original[field], target.get(field)
                            retained = (type(old_value) is list and type(new_value) is list
                                and (_owner.protection._same_json(new_value[:len(old_value)], old_value) if field == "history"
                                    else all(any(_owner.protection._same_json(item, candidate) for candidate in new_value) for item in old_value))) or _owner.protection._same_json(old_value, new_value)
                            if not retained:
                                diagnostics.append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.BUNDLE,
                                    str(task_id), {"field": field, "value": old_value}, new_value, _owner.inventory.TRIPLET[name]).to_dict())


def _compare_preflight_task_envelopes(_owner, before_raw, after_raw, before_docs, after_docs, changes):
    old_projection = _owner.protection.triplet_definition_projection(before_docs)
    new_projection = _owner.protection.triplet_definition_projection(after_docs)
    old_envelope = {name: value for name, value in old_projection.items()}
    new_envelope = {name: value for name, value in new_projection.items()}
    for env, docs in ((old_envelope, before_docs), (new_envelope, after_docs)):
        env["master"] = {key: value for key, value in env["master"].items() if key != "master"} | {
            "master": {key: value for key, value in env["master"]["master"].items() if key != "tasks"}}
        env["order"] = {name: [item["id"] for item in
            (doc["master"]["tasks"] if name == "master" else doc)] for name, doc in docs.items()}
        env.pop("back"); env.pop("gameplay")
    if not _owner.protection._same_json(old_envelope, new_envelope):
        changes.append(_owner._change("file", "task-triplet-envelope", old_envelope, new_envelope,
            [_owner._file_locator(source, before_raw[name])[0] for name, source in _owner.inventory.TRIPLET.items()],
            [_owner._file_locator(source, after_raw[name])[0] for name, source in _owner.inventory.TRIPLET.items()], "task-envelope"))


def _changes(_owner, observations, candidate):
    before_raw = {name: observations.read(source) for name, source in _owner.inventory.TRIPLET.items()}
    provided = set(candidate) & set(_owner.inventory.TRIPLET.values())
    if provided and provided != set(_owner.inventory.TRIPLET.values()):
        _owner.fail(_owner.codec.ReasonCode.MAPPING_MISMATCH, None, "all three complete candidate Task files", sorted(provided))
    after_raw = {name: candidate.get(source, before_raw[name]) for name, source in _owner.inventory.TRIPLET.items()}
    before_docs = {name: _owner.codec.strict_json_loads(raw) for name, raw in before_raw.items()}
    after_docs = {name: _owner.codec.strict_json_loads(raw) for name, raw in after_raw.items()}
    old, new = _owner._task_entities(before_docs, before_raw), _owner._task_entities(after_docs, after_raw)
    changes, diagnostics = [], []
    _collect_preflight_task_entity_changes(_owner, old, new, changes, diagnostics)
    # Envelope/order changes are definitions as well, never normalized away.
    _compare_preflight_task_envelopes(_owner, before_raw, after_raw, before_docs, after_docs, changes)
    return _collect_preflight_candidate_file_changes(
        _owner, observations, candidate, before_docs, after_docs, changes, diagnostics,
    )
