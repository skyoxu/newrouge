"""Commit adoption file facts."""

from __future__ import annotations

from pathlib import Path


def _check_adoption_scope_membership(_owner, root, envelope, intent, facts, _safe, published):
    owned = _owner._owned_paths(root, envelope)
    expected_frame = (_owner._catalog_frame(root, envelope, _owner._decode(intent['catalog_after']), intent['before_files'])
                      if published else intent['catalog_frame'])
    current_catalog = _owner._read(root, _owner.records.CATALOG_PATH, optional=True)
    if current_catalog is not None and current_catalog not in (
            _owner._decode(intent['catalog_before']), _owner._decode(intent['catalog_after'])):
        _owner._require(_owner._catalog_frame(root, envelope, current_catalog, intent['before_files']) == expected_frame,
                 'unchanged affected scope before admitting unrelated formal additions', _owner.records.CATALOG_PATH)
        committed = _owner.records.published_bundle(root, catalog_raw=current_catalog, task_join=_owner._task_join(root))
        owned.update(str(root / name) for name in committed['formal_paths'] if name.startswith(tuple(
            _owner.records.BASE + family + '/' for family in ('plans', 'bindings', 'commits'))))
    for name, expected in intent['directories'].items():
        path = _safe(Path(name), directory=True)
        actual = {item.name for item in path.iterdir()}
        additions = {Path(child).relative_to(path).parts[0] for child in owned
                     if Path(child).is_relative_to(path) and Path(child) != path}
        _owner._require(set(expected) <= actual and actual - set(expected) <= additions,
                 'same directory membership plus exact owned additions', name, _owner.codec.ReasonCode.INPUT_STALE)
        facts.directories[name] = actual
    for name, expected in intent['trees'].items():
        path = _owner.journal._operation_path(root, name)
        actual = set()
        if path.exists():
            for child in path.rglob('*'):
                _owner.journal._operation_no_reparse(child)
                if child.is_file():
                    actual.add(child.relative_to(root).as_posix())
        extra = {Path(child).relative_to(root).as_posix() for child in owned}
        _owner._require(set(expected) <= actual and actual - set(expected) <= extra,
                 'same observed tree plus exact owned additions', name, _owner.codec.ReasonCode.INPUT_STALE)
        facts.trees[name] = actual
    return expected_frame


def _collect_adoption_observed_files(_owner, root, envelope, intent, facts, _safe):
    permitted = {str(root / row['path']): {row['before_raw_digest'], row['after_raw_digest']}
                 for row in envelope['frozen']['targets']}
    permitted[str(root / _owner.records.CATALOG_PATH)] = {_owner._digest(_owner._decode(intent['catalog_before']))}
    if intent['catalog_after'] is not None:
        permitted[str(root / _owner.records.CATALOG_PATH)].add(_owner._digest(_owner._decode(intent['catalog_after'])))
    for name, expected in intent['files'].items():
        if name == str(root / _owner.records.CATALOG_PATH):
            continue
        path = _safe(Path(name), missing=True)
        actual = _owner._digest(path.read_bytes() if path.is_file() else None)
        _owner._require(actual in permitted.get(name, {expected}), 'unchanged source/authority or exact owned target image', name,
                 _owner.codec.ReasonCode.INPUT_STALE)
        facts.file(name, actual)
    return permitted


def _verify_adoption_target_authority_facts(_owner, root, envelope, intent, facts, permitted, expected_frame):
    for target in envelope['frozen']['targets']:
        checked = _owner.journal.classify_frozen_target(root, target)
        facts.file(str(root / target['path']), checked['actual_raw_digest'])
    for ref in envelope['frozen']['authority_refs']:
        if ref['path'] == _owner.records.CATALOG_PATH:
            continue
        name = str(root / ref['path'])
        actual = _owner._digest(_owner._read(root, ref['path']))
        _owner._require(actual in permitted.get(name, {ref['raw_digest']}), 'original authority binding', ref['path'], _owner.codec.ReasonCode.INPUT_STALE)
        facts.file(name, actual)
    current = _owner._read(root, _owner.records.CATALOG_PATH, optional=True)
    if intent['catalog_after'] is None or current != _owner._decode(intent['catalog_after']):
        _owner._require(_owner._catalog_frame(root, envelope, current, intent['before_files']) == expected_frame,
                 'same affected catalog semantics; unrelated publication may advance', _owner.records.CATALOG_PATH,
                 _owner.codec.ReasonCode.INPUT_STALE)
    facts.file(str(root / _owner.records.CATALOG_PATH), _owner._digest(current))
