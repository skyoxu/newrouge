"""Selector recovery publication artifacts."""

from __future__ import annotations


def _history_artifacts(_owner, root, value, operations):
    """Authenticate a finite prefix identity, not a permissive file wildcard."""
    home = _owner.sources.checked_path(root, _owner.RUN_REF + "/recovery/s1")
    expected = {"p": _owner._json_bytes(value), "j": _owner._json_bytes(value)}
    expected.update({"o" + str(index): row[2] for index, row in enumerate(operations)})
    result = {}
    for path in home.iterdir():
        if not path.name.startswith(value["kind"] + "-history-"):
            continue
        pattern = (_owner.re.escape(value["kind"] + "-history-" + value["nonce"] + "-") +
                   r"(p|j|o[0-9]+)-(0|[1-9][0-9]*)-([0-9a-f]{64})\.bin")
        match = _owner.re.fullmatch(pattern, path.name)
        _owner.require(match is not None and match.group(1) in expected, "transaction_history_filename_changed")
        total = expected[match.group(1)]
        count = int(match.group(2))
        _owner.require(count <= len(total), "transaction_history_prefix_length_changed")
        snapshot = total[:count]
        _owner.require(_owner.codec.raw_digest(snapshot)[7:] == match.group(3), "transaction_history_prefix_identity_changed")
        _owner.require(snapshot.startswith(_owner._plain_bytes(path)), "transaction_history_bytes_changed")
        result[path] = snapshot
    return result


def _transaction_artifacts(_owner, root, value, operations):
    result = {path: expected for path, expected in _owner._history_artifacts(root, value, operations).items()}
    raw = _owner._json_bytes(value)
    home = _owner.sources.checked_path(root, _owner.RUN_REF + "/recovery/s1")
    material, part, pending = _owner._publication_paths(home, value, raw)
    for path in (material, part, pending):
        if _owner.os.path.lexists(path):
            data = _owner._plain_bytes(path)
            _owner.require(raw.startswith(data) and (path != material or data == raw), "publication_prefix_changed")
            result[path] = raw
    for index, (target_ref, _before, after) in enumerate(operations):
        _, temporary, legacy_evidence = _owner._operation_paths(root, value, index, target_ref)
        for path in (temporary, legacy_evidence):
            if _owner.os.path.lexists(path):
                _owner.require(after.startswith(_owner._plain_bytes(path)), "transaction_temporary_bytes_changed")
                result[path] = after
    return result


def _journal_artifacts(_owner, root, anchor, *, publication_images):
    """Only journal-bound temporary bytes, including owned partial writes, enter."""
    result = set()
    for kind in _owner._TRANSACTIONS:
        reference = _owner.RUN_REF + "/recovery/s1/" + kind + "-transaction.json"
        if not _owner._has_transaction(root, kind):
            continue
        value, operations = _owner._journal(root, kind, anchor,
            publication_image=(publication_images or {}).get(kind))
        if _owner.os.path.lexists(root / reference):
            result.add(reference)
        result.update(path.relative_to(root).as_posix() for path in _owner._transaction_artifacts(root, value, operations))
        if kind == "reservation":
            # A receipt may exist even when the parent image is uncertain. It
            # remains unqualified evidence; permit only this exact charged row's
            # finite native receipt path while reconciling its liability.
            result.add(_owner.RUN_REF + "/dispatch-receipts/dispatch-13.json")
        for index, (target_ref, _before, after) in enumerate(operations):
            result.add(target_ref)
    return result


def _targets_close(_owner, root, value, operations):
    for index, (target_ref, before, after) in enumerate(operations):
        target, _temporary, _legacy = _owner._operation_paths(root, value, index, target_ref)
        current = _owner.codec.read_reference_bytes(root, target_ref) if _owner.os.path.lexists(target) else None
        _owner.require(current in (before, after), "transaction_target_not_pre_or_postimage:" + target_ref)
    _owner._transaction_artifacts(root, value, operations)


def _complete_publication(_owner, root, value, operations):
    final = _owner.sources.checked_path(root, _owner.RUN_REF + "/recovery/s1/" + value["kind"] + "-transaction.json")
    if _owner.os.path.lexists(final):
        _owner.require(_owner.same(_owner.read(root, final.relative_to(root).as_posix()), value), "published_transaction_changed")
        return
    _owner._targets_close(root, value, operations)
    _owner._durable(final, value, exclusive=True)
    checked, _ = _owner._journal(root, value["kind"], _owner._trusted_anchor(root))
    _owner.require(_owner.same(checked, value), "transaction_changed_during_publication_resume")
