"""Protection capture package."""

from __future__ import annotations

def _assemble_protection_capture(
    _owner, root, report, diagnostics, raw_files, rows, historical, historical_paths,
):
    triplet, tasks, cumulative = None, [], []
    frozen = {"task_set": "unproven", "candidate_count": None, "candidates": [], "classification_authorized": False}
    try:
        triplet, tasks, cumulative, frozen = _owner._materials(report, raw_files)
    except _owner.codec.CodecError as error:
        diagnostics.append(error.diagnostic.to_dict())
    except (KeyError, TypeError, ValueError) as error:
        diagnostics.append(_owner._diagnostic(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, None, "complete raw materialization", type(error).__name__))
    archived = []
    for path in sorted(set(rows) | set(raw_files) | historical_paths):
        data = raw_files.get(path)
        digest = _owner.codec.raw_digest(data) if data is not None else None
        canonical = None
        if data is not None and path.endswith(".json"):
            try:
                canonical = _owner.codec.canonical_digest(_owner.codec.strict_json_loads(data))
            except _owner.codec.CodecError:
                pass  # Original invalid bytes are still preserved and diagnosed by their owner.
        archived.append({"path": path, "exists": data is not None, "raw_digest": digest,
            "canonical_digest": canonical, "size_bytes": len(data) if data is not None else None,
            "artifact": "raw/" + digest[7:] + ".bin" if digest is not None else None,
            "roles": rows.get(path, {}).get("roles", ["historical-backlink"] )})
    stable = report.get("stable") is True and not diagnostics
    from _b_route_initial_legacy import summary
    snapshot = {"schema_version": _owner.SCHEMA, "content_codec": _owner.codec.CODEC_VERSION,
        "projection_codec": _owner.codec.PROJECTION_CODEC, "status_authority": _owner.inventory.TRIPLET["master"],
        "collection": _owner.copy.deepcopy(report.get("collection")),
        "inventory": {"artifact": "inventory.json", "raw_digest": _owner.codec.raw_digest(_owner._json_bytes(report)),
            "content_identity": report.get("content_identity"), "adoptable": report.get("adoptable") is True,
            "diagnostics": _owner.copy.deepcopy(report.get("diagnostics", []))},
        "legacy_manifest_requirement": summary(report),
        "raw_files": archived, "triplet": triplet, "tasks": tasks, "cumulative": cumulative,
        "frozen_a": frozen, "historical_inventory": historical, "diagnostics": diagnostics,
        "stable": stable, "capture_complete": stable and report.get("adoptable") is True and triplet is not None,
        "authorization": dict(_owner.AUTHORIZATION),
        "verification_limits": ["Read-only candidate, not a formal protection baseline or frozen-A policy.",
            "Missing historical debug attachments remain unresolved observations, not operation prerequisites; old done never satisfies new obligations.",
            "No committed reverse-governance proof is implemented; every Task candidate is blocked.",
            "Double-read observations do not isolate against external concurrent writers.",
            "Receipt target projections, policy bootstrap, journal and publication are not implemented."]}
    snapshot["snapshot_digest"] = _owner.codec.canonical_digest(snapshot)
    return _owner.ProtectionCapture(snapshot, report, raw_files, root)
