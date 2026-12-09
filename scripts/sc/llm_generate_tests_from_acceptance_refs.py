#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate missing tests from acceptance refs and verify them."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

def _bootstrap_imports() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))

_bootstrap_imports()

import _b_route_chapter6_gate as _ch6_gate  # noqa: E402
import _acceptance_testgen_flow as _flow_helpers  # noqa: E402
import _acceptance_testgen_llm as _llm_helpers  # noqa: E402
import _acceptance_testgen_quality as _quality_helpers  # noqa: E402
import _acceptance_testgen_red as _red_helpers  # noqa: E402
import _acceptance_testgen_refs as _refs_helpers  # noqa: E402
from _acceptance_verification_surface import collect_acceptance_verification  # noqa: E402
from _llm_backend import KNOWN_LLM_BACKENDS, resolve_llm_backend, run_llm_exec  # noqa: E402
from _taskmaster import resolve_triplet  # noqa: E402
from _util import ci_dir, repo_root, run_cmd, write_json, write_text  # noqa: E402

if __package__:
    from . import _llm_generate_tests_from_acceptance_refs_inputs as _inputs
    from . import _llm_generate_tests_from_acceptance_refs_generation as _generation
    from . import _llm_generate_tests_from_acceptance_refs_red_contract as _red_contract
    from . import _llm_generate_tests_from_acceptance_refs_entry as _entry
    from . import _llm_generate_tests_from_acceptance_refs_verification as _verification
else:
    import _llm_generate_tests_from_acceptance_refs_inputs as _inputs
    import _llm_generate_tests_from_acceptance_refs_generation as _generation
    import _llm_generate_tests_from_acceptance_refs_red_contract as _red_contract
    import _llm_generate_tests_from_acceptance_refs_entry as _entry
    import _llm_generate_tests_from_acceptance_refs_verification as _verification
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())
@dataclass(frozen=True)
class GenResult:
    ref: str
    status: str
    rc: int | None = None
    prompt_path: str | None = None
    trace_path: str | None = None
    output_path: str | None = None
    error: str | None = None
def _read_text(path: Path) -> str:
    return _inputs._read_text(_M, path)


def _truncate(text: str, *, max_chars: int) -> str:
    return _inputs._truncate(_M, text, max_chars=max_chars)
def _extract_testing_framework_excerpt() -> str:
    return _inputs._extract_testing_framework_excerpt(_M)


def _extract_acceptance_refs_with_anchors(*, acceptance, task_id: str):
    return _inputs._extract_acceptance_refs_with_anchors(_M, acceptance=acceptance, task_id=task_id)


def _run_codex_exec(*, backend: str = "codex-cli", prompt: str, out_last_message: Path, timeout_sec: int) -> tuple[int, str, list[str]]:
    return _inputs._run_codex_exec(
        _M, backend=backend, prompt=prompt, out_last_message=out_last_message, timeout_sec=timeout_sec,
    )


def _extract_json_object(text: str):
    return _inputs._extract_json_object(_M, text)


def _artifact_token_for_ref(ref: str) -> str:
    return _inputs._artifact_token_for_ref(_M, ref)


def _validate_anchor_binding(*, ref: str, content: str, required_anchors: list[str]):
    return _inputs._validate_anchor_binding(_M, ref=ref, content=content, required_anchors=required_anchors)


def _validate_generated_test_content(*, ref: str, content: str):
    return _inputs._validate_generated_test_content(_M, ref=ref, content=content)


def _evaluate_red_verification(*, out_dir: Path, verify_mode: str, test_step, verify_log_text: str, expected_test_refs: list[str]):
    return _inputs._evaluate_red_verification(
        _M, out_dir=out_dir, verify_mode=verify_mode, test_step=test_step, verify_log_text=verify_log_text, expected_test_refs=expected_test_refs,
    )


def _load_optional_prd_excerpt(*, include_prd_context: bool, prd_context_path: str) -> str:
    return _inputs._load_optional_prd_excerpt(
        _M, include_prd_context=include_prd_context, prd_context_path=prd_context_path,
    )


def _prompt_for_ref(
    *,
    task_id: str,
    title: str,
    ref: str,
    acceptance_texts: list[str],
    required_anchors: list[str],
    intent: str,
    task_context_markdown: str,
) -> str:
    return _inputs._prompt_for_ref(
        _M, task_id=task_id, title=title, ref=ref, acceptance_texts=acceptance_texts, required_anchors=required_anchors, intent=intent, task_context_markdown=task_context_markdown,
    )


def _is_allowed_test_path(path_text: str) -> bool:
    return _inputs._is_allowed_test_path(_M, path_text)


def _select_primary_ref_prompt(*, task_id: str, title: str, candidates, context_excerpt: str) -> str:
    return _inputs._select_primary_ref_prompt(
        _M, task_id=task_id, title=title, candidates=candidates, context_excerpt=context_excerpt,
    )


def _select_primary_ref_with_llm(*, task_id: str, title: str, by_ref, context_excerpt: str, timeout_sec: int, out_dir: Path, llm_backend: str = "codex-cli"):
    return _inputs._select_primary_ref_with_llm(
        _M, task_id=task_id, title=title, by_ref=by_ref, context_excerpt=context_excerpt, timeout_sec=timeout_sec, out_dir=out_dir, llm_backend=llm_backend,
    )


def _revalidate_b_route_boundary(task_id: str, *, step_name: str, expected_digest: str | None = None) -> None:
    return _inputs._revalidate_b_route_boundary(
        _M, task_id, step_name=step_name, expected_digest=expected_digest,
    )


def _generate_missing_files(*, refs: list[str], by_ref, task_id: str, title: str, args, task_context_md: str, out_dir: Path, expected_digest: str | None = None):
    return _generation._generate_missing_files(
        _M, refs=refs, by_ref=by_ref, task_id=task_id, title=title, args=args, task_context_md=task_context_md, out_dir=out_dir, expected_digest=expected_digest,
    )


def _red_requirement_state(triplet, *, task_id: str) -> dict[str, object]:
    return _red_contract._red_requirement_state(_M, triplet, task_id=task_id)



def main() -> int:
    return _entry.main(_M)


if __name__ == "__main__":
    raise SystemExit(main())
