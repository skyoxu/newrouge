"""Scope runner manifest applicability."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _applicable_manifest_execution_items(_owner, scope_doc, manifest_doc, test_by_id):
    scope_exec = (scope_doc.get("execution_plan") or {}).get("executable_tests") or []
    all_dotnet_gdunit = [
        item for item in scope_exec
        if isinstance(item, dict) and item.get("kind") in {"dotnet", "gdunit"}
    ]
    manifest_flow_ids = {
        f["id"] for f in (manifest_doc.get("flows") or [])
        if isinstance(f, dict) and isinstance(f.get("id"), str)
    }
    auth_refs = scope_doc.get("authority_refs") or {}
    allowed_paths = {
        r["path"]
        for key in ("manifest_refs", "cumulative_baseline_refs")
        for r in (auth_refs.get(key) or [])
        if isinstance(r, dict) and isinstance(r.get("path"), str)
    }
    if len(allowed_paths) <= 1:
        applicable_exec = all_dotnet_gdunit
    else:
        applicable_exec = [
            item for item in all_dotnet_gdunit
            if bool(set(item.get("flow_ids") or []) & manifest_flow_ids) or item.get("test_id") in test_by_id
        ]
        if all_dotnet_gdunit and not applicable_exec:
            applicable_exec = all_dotnet_gdunit
    return applicable_exec


def _check_executable_manifest_members(_owner, applicable_exec, test_by_id, errors, reason_code, manifest_rel, snapshot_root):
    for item in applicable_exec:
        tid = item.get("test_id")
        if tid not in test_by_id:
            errors.append(f"Manifest {manifest_rel} is missing scope-required test: {tid}")
            reason_code = "missing_required_test"
            continue
        mrow = test_by_id[tid]
        if mrow.get("state") != "implemented":
            errors.append(f"Scope-required test {tid} is not implemented in {manifest_rel} (state={mrow.get('state')})")
            reason_code = "missing_required_test"
        elif not _owner.safe_path(snapshot_root, mrow["path"]).is_file():
            errors.append(f"Scope-required test file missing in snapshot: {mrow['path']}")
            reason_code = "missing_required_test"
        else:
            # Verify descriptor compatibility between VerificationScope and manifest (fail closed on conflict!).
            desc_diffs: list[str] = []
            if str(item.get("kind") or "") != str(mrow.get("kind") or ""):
                desc_diffs.append(f"kind({item.get('kind')}!={mrow.get('kind')})")
            item_path = str(item.get("path") or "").replace("\\", "/")
            mrow_path = str(mrow.get("path") or "").replace("\\", "/")
            if item_path and item_path != mrow_path:
                desc_diffs.append(f"path({item_path}!={mrow_path})")
            item_sel = str(item.get("selector") or "")
            mrow_sel = str(mrow.get("selector") or "")
            if item_sel != mrow_sel:
                desc_diffs.append(f"selector({item_sel}!={mrow_sel})")
            if item.get("min_tests") is not None and int(item["min_tests"]) != int(mrow.get("min_tests") or 1):
                desc_diffs.append(f"min_tests({item.get('min_tests')}!={mrow.get('min_tests')})")
            item_lvl = item.get("evidence_level")
            mrow_lvl = mrow.get("evidence_level")
            if item_lvl and mrow_lvl:
                norm_item_lvl = _owner.normalize_evidence_tier(str(item.get("kind") or ""), str(item_lvl))
                norm_mrow_lvl = _owner.normalize_evidence_tier(str(mrow.get("kind") or ""), str(mrow_lvl))
                if norm_item_lvl != norm_mrow_lvl:
                    desc_diffs.append(f"evidence_level({item_lvl}!={mrow_lvl})")
            if desc_diffs:
                errors.append(
                    f"Descriptor mismatch between VerificationScope and manifest for test {tid}: {', '.join(desc_diffs)}"
                )
                reason_code = "descriptor_mismatch"
    return reason_code


def _validate_manifest_for_scope(
    _owner, snapshot_root: Path, manifest_doc: dict[str, Any], scope_doc: dict[str, Any],
    manifest_rel: str, *, is_superset: bool,
) -> tuple[list[str], str]:
    """Validate target manifest via full _mvg_manifest.validate_manifest + verify scheduled tests exist."""
    errors: list[str] = []
    reason_code = "ok"
    if not isinstance(manifest_doc, dict):
        return ["Manifest must be a JSON object"], "schema_validation_failed"
    if manifest_doc.get("schema_version") != "newrouge.mvg-integration.v1":
        return ["Unsupported manifest schema_version"], "unknown_schema"

    base_errors = _owner.validate_manifest(snapshot_root, manifest_doc, executable=False)
    errors.extend(base_errors)

    tests = manifest_doc.get("tests") or []
    test_by_id: dict[str, dict[str, Any]] = {
        row["id"]: row for row in tests
        if isinstance(row, dict) and isinstance(row.get("id"), str)
    }

    # Verify every applicable executable dotnet/gdunit test declared by VerificationScope is present and implemented.
    applicable_exec = _applicable_manifest_execution_items(_owner, scope_doc, manifest_doc, test_by_id)
    reason_code = _check_executable_manifest_members(_owner, applicable_exec, test_by_id, errors, reason_code, manifest_rel, snapshot_root)

    # When running conservative_superset, verify all implemented extra tests exist in snapshot too.
    if is_superset:
        for mrow in tests:
            if not isinstance(mrow, dict) or mrow.get("state") != "implemented":
                continue
            tpath = mrow.get("path")
            if not isinstance(tpath, str) or not tpath:
                continue
            try:
                if not _owner.safe_path(snapshot_root, tpath).is_file():
                    errors.append(f"Superset test file missing in snapshot: {tpath}")
                    reason_code = "missing_required_test"
            except ValueError as exc:
                errors.append(f"{mrow.get('id')}: unsafe path ({exc})")

    if errors and reason_code == "ok":
        reason_code = "schema_validation_failed"
    return errors, reason_code


def _scope_manifest_map(_owner, scope_doc: dict[str, Any]) -> dict[str, str]:
    """Return {manifest_rel_path: declared_manifest_sha256} from VerificationScope authority_refs."""
    auth = scope_doc.get("authority_refs") or {}
    result: dict[str, str] = {}
    for bucket in ("manifest_refs", "cumulative_baseline_refs"):
        for item in auth.get(bucket) or []:
            if isinstance(item, dict) and isinstance(item.get("path"), str) and isinstance(item.get("manifest_sha256"), str):
                result[item["path"]] = item["manifest_sha256"]
    return result
