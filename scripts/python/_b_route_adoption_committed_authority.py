"""Adoption committed authority."""

from __future__ import annotations


def _task_context(_owner, snapshot):
    from _b_route_records import TaskJoinContext
    from _b_route_protection import task_definition_projection
    raws = {name: snapshot.read(path, optional=True) for name, path in _owner.TRIPLET.items()}
    if all(raw is None for raw in raws.values()):
        return TaskJoinContext({'master': {'tasks': []}}, [], [])
    _owner.require(all(raw is not None for raw in raws.values()), 'complete Task join triplet', list(raws))
    documents = {name: _owner.codec.strict_json_loads(raw) for name, raw in raws.items()}
    context = TaskJoinContext(**documents)
    tasks, _ = context.indexes()
    for task_id, task in tasks.items():
        definition = {'master': task_definition_projection(task), 'back': [], 'gameplay': []}
        for name in ('back', 'gameplay'):
            definition[name] = [task_definition_projection(row) for row in documents[name]
                                if row['taskmaster_id'] == task_id]
        snapshot.tasks[task_id] = _owner.codec.canonical_digest(definition)
        snapshot.task_payloads[task_id] = definition
    return context


def _committed(_owner, snapshot):
    import _b_route_records as records
    snapshot.committed, snapshot.tasks, snapshot.task_payloads, snapshot.catalog = [], {}, {}, None
    task_context = _owner._task_context(snapshot)
    raw = snapshot.read(_owner.CATALOG, optional=True)
    files = []
    for directory in ('docs/planning/b-route/plans', 'docs/planning/b-route/bindings'):
        files.extend(snapshot.tree(directory))
    if raw is None:
        _owner.require(not files, 'catalog anchoring any existing planning revisions', files,
                _owner.codec.ReasonCode.UNPUBLISHED)
        return
    result = records.validate_bundle({}, root=snapshot.root, task_join=task_context)
    if not result.ok:
        raise _owner.codec.CodecError(result.diagnostic)
    snapshot.catalog = _owner.codec.strict_json_loads(raw)
    for path in ('docs/planning/b-route/policy.v1.json', 'docs/planning/b-route/task-origins.v1.json'):
        snapshot.read(path)
    snapshot.tree('docs/planning/b-route/commits')
    for path in files:
        value = _owner.codec.strict_json_loads(snapshot.read(path))
        result = records.validate_record(value, path=path)
        if not result.ok:
            raise _owner.codec.CodecError(result.diagnostic)
        _owner.require(value['schema_version'] in {_owner.PLAN, _owner.BINDING}, 'planning revision', path)
        snapshot.committed.append((path, value))
