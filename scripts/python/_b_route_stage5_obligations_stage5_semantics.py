"""Stage5 obligations stage5 semantics."""

from __future__ import annotations

from typing import Any


def _summarize_stage5_formal_obligations(_owner, binding):
    obligations_summary: list[dict[str, Any]] = []
    by_category: dict[str, list[dict[str, Any]]] = {cat: [] for cat in _owner._OBL_CATEGORIES}
    unique_tests: set[str] = set()
    unique_obls: set[str] = set()
    obl_by_id: dict[str, dict[str, Any]] = {}

    for obl in binding.get("obligations", []):
        plain_resp, s5_meta = _owner._parse_stage5_obl_meta(obl.get("responsibility", ""))
        s4_meta = _owner.ch4_binding._parse_prefixed_json(obl.get("responsibility", ""), _owner.STAGE4_OBL_PREFIX) or {}
        category = s5_meta.get("category", "current_new")
        if category not in by_category:
            category = "current_new"
        entry = {
            "id": obl["id"],
            "category": category,
            "requirement_ids": list(obl["requirement_ids"]),
            "flow_ids": list(obl["flow_ids"]),
            "test_ids": list(obl["test_ids"]),
            "responsibility": plain_resp,
            "verification_refs": _owner.deepcopy(obl["verification_refs"]),
            "stage5_meta": s5_meta,
            "stage4_meta": s4_meta,
        }
        obligations_summary.append(entry)
        obl_by_id[obl["id"]] = entry
        unique_obls.add(obl["id"])
        unique_tests.update(obl["test_ids"])
        by_category[category].append(
            {
                "obligation_id": obl["id"],
                "flow_ids": sorted(
                    set(obl["flow_ids"])
                    | set(s5_meta.get("manifest_flow_ids", []))
                    | set(s5_meta.get("non_catalog_flow_ids", []))
                    | set(s5_meta.get("out_of_scope_future_flow_ids", []))
                ),
                "test_ids": list(obl["test_ids"]),
                "requirement_ids": list(obl["requirement_ids"]),
            }
        )
    return obligations_summary, by_category, unique_tests, unique_obls, obl_by_id


def _summarize_stage5_task_reverification(_owner, binding, obl_by_id, manifest_test_states, master_tasks):
    reverification_by_task: list[dict[str, Any]] = []
    for mapping in sorted(binding.get("task_mappings", []), key=lambda m: m["task_id"]):
        tid = mapping["task_id"]
        task_obls = [obl_by_id[oid] for oid in mapping.get("obligation_ids", []) if oid in obl_by_id]
        has_new = any(
            bool(o["stage5_meta"].get("has_new_obligation"))
            or (tid in o["stage5_meta"].get("newly_assigned_task_ids", []))
            for o in task_obls
        )
        planned_tests: set[str] = set()
        for o in task_obls:
            planned_tests.update(o["stage5_meta"].get("planned_test_ids", []))
            for test_id in o["test_ids"]:
                if manifest_test_states.get(test_id) == "planned":
                    planned_tests.add(test_id)
        requires_on_done = bool(has_new or planned_tests or any(
            bool(o["stage5_meta"].get("requires_reverification_on_done")) for o in task_obls
        ))
        is_old_done: bool | None = None
        requires_reverification: bool | None = None
        if master_tasks is not None and tid in master_tasks:
            is_old_done = str(master_tasks[tid].get("status", "")).lower() == "done"
            requires_reverification = bool(is_old_done and requires_on_done)
        reverification_by_task.append(
            {
                "task_id": tid,
                "is_old_done": is_old_done,
                "has_new_obligation": has_new,
                "planned_test_ids": sorted(planned_tests),
                "requires_reverification_on_done": requires_on_done,
                "requires_reverification": requires_reverification,
                "old_done_covers_new_obligations": False,
            }
        )
    return reverification_by_task


def _validate_stage5_semantic_inputs(_owner, plan, binding):
    _owner._require(
        type(plan) is dict and plan.get("schema_version") == "newrouge.b-route-plan.v1",
        "formal newrouge.b-route-plan.v1 document",
        plan.get("schema_version") if type(plan) is dict else type(plan).__name__,
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        stage=_owner.codec.Stage.SCHEMA,
        return_stage="3B",
    )
    _owner._require(
        type(binding) is dict and binding.get("schema_version") == "newrouge.b-route-binding.v1",
        "formal newrouge.b-route-binding.v1 document",
        binding.get("schema_version") if type(binding) is dict else type(binding).__name__,
        _owner.codec.ReasonCode.SCHEMA_MISMATCH,
        stage=_owner.codec.Stage.SCHEMA,
        return_stage="5",
    )
    _owner._require(
        binding.get("plan_id") == plan.get("plan_id"),
        plan.get("plan_id"),
        binding.get("plan_id"),
        _owner.codec.ReasonCode.MAPPING_MISMATCH,
        entity_id=str(binding.get("plan_id")),
        return_stage="5",
    )
    _owner._require(
        binding.get("stage") == "5",
        "binding stage 5",
        binding.get("stage"),
        _owner.codec.ReasonCode.SEMANTIC_ERROR,
        entity_id=binding["plan_id"],
        return_stage="5",
    )


