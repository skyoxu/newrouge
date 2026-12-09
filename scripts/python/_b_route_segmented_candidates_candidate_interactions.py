"""Segmented candidates candidate interactions."""

from __future__ import annotations

import _b_route_segmented_candidates_interaction_source_owners as _interaction_source_owners


def derive_review_domains(_owner, plan, values, *, context):
    """Actual semantic-use components; this pure product is not admission.

    Reverse use edges are essential: F1 -> C <- F2 is one interaction domain,
    even when each outgoing closure alone looks complete. Unrelated definitions
    remain in separate components. Declaration-only acquisition dependencies do
    not create spurious reverse co-consumption edges.
    """
    core = _owner._core()
    forward = _owner._edges(values, include_declared=False)
    external = {sid: [] for sid in values}
    qualified = {}
    qualified_by_slot = {sid: set() for sid in values}
    if context is not None:
        _interaction_source_owners._observe_candidate_interaction_owners(_owner,
            values, context, core, forward, external, qualified, qualified_by_slot,
        )
    adjacency = {sid: set(targets) for sid, targets in forward.items()}
    for source, targets in forward.items():
        for target in targets:
            core._require(target in adjacency, "candidate.interaction_unknown_actual_target")
            adjacency[target].add(source)
    domains, visited = [], set()
    order = {sid: i for i, sid in enumerate(values)}
    material = {m["material_id"]: m for m in plan["manifest"]["materials"]}
    for first in values:
        if first in visited:
            continue
        members, pending = set(), [first]
        while pending:
            sid = pending.pop()
            if sid not in members:
                members.add(sid)
                pending.extend(adjacency[sid] - members)
        visited.update(members)
        member_ids = sorted(members, key=order.get)
        obligation_ids = {o for sid in member_ids for o in values[sid]["slot"]["obligation_ids"]}
        source_segments = {s for o in plan["obligations"] if o["obligation_id"] in obligation_ids for s in o["segment_ids"]}
        originals = {_owner.codec.canonical_digest(ref): ref for sid in member_ids for ref in external[sid]}
        for original in originals.values():
            matching = {s["segment_id"] for s in plan["manifest"]["segments"] if material[s["material_id"]]["path"] == original["path"]}
            core._require(matching, "candidate.interaction_external_original_missing")
            source_segments.update(matching)
        label_set = {values[sid]["slot"]["candidate_label"] for sid in member_ids}
        core._require(len(label_set) == 1, "candidate.interaction_foreign_candidate")
        domain = {"schema_version": "newrouge.b-route-segmented-interaction-domain.v1",
                  "candidate_label": next(iter(label_set)), "member_slot_ids": member_ids,
                  "member_digests": [{"slot_id": sid, "raw_digest": core._raw(values[sid]["piece"]["value_json"].encode("utf-8"))} for sid in member_ids],
                  "interaction_edges": [[sid, target] for sid in member_ids for target in sorted(forward[sid], key=order.get) if target in members],
                  "source_obligation_ids": [o["obligation_id"] for o in plan["obligations"] if o["obligation_id"] in obligation_ids],
                  "required_original_segments": [s["segment_id"] for s in plan["manifest"]["segments"] if s["segment_id"] in source_segments],
                  "external_originals": [originals[k] for k in sorted(originals)],
                  "qualified_definition_identities": [qualified[k] for k in sorted({k for sid in member_ids for k in qualified_by_slot[sid]})]}
        domain["domain_digest"] = _owner.codec.canonical_digest(domain)
        domains.append(domain)
    return domains


def review_interaction_closure(_owner, values, seeds, domains):
    """Complete each touched joint domain, then its forward prerequisites."""
    selected = set(_owner._closed_slots(values, seeds))
    while True:
        expanded = set(selected)
        for domain in domains:
            members = set(domain["member_slot_ids"])
            if members & selected:
                expanded.update(members)
        expanded = set(_owner._closed_slots(values, expanded))
        if expanded == selected:
            return [sid for sid in values if sid in selected]
        selected = expanded
