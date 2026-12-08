"""Preflight service."""

from __future__ import annotations

from _b_route_preflight_preflight_candidate_refs import _verify_preflight_formal_candidate_bytes
from _b_route_preflight_preflight_inputs_and_protection import _compare_preflight_candidate_views
from _b_route_preflight_preflight_inputs_and_protection import _observe_preflight_candidate_and_protection
from _b_route_preflight_preflight_inventory_constraints import _observe_candidate_preflight_inventory
from _b_route_preflight_preflight_inventory_constraints import _observe_current_preflight_inventory
from _b_route_preflight_preflight_repeat_observations import _reread_preflight_inventory
from _b_route_preflight_preflight_repeat_observations import _seal_preflight_preview
from _b_route_preflight_preflight_typed_authority_and_manifests import _collect_preflight_semantic_authority
from pathlib import Path
from typing import Callable


def preflight(_owner, root: Path, epics: str, protection_input: str, candidate_path: str, intents_path: str, *, before_reread: Callable[[], None] | None) -> dict:
    """Return a preview; the optional callback is an explicit fault-test seam."""
    observations = _owner.Observations(root)
    current_inventory = None
    candidate = None
    candidate_inventory = None
    zero_task_manifest_absence = False
    result = {"schema_version": _owner.SCHEMA, "ok": False, "claim": "read_only_migration_preview",
        "scope_id": None, "changes": [], "cumulative_changes": [], "protection_to_current": None,
        "governance": None, "pending": None, "candidate_validation": None, "semantic_review_inputs": [],
        "diagnostics": [], "observations": [], "stable": False, "difference_identity": None,
        "old_done_satisfies_new_obligations": False, "authorization": dict(_owner.protection.AUTHORIZATION),
        "not_implemented_or_enabled": ["formal publication and journal recovery", "Task implementation gate",
                                      "game acceptance", "default B activation"],
        "verification_limits": ["Locator/digest checks do not prove source support or external review approval.",
                                "Structure does not prove committed governance or runtime acceptance.",
                                "Double reading detects observed drift; it supplies no filesystem isolation."]}
    try:
        candidate, value, snapshot = _observe_preflight_candidate_and_protection(
            _owner, observations, result, epics, protection_input, candidate_path,
        )
        zero_task_manifest_absence, changes, before_docs, after_docs = _compare_preflight_candidate_views(
            _owner, observations, candidate, result, snapshot,
        )
        current_inventory = _observe_current_preflight_inventory(
            _owner, observations, zero_task_manifest_absence, result, epics,
        )
        candidate_inventory = _observe_candidate_preflight_inventory(
            _owner, observations, current_inventory, candidate, zero_task_manifest_absence, result, epics,
        )
        _collect_preflight_semantic_authority(
            _owner, observations, current_inventory, candidate, result, epics, value, snapshot,
            protection_input, changes, before_docs, intents_path,
        )
        _verify_preflight_formal_candidate_bytes(_owner, observations, candidate, result, after_docs)
    except _owner.codec.CodecError as error:
        result["diagnostics"].append(error.diagnostic.to_dict())
    except (KeyError, TypeError, ValueError, OSError, UnicodeError, RecursionError, AttributeError) as error:
        result["diagnostics"].append(_owner.codec.Diagnostic(_owner.codec.ReasonCode.IDENTITY_UNPROVABLE, _owner.codec.Stage.BUNDLE,
            expected="complete supported original inputs", actual=type(error).__name__, resume_ref=protection_input).to_dict())
    _reread_preflight_inventory(
        _owner, observations, current_inventory, candidate, candidate_inventory, zero_task_manifest_absence,
        result, epics, candidate_path, before_reread,
    )
    return _seal_preflight_preview(_owner, observations, result)
