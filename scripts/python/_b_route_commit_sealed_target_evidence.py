"""Commit sealed target evidence."""

from __future__ import annotations


def _sealed_targets(_owner, intent):
    return {row['path']: row for row in intent['receipt']['targets']}


def _target_after_raw(_owner, envelope, target, *, before_files):
    if _owner._has_projection_targets(envelope) and target['verification_mode'] == 'task_definition_projection':
        _owner._require(before_files is not None and target['path'] in before_files,
                 'sealed triplet before bytes for live status merge', target['path'])
        before_raw = _owner._decode(before_files[target['path']])
        _owner._require(before_raw is not None, 'existing triplet before bytes', target['path'])
        import _b_route_task_compilation as task_compilation
        return task_compilation.merge_live_triplet_bytes(target['path'], before_raw, target['after_payload'])
    return _owner.projection.serialized(target['after_payload'])


def _target_overrides(_owner, envelope, before_files):
    if not _owner._has_projection_targets(envelope):
        return None
    overrides = {}
    for target in envelope['frozen']['targets']:
        if target['verification_mode'] != 'task_definition_projection':
            continue
        before_raw = _owner._decode(before_files[target['path']])
        _owner._require(before_raw is not None, 'existing live triplet file before compilation', target['path'])
        actual_before_proj = _owner.records.task_document_digest(target['path'], before_raw)
        _owner._require(actual_before_proj == target['before_projection_digest'],
                 target['before_projection_digest'], actual_before_proj, _owner.codec.ReasonCode.INPUT_STALE)
        merged_raw = _owner._target_after_raw(envelope, target, before_files=before_files)
        actual_after_proj = _owner.records.task_document_digest(target['path'], merged_raw)
        _owner._require(actual_after_proj == target['after_projection_digest'],
                 target['after_projection_digest'], actual_after_proj, _owner.codec.ReasonCode.DIGEST_MISMATCH)
        overrides[target['path']] = {
            'before_digest': _owner.codec.raw_digest(before_raw),
            'after_digest': _owner.codec.raw_digest(merged_raw),
            'projection_digest': target['after_projection_digest'],
        }
    return overrides


def _target_task_join(_owner, root, envelope, before_files):
    if not _owner._has_projection_targets(envelope):
        return _owner._task_join(root)
    docs = {}
    mapping = {
        '.taskmaster/tasks/tasks.json': 'master',
        '.taskmaster/tasks/tasks_back.json': 'back',
        '.taskmaster/tasks/tasks_gameplay.json': 'gameplay',
    }
    for target in envelope['frozen']['targets']:
        key = mapping.get(target['path'].casefold())
        if key is not None:
            raw = _owner._target_after_raw(envelope, target, before_files=before_files)
            docs[key] = _owner.codec.strict_json_loads(raw)
    if set(docs) == {'master', 'back', 'gameplay'}:
        join = _owner.records.TaskJoinContext(**docs)
        join.indexes()
        return join
    return _owner._task_join(root)


def _classify_target(_owner, root, target, *, sealed):
    if sealed is not None and target['path'] in sealed:
        row = sealed[target['path']]
        return _owner.journal.classify_frozen_target(
            root, target,
            expected_before_raw_digest=row['before_digest'],
            expected_after_raw_digest=row['after_digest'],
        )
    return _owner.journal.classify_frozen_target(root, target)
