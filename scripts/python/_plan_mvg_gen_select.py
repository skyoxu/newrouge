"""Comparative MVG selection recovery, execution loop, winner publication, and _generate entrypoint."""

from __future__ import annotations

import json
import re
import shutil
import threading
from pathlib import Path
from typing import Any

from _plan_mvg_gen_pool import (
    _evaluate_incumbent_for_selection,
    _run_candidate_replacement_pool,
    _run_legacy_single_generation,
    _stage_selection_candidates,
)
from _plan_mvg_gen_setup import (
    _build_strict_contract_prompt,
    _make_invoke_for,
    _resolve_generation_runner,
    _reuse_selected_generation,
)
from _plan_mvg_runtime import pm


def _recover_completed_selection(
    ctx: dict[str, Any], *, selection_dir: Path, selection_attempts: list[dict[str, Any]],
    selection_input_sha256: str, selection_incumbent_present: bool,
    aliases: dict[str, str], viable_selection_labels: set[str],
) -> dict[str, Any] | None:
    state, run_path = ctx["state"], ctx["run_path"]
    selection_candidates: set[int] = set()
    for completed in selection_attempts:
        if isinstance(completed, dict):
            try:
                selection_candidates.add(int(completed.get("attempt")))
            except (TypeError, ValueError):
                pass
    selection_candidates.update(
        int(match.group(1))
        for path in selection_dir.glob("attempt-*/selection.json")
        if (match := re.search(r"attempt-(\d+)$", path.parent.name))
    )
    for completed_number in sorted(selection_candidates, reverse=True):
        completed_output = selection_dir / f"attempt-{completed_number}" / "selection.json"
        if not completed_output.is_file():
            continue
        receipt = pm.load_json(selection_dir / f"attempt-{completed_number}" / "selection-receipt.json", {})
        if receipt.get("selection_input_sha256") != selection_input_sha256 or receipt.get("output_sha256") != pm.file_sha(completed_output):
            continue
        recorded = next(
            (row for row in selection_attempts if isinstance(row, dict) and str(row.get("attempt")) == str(completed_number)),
            {},
        )
        if recorded.get("selection_input_sha256") and recorded.get("selection_input_sha256") != selection_input_sha256:
            continue
        if recorded.get("output_sha256") and recorded.get("output_sha256") != pm.file_sha(completed_output):
            raise ValueError("selection artifact identity drift")
        try:
            recovered_selection = pm.load_json(completed_output, {})
            recovered_errors = pm.validate_mvg_selection(
                recovered_selection, candidate_labels=set(pm.MVG_CANDIDATE_LABELS),
                incumbent_present=selection_incumbent_present, alias_mapping=aliases,
                viable_labels=viable_selection_labels,
            )
            recovered_errors.extend(pm.validate_selection_execution_receipt(
                state, recovered_selection, receipt,
                selection_input_sha256=selection_input_sha256,
                output_sha256=pm.file_sha(completed_output), expected_attempt=completed_number,
            ))
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            recovered_errors = [str(exc)]
        if not recovered_errors:
            recorded.update(status="completed", output_sha256=pm.file_sha(completed_output), recovered_from_receipt=True)
            pm.atomic_json(run_path, state)
            return recovered_selection
    return None


