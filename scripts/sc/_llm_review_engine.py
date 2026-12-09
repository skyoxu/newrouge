#!/usr/bin/env python3
"""
Engine for sc-llm-review.
"""

from __future__ import annotations

import argparse
import time
from typing import Any

from _acceptance_artifacts import build_acceptance_evidence
from _deterministic_review import DETERMINISTIC_AGENTS, build_deterministic_review
from _llm_review_acceptance import build_acceptance_semantic_context, read_text, strip_emoji, truncate
from _llm_review_cli import (
    apply_delivery_profile_defaults,
    apply_prompt_budget,
    build_parser,
    parse_agent_timeout_overrides,
    resolve_agents,
    summary_base,
    validate_args,
)
from _llm_review_exec import auto_resolve_commit_for_task, build_changed_paths, build_diff_context, run_codex_exec
from _llm_review_models import ReviewResult
from _llm_review_prompting import (
    agent_prompt,
    build_task_context,
    build_threat_model_context,
    derive_surface_focus,
    normalize_host_safe_needs_fix,
    parse_review_contract,
    parse_verdict,
    render_surface_focus_prompt,
    resolve_claude_agents_root,
    resolve_threat_model,
)
from _security_profile import build_security_profile_context, resolve_security_profile, security_profile_payload
from _taskmaster import resolve_triplet
from _util import ci_dir, repo_rel, repo_root, write_json, write_text

if __package__:
    from . import _llm_review_engine_prompts as _prompts
    from . import _llm_review_engine_deterministic as _deterministic
    from . import _llm_review_engine_entry as _entry
    from . import _llm_review_engine_prepare as _prepare
    from . import _llm_review_engine_summary as _summary
    from . import _llm_review_engine_review_agents as _review_agents
else:
    import _llm_review_engine_prompts as _prompts
    import _llm_review_engine_deterministic as _deterministic
    import _llm_review_engine_entry as _entry
    import _llm_review_engine_prepare as _prepare
    import _llm_review_engine_summary as _summary
    import _llm_review_engine_review_agents as _review_agents

import sys
from pathlib import Path
_PYTHON_ROOT = str(Path(__file__).resolve().parents[1] / "python")
if _PYTHON_ROOT not in sys.path:
    sys.path.insert(0, _PYTHON_ROOT)
from _plan_mvg_runtime import _LiveModuleProxy

_M = _LiveModuleProxy()
_M.bind(globals())


_REQUIRED_REVIEW_LENSES = ("Spec Compliance", "Edge Case", "Verification Gap")
_REVIEW_LENSES_PROMPT = """## Required Review Lenses
You are the single Chapter 6 model reviewer. Complete every applicable lens before declaring the review complete.

### Spec Compliance
Compare the changed behavior with the bound Requirement/Acceptance and authority constraints. Identify missing, partial, conflicting, or unsupported success claims.

### Edge Case
Inspect the changed surface plus relevant callers/state/contracts for missing/empty input, re-entry, partial failure, compatibility, state transitions, and real safety boundaries.

### Verification Gap
For each required behavior, identify the expected protection, the observed protection, the concrete executable verification, and why the protection would fail if the behavior regressed. Human-experience obligations require explicit human evidence and must remain pending when absent.

If required input for any lens is unavailable, state that limitation and return an incomplete review instead of an empty/OK result.

## Machine-readable completion contract
After the human-readable lens sections, emit exactly one block beginning with:
Review Contract JSON:

The next value must be one JSON object with:
- completion_status: completed | incomplete | failed
- lenses: one entry for each required lens with name, status (completed | incomplete | not-applicable), and non-empty notes
- findings: an array. Every finding must include finding_id, claim, severity (P0-P4), authority_refs, evidence, failure_scenario, expected_protection, observed_protection, required_action, verification, and disposition {action, rationale}
- uncertainty: an array of {kind, statement}, where kind is Question | Limitation | Declined to Judge

Use completion_status=completed only when every applicable lens had sufficient required input. P0/P1 findings cannot use disposition.action=defer.
"""


def _prompt_shape_for_agent(
    agent: str,
    *,
    delivery_profile: str | None = None,
    resolved_agents: list[str] | None = None,
    semantic_gate: str | None = None,
) -> dict[str, str]:
    # Required semantics are reviewer input, not a persona-specific privilege.
    # Compact mode may reduce prose but never removes Acceptance semantics.
    return _prompts._prompt_shape_for_agent(
        _M, agent, delivery_profile=delivery_profile, resolved_agents=resolved_agents, semantic_gate=semantic_gate,
    )


def _compose_prompt(*, blocks: list[str], diff_ctx: str, acceptance_semantic_ctx: str, diff_position: str) -> str:
    return _prompts._compose_prompt(
        _M, blocks=blocks, diff_ctx=diff_ctx, acceptance_semantic_ctx=acceptance_semantic_ctx, diff_position=diff_position,
    )


def _fit_prompt_context(
    *,
    blocks: list[str],
    diff_ctx: str,
    diff_ctx_summary: str | None,
    acceptance_semantic_ctx: str,
    diff_position: str,
    max_chars: int,
    allow_drop_acceptance_semantic: bool,
) -> tuple[str, dict[str, Any]]:
    return _prompts._fit_prompt_context(
        _M, blocks=blocks, diff_ctx=diff_ctx, diff_ctx_summary=diff_ctx_summary, acceptance_semantic_ctx=acceptance_semantic_ctx, diff_position=diff_position, max_chars=max_chars, allow_drop_acceptance_semantic=allow_drop_acceptance_semantic,
    )


def _review_result_is_clean(result: ReviewResult | dict[str, Any]) -> bool:
    return _deterministic._review_result_is_clean(_M, result)


def _build_agent_execution_plan(agents: list[str]) -> dict[str, Any]:
    return _deterministic._build_agent_execution_plan(_M, agents)


def _run_self_check(args: argparse.Namespace) -> int:
    return _deterministic._run_self_check(_M, args)


def _run_dry_plan(args: argparse.Namespace) -> int:
    return _deterministic._run_dry_plan(_M, args)


def main() -> int:
    return _entry.main(_M)
