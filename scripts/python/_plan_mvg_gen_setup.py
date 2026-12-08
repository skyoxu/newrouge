"""Generation preflight, cached selection reuse, strict contract prompt, and sandboxed model invoker."""

from __future__ import annotations

import json
import os
import shutil
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

from _plan_mvg_runtime import pm


def _reuse_selected_generation(
    root: Path,
    run_dir: Path,
    state: dict[str, Any],
    run_id: str,
) -> dict[str, Any] | None:
    existing_proposal = pm.load_json(run_dir / "proposal.json", {})
    if state.get("selection_status") != "selected" or not isinstance(existing_proposal, dict):
        return None
    validation = pm.validate_proposal(root, state, existing_proposal)
    selected_admission = state.get("selected_admission_review") or {}
    selected_candidate = str(state.get("selected_candidate") or "")
    candidate_admission = (state.get("candidate_admissions") or {}).get(selected_candidate) or {}
    try:
        _proposal_path, proof_path, execution_path = pm._bound_admission_artifacts(root, run_dir, candidate_admission)
        proof_ok = (
            selected_admission.get("path") == proof_path.relative_to(root).as_posix()
            and selected_admission.get("execution_path") == execution_path.relative_to(root).as_posix()
            and proof_path.is_file() and execution_path.is_file()
        )
    except (OSError, ValueError):
        proof_path = execution_path = None
        proof_ok = False
    if proof_ok and proof_path is not None and execution_path is not None:
        expected_proof_sha = str(selected_admission.get("proof_sha256") or "")
        expected_execution_sha = str(selected_admission.get("execution_sha256") or "")
        proof_ok = (
            bool(expected_proof_sha and expected_execution_sha)
            and pm.file_sha(proof_path) == expected_proof_sha
            and pm.file_sha(execution_path) == expected_execution_sha
        )
    if proof_ok and proof_path is not None and execution_path is not None:
        from _mvg_planning_review import review_execution_errors
        proof = pm.load_json(proof_path, {})
        execution = pm.load_json(execution_path, {})
        proof_errors = pm.candidate_admission_errors(root, state, existing_proposal, proof)
        proof_errors.extend(review_execution_errors(state, existing_proposal, execution, proof))
        proof_ok = not proof_errors
    if (
        validation.get("status") == "passed"
        and validation.get("formal_applicable") is True
        and selected_admission.get("proposal_sha256") == pm.canonical_sha(existing_proposal)
        and proof_ok
    ):
        return {
            "run_id": run_id,
            "proposal_sha256": pm.file_sha(run_dir / "proposal.json"),
            "selected": state.get("selected_candidate"),
            "candidate_count": len(state.get("candidate_attempts") or {}),
        }
    if not proof_ok:
        raise ValueError("selected MVG admission proof is missing, stale, or invalid")
    return None


def _resolve_generation_runner(llm_backend: str) -> tuple[Path, dict[str, Any], Any]:
    tool_sc_dir = Path(__file__).resolve().parents[1] / "sc"
    if str(tool_sc_dir) not in sys.path:
        sys.path.insert(0, str(tool_sc_dir))
    from _llm_backend import run_llm_exec

    runner_names = {
        "codex-cli": "codex_isolated_model_runner.py",
        "gemini-cli": "gemini_isolated_model_runner.py",
        "openai-api": "openai_isolated_model_runner.py",
        "copilot-cli": "copilot_isolated_model_runner.py",
    }
    configured_runner = os.environ.get("SC_KNOWLEDGE_PLANNING_RUNNER")
    if not configured_runner and llm_backend not in runner_names:
        raise ValueError(f"Unsupported MVG isolated-runner backend: {llm_backend}")
    runner = (
        Path(configured_runner).resolve()
        if configured_runner
        else Path(__file__).resolve().with_name(runner_names[llm_backend])
    )
    return runner, pm.inspect_isolated_runner(runner), run_llm_exec


