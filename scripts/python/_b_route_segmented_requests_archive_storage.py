"""Segmented requests archive storage."""

from __future__ import annotations

import _b_route_segmented_requests_json_serialization as _json_serialization


def _archive_paths(_owner, root, workspace):
    root, workspace = _owner._location(root, workspace)
    archive = workspace.parent / "i"
    manifest = workspace.parent / "input-archive.json"
    if workspace in (archive, manifest):
        _owner._fail("archive_workspace_role")
    _owner._location(root, archive)
    return root, workspace, archive, manifest


def _archive_json(_owner, raw):
    value = _json_serialization._decode_segmented_json(_owner, raw.decode("utf-8", errors="strict"), boundary="archive")
    _owner._json_text(value).encode("utf-8", errors="strict")
    return value


def _write_archive_file(_owner, path, raw):
    with path.open("xb") as stream:
        stream.write(raw)
        stream.flush()
        _owner.os.fsync(stream.fileno())
