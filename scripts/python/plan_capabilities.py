#!/usr/bin/env python3
"""Post-Chapter-5 Capability planning with three isolated candidates and independent review."""

from __future__ import annotations

import argparse
import functools
import json
import os
from pathlib import Path
from typing import Any

from _capability_alignment import (
    apply_alignment_override as _apply_alignment_override,
    build_alignment,
    normalize_alignment_override,
    slug,
    validate_alignment,
    validate_formal_projection,
)
from _capability_input_integrity import REPORT_NAME
from _mvg_capability_validation import (
    CANDIDATE_SCHEMA,
    REVIEW_SCHEMA,
    normalize_candidate_output,
    validate_candidate,
    validate_review_report,
)
from _plan_capabilities_align import (
    _selected_candidate as _align_selected_candidate,
    _validate_snapshot_freshness as _align_validate_snapshot_freshness,
    align_with_llm_impl,
    preview_alignment_impl,
)
from _plan_capabilities_apply import apply_impl
from _plan_capabilities_budget import (
    _attempt_request_allowance as _budget_attempt_request_allowance,
    _begin_attempt as _budget_begin_attempt,
    _estimated_requests,
    _finish_attempt as _budget_finish_attempt,
    _record_runner_activity as _budget_record_runner_activity,
    _recover_interrupted_attempts as _budget_recover_interrupted_attempts,
    _remaining_attempt_budget as _budget_remaining_attempt_budget,
    _runner_request_count as _budget_runner_request_count,
)
from _plan_capabilities_cli import (
    _resolve_cli_runner,
    build_base_parser,
    dispatch_legacy_command,
)
from _plan_capabilities_corrections import (
    _anonymous_candidates,
    _decode_json_pointer,
    _read_valid_review as _corr_read_valid_review,
    _validate_correction_path,
    apply_review_corrections as _corr_apply_review_corrections,
    normalize_candidate_for_validation as _corr_normalize_candidate_for_validation,
)
from _plan_capabilities_generate import generate_impl
from _plan_capabilities_prepare import (
    _build_incumbent_candidate as _prep_build_incumbent_candidate,
    _prepare_incumbent as _prep_prepare_incumbent,
    _readiness_summary as _prep_readiness_summary,
    prepare_impl,
)
from _plan_capabilities_projection import (
    _formal_payload as _proj_formal_payload,
    _rebind_readiness as _proj_rebind_readiness,
    _task_capability_refs,
)
from _plan_capabilities_prompts import (
    ALIGNMENT_PROMPT,
    CANDIDATE_PROMPT,
    REVIEW_PROMPT,
    REVIEW_PROMPT_WITH_INCUMBENT,
    _candidate_retry_coverage_details,
    _review_prompt as _prompts_review_prompt,
    candidate_output_schema as _prompts_candidate_output_schema,
)
from _plan_capabilities_review import review_impl
from _plan_capabilities_state import (
    DEFAULT_RUN_ROOT,
    FORMAL_CAPABILITIES,
    FORMAL_EDGES,
    FORMAL_MANIFEST,
    FORMAL_SELECTION,
    RUN_SCHEMA,
    TASK_VIEWS,
    _budget,
    _candidate_record,
    _candidate_retry_mode,
    _classify_runner_error,
    _copy_analysis,
    _latest_candidate_attempt_path,
    _load_run as _state_load_run,
    _manifest_artifact_sha as _state_manifest_artifact_sha,
    _preflight_model_input as _state_preflight_model_input,
    _repository_identity as _state_repository_identity,
    _run_dir as _state_run_dir,
    _valid_candidate_reusable as _state_valid_candidate_reusable,
    now,
)
from _planning_skill_common import (
    atomic_json,
    build_blinded_analysis_bundle,
    canonical_sha,
    file_sha,
    inspect_isolated_runner,
    load_json,
    normalized_file_sha,
    parse_model_json,
    relative,
    repo_path,
    run_isolated_model,
    text_sha,
)


