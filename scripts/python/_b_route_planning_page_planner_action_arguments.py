"""Planning page planner action arguments."""

from __future__ import annotations


def _build_planner_family_delegate(_owner, root, clean, stage, info, action):
    family = _owner.FAMILY_FOR_ACTION[action]
    invocation = clean.get("invocation_mode", "new")
    if invocation not in _owner.INVOCATION_MODES:
        raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "invocation_mode",
                     list(_owner.INVOCATION_MODES), invocation)
    if invocation == "new":
        stage = stage or "prepare"
        if stage not in _owner.PLANNER_NEW_STAGES:
            raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "stage", list(_owner.PLANNER_NEW_STAGES),
                         stage)
        run_id = clean.get("run_id") or "page-3b-" + _owner.uuid.uuid4().hex[:16]
        if stage == "prepare":
            check_rels = (f"{_owner.PLANNING_INPUT_DIR}/{run_id}",
                          f"logs/ci/capability-planning/{run_id}",
                          f"logs/ci/mvg-planning/{run_id}")
        else:
            check_rels = (f"logs/ci/{family}/{run_id}",
                          f"logs/ci/{family}/{run_id}/run.json")
        for rel in check_rels:
            safe = _owner._safe_path(root, rel)
            if safe is None:
                raise _owner._error(_owner.codec.ReasonCode.UNSAFE_PATH, _owner.codec.Stage.PATH, "run_id",
                             "canonical non-reparse 3B run path", rel)
            if _owner.os.path.lexists(safe):
                return None, _owner._blocked(clean, [_owner._diag(_owner.codec.ReasonCode.CONFLICT, _owner.codec.Stage.TARGET, run_id,
                                                    "fresh run_id for a new 3B run (never reuse a prior slot)",
                                                    "existing run directory", rel)],
                                      run_id=run_id, invocation_mode=invocation)
        gate = _owner.gate_3b_planning(root, _owner.gate_3a_sources(root, mode=clean["mode"]))
        if not gate["allowed"]:
            return None, _owner._blocked(clean, gate["diagnostics"], gate=gate, run_id=run_id,
                                  invocation_mode=invocation)
        if stage == "prepare":
            _owner._require(clean, "planning_contract")
            argv = _owner._python(_owner.PLANNER_SCRIPT[action]) + ["--repo-root", str(root), "prepare", "--run-id", run_id,
                                                      "--input-stage", "3b", "--planning-contract",
                                                      clean["planning_contract"]]
        else:
            _owner._require(clean, "prepared_ref", "planning_profile")
            argv = _owner._python(_owner.PLANNER_SCRIPT[action]) + ["--repo-root", str(root), "generate", "--run-id", run_id,
                                                      "--input-stage", "3b", "--prepared-ref",
                                                      clean["prepared_ref"], "--planning-profile",
                                                      clean["planning_profile"]]
            if clean.get("runner"):
                argv += ["--runner", clean["runner"]]
    else:
        stage = stage or "status"
        if stage not in _owner.PLANNER_RESUME_STAGES:
            raise _owner._error(_owner.codec.ReasonCode.INVALID_ENUM, _owner.codec.Stage.CONTENT, "stage",
                         list(_owner.PLANNER_RESUME_STAGES), stage)
        _owner._require(clean, "run_id")
        run_id = clean["run_id"]
        problem, run_state = _owner._planner_resume_check(root, family, run_id)
        if problem is not None or run_state is None:
            return None, _owner._blocked(clean, [problem] if problem else [], run_id=run_id, invocation_mode=invocation)
        prepared_ref, planning_profile, bind_problem = _owner._hydrate_resume_bindings(root, family, run_id, clean,
                                                                                run_state)
        if bind_problem is not None:
            return None, _owner._blocked(clean, [bind_problem], run_id=run_id, invocation_mode=invocation)
        argv = _owner._python(_owner.PLANNER_SCRIPT[action]) + ["--repo-root", str(root), stage, "--run-id", run_id,
                                                  "--input-stage", "3b"]
        if prepared_ref:
            argv += ["--prepared-ref", prepared_ref]
        if planning_profile:
            argv += ["--planning-profile", planning_profile]
        if clean.get("runner") and stage in ("generate", "review"):
            argv += ["--runner", clean["runner"]]
    info.update(stage=stage, run_id=run_id, invocation_mode=invocation, family=family,
                budget_preserved=invocation == "resume",
                cli=f"{_owner.PLANNER_SCRIPT[action]} --input-stage 3b")
    return argv, info
