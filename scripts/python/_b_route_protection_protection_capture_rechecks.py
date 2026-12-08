"""Protection capture rechecks."""

from __future__ import annotations

def _recheck_protection_raw_and_historical_reads(
    _owner, root, report, diagnostics, raw_files, rows, historical,
):
    for path, data in list(raw_files.items()):
        try:
            current = _owner._read(root, path)
            if current != data:
                diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, path, _owner.codec.raw_digest(data), _owner.codec.raw_digest(current)))
        except _owner.codec.CodecError as error:
            diagnostics.append(error.diagnostic.to_dict())
    # Previously absent files are observations too: creation during collection is drift.
    for path, row in rows.items():
        if not row["exists"] and path in raw_files:
            diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, path, None, _owner.codec.raw_digest(raw_files[path])))
        if row["exists"] or path in raw_files:
            continue
        try:
            data = _owner._read(root, path)
            diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, path, None, _owner.codec.raw_digest(data)))
        except _owner.codec.CodecError as error:
            if error.diagnostic.reason_code != _owner.codec.ReasonCode.FILE_NOT_FOUND:
                diagnostics.append(error.diagnostic.to_dict())
    historical_paths = set()
    if historical is not None:
        historical_paths = {item["path"] for item in historical["input_comparison"]}
        for item in historical["input_comparison"]:
            path = item["path"]
            if item["current_raw_digest"] is not None or path in rows:
                continue
            try:
                current = _owner._read(root, path)
                diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, path, None, _owner.codec.raw_digest(current)))
            except _owner.codec.CodecError as error:
                before_code = item.get("diagnostic", {}).get("reason_code")
                if error.diagnostic.reason_code.value != before_code:
                    diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, path, before_code, error.diagnostic.reason_code.value))
    try:
        git_end = _owner.inventory.git_identity(root)
        if not _owner._same_json(git_end, report.get("git")):
            # Inventory's private blob index is omitted from its public report.
            if not _owner._same_json({k: v for k, v in git_end.items() if k != "blobs"}, report.get("git")):
                diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, "git", report.get("git"),
                    {k: v for k, v in git_end.items() if k != "blobs"}))
    except (OSError, ValueError) as error:
        diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, "git", "stable current Git observation", str(error)))
    try:
        from _b_route_initial_legacy import verify_live
        verify_live(root, report)
    except (OSError, ValueError, KeyError, TypeError) as error:
        diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, "initial-legacy-boundary",
            "unchanged current governed initial observations", str(error)))
    return historical_paths
