"""Governed impact closure compute payload."""

from __future__ import annotations

from pathlib import Path
from typing import Any
import _b_route_impact_closure_closure_root_traversal as _closure_root_traversal


def _compute(
    _owner, graph: _Graph, root: Path, parsed_roots: list[dict[str, str]], *, plan_ids: list[str],
    manifest_paths: list[str], operation: str, extra_expansions: Iterable[tuple[str, str]],
) -> dict[str, Any]:
    reached: dict[str, dict[str, Any]] = {}
    unknown_items: list[dict[str, Any]] = []
    expansion_reasons: list[str] = []
    root_displays = []

    def record(key: str, display: str, witness: list[dict], via: str, flag: str | None = None) -> None:
        item = reached.setdefault(key, {"roots": set(), "witness": None, "via": via, "flags": set()})
        item["roots"].add(display)
        if item["witness"] is None or (item["via"] != "reverse_edge" and via == "reverse_edge"):
            item["witness"] = witness
            item["via"] = via
        if flag:
            item["flags"].add(flag)

    ordered_roots, pending_expansions = _closure_root_traversal._trace_impact_change_roots(_owner,
        graph, root, parsed_roots, extra_expansions, root_displays, unknown_items, record,
    )
    _closure_root_traversal._expand_impact_gaps(_owner,
        graph, reached, pending_expansions, root_displays, unknown_items, expansion_reasons, record,
    )

    conservative = bool(unknown_items)
    lists, shared_rules, covered = _closure_root_traversal._impact_entity_records(_owner, graph, reached)

    if not any(lists[name] for name in _owner.NONEMPTY_LISTS):
        raise _owner._err(_owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                   "provable nonempty impact boundary (never an empty closure)",
                   {"change_roots": root_displays, "unknown_items": [u["reason"] for u in unknown_items]})

    payload: dict[str, Any] = {
        "schema_version": _owner.SCHEMA,
        "ok": True,
        "status": "computed",
        "operation": operation,
        "reason_code": _owner.codec.ReasonCode.OK.value,
        "change_roots": [{"kind": r["kind"], "id": r["id"]} for r in ordered_roots],
        "plan_ids_filter": list(plan_ids),
        "manifest_paths_filter": list(manifest_paths),
        **lists,
        "shared_rules": shared_rules,
        "unique_requirement_count": len(lists["impacted_requirements"]),
        "cycle_witnesses": _owner._cycle_witnesses(graph, reached),
        "conservative_expanded": conservative,
        "unknown_items": unknown_items,
        "expansion_reasons": expansion_reasons,
        "covered_partitions": sorted(covered),
        "reused": False,
        "invalidated_partitions": [],
        "recomputed_partitions": [],
        "reused_partitions": [],
        "diagnostics": [],
        "report_path": None,
        **_owner.INVARIANT_FLAGS,
    }
    _owner._attach_identities(payload, _owner._identities(graph, root, set(covered)))
    _owner._seal(payload)
    return payload
