"""Selector recovery retained candidate materials."""

from __future__ import annotations

from pathlib import Path


def retained_candidate_artifacts(_owner, root, run_dir, state, scopes, index, accepted, prefix, admission, *, check_originals):
    _owner.require(type(check_originals) is bool and _owner.is_selector_recovery(state), "retained_originals_only")
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    _owner.require(run_dir == _owner.sources.checked_path(root, _owner.RUN_REF), "retained_run_changed")
    _owner.validate_recovery(root, state)
    # Current frozen qualification is a real current input/source/3A check; it
    # does not replace or re-sign the actual original three-admission capture.
    import _b_route_planning_runtime as runtime
    runtime.frozen_input(root, state)
    capture = _owner.capture_retained_selector(root)
    anchor = capture._anchor
    _owner.require(_owner._integer(index, 0) and _owner.same(scopes, anchor["selection"]["scopes"])
            and _owner.same(accepted, anchor["selection"]["accepted_seed"])
            and _owner.same(prefix, anchor["selection"]["records"]), "retained_scope_or_prefix_changed")
    slot = admission.get("candidate")
    _owner.require(slot in anchor["admissions"] and _owner.same(admission, anchor["admissions"][slot]["admission"]), "retained_admission_changed")
    values = []
    for key in ("proposal", "proof", "execution"):
        reference = _owner.RUN_REF + "/" + admission[key + "_path"]
        raw = _owner.codec.read_reference_bytes(root, reference)
        _owner.require(_owner.codec.raw_digest(raw) == anchor["manifest"]["files"][reference], "retained_artifact_raw_changed")
        value = _owner.codec.strict_json_loads(raw)
        _owner.require(_owner.codec.canonical_digest(value) == anchor["admissions"][slot]["canonical_digests"][key], "retained_artifact_content_changed")
        values.append(value)
    _owner.verify_retained_selector_capture(root, capture, current_state=state)
    return tuple(values)