def _build_strict_contract_prompt(root: Path, state: dict[str, Any]) -> tuple[str, str]:
    from _capability_input_integrity import task_master_identity, task_master_rows

    known_task_ids = sorted(pm._task_ids(root))
    task_master_path = root / ".taskmaster/tasks/tasks.json"
    task_master = pm.load_json(task_master_path, {"tasks": []}) if task_master_path.is_file() else {"tasks": []}
    task_statuses = {
        task_master_identity(row): str(row.get("status", "")).lower()
        for row in task_master_rows(task_master)
        if task_master_identity(row) is not None
    }
    known_non_done_ids = sorted(int(tid) for tid, st in task_statuses.items() if st != "done")
    source_manifest = pm.load_json(root / pm.SOURCE_MANIFEST, {})
    known_source_paths = sorted(
        str(row.get("path")) for row in source_manifest.get("sources", [])
        if isinstance(row, dict) and str(row.get("path") or "").strip()
    )
    task_rows = pm._task_view_rows(root)
    known_contract_refs = sorted({str(v) for row in task_rows for v in pm._list_field(row, "contractRefs") if str(v).strip()})
    known_test_refs = sorted({str(v) for row in task_rows for v in pm._list_field(row, "test_refs") if str(v).strip()})
    strict_contract = f"""
Deterministic validation reminders for the FULL replacement proposal:
- manifest_candidate.schema_version must be exactly newrouge.mvg-integration.v1.
- manifest_candidate.mvg_id and every flow/test id must be lowercase kebab-case strings.
- manifest_candidate must contain non-empty flows and tests arrays.
- coverage.mode must be exactly one of pilot, critical, full. For a minimal acceptance journey prefer pilot unless the evidence clearly supports a broader mode.
- manifest_candidate.coverage is mandatory with scope_id, required_flow_ids in exact flow order, blocking_task_ids, and non-empty excluded_claims.
- blocking_task_ids is derived ONLY from Taskmaster status in analysis-input/task-master.json: sorted unique referenced flow tasks whose status is not done, excluding dedicated integration owners that appear as owners but never producers/consumers across all flows. Planned entrypoints/tests and missing runtime evidence do not change Taskmaster status and must not add blockers. Never infer status from implementation obligations.
- Every flow requires id, outcome, task_ids, source_paths, handoffs, test_ids. task_ids and every handoff producer_task/consumer_task/owner_task are JSON integers, never quoted numeric strings.
- Every handoff requires producer_task, consumer_task, owner_task, contract_ref, non-empty behavior, and non-empty test_ids.
- Every test requires id, kind, state, path, selector, evidence_level, min_tests.
- dotnet tests require evidence_level=domain-integration and a Game.Core.Tests/... .cs path.
- Every dotnet selector must be a class name, never a test filter expression, method selector, wildcard, or comparison.
- gdunit tests require evidence_level=scene-method or engine-input and a Tests.Godot/tests/... .gd path.
- source_paths and contract_ref values in the formal manifest are original repository-relative paths, never analysis-input/... paths.
- Every planned entrypoint requires integer owner_task plus non-empty path, symbol, inputs, state, assertions, implementation_acceptance.
- coverage_table rows require a nonempty "rationale" string.
- The explicit capabilities.v1.json is the only Capability SSoT. Do not create or reassign Capability IDs from auxiliary evidence.
    Known Taskmaster IDs for this planning input: {known_task_ids}
Authoritative Taskmaster statuses: {json.dumps(task_statuses, sort_keys=True)}
The only known non-done Taskmaster IDs are: {known_non_done_ids}.
{"coverage.blocking_task_ids MUST be [] when this list is empty." if not known_non_done_ids else "Do not add a blocking task ID unless its Taskmaster status is non-done."}
Declared authoritative source paths: {known_source_paths}
Existing reviewed contract refs: {known_contract_refs}
Existing test refs: {known_test_refs}
Prefer these real refs instead of inventing alternatives. If a required real object does not exist, record a gap and use planning_status=draft.
"""
    planning_scope = state.get("planning_scope") if isinstance(state.get("planning_scope"), dict) else None
    if planning_scope is not None:
        strict_contract += """
This run has an immutable existing-manifest planning scope. The supplied manifest is the
cumulative target and must not be widened. Preserve exactly its flow IDs and test IDs;
do not add any Requirement, Capability, Task, source path, contract route or test outside
the listed scope. Requirements outside this scope are intentionally excluded by the
manifest's excluded_claims and must not be added to coverage_table.
Frozen manifest scope:
""" + json.dumps({
            key: planning_scope.get(key)
            for key in ("scope_id", "mode", "flow_ids", "requirement_ids", "capability_refs",
                        "task_ids", "test_ids", "source_paths", "excluded_claims")
        }, ensure_ascii=False)
    return pm.PROMPT + "\n" + strict_contract, strict_contract


