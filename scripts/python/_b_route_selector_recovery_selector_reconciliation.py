"""Selector recovery selector reconciliation."""

from __future__ import annotations

from pathlib import Path


def reconcile(_owner, root, run_dir, *, retained_capture, publication_images):
    """Finish only proven metadata under the native lock; never authorize retry.

    An incomplete/unsettled reservation is conservatively charged as unknown and
    terminal. Missing row alone is not evidence that dispatch never happened.
    Old unjournaled partial preparation/intent remains blocked with originals.
    """
    from _mvg_capability_checkpoint import coordinator_lock
    import _b_route_execution_transition as transition
    root, run = Path(root).resolve(), Path(run_dir).resolve()
    _owner.require(run == _owner.sources.checked_path(root, _owner.RUN_REF), "explicit_original_selector_run")
    publication_images = dict(_owner._closed_publication_images(publication_images))
    with coordinator_lock(run), _owner._publication_material_scope(root, publication_images):
        # The original witness executes at this read-only scope's exit. It must
        # succeed before publishing material or changing any target.
        with transition._verification_transaction():
            _owner.require(type(retained_capture) is _owner._RetainedSelectorCapture and retained_capture._root == root
                    and _owner.same(retained_capture._identity, _owner._anchor_identity()), "factory_capture_required")
            anchor = _owner._trusted_anchor(root)
            _owner.require(_owner.same(anchor, retained_capture._anchor), "capture_instance_changed")
            home = _owner.sources.checked_path(root, _owner.RUN_REF + "/recovery/s1")
            _owner.require(_owner._has_transaction(root, "prepare"), "legacy_unjournaled_preparation_blocked")
            _owner.require(all(_owner._has_transaction(root, kind) for kind in publication_images or {}), "original_publication_provenance_missing")
            prepare_value, operations = _owner._journal(root, "prepare", anchor,
                publication_image=(publication_images or {}).get("prepare"))
            prepared = _owner.codec.strict_json_loads(_owner.image_bytes(prepare_value["after"]))
            _owner._close_sources(root, anchor)
            actual = _owner.read(root, _owner.RUN_REF + "/run.json")
            _owner._old_files_close(root, anchor, actual, publication_images=publication_images)
            preparation_incomplete = not _owner.os.path.lexists(home / "committed.json")
            transition.validate_transition(root, prepared if preparation_incomplete else actual)
        _owner._complete_publication(root, prepare_value, operations)
        if preparation_incomplete:
            _owner._apply_transaction(root, prepare_value, operations)
        else:
            _owner._record(root, prepared)
        state = _owner.read(root, _owner.RUN_REF + "/run.json")
        _owner.validate_recovery(root, state)
        reservation_path = home / "reservation-transaction.json"
        if _owner._has_transaction(root, "reservation"):
            value, operations = _owner._journal(root, "reservation", anchor,
                publication_image=(publication_images or {}).get("reservation"))
            if not _owner.os.path.lexists(home / "reservation-committed.json"):
                _owner._targets_close(root, value, operations)
            _owner._complete_publication(root, value, operations)
            if not _owner.os.path.lexists(home / "reservation-committed.json"):
                _owner._apply_transaction(root, value, operations)
            if _owner._has_transaction(root, "unknown"):
                unknown, unknown_operations = _owner._journal(root, "unknown", anchor,
                    publication_image=(publication_images or {}).get("unknown"))
                _owner._complete_publication(root, unknown, unknown_operations)
                _owner._apply_transaction(root, unknown, unknown_operations)
            state = _owner.read(root, _owner.RUN_REF + "/run.json")
            calls = state["capability_selection"]["calls"]
            _owner.require(len(calls) == 13, "reconciled_reservation_missing")
            if calls[12].get("outcome") is None:
                if not _owner._has_transaction(root, "unknown"):
                    after = _owner.deepcopy(state)
                    after["capability_selection"]["calls"][12]["outcome"] = {
                        "status": "unknown", "error_type": "metadata_reconcile_dispatch_uncertain"}
                    after["capability_selection"]["terminal"] = True
                    after.update(phase="selection-blocked", selection_status="blocked",
                                 selection_block_reason="selector_metadata_reconcile_dispatch_uncertain")
                    _owner._start_transaction(root, "unknown", value["record"], _owner._json_bytes(state), _owner._json_bytes(after))
                else:
                    unknown, operations = _owner._journal(root, "unknown", anchor,
                        publication_image=(publication_images or {}).get("unknown"))
                    _owner._complete_publication(root, unknown, operations)
                    _owner._apply_transaction(root, unknown, operations)
                state = _owner.read(root, _owner.RUN_REF + "/run.json")
        elif _owner.os.path.lexists(home / "intent.json"):
            _owner.require(False, "legacy_unjournaled_intent_blocked")
        _owner.validate_recovery(root, state)
        return {"status": state["selection_status"], "logical_reserved_calls": state["capability_selection"]["total_invocations"],
                "model_calls": 0, "released": 0, "retry_authorized": False}


def verify_retained_dispatches(_owner, root, run_dir, state):
    """Actual captured old12 plus the original full verifier for new13 only."""
    root, run = Path(root).resolve(), Path(run_dir).resolve()
    _owner.require(run == _owner.sources.checked_path(root, _owner.RUN_REF), "retained_dispatch_run_changed")
    _owner.validate_recovery(root, state)
    calls = state["capability_selection"]["calls"]
    if len(calls) == 13:
        import _b_route_planning_runtime as runtime
        runtime.verify_reserved_call(run, calls[12])
        _owner.require(calls[12].get("outcome", {}).get("status") == "completed", "selector_dispatch_not_completed")
    return {"retained_original_calls": 12, "new_selector_calls": len(calls) - 12,
            "logical_reserved_calls": len(calls), "released": 0}


def preview_selector_materials(_owner, root, state):
    """Return complete real admitted inputs, no writes/intent/model authority."""
    _owner.validate_recovery(root, state)
    capture = _owner.capture_retained_selector(root)
    anchor = capture._anchor
    values = {}
    for slot, row in anchor["admissions"].items():
        values[slot] = _owner.retained_candidate_artifacts(root, Path(root) / _owner.RUN_REF, state,
            anchor["selection"]["scopes"], 0, anchor["selection"]["accepted_seed"], anchor["selection"]["records"],
            row["admission"])[0]
    return {"scopes": _owner.deepcopy(anchor["selection"]["scopes"]), "accepted_seed": _owner.deepcopy(anchor["selection"]["accepted_seed"]),
            "aliases": _owner.deepcopy(anchor["selection"]["aliases"]), "input_identity": _owner.deepcopy(anchor["selection"]["input_identity"]),
            "proposals": values, "selector_transport_policy": _owner._POLICY}
