"""Protection inventory identity."""

from __future__ import annotations

from typing import Any


def _inventory_rows(_owner, report: Any) -> dict[str, dict]:
    if type(report) is not dict or report.get("schema_version") != _owner.inventory.SCHEMA:
        _owner._fail(_owner.codec.ReasonCode.UNKNOWN_SCHEMA, None, _owner.inventory.SCHEMA,
              report.get("schema_version") if type(report) is dict else type(report).__name__)
    if type(report.get("inputs")) is not list or not report["inputs"]:
        _owner._fail(_owner.codec.ReasonCode.MISSING_REQUIRED_FIELD, None, "nonempty complete inventory inputs", "missing inputs")
    rows = {}
    for row in report["inputs"]:
        if type(row) is not dict or type(row.get("exists")) is not bool:
            _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, None, "inventory input observation", row)
        path = row.get("path")
        try:
            _owner.inventory.canonical_path(path, allow_logs=True)
        except ValueError:
            _owner._fail(_owner.codec.ReasonCode.UNSAFE_PATH, str(path), "canonical inventory path", path)
        if path.casefold() in {key.casefold() for key in rows}:
            _owner._fail(_owner.codec.ReasonCode.CONFLICT, path, "unique inventory input path", path)
        if row["exists"]:
            _owner._checked_digest(row.get("raw_sha256"), path)
        elif row.get("raw_sha256") is not None:
            _owner._fail(_owner.codec.ReasonCode.INVALID_DIGEST, path, "null identity for absent bytes", row.get("raw_sha256"))
        rows[path] = row
    if not set(_owner.inventory.TRIPLET.values()) <= set(rows):
        _owner._fail(_owner.codec.ReasonCode.MISSING_REQUIRED_FIELD, None, "all three original Task files in inventory", "incomplete triplet")
    return rows


def _inventory_identity(_owner, report: dict) -> None:
    _owner._inventory_rows(report)
    if (type(report.get("collection")) is not dict or type(report["collection"].get("root_real")) is not str
            or not report["collection"]["root_real"]
            or (report.get("historical_inventory_ref") is not None and type(report["historical_inventory_ref"]) is not str)):
        _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, None, "v3 original root and historical locator", "malformed observation")
    # A v3 label and self-consistent hashes do not establish which rules the
    # report claims. Support one exact installed policy, without a legacy shim.
    # This does not authenticate the collection event or prove current inputs.
    rules = _owner.inventory.rule_identity()
    if type(report.get("rules")) is not dict or not _owner._same_json(report["rules"], rules):
        _owner._fail(_owner.codec.ReasonCode.UNKNOWN_CODEC_VERSION, None,
              {"supported_inventory_rules": rules}, {"inventory_rules": report.get("rules")})
    for field in ("content_identity", "second_pass_identity"):
        _owner._checked_digest(report.get(field), None)
    diagnostics = report.get("diagnostics")
    if type(diagnostics) is not list or any(type(row) is not dict
            or row.get("severity") not in ("error", "warning") for row in diagnostics):
        _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, None, "inventory diagnostic array with error or warning severity", diagnostics)
    if (report.get("stable") is not True or report["content_identity"] != report["second_pass_identity"]
            or any(row.get("code") in ("git-drift-within-pass", "unstable-inputs") for row in diagnostics)):
        _owner._fail(_owner.codec.ReasonCode.FILE_CHANGED, None, "stable double-read inventory", "unstable inventory")
    # These collector-derived fields are excluded from content_identity. Check
    # their original contract before accepting even a consistently rehashed copy.
    has_errors = any(row["severity"] == "error" for row in diagnostics)
    expected = {"adoptable": not has_errors, "status": "invalid" if has_errors else "stable"}
    actual_metadata = {key: report.get(key) for key in expected}
    if report.get("adoptable") is not expected["adoptable"] or report.get("status") != expected["status"]:
        _owner._fail(_owner.codec.ReasonCode.CONFLICT, None, expected, actual_metadata)
    expected_drift = {"added_inputs": [], "removed_inputs": [], "changed_inputs": [],
                      "git_changed": False, "rules_changed": False}
    if _owner.codec.canonical_digest(report.get("drift")) != _owner.codec.canonical_digest(expected_drift):
        _owner._fail(_owner.codec.ReasonCode.CONFLICT, None, expected_drift, report.get("drift"))
    body = {key: value for key, value in report.items() if key not in _owner._INVENTORY_ENVELOPE}
    actual = _owner.codec.canonical_digest(body)
    if actual != report["content_identity"]:
        _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, None, report["content_identity"], actual)