def _stage_invoke_sandbox(
    candidate_root: Path,
    attempt_root: Path,
    attempt: int,
    output_name: str | None,
    output_schema_path: Path | None,
    output_schema: dict[str, Any] | None,
    *,
    incremental: bool,
) -> tuple[Path, Path, Path | None, str]:
    relative_output = Path(output_name or f"proposal-attempt-{attempt}.json")
    prompt_stem = relative_output.with_suffix("").as_posix().replace("/", "-")
    # Equivalent to the former `llm_workspace = workspace / "llm-sandbox"` layout.
    llm_workspace = attempt_root / "llm-sandbox" / f"attempt-{attempt}" / prompt_stem
    llm_workspace.mkdir(parents=True, exist_ok=True)
    if relative_output.parts[0] != "segments":
        if incremental and relative_output.name == "selection.json":
            for alias in ("A", "B", "C"):
                shutil.copyfile(candidate_root / f"comparison-{alias}.json", llm_workspace / f"{alias}.json")
            shutil.copyfile(candidate_root / "comparison-seed.json", llm_workspace / "accepted-seed.json")
            shutil.copyfile(candidate_root / "comparison-context.json", llm_workspace / "comparison-context.json")
        admission_proposal = candidate_root / "admission-review" / "proposal.json"
        if not admission_proposal.is_file():
            admission_proposal = candidate_root / "proposal.json"
        if admission_proposal.is_file():
            shutil.copyfile(admission_proposal, llm_workspace / "proposal.json")
        admission_input = candidate_root / "admission-review" / "analysis-input"
        if not admission_input.is_dir():
            admission_input = candidate_root / "analysis-input"
        if admission_input.is_dir() and not (incremental and relative_output.name == "selection.json"):
            shutil.copytree(admission_input, llm_workspace / "analysis-input", dirs_exist_ok=True)
    output = llm_workspace / relative_output.name
    if output_schema_path is not None and output_schema is not None:
        pm.atomic_json(output_schema_path, output_schema)
    sandbox_schema_path = None
    if output_schema_path is not None:
        sandbox_schema_path = llm_workspace / "output-schema.json"
        shutil.copyfile(output_schema_path, sandbox_schema_path)
    return llm_workspace, output, sandbox_schema_path, prompt_stem


