"""Task preview create proposal fields."""

from __future__ import annotations

from typing import Any


def _normalize_preview_intent_fields(
    _owner, requirement_ids, req_by_id, ledger_blocks, view, flow_ids, part_kinds, title_override,
    split_index, candidate_key,
):
    anchors = []
    for rid in sorted(set(requirement_ids)):
        req = req_by_id.get(rid, {})
        block_ids = list(req.get("source_block_ids", []))
        first_block = ledger_blocks.get(block_ids[0], {}) if block_ids else {}
        anchors.append(
            {
                "requirement_id": rid,
                "source_path": str(first_block.get("source_path") or "docs/gdd/unknown.md"),
                "line": int(first_block.get("line_start") or 1),
                "kind": "functional" if view == "gameplay" else "non_functional",
                "priority": "P1" if flow_ids else "P2",
                "text": str(req.get("acceptance_intent") or rid),
                "refs": [],
                "source_block_ids": block_ids,
                "heading_path": list(first_block.get("heading_path", [])),
                "layer_hint": "core" if "domain_rules" in part_kinds else ("adapter" if "csharp_adapter" in part_kinds or "scene" in part_kinds else "ci"),
                "owner_hint": "gameplay" if view == "gameplay" else "architecture",
                "semantic": True,
            }
        )
    if anchors:
        topic, layer, owner = _owner.normalizer.choose_topic(anchors[0])
        phrase = _owner.normalizer.title_phrase(anchors, topic)
        title = title_override or _owner.normalizer.intent_title(topic, phrase, split_index)
        details = _owner.normalizer.intent_details(topic, layer, owner, phrase)
        test_strategy = _owner.normalizer.intent_test_strategy(topic, layer)
        priority = _owner.normalizer.priority_of(anchors)
        description = " ".join(str(anchors[0].get("text") or title).split())[:700]
        source_refs = [f"{a['source_path']}:{a['line']}" for a in anchors]
    else:
        topic, layer, owner = ("validation-gates", "ci", "architecture")
        title = title_override or f"Deliver {candidate_key}"
        details = _owner.normalizer.intent_details(topic, layer, owner, candidate_key)
        test_strategy = _owner.normalizer.intent_test_strategy(topic, layer)
        priority = "P2"
        description = title
        source_refs = []
    return topic, layer, owner, title, details, test_strategy, priority, description, source_refs


def _compose_preview_acceptance_refs(_owner, requirement_ids, req_by_id, ledger_blocks, plan_ref, plan_id, candidate_key):
    acceptance: list[str] = []
    for rid in sorted(set(requirement_ids)):
        req = req_by_id.get(rid, {})
        intent = " ".join(str(req.get("acceptance_intent") or f"Requirement {rid} is delivered and verified.").split())
        ref_tokens = [
            f"{ledger_blocks[bid]['source_path']}:{ledger_blocks[bid].get('line_start', 1)}"
            for bid in req.get("source_block_ids", [])
            if bid in ledger_blocks and ledger_blocks[bid].get("source_path")
        ]
        if not ref_tokens:
            ref_tokens = [plan_ref["path"]]
        refs_joined = ", ".join(dict.fromkeys(ref_tokens))
        acceptance.append(f"{rid}: {intent} (plan {plan_id}) Refs: {refs_joined}")
    if not acceptance:
        acceptance.append(f"Deliver {candidate_key} under plan {plan_id}. Refs: {plan_ref['path']}")
    return acceptance


def _normalize_create_proposal(
    _owner, *, plan_id: str, plan_ref: dict[str, Any], view: str, action: str, candidate_key: str,
    requirement_ids: list[str], flow_ids: list[str], part_kinds: list[str], roles: list[str],
    obligation_ids: list[str], req_by_id: dict[str, dict[str, Any]],
    ledger_blocks: dict[str, Any], proposed_business_id: str | None, title_override: str | None,
    split_index: int, lineage: dict[str, Any] | None, scope: Any,
    source_diff_evidence: list[Any] | None, rationale: str | None,
    proposed_fields: dict[str, Any] | None,
) -> dict[str, Any]:
    (topic, layer, owner, title, details, test_strategy, priority, description,
     source_refs) = _normalize_preview_intent_fields(_owner,
        requirement_ids, req_by_id, ledger_blocks, view, flow_ids, part_kinds, title_override, split_index, candidate_key,
    )

    proposed_bid = proposed_business_id or _owner._candidate_business_id(view, candidate_key)
    acceptance = _compose_preview_acceptance_refs(_owner,
        requirement_ids, req_by_id, ledger_blocks, plan_ref, plan_id, candidate_key,
    )

    delta: dict[str, Any] = {
        "action": action,
        "task_id": None,
        "candidate_key": candidate_key,
        "proposed_business_id": proposed_bid,
        "view": view,
        "topic": topic,
        "plan_ref": _owner.copy.deepcopy(plan_ref),
        "semantic_review_tier": "targeted",
        "title": title,
        "description": description,
        "details": details,
        "priority": priority,
        "layer": layer,
        "owner": owner,
        "requirement_ids": sorted(set(requirement_ids)),
        "semantic_refs": sorted(set(requirement_ids)),
        "flow_ids": sorted(set(flow_ids)),
        "part_kinds": sorted(set(part_kinds)),
        "roles": sorted(set(roles)),
        "obligation_ids": sorted(set(obligation_ids)),
        "source_refs": source_refs,
        "acceptance": acceptance,
        "test_strategy": test_strategy,
        "labels": sorted({"b-route", "3c-preview", view, layer, *roles}),
        "old_done_satisfies_new_obligations": False,
        "permanent_id_allocated": False,
    }
    if lineage is not None:
        delta["lineage"] = _owner.copy.deepcopy(lineage)
    if scope is not None:
        delta["scope"] = _owner.copy.deepcopy(scope)
    if source_diff_evidence is not None:
        delta["source_diff_evidence"] = _owner.copy.deepcopy(source_diff_evidence)
    if rationale is not None:
        delta["rationale"] = rationale
    if proposed_fields is not None:
        delta["proposed_fields"] = _owner.copy.deepcopy(proposed_fields)
    return delta