def _execute_selection_attempt(
    ctx: dict[str, Any],
    *,
    attempt: int,
    selection_dir: Path,
    selection_prompt: str,
    selection_input_sha256: str,
    selection_incumbent_present: bool,
    aliases: dict[str, str],
    viable_selection_labels: set[str],
    record: dict[str, Any],
) -> dict[str, Any]:
    run_dir, state = ctx["run_dir"], ctx["state"]
    attempt_dir = selection_dir / f"attempt-{attempt}"
    attempt_dir.mkdir(parents=True, exist_ok=True)
    selection_input = attempt_dir / "analysis-input"
    if selection_input.exists():
        shutil.rmtree(selection_input)
    shutil.copytree(run_dir / "analysis-input", selection_input)
    for alias in ("A", "B", "C", "D"):
        source = selection_dir / f"{alias}.json"
        if source.is_file():
            shutil.copyfile(source, attempt_dir / f"{alias}.json")
    output = attempt_dir / "selection.json"
    schema_path = attempt_dir / "selection-output-schema.json"
    pm.atomic_json(schema_path, pm.mvg_selection_output_schema(incumbent_present=selection_incumbent_present))
    prompt_path = attempt_dir / "prompt.txt"
    prompt_path.write_text(selection_prompt, encoding="utf-8", newline="\n")
    if ctx["runner"] is not None:
        record["receipt"] = pm.run_isolated_model(
            ctx["runner"], workspace=attempt_dir, prompt_path=prompt_path,
            output_path=output, timeout_sec=ctx["timeout_sec"], output_schema=schema_path,
        )
    else:
        rc, stdout, command = ctx["run_llm_exec"](
            backend=ctx["llm_backend"], root=attempt_dir, prompt=selection_prompt,
            output_last_message=output, timeout_sec=ctx["timeout_sec"], codex_configs=[],
            output_schema=schema_path,
        )
        record.update(returncode=rc, command=command, stdout_tail=stdout[-2000:])
        if rc != 0:
            raise RuntimeError(f"MVG selection model failed: {stdout[-2000:]}")
    selection_result = pm.parse_model_json(output)
    selection_errors = pm.validate_mvg_selection(
        selection_result, candidate_labels=set(pm.MVG_CANDIDATE_LABELS),
        incumbent_present=selection_incumbent_present, alias_mapping=aliases,
        viable_labels=viable_selection_labels,
    )
    if selection_errors:
        raise ValueError("MVG selection output invalid: " + ";".join(selection_errors))
    record.update(status="completed", output_sha256=pm.file_sha(output))
    selection_receipt = {
        "schema_version": "newrouge.mvg-selection-execution-receipt.v1",
        "attempt": attempt, "backend": ctx["llm_backend"],
        "analysis_identity_sha256": state["analysis_identity_sha256"],
        "selection_input_sha256": selection_input_sha256,
        "output_sha256": pm.file_sha(output), "runner_info": ctx["backend_info"],
        "runner_receipt": record.get("receipt"), "returncode": record.get("returncode"),
    }
    pm.atomic_json(attempt_dir / "selection-receipt.json", selection_receipt)
    receipt_errors = pm.validate_selection_execution_receipt(
        state, selection_result, selection_receipt,
        selection_input_sha256=selection_input_sha256,
        output_sha256=pm.file_sha(output), expected_attempt=attempt,
    )
    if receipt_errors:
        raise ValueError("MVG selection execution receipt invalid: " + ";".join(receipt_errors))
    return selection_result


