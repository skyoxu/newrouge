"""Preflight typed authority and manifests."""

from __future__ import annotations

def _collect_preflight_semantic_authority(
    _owner, observations, current_inventory, candidate, result, epics, value, snapshot, protection_input,
    changes, before_docs, intents_path,
):
    inv_path = value["inventory_ref"]["ref"].split("#", 1)[0]
    scope, reviews, diagnostics = _owner._intents(observations, _owner.path(intents_path), epics, protection_input,
                                         inv_path, candidate, changes)
    result.update(scope_id=scope, semantic_review_inputs=reviews)
    result["diagnostics"].extend(diagnostics)
    current_projection = _owner.protection.triplet_definition_projection(before_docs)
    result["protection_to_current"] = {
        "triplet_definition_changed": not _owner.protection._same_json(snapshot["triplet"]["definition"], current_projection),
        "raw_changes": [{"path": row["path"], "before_raw_digest": row["raw_digest"],
                         "current_raw_digest": _owner.codec.raw_digest(observations.values[row["path"]])
                            if observations.values.get(row["path"]) is not None else None}
                        for row in snapshot["raw_files"] if row["path"] in observations.values and
                        row["raw_digest"] != (_owner.codec.raw_digest(observations.values[row["path"]])
                            if observations.values[row["path"]] is not None else None)]}
    governance, diagnostics = _owner._governance(observations, candidate, before_docs)
    result["governance"] = governance
    result["diagnostics"].extend(diagnostics)
    pending, diagnostics = _owner._pending(observations)
    result["pending"] = pending
    result["diagnostics"].extend(diagnostics)
    current_manifests, after_manifests = [], []
    manifest_paths = {row["path"] for row in snapshot["cumulative"]} | {
        row["path"] for row in current_inventory["manifests"]} | {
        source for source in candidate if source.startswith("docs/testing/mvg/")}
    for source in sorted(manifest_paths):
        raw = observations.read(source, optional=True)
        if raw is not None:
            current = _owner.codec.strict_json_loads(raw)
            current_manifests.append({"path": source, "document": current, "canonical_digest": _owner.codec.canonical_digest(current)})
        after_raw = candidate.get(source, raw)
        if after_raw is not None:
            after = _owner.codec.strict_json_loads(after_raw)
            after_manifests.append({"path": source, "document": after, "canonical_digest": _owner.codec.canonical_digest(after)})
    baseline_changes = _owner.protection._manifest_changes(snapshot["cumulative"], current_manifests)
    result["cumulative_changes"] = _owner.protection._manifest_changes(current_manifests, after_manifests)
    for change in [*baseline_changes, *result["cumulative_changes"]]:
        # The baseline owner compares exclusions conservatively even when
        # there is no before manifest. Its own applicability flag marks
        # that case as additive: there is no prior obligation to weaken.
        if not change["source_backed_review_required"]:
            change["weakening_detected"] = False
        if change["weakening_detected"]:
            result["diagnostics"].append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.SEMANTIC_ERROR, _owner.codec.Stage.BUNDLE,
                change["path"], "independent source-backed weakening review; locator alone cannot authorize",
                {key: change[key] for key in ("removed_obligations", "weakened_obligations", "manual_limits_changed")},
                change["path"]).to_dict())