class _LiveModuleProxy:
    def __init__(self, namespace: dict[str, Any]) -> None:
        self._ns = namespace

    def __getattr__(self, name: str) -> Any:
        return self._ns[name]


def _bind_proxy(cap: _LiveModuleProxy, fn: Any) -> Any:
    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        return fn(cap, *args, **kwargs)

    return wrapper


_CAP_PROXY = _LiveModuleProxy(globals())

_PROXY_BOUND: dict[str, Any] = {
    "_manifest_artifact_sha": _state_manifest_artifact_sha,
    "_run_dir": _state_run_dir,
    "_load_run": _state_load_run,
    "_repository_identity": _state_repository_identity,
    "_valid_candidate_reusable": _state_valid_candidate_reusable,
    "_preflight_model_input": _state_preflight_model_input,
    "_attempt_request_allowance": _budget_attempt_request_allowance,
    "_remaining_attempt_budget": _budget_remaining_attempt_budget,
    "_record_runner_activity": _budget_record_runner_activity,
    "_begin_attempt": _budget_begin_attempt,
    "_finish_attempt": _budget_finish_attempt,
    "_runner_request_count": _budget_runner_request_count,
    "_recover_interrupted_attempts": _budget_recover_interrupted_attempts,
    "candidate_output_schema": _prompts_candidate_output_schema,
    "_review_prompt": _prompts_review_prompt,
    "_readiness_summary": _prep_readiness_summary,
    "_build_incumbent_candidate": _prep_build_incumbent_candidate,
    "_prepare_incumbent": _prep_prepare_incumbent,
    "normalize_candidate_for_validation": _corr_normalize_candidate_for_validation,
    "apply_review_corrections": _corr_apply_review_corrections,
    "_read_valid_review": _corr_read_valid_review,
    "_selected_candidate": _align_selected_candidate,
    "_validate_snapshot_freshness": _align_validate_snapshot_freshness,
    "_formal_payload": _proj_formal_payload,
    "_rebind_readiness": _proj_rebind_readiness,
}
globals().update({name: _bind_proxy(_CAP_PROXY, fn) for name, fn in _PROXY_BOUND.items()})


def prepare(
    root: Path,
    *,
    run_id: str,
    task_ids: list[str],
    allow_unready: bool,
    source_manifest: Path,
    ledger: Path,
    semantics: Path,
    model_batch_char_budget: int,
    candidate_retry_limit: int,
    review_retry_limit: int,
    candidate_budget_sec: int,
    synthesis_budget_sec: int = 1200,
    total_budget_sec: int,
    request_limit: int,
) -> dict[str, Any]:
    return prepare_impl(
        _CAP_PROXY,
        root,
        run_id=run_id,
        task_ids=task_ids,
        allow_unready=allow_unready,
        source_manifest=source_manifest,
        ledger=ledger,
        semantics=semantics,
        model_batch_char_budget=model_batch_char_budget,
        candidate_retry_limit=candidate_retry_limit,
        review_retry_limit=review_retry_limit,
        candidate_budget_sec=candidate_budget_sec,
        synthesis_budget_sec=synthesis_budget_sec,
        total_budget_sec=total_budget_sec,
        request_limit=request_limit,
    )


def generate(root: Path, *, run_id: str, runner: Path, timeout_sec: int) -> dict[str, Any]:
    return generate_impl(_CAP_PROXY, root, run_id=run_id, runner=runner, timeout_sec=timeout_sec)


def review(root: Path, *, run_id: str, runner: Path, timeout_sec: int) -> dict[str, Any]:
    return review_impl(_CAP_PROXY, root, run_id=run_id, runner=runner, timeout_sec=timeout_sec)


def preview_alignment(root: Path, *, run_id: str) -> dict[str, Any]:
    return preview_alignment_impl(_CAP_PROXY, root, run_id=run_id)