def _run_selection_attempts(
    ctx: dict[str, Any],
    *,
    selection_dir: Path,
    selection_attempts: list[dict[str, Any]],
    selection_prompt: str,
    selection_input_identity: dict[str, Any],
    selection_input_sha256: str,
    selection_incumbent_present: bool,
    aliases: dict[str, str],
    viable_selection_labels: set[str],
) -> dict[str, Any]:
    run_path, state = ctx["run_path"], ctx["state"]
    selection_result = _recover_completed_selection(
        ctx, selection_dir=selection_dir, selection_attempts=selection_attempts,
        selection_input_sha256=selection_input_sha256,
        selection_incumbent_present=selection_incumbent_present,
        aliases=aliases, viable_selection_labels=viable_selection_labels,
    )
    selection_errors: list[str] = []
    for attempt in range(len(selection_attempts) + 1, pm.MVG_SELECTION_ATTEMPT_LIMIT + 1):
        if selection_result is not None:
            break
        record: dict[str, Any] = {
            "attempt": attempt, "status": "running", "backend": ctx["llm_backend"],
            "runner_info": ctx["backend_info"],
            "selection_input_sha256": selection_input_sha256,
            "selection_input_identity": selection_input_identity,
        }
        selection_attempts.append(record)
        pm.atomic_json(run_path, state)
        try:
            selection_result = _execute_selection_attempt(
                ctx, attempt=attempt, selection_dir=selection_dir, selection_prompt=selection_prompt,
                selection_input_sha256=selection_input_sha256,
                selection_incumbent_present=selection_incumbent_present,
                aliases=aliases, viable_selection_labels=viable_selection_labels, record=record,
            )
            break
        except (OSError, RuntimeError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            selection_result = None
            selection_errors = [str(exc)]
            record.update(status="execution-failed", error=pm._compact_exception_message(exc), error_type=pm.classify_review_error(exc))
        finally:
            pm.atomic_json(run_path, state)
    if selection_result is None:
        state["phase"] = "selection-blocked"
        pm.atomic_json(run_path, state)
        raise ValueError("MVG comparative selection failed after bounded attempts: " + ";".join(selection_errors))
    return selection_result


def _publish_selected_winner(
    ctx: dict[str, Any],
    *,
    selection_result: dict[str, Any],
    selection_attempts: list[dict[str, Any]],
    aliases: dict[str, str],
    results: list[dict[str, Any]],
    valid_results: list[dict[str, Any]],
    incumbent_proposal: dict[str, Any] | None,
    incumbent_valid: bool,
    selection_incumbent_present: bool,
) -> dict[str, Any]:
    root, run_dir, run_path, state = ctx["root"], ctx["run_dir"], ctx["run_path"], ctx["state"]
    pm.atomic_json(run_dir / "selection-review.json", selection_result)
    selected_alias = selection_result.get("selected")
    if selected_alias in aliases:
        selected_label = aliases[selected_alias]
        selected_meta = state.get("candidate_admissions", {}).get(selected_label) or {}
        selected_root = run_dir / str(selected_meta.get("workspace")) if selected_meta.get("workspace") else ctx["workspace_base"] / selected_label
        selected_proposal = pm.load_json(selected_root / "proposal.json", {})
        selected_admission = state.get("candidate_admissions", {}).get(selected_label) or {}
    elif selected_alias == "D" and incumbent_proposal is not None and incumbent_valid:
        selected_label, selected_proposal = "incumbent", incumbent_proposal
        incumbent_root = run_dir / "incumbent-admission"
        incumbent_execution = pm._admission_execution_artifact(incumbent_root, "incumbent")
        incumbent_review = incumbent_root / "semantic-review.json"
        if incumbent_execution is None or not incumbent_review.is_file():
            raise ValueError("selected incumbent admission proof or execution receipt is missing")
        selected_admission = {
            "candidate": "incumbent", "lineage": "incumbent-r1", "status": "admitted",
            "workspace": incumbent_root.relative_to(run_dir).as_posix(),
            "proposal_sha256": pm.canonical_sha(selected_proposal),
            "review_path": incumbent_review.relative_to(root).as_posix(),
            "review_execution_path": incumbent_execution.relative_to(root).as_posix(),
            "proof_sha256": pm.file_sha(incumbent_review), "execution_sha256": pm.file_sha(incumbent_execution),
        }
        state.setdefault("candidate_admissions", {})["incumbent"] = selected_admission
    else:
        raise ValueError("MVG comparative selection returned no usable winner")
    pm.atomic_json(run_dir / "proposal.json", selected_proposal)
    if selected_admission.get("review_path") and selected_admission.get("review_execution_path"):
        proof_file = pm.repo_path(root, selected_admission["review_path"])
        execution_file = pm.repo_path(root, selected_admission["review_execution_path"])
        state["selected_admission_review"] = {
            "path": selected_admission["review_path"], "execution_path": selected_admission["review_execution_path"],
            "proposal_sha256": pm.canonical_sha(selected_proposal),
            "proof_sha256": pm.file_sha(proof_file) if proof_file.is_file() else None,
            "execution_sha256": pm.file_sha(execution_file) if execution_file.is_file() else None,
        }
    state.update(
        phase="generated", selection_status="selected", selected_candidate=selected_label,
        selection_alias=selected_alias, selection_path="selection-review.json",
        selection_schema=pm.MVG_SELECTION_SCHEMA, model_backend=ctx["llm_backend"],
        model_execution={
            "path": (run_dir / "model-execution.json").relative_to(root).as_posix(),
            "backend": ctx["llm_backend"], "candidate_count": len(valid_results),
            "attempt_count": sum(int(row["summary"].get("attempt_count", 0)) for row in results),
            "selection_attempt_count": len(selection_attempts),
            "incumbent_present": selection_incumbent_present, "incumbent_valid": incumbent_valid,
        },
    )
    pm.atomic_json(run_dir / "model-execution.json", {
        "schema_version": "newrouge.mvg-planning-model-execution.v1",
        "backend": ctx["llm_backend"], "candidate_attempts": state["candidate_attempts"],
        "selection_attempts": selection_attempts, "selected_alias": selected_alias,
        "selected_candidate": selected_label,
        "incumbent_present": selection_incumbent_present, "incumbent_valid": incumbent_valid,
    })
    pm.atomic_json(run_path, state)
    return {
        "run_id": ctx["run_id"], "proposal_sha256": pm.file_sha(run_dir / "proposal.json"),
        "selected": selected_label, "selection_alias": selected_alias,
        "candidate_count": len(valid_results), "attempt_count": state["model_execution"]["attempt_count"],
    }


def _prepare_generate_context(
    root: Path,
    *,
    run_id: str,
    timeout_sec: int,
    llm_backend: str,
    segmented: bool,
    max_workers: int | None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    from _mvg_capability_selection import STRATEGY

    run_path, state = pm._load_run(root, run_id)
    pm._validate_input_freshness(root, run_path.parent, state)
    legacy_segmented_run = state.get("generation_strategy") == "independent-candidates-segmented"
    strategy = state.get("generation_strategy")
    incremental = strategy == STRATEGY
    if not incremental and max_workers is not None:
        raise ValueError("b_route_runtime_requires_explicit_3b")
    if strategy not in {None, STRATEGY, "independent-candidates-segmented",
                        "independent-candidates-capability-append", "independent-candidates-single"}:
        raise ValueError("MVG generation strategy is unsupported")
    if incremental and not segmented:
        raise ValueError("new MVG runs require Capability-local selection")
    if state.get("formal_ready") is not True:
        raise ValueError("formal MVG planning is blocked until the explicit Chapter 5 scope is ready")
    if llm_backend not in pm.SUPPORTED_LLM_BACKENDS:
        raise ValueError("MVG planning requires one of: " + ", ".join(sorted(pm.SUPPORTED_LLM_BACKENDS)))
    run_dir = run_path.parent
    if not incremental:
        reused = _reuse_selected_generation(root, run_dir, state, run_id)
        if reused is not None:
            return reused, None
    workspace_base = run_dir / "candidates"
    workspace_base.mkdir(parents=True, exist_ok=True)
    runner, backend_info, run_llm_exec = _resolve_generation_runner(llm_backend)
    prompt, strict_contract = _build_strict_contract_prompt(root, state)
    state["generation_strategy"] = (
        STRATEGY if incremental else (
            ("independent-candidates-segmented" if legacy_segmented_run else "independent-candidates-capability-append")
            if segmented else "independent-candidates-single"
        )
    )
    state.setdefault("candidate_attempts", {})
    state.setdefault("candidate_admissions", {})
    state.setdefault("admission_events", [])
    state["model_backend"] = llm_backend
    pm.atomic_json(run_path, state)
    ctx: dict[str, Any] = {
        "root": root, "run_dir": run_dir, "run_path": run_path, "run_id": run_id, "state": state,
        "workspace_base": workspace_base, "runner": runner, "backend_info": backend_info,
        "run_llm_exec": run_llm_exec, "llm_backend": llm_backend, "timeout_sec": timeout_sec,
        "segmented": segmented, "incremental": incremental, "legacy_segmented_run": legacy_segmented_run,
        "prompt": prompt, "strict_contract": strict_contract, "state_lock": threading.Lock(),
    }
    ctx["invoke_for"] = _make_invoke_for(ctx)
    return None, ctx


def _generate(
    root: Path,
    *,
    run_id: str,
    timeout_sec: int,
    llm_backend: str,
    segmented: bool = True,
    max_workers: int | None = None,
) -> dict[str, Any]:
    """Generate three isolated MVG proposals, then have an isolated reviewer select one."""
    reused, ctx = _prepare_generate_context(
        root, run_id=run_id, timeout_sec=timeout_sec,
        llm_backend=llm_backend, segmented=segmented, max_workers=max_workers,
    )
    if reused is not None or ctx is None:
        return reused or {}
    state, run_dir = ctx["state"], ctx["run_dir"]
    if ctx["incremental"]:
        from _mvg_capability_selection import generate_selected_capabilities
        return generate_selected_capabilities(
            root, run_dir, state, backend=llm_backend,
            invoke_factory=lambda budget_root, workspace, label: ctx["invoke_for"](
                budget_root, workspace, candidate_label=label,
                lineage=f"{label}-r{state['capability_selection'].get('generation', 1)}",
            ),
            selector_factory=lambda workspace: ctx["invoke_for"](workspace, workspace),
            worker_config={"runner": str(ctx["runner"]), "backend": llm_backend, "backend_info": ctx["backend_info"], "timeout_sec": timeout_sec},
            max_workers=max_workers,
        )
    if not segmented:
        return _run_legacy_single_generation(ctx)
    results, valid_results = _run_candidate_replacement_pool(ctx)
    pm._validate_input_freshness(root, run_dir, state)
    incumbent_present, incumbent_valid, incumbent_proposal = _evaluate_incumbent_for_selection(ctx)
    selection_incumbent_present = incumbent_present and incumbent_valid
    selection_dir, aliases, sel_identity, sel_sha = _stage_selection_candidates(
        ctx, selection_incumbent_present=selection_incumbent_present, incumbent_proposal=incumbent_proposal,
    )
    selection_prompt = pm.mvg_selection_prompt(
        incumbent_present=selection_incumbent_present,
        planning_scope=state.get("planning_scope") if isinstance(state.get("planning_scope"), dict) else None,
    )
    selection_attempts = state.setdefault("selection_attempts", [])
    viable_selection_labels = {
        aliases[alias] for alias, label in aliases.items() if label in {row["label"] for row in valid_results}
    }
    if incumbent_valid:
        viable_selection_labels.add("incumbent")
    selection_result = _run_selection_attempts(
        ctx, selection_dir=selection_dir, selection_attempts=selection_attempts,
        selection_prompt=selection_prompt, selection_input_identity=sel_identity,
        selection_input_sha256=sel_sha, selection_incumbent_present=selection_incumbent_present,
        aliases=aliases, viable_selection_labels=viable_selection_labels,
    )
    return _publish_selected_winner(
        ctx, selection_result=selection_result, selection_attempts=selection_attempts,
        aliases=aliases, results=results, valid_results=valid_results,
        incumbent_proposal=incumbent_proposal, incumbent_valid=incumbent_valid,
        selection_incumbent_present=selection_incumbent_present,
    )


EXPORTS = ("_generate",)
