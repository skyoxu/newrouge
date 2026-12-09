"""Exit b origin proofs."""

from __future__ import annotations

from pathlib import Path
from typing import Any


def _verify_b_origin_entry(_owner, root: Path, entry: dict[str, Any], published_plans: dict[tuple[str, str], dict[str, Any]], published_bindings: dict[tuple[str, str], dict[str, Any]], source_ref_digests: dict[str, str | None]) -> tuple[bool, list[str]]:
    """Verify a task-origins.v1.json entry has valid source_refs and catalog-published plan/binding refs."""
    reasons: list[str] = []
    src_refs = entry.get("source_refs")
    if not isinstance(src_refs, list) or not src_refs:
        reasons.append("missing_source_refs")
    else:
        for sref in src_refs:
            if not isinstance(sref, dict) or not isinstance(sref.get("files"), list) or not sref["files"]:
                reasons.append("invalid_source_ref")
                continue
            for fentry in sref["files"]:
                if not isinstance(fentry, dict) or type(fentry.get("path")) is not str or type(fentry.get("raw_digest")) is not str:
                    reasons.append("invalid_source_ref_file")
                    continue
                fpath = fentry["path"]
                declared_dg = fentry["raw_digest"]
                if fpath not in source_ref_digests:
                    raw_s, err_s = _owner._safe_read_bytes(root, fpath, optional=True)
                    if err_s is not None:
                        source_ref_digests[fpath] = None
                        reasons.append(f"source_ref_read_error:{fpath}")
                    elif raw_s is not None:
                        live_dg = _owner.codec.raw_digest(raw_s)
                        source_ref_digests[fpath] = live_dg
                        if live_dg != declared_dg:
                            reasons.append(f"source_ref_digest_mismatch:{fpath}")
                    else:
                        # Clean-clone logs/** source artifacts may be absent; non-log sources MUST exist.
                        if fpath.startswith("logs/"):
                            source_ref_digests[fpath] = f"declared:{declared_dg}"
                        else:
                            source_ref_digests[fpath] = None
                            reasons.append(f"source_ref_missing:{fpath}")
                else:
                    recorded = source_ref_digests[fpath]
                    if recorded is None:
                        reasons.append(f"source_ref_missing_or_unreadable:{fpath}")
                    elif recorded.startswith("declared:"):
                        if recorded != f"declared:{declared_dg}":
                            reasons.append(f"source_ref_digest_mismatch:{fpath}")
                    elif recorded != declared_dg:
                        reasons.append(f"source_ref_digest_mismatch:{fpath}")

    plan_refs = entry.get("plan_refs")
    if not isinstance(plan_refs, list) or not plan_refs:
        reasons.append("missing_plan_refs")
    else:
        for pref in plan_refs:
            if not isinstance(pref, dict) or type(pref.get("path")) is not str or type(pref.get("digest")) is not str:
                reasons.append("invalid_plan_ref")
                continue
            if (pref["path"], pref["digest"]) not in published_plans:
                reasons.append(f"unpublished_or_mismatched_plan:{pref['path']}")

    binding_refs = entry.get("binding_refs")
    if not isinstance(binding_refs, list) or not binding_refs:
        reasons.append("missing_binding_refs")
    else:
        for bref in binding_refs:
            if not isinstance(bref, dict) or type(bref.get("path")) is not str or type(bref.get("digest")) is not str:
                reasons.append("invalid_binding_ref")
                continue
            if (bref["path"], bref["digest"]) not in published_bindings:
                reasons.append(f"unpublished_or_mismatched_binding:{bref['path']}")

    return len(reasons) == 0, reasons
