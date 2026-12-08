"""Task preview intent parse."""

from __future__ import annotations

from typing import Any
import _b_route_task_preview_intent_mature_fields as _intent_mature_fields
import _b_route_task_preview_intent_source_evidence as _intent_source_evidence
import _b_route_task_preview_intent_validation_actions as _intent_validation_actions
import _b_route_task_preview_intent_validation_rules as _intent_validation_rules


def _validate_change_intents(
    _owner, obs: preflight.Observations, change_intents_ref: str | None, *, plan: dict[str, Any],
    flows_by_id: dict[str, dict[str, Any]], triplet: dict[str, Any],
    manifest_info: dict[str, Any] | None, ledger_blocks: dict[str, Any],
) -> dict[str, Any] | None:
    if not change_intents_ref:
        return None
    ci_path = _owner.preflight.path(change_intents_ref)
    doc = obs.json(ci_path)
    if type(doc) is not dict or doc.get("schema_version") != _owner.CHANGE_INTENTS_SCHEMA:
        _owner._fail(
            _owner.codec.ReasonCode.UNKNOWN_SCHEMA,
            owning_stage="3C",
            stage=_owner.codec.Stage.SCHEMA,
            entity_id=ci_path,
            expected=_owner.CHANGE_INTENTS_SCHEMA,
            actual=doc.get("schema_version") if isinstance(doc, dict) else type(doc).__name__,
            resume_ref=ci_path,
            path=ci_path,
        )
    operations = doc.get("operations")
    if type(operations) is not list:
        _owner._fail(
            _owner.codec.ReasonCode.INVALID_TYPE,
            owning_stage="3C",
            entity_id=ci_path,
            expected="operations array",
            actual=type(operations).__name__,
            resume_ref=ci_path,
            path=ci_path,
        )

    plan_req_ids = {row["requirement_id"] for row in plan["requirements"]}
    allowed_flow_ids = set(flows_by_id)
    seen_targets: set[tuple[str, int]] = set()
    seen_candidate_keys: set[str] = set()
    seen_business_ids: set[str] = set(triplet["back_by_bid"]) | set(triplet["gameplay_by_bid"])

    register_target, check_not_story_like, check_roles, check_part_kinds = _intent_validation_rules._build_intent_identity_checks(_owner,
        ci_path, seen_targets,
    )
    check_id_lists = _intent_validation_rules._build_intent_mapping_check(_owner, ci_path, plan_req_ids, allowed_flow_ids)
    register_candidate = _intent_validation_rules._build_intent_candidate_registration(_owner,
        ci_path, check_not_story_like, plan, seen_candidate_keys, seen_business_ids,
    )
    check_governance_fields = _intent_source_evidence._build_intent_governance_check(_owner,
        obs, ci_path, ledger_blocks, plan_req_ids, allowed_flow_ids,
    )
    check_mature_protections = _intent_mature_fields._build_mature_task_protection_check(_owner, ci_path, check_not_story_like)
    _intent_validation_actions._validate_preview_operations(_owner,
        operations, ci_path, triplet, obs, plan, register_target, check_not_story_like, check_roles, check_part_kinds,
        check_id_lists, register_candidate, check_governance_fields, check_mature_protections,
    )
    _intent_validation_actions._check_change_intents_manifest_baseline(_owner, manifest_info, doc, ci_path)

    return {
        "path": ci_path,
        "document": doc,
        "operations": operations,
        "seen_candidate_keys": seen_candidate_keys,
        "seen_business_ids": seen_business_ids,
    }