def _run_runner_dispatch(
    ctx: dict[str, Any],
    candidate_root: Path,
    llm_workspace: Path,
    output: Path,
    sandbox_schema_path: Path | None,
    *,
    prompt_text: str,
    prompt_stem: str,
    attempt: int,
    candidate_label: str | None,
    lineage: str | None,
    before_dispatch: Any,
) -> tuple[Path, dict[str, Any]]:
    incremental = ctx["incremental"]
    root, run_dir, run_path, state = ctx["root"], ctx["run_dir"], ctx["run_path"], ctx["state"]
    runner, timeout_sec = ctx["runner"], ctx["timeout_sec"]
    prompt_path = llm_workspace / f"prompt-{attempt}-{prompt_stem}.txt"
    prompt_path.write_text(prompt_text, encoding="utf-8", newline="\n")
    pm._validate_input_freshness(root, run_dir, state)
    if incremental and (llm_workspace / "analysis-input").is_dir():
        pm._validate_input_freshness(root, llm_workspace, state)
    if incremental:
        from _mvg_capability_generation import dispatch_request_identity, preflight_dispatch
        preflight_dispatch(
            runner, workspace=llm_workspace, prompt_path=prompt_path,
            output_path=output, output_schema=sandbox_schema_path, timeout_sec=timeout_sec,
        )
        request_identity = dispatch_request_identity(
            run_dir, runner, workspace=llm_workspace, prompt_path=prompt_path,
            output_path=output, output_schema=sandbox_schema_path, attempt=attempt,
        )
    else:
        request_identity = None
    reservation = (before_dispatch(request_identity) if incremental else before_dispatch()) if before_dispatch else None
    if incremental and before_dispatch:
        reservation = deepcopy(state["capability_selection"]["calls"][-1])
    invocation_number = (
        pm.reserve_candidate_model_invocation(candidate_root, candidate_label, lineage)
        if not incremental and candidate_label and lineage
        else reservation
    )
    dispatch_path = (
        run_dir / "dispatch-receipts" / f"dispatch-{reservation['number']}.json"
        if incremental and isinstance(reservation, dict) else None
    )
    dispatch_receipt = {**reservation, "status": "reserved"} if dispatch_path is not None else None
    if dispatch_path is not None:
        pm.atomic_json(dispatch_path, dispatch_receipt)
    try:
        receipt = pm.run_isolated_model(
            runner, workspace=llm_workspace, prompt_path=prompt_path,
            output_path=output, timeout_sec=timeout_sec, output_schema=sandbox_schema_path,
        )
        if dispatch_path is not None and dispatch_receipt is not None:
            pm.parse_model_json(output)
            outcome = {"status": "completed", "completed_at_utc": pm.now(), "error_type": None, "output_sha256": pm.file_sha(output)}
            state["capability_selection"]["calls"][-1]["outcome"] = outcome
            pm.atomic_json(run_path, state)
            dispatch_receipt.update(outcome)
            pm.atomic_json(dispatch_path, dispatch_receipt)
    except Exception as exc:
        if dispatch_path is not None and dispatch_receipt is not None:
            outcome = {
                "status": "failed", "completed_at_utc": pm.now(),
                "error_type": pm.classify_review_error(exc), "error_class": type(exc).__name__,
            }
            state["capability_selection"]["calls"][-1]["outcome"] = outcome
            pm.atomic_json(run_path, state)
            dispatch_receipt.update(outcome)
            pm.atomic_json(dispatch_path, dispatch_receipt)
        raise
    return output, {
        "attempt": attempt, "invocation": invocation_number, "backend": ctx["llm_backend"],
        "backend_info": ctx["backend_info"], "runner": runner.as_posix(), "returncode": 0, "receipt": receipt,
    }


def _make_invoke_for(ctx: dict[str, Any]) -> Any:
    def invoke_for(
        candidate_root: Path,
        attempt_root: Path,
        *,
        candidate_label: str | None = None,
        lineage: str | None = None,
    ) -> Any:
        def invoke(
            prompt_text: str,
            attempt: int,
            *,
            output_name: str | None = None,
            output_schema_path: Path | None = None,
            output_schema: dict[str, Any] | None = None,
            before_dispatch: Any = None,
        ) -> tuple[Path, dict[str, Any]]:
            llm_workspace, output, sandbox_schema_path, prompt_stem = _stage_invoke_sandbox(
                candidate_root, attempt_root, attempt, output_name, output_schema_path, output_schema,
                incremental=ctx["incremental"],
            )
            if ctx["runner"] is not None:
                return _run_runner_dispatch(
                    ctx, candidate_root, llm_workspace, output, sandbox_schema_path,
                    prompt_text=prompt_text, prompt_stem=prompt_stem, attempt=attempt,
                    candidate_label=candidate_label, lineage=lineage, before_dispatch=before_dispatch,
                )
            reservation = before_dispatch() if before_dispatch else None
            invocation_number = (
                pm.reserve_candidate_model_invocation(candidate_root, candidate_label, lineage)
                if not ctx["incremental"] and candidate_label and lineage else reservation
            )
            rc, stdout, cmd = ctx["run_llm_exec"](
                backend=ctx["llm_backend"], root=llm_workspace, prompt=prompt_text,
                output_last_message=output, timeout_sec=ctx["timeout_sec"], codex_configs=[],
                output_schema=sandbox_schema_path,
            )
            execution: dict[str, Any] = {
                "attempt": attempt, "invocation": invocation_number, "backend": ctx["llm_backend"],
                "backend_info": ctx["backend_info"], "command": cmd, "returncode": rc,
            }
            try:
                trace = json.loads(stdout)
            except json.JSONDecodeError:
                trace = None
            if isinstance(trace, dict):
                execution["trace"] = trace
            else:
                execution["stdout_tail"] = stdout[-4000:]
            if rc != 0:
                raise RuntimeError(f"MVG planning model failed: {stdout[-2000:]}")
            return output, execution

        return invoke

    return invoke_for


EXPORTS = ()
