"""Segmented workflow run policy."""

from __future__ import annotations

from pathlib import Path


def policy_identity(_owner, root):
    from _b_route_segmented_runtime_segmented_policy_identity import include_split_policy_sources

    names = ("_b_route_segmented_workflow.py", "_b_route_segmented_candidates.py", "_b_route_segmented_requests.py", "_b_route_segmented_journal.py", "_b_route_segmented_runtime.py",
             "_b_route_segmented_plan.py", "plan_segmented.py", "_b_route_compact_literal.py", "_b_route_segmented_response_wire.py",
             "_planning_execution_binding.py", "_planning_skill_common.py", "_b_route_planning_runtime.py",
             "_mvg_capability_selection.py", "_mvg_capability_recovery.py", "_mvg_capability_checkpoint.py",
             "_planning_apply_journal.py", "_capability_input_integrity.py", "codex_isolated_model_runner.py",
             "openai_isolated_model_runner.py", "_codex_app_server.py", "_b_route_codec.py",
             "_b_route_sources.py", "_b_route_inventory.py")
    try:
        import _b_route_segmented_runtime as _seg_rt
        if _seg_rt._configured_segmented_runner_script() == "gemini_isolated_model_runner.py":
            names = (*names, "_gemini_cli_protocol.py", "gemini_isolated_model_runner.py", "_isolated_runner_registry.py")
    except ImportError:
        pass
    names = include_split_policy_sources(names)
    source_root = Path(_owner.__file__).resolve().parents[2]
    import _b_route_candidate as business
    return {"protocol": _owner.PROTOCOL, "source_root": source_root.as_posix(),
            "business_rules": business.rules_identity(),
            "files": {"scripts/python/" + name: _owner._raw(_owner._read(source_root, "scripts/python/" + name)) for name in names}}


def require_segmented_run(_owner, root, run_dir, state, plan):
    """No existing run is retroactively opted in by this adapter."""
    _owner.validate_plan(plan)
    try:
        from _b_route_segmented_runtime import segmented_run_contract
    except ImportError as exc:
        raise _owner.DependencyUnavailable("segmented_native_born_contract_unavailable") from exc
    witness = segmented_run_contract(root, state, run_dir, plan_digest=plan["plan_digest"], protocol=_owner.PROTOCOL)
    _owner._keys(witness, "schema_version protocol plan_digest run_id planner run_path run_raw_digest born_ref native_profile registry_store registry_epoch source_identity runtime_identity funding candidate_lineages native_limit", "native_run")
    _owner._require(witness["schema_version"] == _owner.NATIVE_RUN and witness["protocol"] == _owner.PROTOCOL
             and witness["plan_digest"] == plan["plan_digest"] and witness["run_id"] == plan["run_id"]
             and witness["planner"] == plan["planner"], "native_run.identity")
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    _owner._require(_owner._safe(root, witness["run_path"]) == run_dir / "run.json"
             and _owner._raw(_owner._read(root, witness["run_path"])) == witness["run_raw_digest"]
             and _owner._same(_owner.codec.strict_json_loads(_owner._read(root, witness["run_path"])), state), "native_run.actual_state")
    expected_profile = "3b-capabilities-v1" if plan["planner"] == "capability" else "3b-mvg-v1"
    _owner._require(witness["native_profile"] == expected_profile and type(witness["native_limit"]) is int
             and witness["native_limit"] == plan["budget"]["native_limit"]
             and type(witness["registry_epoch"]) is int and witness["registry_epoch"] >= 0
             and Path(witness["registry_store"]) == root / "logs/ci/mvg-recovery", "native_run.original_owners")
    labels = [c["label"] for c in plan["manifest"]["candidates"]]
    _owner._require(type(witness["candidate_lineages"]) is dict and set(witness["candidate_lineages"]) == set(labels)
             and all(type(v) is str and v for v in witness["candidate_lineages"].values()), "native_run.lineages")
    for key in ("source_identity", "runtime_identity", "funding"):
        _owner._require(type(witness[key]) is dict and witness[key], "native_run." + key)
    born, _ = _owner._ref(root, witness["born_ref"])
    _owner._keys(born, "schema_version protocol plan_digest run_id initial_run_ref initial_calls native_profile source_identity runtime_identity", "born")
    _owner._require(born["schema_version"] == _owner.BORN and born["protocol"] == _owner.PROTOCOL
             and born["plan_digest"] == plan["plan_digest"] and born["run_id"] == plan["run_id"]
             and type(born["initial_calls"]) is int and born["initial_calls"] == 0
             and born["native_profile"] == expected_profile
             and _owner._same(born["source_identity"], witness["source_identity"])
             and _owner._same(born["runtime_identity"], witness["runtime_identity"]), "born.not_retrospective")
    initial, _ = _owner._ref(root, born["initial_run_ref"])
    _owner._require(initial.get("run_id") == plan["run_id"] and initial.get("capability_selection", {}).get("calls") == [], "born.before_first_dispatch")
    return _owner.deepcopy(witness)
