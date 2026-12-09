"""Defect routing review findings."""

from __future__ import annotations

from typing import Any


def _evaluate_needs_fix_findings(
    _owner, findings: list[dict[str, Any]], *, fix_through: str,
) -> dict[str, Any]:
    """Enforce Needs Fix and P1 floor on review findings."""
    threshold = _owner.SEVERITY_RANK.get(fix_through, 1)
    blocking: list[dict[str, Any]] = []
    deferrable: list[dict[str, Any]] = []
    for item in findings:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "open").strip().lower()
        if status in {"fixed", "resolved", "closed"}:
            continue
        raw_sev = str(item.get("severity") or "").strip().upper()
        sev_map = {"CRITICAL": "P0", "HIGH": "P1", "MEDIUM": "P2", "LOW": "P3", "INFO": "P4"}
        norm_sev = sev_map.get(raw_sev, raw_sev if raw_sev in _owner.SEVERITY_RANK else "P1")
        rank = _owner.SEVERITY_RANK.get(norm_sev, 1)
        entry = {
            "finding_id": str(item.get("finding_id") or item.get("id") or "finding"),
            "severity": norm_sev,
            "message": str(item.get("message") or ""),
            "status": status or "open",
        }
        if rank <= threshold:
            blocking.append(entry)
        else:
            deferrable.append(entry)
    return {
        "fix_through": fix_through,
        "p1_floor_enforced": True,
        "has_blocking_findings": bool(blocking),
        "must_fix_blocking_findings": blocking,
        "deferrable_findings": deferrable,
    }
