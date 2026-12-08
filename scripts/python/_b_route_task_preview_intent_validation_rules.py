"""Task preview intent validation rules."""

from __future__ import annotations

from typing import Any


def _build_intent_identity_checks(_owner, ci_path, seen_targets):
    def register_target(view_name: str, tid: int) -> None:
        if (view_name, tid) in seen_targets:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                owning_stage="3C",
                entity_id=str(tid),
                expected="at most one change intent per existing (view, task_id)",
                actual=[view_name, tid],
                resume_ref=ci_path,
                path=ci_path,
            )
        seen_targets.add((view_name, tid))

    def check_not_story_like(val: Any, label: str) -> None:
        if _owner._is_story_like_id(val):
            _owner._fail(
                _owner.codec.ReasonCode.SEMANTIC_ERROR,
                owning_stage="3C",
                entity_id=str(val),
                expected="Task/business/candidate identifier (never Story ID)",
                actual={label: val},
                resume_ref=ci_path,
                path=ci_path,
            )

    def check_roles(roles_val: Any, entity: str) -> list[str]:
        if type(roles_val) is not list or any(r not in _owner.ALLOWED_ROLES for r in roles_val):
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_ENUM,
                owning_stage="3C",
                entity_id=entity,
                expected=sorted(_owner.ALLOWED_ROLES),
                actual=roles_val,
                resume_ref=ci_path,
                path=ci_path,
            )
        return sorted(set(roles_val))

    def check_part_kinds(kinds_val: Any, entity: str) -> list[str]:
        if type(kinds_val) is not list or any(k not in _owner.PART_KINDS for k in kinds_val):
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_ENUM,
                owning_stage="3C",
                entity_id=entity,
                expected=list(_owner.PART_KINDS),
                actual=kinds_val,
                resume_ref=ci_path,
                path=ci_path,
            )
        return sorted(set(kinds_val))
    return register_target, check_not_story_like, check_roles, check_part_kinds


def _build_intent_mapping_check(_owner, ci_path, plan_req_ids, allowed_flow_ids):
    def check_id_lists(container: dict[str, Any], entity: str) -> tuple[list[str], list[str]]:
        raw_reqs = container.get("requirement_ids", [])
        if type(raw_reqs) is not list or any(type(r) is not str or not r.strip() for r in raw_reqs):
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_TYPE,
                owning_stage="3C",
                entity_id=entity,
                expected="requirement_ids array of nonempty strings",
                actual=raw_reqs,
                resume_ref=ci_path,
                path=ci_path,
            )
        unknown_reqs = sorted(set(raw_reqs) - plan_req_ids)
        if unknown_reqs:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                owning_stage="3C",
                entity_id=entity,
                expected="requirement_ids declared in committed 3B plan",
                actual=unknown_reqs,
                resume_ref=ci_path,
                path=ci_path,
            )

        raw_flows = container.get("flow_ids", [])
        if type(raw_flows) is not list or any(type(f) is not str or not f.strip() for f in raw_flows):
            _owner._fail(
                _owner.codec.ReasonCode.INVALID_TYPE,
                owning_stage="3C",
                entity_id=entity,
                expected="flow_ids array of nonempty strings",
                actual=raw_flows,
                resume_ref=ci_path,
                path=ci_path,
            )
        unknown_flows = sorted(set(raw_flows) - allowed_flow_ids)
        if unknown_flows:
            _owner._fail(
                _owner.codec.ReasonCode.UNRESOLVED_REFERENCE,
                owning_stage="3C",
                entity_id=entity,
                expected="flow_ids declared in committed 3B plan or catalog definition_owners",
                actual=unknown_flows,
                resume_ref=ci_path,
                path=ci_path,
            )

        if "obligation_ids" in container:
            raw_obls = container["obligation_ids"]
            if type(raw_obls) is not list or any(type(o) is not str or not o.strip() for o in raw_obls):
                _owner._fail(
                    _owner.codec.ReasonCode.INVALID_TYPE,
                    owning_stage="3C",
                    entity_id=entity,
                    expected="obligation_ids array of nonempty strings",
                    actual=raw_obls,
                    resume_ref=ci_path,
                    path=ci_path,
                )
        return sorted(set(raw_reqs)), sorted(set(raw_flows))
    return check_id_lists


def _build_intent_candidate_registration(_owner, ci_path, check_not_story_like, plan, seen_candidate_keys, seen_business_ids):
    def register_candidate(
        *,
        view_name: str,
        action_name: str,
        f_ids: list[str],
        req_ids: list[str],
        explicit_ckey: Any,
        explicit_bid: Any,
        entity: str,
        split_index: int = 0,
    ) -> tuple[str, str]:
        if explicit_ckey is not None:
            _owner._validate_nonempty_str(explicit_ckey, f"{entity}.candidate_key", path=ci_path)
            check_not_story_like(explicit_ckey, f"{entity}.candidate_key")
            ckey = explicit_ckey
        else:
            ckey = _owner._candidate_key(
                plan["plan_id"], view_name, action_name, f_ids, req_ids, split_index=split_index
            )
        if ckey in seen_candidate_keys:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                owning_stage="3C",
                entity_id=ckey,
                expected="unique candidate_key across all create/split/merge candidates",
                actual=ckey,
                resume_ref=ci_path,
                path=ci_path,
            )
        seen_candidate_keys.add(ckey)

        if explicit_bid is not None:
            _owner._validate_nonempty_str(explicit_bid, f"{entity}.business_id", path=ci_path)
            check_not_story_like(explicit_bid, f"{entity}.business_id")
            bid = explicit_bid
        else:
            bid = _owner._candidate_business_id(view_name, ckey)
        if bid in seen_business_ids:
            _owner._fail(
                _owner.codec.ReasonCode.CONFLICT,
                owning_stage="3C",
                entity_id=bid,
                expected="unique business_id across existing tasks and proposed candidates",
                actual=bid,
                resume_ref=ci_path,
                path=ci_path,
            )
        seen_business_ids.add(bid)
        return ckey, bid
    return register_candidate
