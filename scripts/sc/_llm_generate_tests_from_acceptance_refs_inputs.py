"""Prepare existing acceptance references, prompts and the governed generation boundary."""

from __future__ import annotations

from pathlib import Path


def _read_text(m, path: Path) -> str:
    return m._refs_helpers.read_text(path)


def _truncate(m, text: str, *, max_chars: int) -> str:
    return m._refs_helpers.truncate(text, max_chars=max_chars)


def _extract_testing_framework_excerpt(m) -> str:
    return m._refs_helpers.extract_testing_framework_excerpt(repo_root_fn=m.repo_root, read_text_fn=m._read_text)


def _extract_acceptance_refs_with_anchors(m, *, acceptance, task_id: str):
    return m._refs_helpers.extract_acceptance_refs_with_anchors(acceptance=acceptance, task_id=task_id)


def _run_codex_exec(m, *, backend: str, prompt: str, out_last_message: Path, timeout_sec: int) -> tuple[int, str, list[str]]:
    return m.run_llm_exec(
        backend=backend,
        root=m.repo_root(),
        prompt=prompt,
        output_last_message=out_last_message,
        timeout_sec=timeout_sec,
    )


def _extract_json_object(m, text: str):
    return m._llm_helpers.extract_json_object(text)


def _artifact_token_for_ref(m, ref: str) -> str:
    return m._refs_helpers.artifact_token_for_ref(ref)


def _validate_anchor_binding(m, *, ref: str, content: str, required_anchors: list[str]):
    return m._refs_helpers.validate_anchor_binding(ref=ref, content=content, required_anchors=required_anchors)


def _validate_generated_test_content(m, *, ref: str, content: str):
    return m._quality_helpers.validate_generated_test_content(ref=ref, content=content)


def _evaluate_red_verification(m, *, out_dir: Path, verify_mode: str, test_step, verify_log_text: str, expected_test_refs: list[str]):
    return m._red_helpers.evaluate_red_verification(
        repo_root=m.repo_root(),
        out_dir=out_dir,
        verify_mode=verify_mode,
        test_step=test_step,
        verify_log_text=verify_log_text,
        expected_test_refs=expected_test_refs,
    )


def _load_optional_prd_excerpt(m, *, include_prd_context: bool, prd_context_path: str) -> str:
    return m._refs_helpers.load_optional_prd_excerpt(
        include_prd_context=include_prd_context,
        prd_context_path=prd_context_path,
        repo_root_fn=m.repo_root,
        read_text_fn=m._read_text,
        truncate_fn=lambda text: m._truncate(text, max_chars=8_000),
    )


def _prompt_for_ref(
    m,
    *,
    task_id: str,
    title: str,
    ref: str,
    acceptance_texts: list[str],
    required_anchors: list[str],
    intent: str,
    task_context_markdown: str,
) -> str:
    return m._llm_helpers.build_prompt_for_ref(
        task_id=task_id,
        title=title,
        ref=ref,
        acceptance_texts=acceptance_texts,
        required_anchors=required_anchors,
        intent=intent,
        task_context_markdown=task_context_markdown,
        testing_framework_excerpt=m._extract_testing_framework_excerpt(),
        truncate_fn=lambda text, limit: m._truncate(text, max_chars=limit),
    )


def _is_allowed_test_path(m, path_text: str) -> bool:
    return m._refs_helpers.is_allowed_test_path(path_text)


def _select_primary_ref_prompt(m, *, task_id: str, title: str, candidates, context_excerpt: str) -> str:
    return m._llm_helpers.build_select_primary_ref_prompt(
        task_id=task_id,
        title=title,
        candidates=candidates,
        context_excerpt=context_excerpt,
    )


def _select_primary_ref_with_llm(
    m,
    *,
    task_id: str,
    title: str,
    by_ref,
    context_excerpt: str,
    timeout_sec: int,
    out_dir: Path,
    llm_backend: str,
):
    return m._llm_helpers.select_primary_ref_with_llm(
        task_id=task_id,
        title=title,
        by_ref=by_ref,
        context_excerpt=context_excerpt,
        timeout_sec=timeout_sec,
        out_dir=out_dir,
        is_allowed_test_path_fn=m._is_allowed_test_path,
        build_prompt_fn=m._select_primary_ref_prompt,
        run_codex_exec_fn=lambda **kwargs: m._run_codex_exec(backend=str(llm_backend or "codex-cli"), **kwargs),
        read_text_fn=m._read_text,
        write_text_fn=m.write_text,
    )


def _revalidate_b_route_boundary(m, task_id: str, *, step_name: str, expected_digest: str | None) -> None:
    gate_res = m._ch6_gate.enforce_internal_script_gate(
        m.repo_root(),
        task_id,
        consumer=f"llm_generate_tests_from_acceptance_refs:{step_name}",
    )
    if not gate_res.get("ok"):
        raise m._ch6_gate.Chapter6GateBlockedError(gate_res)
    if expected_digest and gate_res.get("input_set_digest") and gate_res.get("input_set_digest") != expected_digest:
        drift_res = m._ch6_gate.evaluate_chapter6_gate(
            m.repo_root(),
            task_id,
            expected_input_set_digest=expected_digest,
            consumer=f"llm_generate_tests_from_acceptance_refs:{step_name}",
        )
        raise m._ch6_gate.Chapter6GateBlockedError(drift_res)
