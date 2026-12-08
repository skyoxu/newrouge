"""Scope external proposal."""

from __future__ import annotations

from typing import Any


def _validate_proposed_reference_and_api_scope(_owner, proposal, diagnostics):
    ref_cfg = proposal.get("inspection_reference_tasks")
    if isinstance(ref_cfg, dict):
        if ref_cfg.get("is_new_task_allocation") is True:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "inspection_reference_tasks",
                False,
                True,
                None,
            ))
        if ref_cfg.get("mandatory_rebuild_or_rerun_count") is not None:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "inspection_reference_tasks.mandatory_rebuild_or_rerun_count",
                None,
                ref_cfg.get("mandatory_rebuild_or_rerun_count"),
                None,
            ))
        role = ref_cfg.get("role")
        if role is not None and role != "inspection_reference_only":
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "inspection_reference_tasks.role",
                "inspection_reference_only",
                role,
                None,
            ))
    if proposal.get("treat_reference_tasks_as_new") is True:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "treat_reference_tasks_as_new",
            False,
            True,
            None,
        ))

    # AC-2: Reject pre-freezing future class/API/node names or declaring Flow failed by ForTest naming alone.
    if proposal.get("future_api_class_or_node_names_prefrozen") is True:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "future_api_class_or_node_names_prefrozen",
            False,
            True,
            None,
        ))
    for key in _owner._PREFREEZE_PROPOSAL_KEYS:
        val = proposal.get(key)
        if isinstance(val, list) and len(val) > 0:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                key,
                "empty (future internal class/method/node names must not be pre-frozen)",
                val,
                None,
            ))
    if (
        proposal.get("existing_flow_declared_failed_by_naming_alone") is True
        or proposal.get("declare_flow_failed_by_naming") is True
    ):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "existing_flow_declared_failed_by_naming_alone",
            False,
            True,
            None,
        ))


def _validate_proposed_flow_and_boundaries(_owner, proposal, diagnostics):
    if proposal.get("target_flow_id") is not None and proposal.get("target_flow_id") != _owner.TARGET_FLOW_ID:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "target_flow_id",
            _owner.TARGET_FLOW_ID,
            proposal.get("target_flow_id"),
            None,
        ))
    if proposal.get("second_synonymous_reward_flow") is True:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "second_synonymous_reward_flow",
            False,
            True,
            None,
        ))
    requested_expansions = proposal.get("requested_expansions")
    if isinstance(requested_expansions, list):
        bad = [str(x) for x in requested_expansions if str(x) in _owner.OUT_OF_SCOPE_EXPANSIONS_REJECTED]
        if bad:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                "requested_expansions",
                "none of OUT_OF_SCOPE_EXPANSIONS_REJECTED",
                bad,
                None,
            ))

    # AC-2/AC-3: Reject explicit false preservation flags, non-standalone scene override, or nested prefrozen flags.
    for preserve_key in (
        "existing_domain_and_route_owners_preserved",
        "map_return_ownership_preserved",
        "offer_lock_and_order_preserved",
        "ui_rng_non_advancement_preserved",
        "manual_scene_zones_preserved",
        "save_boundary_preserved",
    ):
        if proposal.get(preserve_key) is False:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                preserve_key,
                True,
                False,
                None,
            ))

    if (
        proposal.get("standalone_route_owned_scene") is not None
        and proposal.get("standalone_route_owned_scene") != _owner.STANDALONE_REWARD_SCENE
    ):
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "standalone_route_owned_scene",
            _owner.STANDALONE_REWARD_SCENE,
            proposal.get("standalone_route_owned_scene"),
            None,
        ))


def _validate_proposed_public_contract(_owner, proposal, diagnostics):
    cond_updates_lists: list[tuple[str, _owner.Any]] = [
        ("conditional_public_boundary_updates", proposal.get("conditional_public_boundary_updates")),
    ]
    pub_prop = proposal.get("public_boundary_proposal")
    if isinstance(pub_prop, dict):
        cond_updates_lists.append((
            "public_boundary_proposal.conditional_public_boundary_updates",
            pub_prop.get("conditional_public_boundary_updates"),
        ))
    for label, cond_list in cond_updates_lists:
        if isinstance(cond_list, list):
            for idx, item in enumerate(cond_list):
                if isinstance(item, dict) and item.get("names_prefrozen") is True:
                    diagnostics.append(_owner._diag(
                        _owner.codec.ReasonCode.CONFLICT,
                        _owner.codec.Stage.CONTENT,
                        f"{label}[{idx}].names_prefrozen",
                        False,
                        True,
                        None,
                    ))

    repl_resp = proposal.get("replacement_responsibilities")
    if isinstance(repl_resp, dict):
        for rkey, rval in repl_resp.items():
            if isinstance(rval, dict) and rval.get("names_prefrozen") is True:
                diagnostics.append(_owner._diag(
                    _owner.codec.ReasonCode.CONFLICT,
                    _owner.codec.Stage.CONTENT,
                    f"replacement_responsibilities.{rkey}.names_prefrozen",
                    False,
                    True,
                    None,
                ))

    # AC-5: Reject gratuitous DTO or event creation.
    if proposal.get("gratuitous_dto_or_event_creation_rejected") is False:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.CONFLICT,
            _owner.codec.Stage.CONTENT,
            "gratuitous_dto_or_event_creation_rejected",
            True,
            False,
            None,
        ))
    for key in ("unjustified_new_dtos", "unjustified_new_events"):
        val = proposal.get(key)
        if isinstance(val, list) and len(val) > 0:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                key,
                "empty (prefer existing M1 contracts and overlay)",
                val,
                None,
            ))


def validate_external_proposal(_owner, proposal: dict[str, Any], diagnostics: list[dict[str, Any]]) -> None:
    """Validate an optional external scope proposal against AC-1..AC-5 redlines."""
    if type(proposal) is not dict:
        diagnostics.append(_owner._diag(
            _owner.codec.ReasonCode.INVALID_TYPE,
            _owner.codec.Stage.CONTENT,
            "proposal",
            "JSON object",
            type(proposal).__name__,
            None,
        ))
        return

    # AC-1: Reference tasks must never be treated as new task allocation or mandatory rebuild count.
    _validate_proposed_reference_and_api_scope(_owner, proposal, diagnostics)

    # AC-3: Reject out-of-scope expansions or second synonymous Reward flow.
    _validate_proposed_flow_and_boundaries(_owner, proposal, diagnostics)

    _validate_proposed_public_contract(_owner, proposal, diagnostics)
