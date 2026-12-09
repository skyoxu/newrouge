"""Planning page task action arguments."""

from __future__ import annotations


def _build_page_task_stage_delegate(_owner, root, clean, stage, info, action):
    proj = _owner.projection.build_b_route_knowledge_projection(root, mode=clean["mode"], scope_id=clean.get("scope_id"),
                                                         compute_impact=False)
    gate = _owner.gate_3c_tasks(proj)
    if not gate["allowed"]:
        return None, _owner._blocked(clean, gate["diagnostics"], gate=gate)
    if action == "3c_task_preview":
        _owner._require(clean, "plan_id", "run_id", "audit_ref", "scope_id")
        argv = _owner._python("preview_b_route_task_changes.py") + [
            "--root", str(root), "--plan-id", clean["plan_id"], "--run-id", clean["run_id"],
            "--audit-ref", clean["audit_ref"], "--scope-id", clean["scope_id"]]
        for name in ("protection_ref", "manifest", "change_intents"):
            if clean.get(name):
                argv += ["--" + name.replace("_", "-"), clean[name]]
        info.update(cli="dev_cli.py b-route-task-preview")
        return argv, info
    stage = stage or "prepare"
    if stage not in _owner.COMPILE_STAGES:
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "stage", list(_owner.COMPILE_STAGES), stage)
    _owner._require(clean, "operation_id")
    if stage == "prepare":
        _owner._require(clean, "request_ref")
    argv = _owner._python("compile_b_route_tasks.py") + ["--root", str(root), "--stage", stage,
                                                  "--operation-id", clean["operation_id"]]
    if stage == "prepare":
        argv += ["--request", clean["request_ref"]]
    info.update(stage=stage, cli="dev_cli.py b-route-task-compile")
    return argv, info
