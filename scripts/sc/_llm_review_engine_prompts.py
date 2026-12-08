"""Build agent prompt shape and context under the original budget."""

from __future__ import annotations

from typing import Any


def _prompt_shape_for_agent(
    m,
    agent: str,
    *,
    delivery_profile: str | None,
    resolved_agents: list[str] | None,
    semantic_gate: str | None,
) -> dict[str, str]:
    return {
        "task_context_mode": "compact",
        "acceptance_semantic_profile": "compact",
        "diff_position": "before_acceptance_semantic",
    }


def _compose_prompt(m, *, blocks: list[str], diff_ctx: str, acceptance_semantic_ctx: str, diff_position: str) -> str:
    rendered = [*blocks]
    if diff_position == "before_acceptance_semantic":
        rendered.append(diff_ctx)
    if acceptance_semantic_ctx:
        rendered.append(acceptance_semantic_ctx)
    if diff_position != "before_acceptance_semantic":
        rendered.append(diff_ctx)
    return "\n\n".join([b for b in rendered if str(b or "").strip()]).strip() + "\n"


def _fit_prompt_context(
    m,
    *,
    blocks: list[str],
    diff_ctx: str,
    diff_ctx_summary: str | None,
    acceptance_semantic_ctx: str,
    diff_position: str,
    max_chars: int,
    allow_drop_acceptance_semantic: bool,
) -> tuple[str, dict[str, Any]]:
    prompt = m._compose_prompt(
        blocks=blocks,
        diff_ctx=diff_ctx,
        acceptance_semantic_ctx=acceptance_semantic_ctx,
        diff_position=diff_position,
    )
    meta: dict[str, Any] = {
        "diff_mode_used": "full",
        "acceptance_semantic_included": bool(acceptance_semantic_ctx),
        "fallbacks_applied": [],
        "pre_budget_chars": len(prompt),
    }
    if len(prompt) <= max_chars:
        return prompt, meta

    if diff_ctx_summary and diff_ctx_summary != diff_ctx:
        summary_prompt = m._compose_prompt(
            blocks=blocks,
            diff_ctx=diff_ctx_summary,
            acceptance_semantic_ctx=acceptance_semantic_ctx,
            diff_position=diff_position,
        )
        if len(summary_prompt) < len(prompt):
            prompt = summary_prompt
            meta["diff_mode_used"] = "summary"
            meta["fallbacks_applied"].append("summary_diff")
            meta["pre_budget_chars"] = len(prompt)

    if len(prompt) > max_chars and allow_drop_acceptance_semantic and acceptance_semantic_ctx:
        reduced_prompt = m._compose_prompt(
            blocks=blocks,
            diff_ctx=diff_ctx_summary if meta["diff_mode_used"] == "summary" and diff_ctx_summary else diff_ctx,
            acceptance_semantic_ctx="",
            diff_position=diff_position,
        )
        if len(reduced_prompt) < len(prompt):
            prompt = reduced_prompt
            meta["acceptance_semantic_included"] = False
            meta["fallbacks_applied"].append("drop_acceptance_semantic")
            meta["pre_budget_chars"] = len(prompt)

    return prompt, meta
