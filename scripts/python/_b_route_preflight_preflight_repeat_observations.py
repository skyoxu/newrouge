"""Preflight repeat observations."""

from __future__ import annotations

def _reread_preflight_inventory(
    _owner, observations, current_inventory, candidate, candidate_inventory, zero_task_manifest_absence,
    result, epics, candidate_path, before_reread,
):
    if before_reread is not None:
        before_reread()
    if current_inventory is not None:
        try:
            final_inventory, final_summary, diagnostics = _owner._current_inventory(observations, epics,
                zero_task_manifest_absence=zero_task_manifest_absence)
            result["diagnostics"].extend(diagnostics)
            if candidate_inventory is not None:
                final_candidate, diagnostics = _owner._candidate_inventory(observations, epics, candidate, final_inventory,
                    zero_task_manifest_absence=zero_task_manifest_absence)
                result["diagnostics"].extend(diagnostics)
                if final_candidate["content_identity"] != candidate_inventory["content_identity"]:
                    result["diagnostics"].append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, _owner.codec.Stage.BUNDLE,
                        expected={"path": candidate_path, "value": candidate_inventory["content_identity"]},
                        actual={"candidate_content_identity": final_candidate["content_identity"]},
                        resume_ref=candidate_path).to_dict())
            if final_summary["content_identity"] != result["current_inventory"]["content_identity"]:
                initial_rows = {row["path"]: row["raw_sha256"] for row in current_inventory["inputs"]}
                final_rows = {row["path"]: row["raw_sha256"] for row in final_inventory["inputs"]}
                result["diagnostics"].append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, _owner.codec.Stage.BUNDLE,
                    expected={"path": epics, "value": result["current_inventory"]["content_identity"]},
                    actual={"content_identity": final_summary["content_identity"],
                        "added_inputs": sorted(set(final_rows) - set(initial_rows)),
                        "removed_inputs": sorted(set(initial_rows) - set(final_rows)),
                        "changed_inputs": sorted(source for source in set(initial_rows) & set(final_rows)
                                                 if initial_rows[source] != final_rows[source])},
                    resume_ref=epics).to_dict())
        except _owner.codec.CodecError as error:
            result["diagnostics"].append(error.diagnostic.to_dict())
        except (KeyError, TypeError, ValueError, OSError, UnicodeError, AttributeError) as error:
            result["diagnostics"].append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.FILE_CHANGED, _owner.codec.Stage.BUNDLE,
                expected="same complete current inventory closure", actual=type(error).__name__, resume_ref=epics).to_dict())


def _seal_preflight_preview(_owner, observations, result):
    drift = observations.finish()
    result["diagnostics"].extend(drift)
    result["stable"] = not drift and not any(row["reason_code"] == _owner.codec.ReasonCode.FILE_CHANGED.value
        for row in result["diagnostics"])
    result["observations"] = observations.identities()
    result["ok"] = not result["diagnostics"] and result["stable"]
    result["conclusion_valid"] = result["stable"]
    result["difference_identity"] = _owner.codec.canonical_digest({key: result[key] for key in
        ("scope_id", "changes", "cumulative_changes", "protection_to_current", "governance", "pending",
         "candidate_validation", "semantic_review_inputs", "diagnostics", "observations", "stable")}
        | {"current_inventory": result.get("current_inventory"),
           "candidate_inventory": result.get("candidate_inventory")})
    return result
