"""Check Capability request payloads, costs and dispatch receipts."""

from __future__ import annotations

from pathlib import Path


def bounded_request(m, prompt, schema):
    from _capability_input_integrity import configured_input_limit, measure_request
    return measure_request(prompt + "\n" + m.json.dumps(schema, ensure_ascii=False),
        max_bytes=m.INPUT_LIMIT, max_input_tokens=configured_input_limit())


def preflight_runner_payload(m, attempt_root, attempt, prompt, schema, output_name):
    """Measure the isolated runner's fully wrapped, schema-bearing request."""
    from _capability_input_integrity import check_workspace_request, configured_input_limit, REPORT_NAME
    from _mvg_evidence_transport import text_sha
    from openai_isolated_model_runner import workspace_payload
    relative_output = Path(output_name)
    prompt_stem = relative_output.with_suffix("").as_posix().replace("/", "-")
    sandbox = attempt_root / "llm-sandbox" / f"attempt-{attempt}" / prompt_stem
    sandbox.mkdir(parents=True, exist_ok=True)
    prompt_path = sandbox / f"prompt-{attempt}-{prompt_stem}.txt"
    schema_path = sandbox / "output-schema.json"
    prompt_path.write_text(prompt, encoding="utf-8", newline="\n")
    m.atomic_json(schema_path, schema)
    output_path = sandbox / relative_output.name
    payload = workspace_payload(sandbox, prompt_path=prompt_path, output_path=output_path, max_bytes=m.INPUT_LIMIT)
    limit = configured_input_limit()
    key = (text_sha(payload), m.INPUT_LIMIT, limit)
    cached = m._PREFLIGHT_REQUEST_CACHE.get(key)
    if cached is not None:
        if isinstance(cached, str):
            m.atomic_json(sandbox / REPORT_NAME, {"status": "blocked", "reason": cached,
                "complete_request_bytes": len(payload.encode("utf-8")), "model_invoked": False,
                "truncation_allowed": False})
            raise ValueError(cached)
        m.atomic_json(sandbox / REPORT_NAME, {"status": "ready", "complete": True, **cached})
        return m.deepcopy(cached)
    if len(m._PREFLIGHT_REQUEST_CACHE) >= 256:
        m._PREFLIGHT_REQUEST_CACHE.clear()
    try:
        report = check_workspace_request(sandbox, payload, max_bytes=m.INPUT_LIMIT, max_input_tokens=limit)
    except ValueError as exc:
        if any(code in str(exc) for code in ("runner_input_too_large", "runner_context_budget_exceeded")):
            m._PREFLIGHT_REQUEST_CACHE[key] = str(exc)
        raise
    m._PREFLIGHT_REQUEST_CACHE[key] = m.deepcopy(report)
    return report


