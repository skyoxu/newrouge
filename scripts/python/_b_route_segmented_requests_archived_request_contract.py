"""Segmented requests archived request contract."""

from __future__ import annotations

from pathlib import Path


def archive_request_inputs(_owner, root, rendered_request):
    """Permanently copy exactly three issued inputs outside the model workspace."""
    _owner.verify_rendered_request(root, rendered_request)
    root, workspace, archive, manifest_path = _owner._archive_paths(root, rendered_request["workspace"])
    if _owner.os.path.lexists(archive) or _owner.os.path.lexists(manifest_path):
        _owner._fail("input_archive_already_exists")
    state = _owner._ISSUED[rendered_request]
    archive.mkdir(exist_ok=False)
    _owner._location(root, archive)
    rows = []
    for name in sorted(_owner._INPUT_NAMES):
        data = state["pins"][name][0]
        _owner._write_archive_file(archive / name, data)
        rows.append({"name": name, "raw_digest": _owner._raw_digest(data), "byte_length": len(data)})
    manifest = {"schema_version": _owner.ARCHIVE, "protocol": _owner.PROTOCOL,
        "workspace": workspace.relative_to(root).as_posix(), "archive": archive.relative_to(root).as_posix(),
        "inputs": rows, "request_sha256": rendered_request["request_sha256"],
        "envelope_digest": rendered_request["envelope_digest"], "schema_digest": rendered_request["schema_digest"],
        "model_prompt_digest": _owner._raw_digest(rendered_request["model_prompt"].encode("utf-8")),
        "measurement": rendered_request["measurement"]}
    encoded = (_owner._json_text(manifest) + "\n").encode("utf-8")
    _owner._write_archive_file(manifest_path, encoded)
    reference = {"path": manifest_path.relative_to(root).as_posix(), "schema_version": _owner.ARCHIVE,
        "raw_digest": _owner._raw_digest(encoded)}
    actual = _owner._archive_observation(root, reference, workspace)
    if (actual["full_request"] != rendered_request["full_request"]
            or actual["schema_digest"] != rendered_request["schema_digest"]
            or actual["envelope_digest"] != rendered_request["envelope_digest"]):
        _owner._fail("issued_request_archive_changed")
    _owner.verify_rendered_request(root, rendered_request)
    return reference


def verify_request_archive(_owner, root, *, archive_ref, workspace, request_identity):
    """Rebuild cold input from permanent bytes and compare the original claim.

    The core calls this owner directly with its actual immutable reservation.
    This fresh literal observation is not execution/output/semantic authority.
    """
    _owner._closed(request_identity, _owner._ARCHIVE_REQUEST_FIELDS, "archive_request_identity_fields")
    _owner._json_text(request_identity)
    if _owner._identity(request_identity["input_archive_ref"]) != _owner._identity(archive_ref):
        _owner._fail("archive_claim_reference")
    # Claim locators are role assertions, never caller-selected read targets.
    for key, name, version in (("request_ref", "prompt.txt", "newrouge.b-route-segmented-prompt.v1"),
            ("schema_ref", "output-schema.json", "newrouge.b-route-segmented-output-schema.v1")):
        reference = request_identity[key]
        _owner._closed(reference, {"path", "schema_version", "raw_digest"}, "archive_claim_input_reference")
        try:
            expected = (Path(workspace) / name).relative_to(Path(root)).as_posix()
        except ValueError:
            _owner._fail("archive_claim_input_path_or_bytes")
        if reference["path"] != expected or reference["schema_version"] != version:
            _owner._fail("archive_claim_input_path_or_bytes")
        _owner._digest(reference["raw_digest"], "archive_claim_input_digest")
    actual = _owner._archive_observation(root, archive_ref, workspace)
    envelope = actual["envelope"]
    for key in ("protocol", "plan_digest", "node_id", "phase"):
        if request_identity[key] != envelope[key]:
            _owner._fail("archive_claim_" + key)
    if (request_identity["request_sha256"] != actual["request_sha256"]
            or request_identity["schema_digest"] != actual["schema_digest"]
            or _owner._identity(request_identity["input_measurement"]) != _owner._identity(actual["measurement"])):
        _owner._fail("archive_claim_wrapper_schema_or_measurement")
    reserve = request_identity["output_reserve"]
    if type(reserve) is not int or reserve != envelope["output_reserve"]:
        _owner._fail("archive_claim_output_reserve")
    for key, name, version in (("request_ref", "prompt.txt", "newrouge.b-route-segmented-prompt.v1"),
            ("schema_ref", "output-schema.json", "newrouge.b-route-segmented-output-schema.v1")):
        reference = request_identity[key]
        _owner._closed(reference, {"path", "schema_version", "raw_digest"}, "archive_claim_input_reference")
        expected = (actual["workspace"] / name).relative_to(Path(root)).as_posix()
        if (reference["path"] != expected or reference["schema_version"] != version
                or reference["raw_digest"] != actual["input_files"][name]["raw_digest"]):
            _owner._fail("archive_claim_input_path_or_bytes")
    _owner._measurement(request_identity["input_measurement"], actual["full_request"], reserve)
    return actual
