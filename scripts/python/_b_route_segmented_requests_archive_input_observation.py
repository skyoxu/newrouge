"""Segmented requests archive input observation."""

from __future__ import annotations


def _observe_archived_request_inputs(_owner, root, workspace, archive, manifest_path, manifest):
    rows = manifest["inputs"]
    if type(rows) is not list or len(rows) != 3:
        _owner._fail("archive_input_inventory")
    for row in rows:
        _owner._closed(row, {"name", "raw_digest", "byte_length"}, "archive_input_fields")
        _owner._digest(row["raw_digest"], "archive_input_digest")
        if type(row["byte_length"]) is not int or row["byte_length"] < 0:
            _owner._fail("archive_input_length")
    if [row["name"] for row in rows] != sorted(_owner._INPUT_NAMES):
        _owner._fail("archive_input_order_or_membership")
    if {path.name for path in archive.iterdir()} != _owner._INPUT_NAMES:
        _owner._fail("archive_not_input_only")
    # Record all actual members without granting or masking a single sidecar.
    # Core must still authenticate the entire real output inventory separately.
    members = tuple(sorted(path.name for path in workspace.iterdir()))
    if not _owner._INPUT_NAMES <= set(members):
        _owner._fail("archive_actual_inputs_missing")
    directories = {}
    for directory in (root, workspace, archive, manifest_path.parent):
        info = directory.lstat()
        directories[directory] = (info.st_dev, info.st_ino)
    observed, pins, input_files = {}, {}, {}
    for row in rows:
        name = row["name"]
        data, identity = _owner._read_plain(archive / name)
        actual, actual_identity = _owner._read_plain(workspace / name)
        if (len(data) != row["byte_length"] or _owner._raw_digest(data) != row["raw_digest"] or actual != data):
            _owner._fail("archive_original_input_bytes_changed")
        observed[name] = data
        pins[archive / name] = (data, identity)
        pins[workspace / name] = (actual, actual_identity)
        input_files[name] = {"raw_digest": row["raw_digest"], "byte_length": row["byte_length"]}
    return members, directories, observed, pins, input_files


def _recheck_archived_request_inputs(
    _owner, root, workspace, archive, manifest_path, manifest_raw, manifest_identity, members,
    directories, pins,
):
    for path, (before, identity) in pins.items():
        after, after_identity = _owner._read_plain(path)
        if before != after or identity != after_identity:
            _owner._fail("archive_inputs_changed_during_observation")
    after_manifest, after_identity = _owner._read_plain(manifest_path)
    if after_manifest != manifest_raw or after_identity != manifest_identity:
        _owner._fail("archive_manifest_changed_during_observation")
    if ({path.name for path in archive.iterdir()} != _owner._INPUT_NAMES
            or tuple(sorted(path.name for path in workspace.iterdir())) != members):
        _owner._fail("archive_membership_changed_during_observation")
    _owner._location(root, workspace)
    _owner._location(root, archive)
    for directory, identity in directories.items():
        info = directory.lstat()
        if (info.st_dev, info.st_ino) != identity:
            _owner._fail("archive_directory_changed_during_observation")
