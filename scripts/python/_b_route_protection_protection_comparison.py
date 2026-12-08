"""Protection comparison."""

from __future__ import annotations

from pathlib import Path


def _changes(_owner, before: dict, after: dict) -> dict:
    return {"added": sorted(after.keys() - before.keys()), "removed": sorted(before.keys() - after.keys()),
            "changed": sorted(key for key in before.keys() & after.keys() if not _owner._same_json(before[key], after[key]))}


def _manifest_changes(_owner, before: list[dict], after: list[dict]) -> list[dict]:
    old, new = {row["path"]: row for row in before}, {row["path"]: row for row in after}
    changes = []
    for path in sorted(set(old) | set(new)):
        left, right = old.get(path), new.get(path)
        if left is not None and right is not None and _owner._same_json(left["document"], right["document"]):
            continue
        a, b = (left or {}).get("document", {}), (right or {}).get("document", {})
        for document in (a, b):
            if type(document) is not dict or type(document.get("coverage", {})) is not dict:
                _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, path, "manifest object and coverage object", "malformed cumulative input")
            for section in ("flows", "tests"):
                values = document.get(section, [])
                if type(values) is not list or any(type(row) is not dict or type(row.get("id")) is not str
                                                  or not row["id"] for row in values):
                    _owner._fail(_owner.codec.ReasonCode.INVALID_TYPE, path + "#/" + section,
                          "original manifest rows with nonempty string IDs", "malformed cumulative rows")
        removed, weakened, added = [], [], []
        for section in ("flows", "tests"):
            old_rows = {row["id"]: row for row in a.get(section, [])}
            new_rows = {row["id"]: row for row in b.get(section, [])}
            removed.extend(section + "/" + str(key) for key in old_rows.keys() - new_rows.keys())
            added.extend(section + "/" + str(key) for key in new_rows.keys() - old_rows.keys())
            weakened.extend(section + "/" + str(key) for key in old_rows.keys() & new_rows.keys()
                            if _owner._weakens_baseline(old_rows[key], new_rows[key]))
        manual_changed = not _owner._same_json(a.get("coverage", {}).get("excluded_claims"), b.get("coverage", {}).get("excluded_claims"))
        coverage_weakened = _owner._weakens_baseline(a.get("coverage", {}), b.get("coverage", {}))
        changes.append({"path": path, "before_digest": left["canonical_digest"] if left else None,
            "after_digest": right["canonical_digest"] if right else None,
            "removed_obligations": sorted(removed), "added_obligations": sorted(added),
            "weakened_obligations": sorted(weakened), "manual_limits_changed": manual_changed,
            "weakening_detected": bool(removed or weakened or coverage_weakened or (left is not None and right is None)),
            "source_backed_review_required": left is not None,
            "source_backed_review_verified": False, "apply_authorized": False})
    return changes


def compare_protection(_owner, root: Path, baseline_path: str, epics: str, *, historical_inventory: str | None) -> ProtectionComparison:
    """Capture current state even if the old archive is corrupt; never restore it."""
    current = _owner.collect_protection(root, epics, historical_inventory=historical_inventory)
    baseline, previous = _owner._verification_summary(baseline_path), None
    try:
        previous, _inventory_report, _raw = _owner._load_snapshot(_owner.Path(root).absolute(), baseline_path)
        baseline = _owner._verification_summary(baseline_path, previous)
    except _owner.codec.CodecError as error:
        baseline["diagnostics"].append(error.diagnostic.to_dict())
    except (KeyError, TypeError, ValueError, OSError) as error:
        baseline["diagnostics"].append(_owner._diagnostic(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, baseline_path,
            "complete supported protection archive", type(error).__name__))
    report = {"ok": False, "claim": "read_only_protection_comparison", "baseline": baseline,
        "current_snapshot_digest": current.snapshot["snapshot_digest"], "changes": None,
        "old_done_satisfies_new_obligations": False, "authorization": dict(_owner.AUTHORIZATION), "diagnostics": []}
    if baseline["ok"]:
        try:
            now = current.snapshot
            if now["triplet"] is None:
                _owner._fail(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, None, "current complete triplet", "invalid current inputs")
            report["changes"] = {
                "task_definitions": _owner._changes({row["task_id"]: row["definition_digest"] for row in previous["tasks"]},
                                             {row["task_id"]: row["definition_digest"] for row in now["tasks"]}),
                "task_states": _owner._changes({row["task_id"]: row["state_digest"] for row in previous["tasks"]},
                                        {row["task_id"]: row["state_digest"] for row in now["tasks"]}),
                "raw_files": _owner._changes({row["path"]: row["raw_digest"] for row in previous["raw_files"]},
                                      {row["path"]: row["raw_digest"] for row in now["raw_files"]}),
                "triplet_definition_changed": previous["triplet"]["definition_digest"] != now["triplet"]["definition_digest"],
                "manifests": _owner._manifest_changes(previous["cumulative"], now["cumulative"]),
                "source_test_history_references_changed": _owner._changes(
                    {row["task_id"]: row["source_test_history_references"] for row in previous["tasks"]},
                    {row["task_id"]: row["source_test_history_references"] for row in now["tasks"]})}
            report["ok"] = now["capture_complete"] is True
            if not report["ok"]:
                report["diagnostics"].append(_owner._diagnostic(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, None,
                    "complete current capture", "current inventory has unresolved input errors"))
        except _owner.codec.CodecError as error:
            report["diagnostics"].append(error.diagnostic.to_dict())
        except (KeyError, TypeError, ValueError, AttributeError) as error:
            report["diagnostics"].append(_owner._diagnostic(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, baseline_path,
                "complete comparable current cumulative inputs", type(error).__name__))
    else:
        report["diagnostics"] = _owner.copy.deepcopy(baseline["diagnostics"])
    return _owner.ProtectionComparison(current, report)
