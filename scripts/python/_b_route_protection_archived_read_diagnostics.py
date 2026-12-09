"""Archived read diagnostics."""

from __future__ import annotations

def _verify_archived_inventory_diagnostics(_owner, report, reader, rows):
    requirement = report["legacy_manifest_requirement"]
    if requirement["proof"] is not None:
        for path in requirement["proof"]["current"]["files"]:
            reader.read(path, "initial-legacy-boundary", evidence=path.startswith("logs/"))

    historical_ref = report.get("historical_inventory_ref")
    if historical_ref is not None:
        reader.read(historical_ref, "historical-inventory", required=False, evidence=True)
    diagnostics = report["diagnostics"]
    for request in reader.requests:
        path = request["path"]
        if type(path) is not str or path not in rows:
            _owner._fail(_owner.codec.ReasonCode.MISSING_REQUIRED_FIELD, path, "observation for every declared owner read", "missing inventory path binding")
        if not request["allowed"] or (request["required"] and not request["available"]):
            if not any(item.get("location") == path and item.get("severity") == "error"
                       and item.get("code") in ("missing-input", "unsafe-or-unreadable-input") for item in diagnostics):
                _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, path, "retained owner error for unavailable required input", "missing required error diagnostic")
    for diagnostic in reader.diagnostics:
        if not any(
                all(_owner._same_json(item.get(key), diagnostic[key]) for key in ("code", "location", "severity"))
                for item in diagnostics):
            _owner._fail(_owner.codec.ReasonCode.DIGEST_MISMATCH, diagnostic["location"],
                  "retained raw-derived owner diagnostic", diagnostic["code"])
