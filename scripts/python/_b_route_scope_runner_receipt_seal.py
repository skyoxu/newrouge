"""Scope runner receipt seal."""

from __future__ import annotations

from typing import Any


def _seal_receipt(_owner, receipt: dict[str, Any]) -> None:
    body = {k: v for k, v in receipt.items() if k not in _owner._VOLATILE_RECEIPT_FIELDS}
    receipt["receipt_id"] = _owner.codec.canonical_digest(body)


def _build_evidence_tiers_summary(
    _owner, executed_tests: list[dict[str, Any]], not_run: list[dict[str, Any]],
    manual_obligations: list[dict[str, Any]],
) -> dict[str, dict[str, int]]:
    tiers: dict[str, dict[str, int]] = {
        name: {"count": 0, "passed": 0, "failed": 0, "not_run": 0, "pending": 0}
        for name in _owner.SIX_EVIDENCE_TIERS
    }

    def _tier_names(item: dict[str, Any]) -> list[str]:
        primary = item.get("evidence_level") or "godot-gdunit"
        return [primary]

    for item in executed_tests:
        for t in _tier_names(item):
            bucket = tiers.setdefault(t, {"count": 0, "passed": 0, "failed": 0, "not_run": 0, "pending": 0})
            bucket["count"] += 1
            if item.get("status") == "passed":
                bucket["passed"] += 1
            else:
                bucket["failed"] += 1
    for item in not_run:
        for t in _tier_names(item):
            bucket = tiers.setdefault(t, {"count": 0, "passed": 0, "failed": 0, "not_run": 0, "pending": 0})
            bucket["count"] += 1
            bucket["not_run"] += 1
            if item.get("blocking_current_delivery"):
                bucket["pending"] += 1
    for _m in manual_obligations:
        tiers["manual"]["count"] += 1
        tiers["manual"]["pending"] += 1
    return tiers
