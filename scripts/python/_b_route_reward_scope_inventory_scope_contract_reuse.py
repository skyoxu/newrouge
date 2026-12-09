"""Scope contract reuse."""

from __future__ import annotations

from typing import Any


def _describe_scope_contract_reuse(_owner, overlay_rel, audited_contracts):
    return {
        "m1_contracts_overlay": overlay_rel,
        "reusable_contracts": audited_contracts,
        "all_reusable_contracts_bcl_only": all(c["bcl_only"] for c in audited_contracts),
        "all_reusable_contracts_in_m1_overlay": all(c["referenced_in_m1_overlay"] for c in audited_contracts),
        "public_boundary_proposal": {
            "reuse_priority": "existing_m1_contracts_and_overlay_first",
            "gratuitous_dto_or_event_creation_rejected": True,
            "reusable_existing_symbols": [
                "OfferItem",
                "OfferLockSnapshot",
                "OfferProvenance",
                "OfferSourceType",
                "IOfferService",
                "RewardOfferLockedEvent",
                "RewardOfferPresentedEvent",
                "RewardOfferSelectedEvent",
                "RewardOfferSkippedEvent",
            ],
            "conditional_public_boundary_updates": [
                {
                    "candidate_id": "reward_controlled_production_command_boundary",
                    "condition": (
                        "Only if Stage 4 proves existing RunCommand / IOfferService / Reward event "
                        "contracts cannot express controlled Reward claim/pass/return without "
                        "string/Dictionary payloads."
                    ),
                    "bcl_only_required": True,
                    "names_prefrozen": False,
                },
                {
                    "candidate_id": "reward_immutable_presentation_snapshot_boundary",
                    "condition": (
                        "Only if Stage 4 proves OfferLockSnapshot + existing Reward events cannot "
                        "expose immutable read-only presentation state to the thin C# adapter."
                    ),
                    "bcl_only_required": True,
                    "names_prefrozen": False,
                },
            ],
        },
    }


def _audit_ac5_contract_reuse(_owner, raw_map: dict[str, bytes], diagnostics: list[dict[str, Any]]) -> dict[str, Any]:
    overlay_rel = "docs/architecture/overlays/PRD-NEWROUGE-GAME-0001/08/08-Contracts-M1.md"
    overlay_raw = raw_map.get(overlay_rel)
    overlay_text = overlay_raw.decode("utf-8-sig", errors="strict") if overlay_raw is not None else ""

    audited_contracts: list[dict[str, _owner.Any]] = []
    for rel in _owner.REUSABLE_CONTRACT_PATHS:
        raw = raw_map.get(rel)
        present = raw is not None
        text = raw.decode("utf-8-sig", errors="strict") if raw is not None else ""
        bcl_only = present and (_owner._GODOT_USAGE_RE.search(text) is None)
        referenced_in_overlay = rel in overlay_text
        if present and not bcl_only:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.CONFLICT,
                _owner.codec.Stage.CONTENT,
                rel,
                "BCL-only contract without Godot.* dependency",
                "godot_reference_detected",
                rel,
            ))
        if present and not referenced_in_overlay:
            diagnostics.append(_owner._diag(
                _owner.codec.ReasonCode.REQUIRED_GOVERNANCE_MISSING,
                _owner.codec.Stage.CONTENT,
                rel,
                f"contract path referenced in {overlay_rel}",
                "missing_overlay_backlink",
                overlay_rel,
            ))
        audited_contracts.append({
            "path": rel,
            "present": present,
            "bcl_only": bcl_only,
            "referenced_in_m1_overlay": referenced_in_overlay,
        })

    return _describe_scope_contract_reuse(_owner, overlay_rel, audited_contracts)