def _split_stage4_suffix(_owner, text: str) -> tuple[str, str | None]:
    """Return (prefix_before_stage4, raw_stage4_json_payload_or_None)."""
    marker = " | " + _owner.STAGE4_OBL_PREFIX
    idx = text.find(marker)
    if idx >= 0:
        return text[:idx], text[idx + len(marker) :].strip()
    if text.startswith(_owner.STAGE4_OBL_PREFIX):
        return "", text[len(_owner.STAGE4_OBL_PREFIX) :].strip()
    return text, None


def _parse_stage5_obl_meta(_owner, text: str) -> tuple[str, dict[str, Any]]:
    """Extract (plain_responsibility, stage5_meta) while tolerating a trailing STAGE4_OBL_PREFIX."""
    if not isinstance(text, str):
        return "", {}
    before_s4, _s4_raw = _owner._split_stage4_suffix(text)
    marker = " | " + _owner.STAGE5_OBL_PREFIX
    idx = before_s4.find(marker)
    if idx >= 0:
        plain = before_s4[:idx].strip()
        payload = before_s4[idx + len(marker) :].strip()
    elif before_s4.startswith(_owner.STAGE5_OBL_PREFIX):
        plain = ""
        payload = before_s4[len(_owner.STAGE5_OBL_PREFIX) :].strip()
    else:
        return before_s4.strip(), {}
    parsed = _owner.codec.strict_json_loads(payload)
    if type(parsed) is not dict:
        _owner._fail(
            _owner.codec.ReasonCode.SCHEMA_VALIDATION_FAILED,
            "JSON object in Stage-5 obligation tag",
            type(parsed).__name__,
            stage=_owner.codec.Stage.CONTENT,
            return_stage="5",
        )
    return plain, parsed


def extract_stage5_semantics(
    _owner, plan: dict[str, Any], binding: dict[str, Any], *,
    master_tasks: dict[int, dict[str, Any]] | None, manifests: dict[str, dict[str, Any]] | None,
) -> dict[str, Any]:
    """Parse Stage-5 obligations semantics directly from formal plan and binding records.

    Works on clean clones without any logs/ directory. Never writes or copies
    Task status into formal authority; optional master_tasks/manifests compute
    live read-only reverification status on the fly.
    """
    _validate_stage5_semantic_inputs(_owner, plan, binding)

    manifest_test_states: dict[str, str] = {}
    if manifests:
        for m_doc in manifests.values():
            for test in m_doc.get("tests", []):
                manifest_test_states[test["id"]] = test["state"]

    obligations_summary, by_category, unique_tests, unique_obls, obl_by_id = _summarize_stage5_formal_obligations(_owner,
        binding,
    )

    unique_reqs = sorted({r["requirement_id"] for r in plan.get("requirement_verification", [])})
    unique_routes = sorted(
        {(r["requirement_id"], r["flow_id"]) for r in plan.get("requirement_route_memberships", [])}
    )
    unique_evidence = sorted(
        {(r["requirement_id"], r["evidence_id"]) for r in plan.get("requirement_evidence", [])}
    )

    reverification_by_task = _summarize_stage5_task_reverification(_owner,
        binding, obl_by_id, manifest_test_states, master_tasks,
    )

    retired_items: list[dict[str, Any]] = []
    seen_retired: set[str] = set()
    for entry in obligations_summary:
        for ritem in entry["stage5_meta"].get("retired_items", []):
            rkey = _owner.codec.canonical_digest(ritem)
            if rkey not in seen_retired:
                seen_retired.add(rkey)
                retired_items.append(_owner.deepcopy(ritem))

    return {
        "schema_version": _owner.STAGE5_SEMANTICS_SCHEMA,
        "plan_id": plan["plan_id"],
        "plan_revision": plan["revision"],
        "binding_revision": binding["binding_revision"],
        "stage": binding["stage"],
        "task_ids": sorted(m["task_id"] for m in binding.get("task_mappings", [])),
        "task_mappings": _owner.deepcopy(binding.get("task_mappings", [])),
        "manifest_refs": _owner.deepcopy(binding.get("manifest_refs", [])),
        "other_verification_refs": _owner.deepcopy(binding.get("other_verification_refs", [])),
        "obligations": obligations_summary,
        "impact_classification": by_category,
        "retired_items": retired_items,
        "deduplication": {
            "unique_requirement_ids": unique_reqs,
            "unique_requirement_count": len(unique_reqs),
            "unique_route_pairs": [list(p) for p in unique_routes],
            "unique_route_count": len(unique_routes),
            "unique_evidence_keys": [list(p) for p in unique_evidence],
            "unique_evidence_count": len(unique_evidence),
            "unique_obligation_ids": sorted(unique_obls),
            "unique_test_ids": sorted(unique_tests),
            "unique_test_count": len(unique_tests),
            "double_counting_detected": False,
        },
        "reverification_summary": {
            "status_copied_into_authority": False,
            "tasks": reverification_by_task,
        },
        **_owner.FLAGS,
    }
