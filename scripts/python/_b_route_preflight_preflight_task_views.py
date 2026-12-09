"""Preflight task views."""

from __future__ import annotations

def _task_entities(_owner, documents, locations):
    tasks, _views = _owner.protection._join(documents)
    result = {}
    for task_id, task in tasks.items():
        definition, state, locators = {}, {}, []
        for name, document in documents.items():
            rows = document["master"]["tasks"] if name == "master" else document
            selected = [(index, row) for index, row in enumerate(rows)
                        if (row["id"] if name == "master" else row["taskmaster_id"]) == task_id]
            definition[name] = [_owner.protection.task_definition_projection(row) for _, row in selected]
            state[name] = [_owner.protection._task_state(row, master=name == "master") for _, row in selected]
            for index, _row in selected:
                locators.append({"path": _owner.inventory.TRIPLET[name], "json_pointer":
                    ("/master/tasks/" if name == "master" else "/") + str(index),
                    "raw_digest": _owner.codec.raw_digest(locations[name])})
        result[task_id] = {"definition": definition, "state": state, "locators": locators}
    return result


def _state_preserved(_owner, before, after):
    if after is None:
        return False
    for view, old_rows in before.items():
        new_rows = after.get(view, [])
        if len(new_rows) < len(old_rows):
            return False
        for old, new in zip(old_rows, new_rows):
            if old["status"] != new["status"] or not _owner.protection._same_json(new["subtasks"][:len(old["subtasks"])], old["subtasks"]):
                return False
    return True


def _file_locator(_owner, source, data):
    return [] if data is None else [{"path": source, "json_pointer": "", "raw_digest": _owner.codec.raw_digest(data)}]


def _change(_owner, kind, entity, left, right, before, after, category):
    operation = "new" if left is None else "retire" if right is None else (
        "reuse" if _owner.codec.canonical_digest(left) == _owner.codec.canonical_digest(right) else "update")
    return {"entity_type": kind, "entity_id": entity, "category": category, "operation": operation,
        "before": before, "after": after,
        "before_definition_digest": _owner.codec.canonical_digest(left) if left is not None else None,
        "after_definition_digest": _owner.codec.canonical_digest(right) if right is not None else None}