def align_with_llm(root: Path, *, run_id: str, runner: Path, timeout_sec: int) -> dict[str, Any]:
    return align_with_llm_impl(_CAP_PROXY, root, run_id=run_id, runner=runner, timeout_sec=timeout_sec)


def apply(root: Path, *, run_id: str, alignment_override: Path | None, confirm: bool) -> dict[str, Any]:
    if not confirm:
        raise ValueError("Capability apply requires --confirm")
    pol_path = Path(root) / "docs/planning/b-route/policy.v1.json"
    if pol_path.is_file():
        from _b_route_codec import strict_json_loads
        pol_doc = strict_json_loads(pol_path.read_bytes())
        if isinstance(pol_doc, dict) and (pol_doc.get("switch_boundary") or {}).get("a_write_allowed") is False:
            raise ValueError("Legacy A planning writes are revoked by policy.v1.json (a_write_allowed=false)")
    from _b_route_operation_scope import scope_guard
    owner = {
        "kind": "capabilities",
        "run_id": run_id,
        "journal_path": "logs/ci/capability-planning/" + run_id + "/apply-journal.json",
    }
    with scope_guard(root, (), prepare_under_lease=lambda: None, legacy_owner=owner):
        return _apply_impl(root, run_id=run_id, alignment_override=alignment_override)


def _apply_impl(root: Path, *, run_id: str, alignment_override: Path | None) -> dict[str, Any]:
    return apply_impl(_CAP_PROXY, root, run_id=run_id, alignment_override=alignment_override)


def build_parser() -> argparse.ArgumentParser:
    default_runner = str(Path(__file__).resolve().with_name("codex_isolated_model_runner.py"))
    parser, sub = build_base_parser(description=__doc__, default_runner=default_runner)
    for runtime_name in ("generate", "review", "status", "verify-selection"):
        runtime_parser = sub.choices[runtime_name]
        runtime_parser.add_argument("--input-stage", choices=("legacy", "3b"), default="legacy")
        runtime_parser.add_argument("--prepared-ref")
        runtime_parser.add_argument("--planning-profile")
    for sub_parser in sub.choices.values():
        sub_parser.add_argument(
            "--allow-paid-api",
            action="store_true",
            default=argparse.SUPPRESS,
            help="explicitly authorize opt-in paid API backends (openai-api, gemini-api)",
        )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if bool(getattr(args, "allow_paid_api", False)) or (
        str(os.environ.get("NEWROGUE_ALLOW_PAID_API") or os.environ.get("SC_ALLOW_PAID_API") or "")
        .strip()
        .lower()
        in {"1", "true", "yes"}
    ):
        os.environ["NEWROGUE_ALLOW_PAID_API"] = "1"
    root = Path(args.repo_root).absolute()
    try:
        max_workers = getattr(args, "max_workers", None)
        if max_workers is not None:
            from _mvg_capability_selection import resolve_3b_max_workers
            resolve_3b_max_workers(max_workers)
        if hasattr(args, "runner"):
            args.runner = _resolve_cli_runner(
                args.runner,
                root,
                input_stage=str(getattr(args, "input_stage", "legacy") or "legacy"),
            )
        from _b_route_planning_runtime import cli_stage
        runtime_result = cli_stage(args, planner="capabilities")
        if runtime_result is not None:
            print(json.dumps(runtime_result, ensure_ascii=False, indent=2))
            return 0
        if args.command == "validate-candidate":
            from _b_route_candidate import from_cli
            stage_result = from_cli(args, planner="capabilities")
            if stage_result is not None:
                print(json.dumps(stage_result, ensure_ascii=False, indent=2))
                return stage_result["exit_code"]
        if args.command == "prepare":
            from _b_route_3b_segmented_input import prepare_from_cli
            stage_result = prepare_from_cli(root, args, planner="capabilities")
            if stage_result is not None:
                print(json.dumps(stage_result, ensure_ascii=False, indent=2))
                return stage_result["exit_code"]
        result = dispatch_legacy_command(_CAP_PROXY, root, args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "blocked", "reason": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
