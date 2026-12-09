"""Protection capture reads."""

from __future__ import annotations

def _read_protection_inventory_and_archive(_owner, root, epics, historical_inventory, between_reads):
    report = _owner.codec.strict_json_loads(_owner.json.dumps(_owner.inventory.collect_inventory(root, epics,
        **({"historical_inventory": historical_inventory} if historical_inventory is not None else {})), ensure_ascii=False))
    diagnostics, raw_files = [], {}
    try:
        rows = _owner._inventory_rows(report)
    except _owner.codec.CodecError as error:
        # Malformed inventory rows still yield a blocked candidate with diagnostics.
        diagnostics.append(error.diagnostic.to_dict())
        rows = {}
    except (KeyError, TypeError, ValueError) as error:
        diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, None,
            "valid inventory input rows", type(error).__name__))
        rows = {}
    try:
        _owner._inventory_identity(report)
    except _owner.codec.CodecError as error:
        diagnostics.append(error.diagnostic.to_dict())
    except (KeyError, TypeError, ValueError) as error:
        diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, None,
            "valid inventory identity", type(error).__name__))
    for path, row in rows.items():
        try:
            data = _owner._read(root, path)
            raw_files[path] = data
            actual = _owner.codec.raw_digest(data)
            if actual != row["raw_sha256"] or not row["exists"]:
                diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, path, row["raw_sha256"], actual))
        except _owner.codec.CodecError as error:
            if row["exists"] or error.diagnostic.reason_code != _owner.codec.ReasonCode.FILE_NOT_FOUND:
                diagnostics.append(error.diagnostic.to_dict())
    historical = _owner._historical(root, historical_inventory, raw_files, diagnostics) if historical_inventory is not None else None
    if between_reads is not None:
        between_reads()
    return report, diagnostics, raw_files, rows, historical
