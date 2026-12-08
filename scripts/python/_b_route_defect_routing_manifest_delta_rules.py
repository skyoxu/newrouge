"""Defect routing manifest delta rules."""

from __future__ import annotations

from typing import Any


def _check_manifest_weakening(_owner, base_doc: dict[str, Any], proposed_doc: dict[str, Any]) -> list[str]:
    """Compare a proposed MVG manifest against cumulative baseline using update_mvg_baseline._weakens_baseline."""
    reasons: list[str] = []
    base_cov = base_doc.get("coverage") if isinstance(base_doc.get("coverage"), dict) else {}
    prop_cov = proposed_doc.get("coverage") if isinstance(proposed_doc.get("coverage"), dict) else {}
    if _owner.mvg_update._weakens_baseline(base_cov, prop_cov):
        reasons.append("coverage_weakened")

    base_flows = {str(r.get("id")): r for r in (base_doc.get("flows") or []) if isinstance(r, dict) and r.get("id")}
    prop_flows = {str(r.get("id")): r for r in (proposed_doc.get("flows") or []) if isinstance(r, dict) and r.get("id")}
    for fid, frow in sorted(base_flows.items()):
        if fid not in prop_flows:
            reasons.append(f"flow_removed:{fid}")
        elif _owner.mvg_update._weakens_baseline(frow, prop_flows[fid]):
            reasons.append(f"flow_weakened:{fid}")

    base_tests = {str(r.get("id")): r for r in (base_doc.get("tests") or []) if isinstance(r, dict) and r.get("id")}
    prop_tests = {str(r.get("id")): r for r in (proposed_doc.get("tests") or []) if isinstance(r, dict) and r.get("id")}
    for tid_key, trow in sorted(base_tests.items()):
        if tid_key not in prop_tests:
            reasons.append(f"test_removed:{tid_key}")
        elif _owner.mvg_update._weakens_baseline(trow, prop_tests[tid_key]):
            reasons.append(f"test_weakened:{tid_key}")

    return reasons
