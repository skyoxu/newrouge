"""Mvg synthesis recovery synthesis materials."""

from __future__ import annotations

from pathlib import Path


def _expected_recovery_materials(_owner, root, state, materials, *, check_claim):
    """One exact typed hint, never a business finding or an output correction."""
    if not _owner._active_recovery(state):
        _owner.require(_owner.HINT_KEY not in materials, "hint_without_recovery")
        return None
    record = _owner.validate_recovery(root, state)
    prior_drafts = materials.get("root_request", {}).get("input", {}).get("prior_drafts", [])
    selected = (materials.get("phase") == "generation" and materials.get("slot") == "candidate-2"
                and all(_owner._integer(materials.get(key), 1) for key in ("generation", "execution", "lineage_context"))
                and materials.get("prior_candidate") is None and materials.get("repair_issue") is None)
    if not selected:
        _owner.require(_owner.HINT_KEY not in materials, "hint_on_other_generation_or_review")
        return None
    _owner.require(len(prior_drafts) == 2, "initial_extra_synthesis_must_retain_both_paid_drafts")
    _owner.require([_owner.codec.canonical_digest(item["value"]) for item in prior_drafts] ==
            [record["batch_draft_digest"], record["rejected_synthesis_draft_digest"]], "hint_original_draft_chain_changed")
    _owner.require(materials["root_request"]["input"]["stage"] == "synthesis"
            and _owner._integer(materials["root_request"]["input"]["ordinal"], 3), "hint_not_one_extra_synthesis")
    old_append = _owner.codec.strict_json_loads(_owner.image_bytes(record["previous_append"]))
    _owner.require(_owner.same(materials["accepted_seed"], old_append["accepted"]), "hint_original_seed_changed")
    if check_claim:
        _owner._check_synthesis_claim(Path(root).resolve(), state, record)
    hint = {"schema_version": _owner.SCHEMA + ".hint", "record_digest": state[_owner.REFERENCE]["record_digest"],
            "rejected_synthesis_draft_digest": record["rejected_synthesis_draft_digest"],
            **record["schema_rejection"],
            "instruction": "The prior synthesis is retained exactly but fails the candidate schema at this pointer. "
                           "Produce one complete new synthesis with the exact original authoritative source digest. "
                           "Preserve all prior draft identities; the host does not patch your output."}
    if _owner.HINT_KEY in materials:
        _owner.require(_owner.same(materials[_owner.HINT_KEY], hint), "typed_hint_changed")
    return hint


def expected_recovery_materials(_owner, root, state, materials):
    """Actual dispatch/proof path always requires the consumed one-use claim."""
    return _owner._expected_recovery_materials(root, state, materials, check_claim=True)


def decorate_payload(_owner, root, state, payload, *, local_number):
    """Called before materials identity/render; all unrelated payloads stay exact."""
    _owner.require(_owner.HINT_KEY not in payload, "hint_prepopulated")
    value = _owner.deepcopy(payload)
    expected = _owner.expected_recovery_materials(root, state, value)
    if expected is not None:
        _owner.require(_owner._integer(local_number, 3), "extra_synthesis_local_call_changed")
        value[_owner.HINT_KEY] = expected
    return value


def preview_payload(_owner, root, state, payload, *, local_number):
    """Exact data-only preview; actual bound-material validation never uses this."""
    _owner.require(_owner.HINT_KEY not in payload, "preview_hint_prepopulated")
    value = _owner.deepcopy(payload)
    hint = _owner._expected_recovery_materials(root, state, value, check_claim=False)
    _owner.require(hint is not None and _owner._integer(local_number, 3), "preview_only_extra_synthesis")
    value[_owner.HINT_KEY] = hint
    return value