def preflight_dispatch(m, runner, *, workspace, prompt_path, output_path, output_schema, timeout_sec):
    """Validate the final sandbox and backend availability without model dispatch."""
    import argparse
    import contextlib
    import io
    import os
    import shutil
    from _capability_input_integrity import check_workspace_request, configured_input_limit
    from openai_isolated_model_runner import DEFAULT_MAX_BYTES, workspace_payload
    if (workspace / "analysis-input/model-batches/batch-index.json").exists():
        raise ValueError("mvg_runner_batched_input_unsupported")
    if output_schema is not None:
        schema = m.load_json(output_schema, None)
        if not isinstance(schema, dict) or not output_schema.resolve().is_relative_to(workspace.resolve()):
            raise ValueError("runner_output_schema_preparation_invalid")
        import jsonschema
        try:
            jsonschema.validators.validator_for(schema).check_schema(schema)
        except jsonschema.exceptions.SchemaError as exc:
            raise ValueError("runner_output_schema_preparation_invalid") from exc
    if runner.name == "codex_isolated_model_runner.py":
        import codex_isolated_model_runner as codex
        args = argparse.Namespace(workspace=str(workspace), prompt_file=str(prompt_path),
            output=str(output_path), output_schema=str(output_schema) if output_schema else "",
            max_bytes=DEFAULT_MAX_BYTES, max_input_tokens=configured_input_limit(),
            timeout_sec=timeout_sec, preflight=True)
        with contextlib.redirect_stdout(io.StringIO()):
            codex.run(args)
        codex._codex_executable()
        return
    if runner.name == "gemini_isolated_model_runner.py":
        from _isolated_runner_registry import is_official_isolated_runner_name
        if not is_official_isolated_runner_name(runner.name):
            raise ValueError("MVG runner preflight is unsupported")
        import gemini_isolated_model_runner as gemini_runner
        args = argparse.Namespace(workspace=str(workspace), prompt_file=str(prompt_path),
            output=str(output_path), output_schema=str(output_schema) if output_schema else "",
            max_bytes=DEFAULT_MAX_BYTES, max_input_tokens=configured_input_limit(),
            timeout_sec=timeout_sec, preflight=True)
        with contextlib.redirect_stdout(io.StringIO()):
            rc = gemini_runner.run(args)
        if rc not in (None, 0):
            raise ValueError("gemini isolated runner preflight failed")
        if hasattr(gemini_runner, "find_gemini_executable"):
            gemini_runner.find_gemini_executable()
        elif hasattr(gemini_runner, "_gemini_executable"):
            gemini_runner._gemini_executable()
        return
    payload = workspace_payload(workspace, prompt_path=prompt_path, output_path=output_path,
                                max_bytes=DEFAULT_MAX_BYTES)
    if runner.name == "openai_isolated_model_runner.py":
        from openai_isolated_model_runner import inspect_llm_backend
        backend = inspect_llm_backend("openai-api")
        if backend.get("available") is not True:
            raise ValueError("openai-api backend unavailable: " + "; ".join(backend.get("blocking_errors", [])))
        if output_schema is not None:
            payload += "\n" + m.json.dumps({"text": {"format": {"type": "json_schema", "name": "newrouge_mvg_review",
                "strict": True, "schema": schema}}}, ensure_ascii=False)
    elif runner.name == "copilot_isolated_model_runner.py":
        if not shutil.which("copilot"):
            raise ValueError("GitHub Copilot CLI is unavailable")
        if not str(os.environ.get("COPILOT_GITHUB_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip():
            raise ValueError("GITHUB_TOKEN/COPILOT_GITHUB_TOKEN is unavailable")
    else:
        from _planning_skill_common import inspect_isolated_runner
        configured = os.environ.get("SC_KNOWLEDGE_PLANNING_RUNNER")
        if not configured or Path(configured).resolve() != runner.resolve():
            raise ValueError("MVG runner preflight is unsupported")
        inspect_isolated_runner(runner)
    check_workspace_request(workspace, payload, max_bytes=DEFAULT_MAX_BYTES,
                            max_input_tokens=configured_input_limit())


def dispatch_request_identity(m, run_dir, runner, *, workspace, prompt_path, output_path, output_schema, attempt):
    """Bind every final sandbox input and runner wrapper before reservation."""
    from _capability_input_integrity import REPORT_NAME
    workspace = workspace.resolve()
    def relative(path):
        path = path.resolve()
        if not path.is_relative_to(run_dir.resolve()):
            raise ValueError("mvg_dispatch_request_path_invalid")
        return path.relative_to(run_dir.resolve()).as_posix()
    excluded = {output_path.resolve(), (workspace / REPORT_NAME).resolve()}
    files = {path.relative_to(workspace).as_posix(): m.file_sha(path) for path in sorted(workspace.rglob("*"))
             if path.is_file() and path.resolve() not in excluded}
    identity = {"attempt": attempt, "workspace": relative(workspace), "prompt_path": relative(prompt_path),
        "schema_path": relative(output_schema) if output_schema else None, "output_path": relative(output_path),
        "runner": runner.name, "runner_sha256": m.file_sha(runner) if runner.is_file() else None,
        "input_files": files}
    identity["request_sha256"] = m.canonical_sha(identity)
    return identity


def verify_dispatch_receipts(m, run_dir, calls, *, state=None, check_originals=True):
    """The coordinator owns request and outcome identity; sidecars are projections."""
    from _planning_skill_common import repo_path
    from _capability_input_integrity import REPORT_NAME
    generations = {}
    for row in calls:
        request = row.get("request_identity")
        if isinstance(request, dict) and request.get("planning_profile"):
            from _b_route_planning_runtime import verify_reserved_call, _reserved_state
            attempt = row.get("generation", 1)
            if attempt not in generations:
                generations[attempt] = _reserved_state(run_dir, row, state)
            verify_reserved_call(run_dir, row, state=generations[attempt], check_originals=check_originals)
            continue
        if request is None:
            continue  # Historical calls remain read-only and retain their original identity.
        if not isinstance(request, dict) or m.canonical_sha({key: value for key, value in request.items()
                if key != "request_sha256"}) != request.get("request_sha256"):
            raise ValueError("mvg_dispatch_request_identity_changed")
        def safe_path(value):
            path = repo_path(run_dir, value)
            if not path.is_relative_to(run_dir.resolve()):
                raise ValueError("mvg_dispatch_request_path_invalid")
            return path
        workspace, output = safe_path(request["workspace"]), safe_path(request["output_path"])
        prompt = safe_path(request["prompt_path"])
        schema = safe_path(request["schema_path"]) if request.get("schema_path") else None
        if (type(request.get("attempt")) is not int or request["attempt"] <= 0
                or not output.is_relative_to(workspace) or not prompt.is_relative_to(workspace)
                or (schema is not None and not schema.is_relative_to(workspace))):
            raise ValueError("mvg_dispatch_request_path_invalid")
        excluded = {output.resolve(), (workspace / REPORT_NAME).resolve()}
        if request.get("runner") == "copilot_isolated_model_runner.py" and "copilot-model-evidence.json" not in request.get("input_files", {}):
            excluded.add((workspace / "copilot-model-evidence.json").resolve())
        files = {path.relative_to(workspace).as_posix(): m.file_sha(path) for path in sorted(workspace.rglob("*"))
                 if path.is_file() and path.resolve() not in excluded}
        if files != request.get("input_files"):
            raise ValueError("mvg_dispatch_request_inputs_changed:" + request["workspace"] + ":" + str([
                key for key in set(files) | set(request.get("input_files", {}))
                if files.get(key) != request.get("input_files", {}).get(key)]))
        outcome = m.load_json(run_dir / "dispatch-receipts" / f"dispatch-{row['number']}.json", None)
        bound = row.get("outcome")
        reserved_projection = {key: m.deepcopy(value) for key, value in row.items() if key != "outcome"}
        expected = m.deepcopy(reserved_projection)
        if bound is not None:
            expected.update(bound)
        if (outcome is not None and m.canonical_sha(outcome) != m.canonical_sha(expected)
                and m.canonical_sha(outcome) != m.canonical_sha(reserved_projection)):
            raise ValueError("mvg_dispatch_outcome_projection_changed")
        if bound is not None:
            if bound.get("status") == "completed":
                if not output.is_file() or m.file_sha(output) != bound.get("output_sha256"):
                    raise ValueError("mvg_dispatch_completed_output_changed")
                if schema is not None:
                    m.validate_output_schema(output, schema)
                m.parse_model_json(output)
            elif bound.get("status") != "failed" or not bound.get("error_type") or not bound.get("error_class"):
                raise ValueError("mvg_dispatch_failed_outcome_invalid")


def stage_cost_preflight(m, path, *, phase, evidence_calls, remaining, future, selector_calls=0,
                         unknown_future_scope_estimate=None):
    """Reject a known impossible stage; unknown future model output is never predicted."""
    stage = evidence_calls + 1
    required = {"run": stage + future["run"] + selector_calls,
                "lineage": (0 if phase == "selection" else stage) + future["lineage"]}
    blocked = [key for key in required if required[key] > remaining[key]]
    report = {"schema_version": "newrouge.mvg-stage-cost.v1", "phase": phase,
        "measured_evidence_calls": evidence_calls, "synthesis_calls": 0 if phase == "selection" else 1,
        "current_selector_calls": 1 if phase == "selection" else 0,
        "measured_stage_calls": stage, "necessary_future_base_calls": future,
        "selector_calls": selector_calls, "minimum_required_calls": required,
        "remaining_calls": remaining, "dynamic_review_and_repair_calls": "unknown",
        "stage_dispatch_status": "not_dispatched", "status": "blocked" if blocked else "ready",
        "blocking_budgets": blocked}
    if unknown_future_scope_estimate is not None:
        report["unknown_future_scope_estimate"] = unknown_future_scope_estimate
    m.atomic_json(path, report)
    if blocked:
        raise ValueError("mvg_stage_cost_budget_insufficient:" + ";".join(
            key + "=" + str(required[key]) + ">" + str(remaining[key]) for key in blocked))
    return report


def restore_inspection_cost(m, candidate_root, context_number, expected):
    """Recover only measured cost from this candidate's exact verified inspection."""
    path = (candidate_root / "capability-append/evidence-contexts" / str(context_number) / "inspect" /
            m.canonical_sha(expected).split(":")[-1] / "transport.json")
    transport = m.load_json(path, None)
    if transport is None:
        return 0
    if transport.get("context") != expected or transport.get("plan", {}).get("phase") != "inspect":
        raise ValueError("mvg_evidence_transport_invalid:inspection_cost_context_changed")
    plan = transport["plan"]
    errors = m.plan_errors(expected, plan)
    if len(transport.get("audits", [])) != len(plan["batches"]):
        errors.append("evidence_transport_audits_incomplete")
    for batch, record in zip(plan["batches"], transport.get("audits", [])):
        errors += m.audit_errors(plan, batch, record["audit"])
        errors += m.audit_execution_errors(batch, record["audit"], record["execution"])
    if errors:
        raise ValueError("mvg_evidence_transport_invalid:" + ";".join(errors))
    return len(plan["batches"])
