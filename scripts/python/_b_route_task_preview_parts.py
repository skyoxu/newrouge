"""Task preview parts."""

from __future__ import annotations

from typing import Any


def _aggregate_parts(_owner, plan: dict[str, Any], flows_by_id: dict[str, dict[str, Any]] | None) -> list[dict[str, Any]]:
    by_kind: dict[str, dict[str, Any]] = {}
    flows = list(flows_by_id.values()) if flows_by_id is not None else list(plan["definitions"]["flows"])
    for flow in flows:
        for part in flow.get("parts", []):
            kind = part["kind"]
            entry = by_kind.setdefault(
                kind,
                {"kind": kind, "applicable": False, "rationales": [], "responsibilities": []},
            )
            if part["applicability"] == "applicable":
                entry["applicable"] = True
                for item in part.get("responsibilities", []):
                    if item not in entry["responsibilities"]:
                        entry["responsibilities"].append(item)
            if part.get("rationale") and part["rationale"] not in entry["rationales"]:
                entry["rationales"].append(part["rationale"])

    result: list[dict[str, Any]] = []
    for kind in _owner.PART_KINDS:
        entry = by_kind.get(kind)
        if entry is None:
            result.append(
                {
                    "kind": kind,
                    "applicability": "not_applicable",
                    "rationale": f"No committed Flow in plan {plan['plan_id']} declares applicable {kind} responsibilities.",
                    "responsibilities": [],
                }
            )
        elif entry["applicable"]:
            responsibilities = entry["responsibilities"] or [f"Deliver {kind} responsibilities for {plan['plan_id']}."]
            result.append(
                {
                    "kind": kind,
                    "applicability": "applicable",
                    "rationale": " | ".join(entry["rationales"]) or f"Applicable {kind} responsibilities.",
                    "responsibilities": responsibilities,
                }
            )
        else:
            result.append(
                {
                    "kind": kind,
                    "applicability": "not_applicable",
                    "rationale": " | ".join(entry["rationales"]) or f"Not applicable for plan {plan['plan_id']}.",
                    "responsibilities": [],
                }
            )
    return result


def _choose_view_for_flow(_owner, flow: dict[str, Any], parts: list[dict[str, Any]]) -> str:
    applicable_kinds = {p["kind"] for p in parts if p["applicability"] == "applicable"}
    if applicable_kinds & {"domain_rules", "csharp_adapter", "scene"}:
        return "gameplay"
    return "back"
