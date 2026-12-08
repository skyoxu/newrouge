"""Segmented requests archive read proof."""

from __future__ import annotations

from pathlib import Path
import _b_route_segmented_requests_archive_input_observation as _archive_input_observation


def _archive_observation(_owner, root, archive_ref, workspace):
    """Observe literal inputs; this does not authorize any model-workspace output."""
    _owner._closed(archive_ref, {"path", "schema_version", "raw_digest"}, "archive_reference_fields")
    if archive_ref["schema_version"] != _owner.ARCHIVE:
        _owner._fail("archive_reference_schema")
    _owner._digest(archive_ref["raw_digest"], "archive_reference_digest")
    try:
        expected_locator = (Path(workspace).parent / "input-archive.json").relative_to(Path(root)).as_posix()
    except ValueError:
        _owner._fail("archive_reference_locator")
    if archive_ref["path"] != expected_locator:
        _owner._fail("archive_reference_locator")
    root, workspace, archive, manifest_path = _owner._archive_paths(root, workspace)
    # A caller locator never selects a different file, even for metadata access.
    if archive_ref["path"] != manifest_path.relative_to(root).as_posix():
        _owner._fail("archive_reference_locator")
    manifest_raw, manifest_identity = _owner._read_plain(manifest_path)
    if _owner._raw_digest(manifest_raw) != archive_ref["raw_digest"]:
        _owner._fail("archive_manifest_raw_binding")
    manifest = _owner._archive_json(manifest_raw)
    _owner._closed(manifest, _owner._ARCHIVE_FIELDS, "archive_manifest_fields")
    if (manifest["schema_version"] != _owner.ARCHIVE or manifest["protocol"] != _owner.PROTOCOL
            or manifest["workspace"] != workspace.relative_to(root).as_posix()
            or manifest["archive"] != archive.relative_to(root).as_posix()):
        _owner._fail("archive_manifest_locations")
    members, directories, observed, pins, input_files = _archive_input_observation._observe_archived_request_inputs(_owner,
        root, workspace, archive, manifest_path, manifest,
    )
    schema = _owner._archive_json(observed["output-schema.json"])
    envelope = _owner._input_envelope_bytes(observed["input.json"])
    if type(schema) is not dict:
        _owner._fail("archive_schema_not_object")
    reserve = manifest["measurement"].get("reserved_continuation_tokens") if type(manifest["measurement"]) is dict else None
    _owner._envelope(envelope, reserve)
    model_prompt = _owner._model_prompt(archive, archive / "prompt.txt", archive / "output.json")
    _owner._text(model_prompt, "archive_model_prompt")
    full_request = _owner._json_text({"prompt": model_prompt, "output_schema": schema})
    expected = {"request_sha256": _owner._raw_digest(full_request.encode("utf-8")), "schema_digest": _owner._identity(schema),
        "envelope_digest": _owner._identity(envelope), "model_prompt_digest": _owner._raw_digest(model_prompt.encode("utf-8"))}
    for key, digest in expected.items():
        if manifest[key] != digest:
            _owner._fail("archive_" + key + "_binding")
    _owner._measurement(manifest["measurement"], full_request, reserve)
    _archive_input_observation._recheck_archived_request_inputs(_owner,
        root, workspace, archive, manifest_path, manifest_raw, manifest_identity, members, directories, pins,
    )
    paths = {"workspace": workspace, "prompt_path": workspace / "prompt.txt",
        "schema_path": workspace / "output-schema.json", "output_path": workspace / "output.json"}
    return {**paths, "paths": paths, "archive_ref": _owner.deepcopy(archive_ref), "archive_path": archive,
        "manifest_digest": archive_ref["raw_digest"], "model_prompt": model_prompt, "full_request": full_request,
        "request_sha256": expected["request_sha256"], "schema": schema, "envelope": envelope,
        "measurement": _owner.deepcopy(manifest["measurement"]), "envelope_digest": expected["envelope_digest"],
        "schema_digest": expected["schema_digest"], "input_files": input_files, "workspace_members": members}
