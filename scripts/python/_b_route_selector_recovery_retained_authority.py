"""Selector recovery retained authority."""

from __future__ import annotations

from pathlib import Path


def _trusted_anchor(_owner, root):
    _owner.require(type(_owner.ANCHOR_DIGEST) is str and type(_owner.CAPTURE_EXIT_DIGEST) is str, "capture_not_naturally_sealed")
    task = root.parent
    helper = _owner.codec.read_reference_bytes(task, _owner.HELPER_REF)
    raw = _owner.codec.read_reference_bytes(task, _owner.CAPTURE_HOME + "/anchor.json")
    receipt_raw = _owner.codec.read_reference_bytes(task, _owner.CAPTURE_HOME + "/exit.json")
    _owner.require(_owner.codec.raw_digest(helper) == _owner.HELPER_DIGEST and _owner.codec.raw_digest(raw) == _owner.ANCHOR_DIGEST
            and _owner.codec.raw_digest(receipt_raw) == _owner.CAPTURE_EXIT_DIGEST, "trusted_capture_controls_changed")
    receipt, anchor = _owner.codec.strict_json_loads(receipt_raw), _owner.codec.strict_json_loads(raw)
    _owner.require(_owner._integer(receipt["os_exit_code"], 0) and receipt["exit_source"] == "held_subprocess_handle_wait"
            and receipt["source_pins_unchanged"] is True and receipt["anchor_sha256"] == _owner.ANCHOR_DIGEST,
            "actual_original_capture_os0_required")
    for reference, digest in receipt["source_pins"].items():
        path = Path(reference)
        _owner.require(path.is_absolute() and path.is_relative_to(task), "capture_source_escape")
        _owner.require(_owner.codec.raw_digest(_owner.codec.read_reference_bytes(path.parent, path.name)) == "sha256:" + digest,
                "capture_source_changed")
    for name in ("stdout", "stderr"):
        _owner.require(_owner.codec.raw_digest(_owner.codec.read_reference_bytes(task, _owner.CAPTURE_HOME + "/" + name + ".txt")) ==
                "sha256:" + receipt[name + "_sha256"], "capture_output_changed")
    _owner.require(set(anchor) == _owner._CAPTURE_FIELDS and anchor["schema_version"] == _owner.CAPTURE_SCHEMA
            and Path(anchor["artifact_root"]).resolve() == root and anchor["run_ref"] == _owner.RUN_REF
            and anchor["original_run_raw_digest"] == _owner.ORIGINAL_RUN_DIGEST
            and anchor["source"]["commit"] == _owner.PRIOR_COMMIT
            and Path(anchor["source"]["root"]).resolve() == task / "r19"
            and anchor["helper_sha256"] == _owner.HELPER_DIGEST and _owner._integer(anchor["actual_model_dispatches"], 0),
            "trusted_capture_identity")
    _owner.retained_shape(anchor["original_state"])
    _owner.require(_owner.same(anchor["original_m1_ref"], anchor["original_state"]["b_route_mvg_synthesis_recovery"])
            and set(anchor["admissions"]) == {"candidate-1", "candidate-2", "candidate-3"}, "original_capture_domains")
    _owner.require(len(anchor["selection"]["scopes"]) == 1 and anchor["selection"]["records"] == [], "single_retained_scope")
    return anchor


def _anchor_identity(_owner):
    return {"schema_version": "newrouge.b-route-selector-anchor-identity.v1", "anchor_raw_digest": _owner.ANCHOR_DIGEST,
                "helper_raw_digest": _owner.HELPER_DIGEST, "supervisor_exit_raw_digest": _owner.CAPTURE_EXIT_DIGEST,
                "original_run_raw_digest": _owner.ORIGINAL_RUN_DIGEST}


def capture_retained_selector(_owner, root):
    """Load only the actual Root-pinned original validation, never caller proof."""
    root = Path(root).resolve()
    anchor = _owner._trusted_anchor(root)
    return _owner._RetainedSelectorCapture(_owner._SEAL, root, anchor, _owner._anchor_identity())


def _original_admissions(_owner, state):
    ledger = state["capability_selection"]
    matches = []
    current = ledger.get("current")
    if current is not None and _owner._integer(current.get("order_index"), 0):
        matches.append(current)
    for step in ledger.get("selected", []):
        if _owner._integer(step.get("input_identity", {}).get("order_index"), 0):
            matches.append(step)
    _owner.require(len(matches) == 1 and len(ledger.get("selected", [])) <= 1, "original_scope_position")
    return matches[0]
