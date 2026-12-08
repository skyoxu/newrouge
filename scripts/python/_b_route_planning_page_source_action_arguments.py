"""Planning page source action arguments."""

from __future__ import annotations


def _build_source_stage_delegate(_owner, root, clean, stage, info):
    stage = stage or "prepare"
    if stage not in _owner.SOURCE_STAGES:
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "stage", list(_owner.SOURCE_STAGES), stage)
    _owner._require(clean, "run_id", "scope_id")
    if stage == "prepare":
        gate = _owner.gate_3a_sources(root, mode=clean["mode"])
        if not gate["allowed"]:
            return None, _owner._blocked(clean, gate["diagnostics"], gate=gate)
    argv = _owner._python("account_b_route_sources.py") + [
        "--stage", stage, "--root", str(root), "--run-id", clean["run_id"], "--scope-id", clean["scope_id"],
        "--attempt-id", clean.get("attempt_id") or "attempt-1"]
    audit_opts = ("accounted", "audit_ref", "completed_extraction_ref", "runner", "expected_model",
                  "request_budget", "active_budget_seconds", "timeout_seconds", "citation_guidance")
    options = {"prepare": ("source_set",), "account": ("prepared", "candidate"),
               "audit": audit_opts, "verify": audit_opts}[stage]
    if stage == "prepare" and "source_set" not in clean:
        clean["source_set"] = _owner.SOURCE_SET_PATH
    for name in options:
        if clean.get(name) is not None:
            argv += ["--" + name.replace("_", "-"), str(clean[name])]
    info.update(stage=stage, cli="dev_cli.py b-route-sources")
    return argv, info
