#!/usr/bin/env python3
"""
Fast, bounded workflow to clear llm_review "Needs Fix" with stop-loss.

Windows usage example:
  py -3 scripts/sc/llm_review_needs_fix_fast.py --task-id 1
"""

from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any


def _bootstrap_imports() -> None:
    for candidate in (
        Path(__file__).resolve().parent,
        Path(__file__).resolve().parents[1] / "python",
    ):
        text = str(candidate)
        if text not in sys.path:
            sys.path.insert(0, text)


_bootstrap_imports()

from _change_scope import classify_change_scope_between_snapshots  # noqa: E402
from _delivery_profile import (  # noqa: E402
    default_security_profile_for_delivery,
    known_delivery_profiles,
    profile_needs_fix_fast_defaults,
    resolve_delivery_profile,
)
from _deterministic_review import DETERMINISTIC_AGENTS  # noqa: E402
from _llm_backend import KNOWN_LLM_BACKENDS, resolve_llm_backend  # noqa: E402
from _llm_review_cli import resolve_agents as resolve_llm_review_agents  # noqa: E402
from _needs_fix_budget import bind_budget_helpers  # noqa: E402
from _needs_fix_inspect import bind_inspect_helpers  # noqa: E402
from _needs_fix_outcomes import bind_outcome_helpers  # noqa: E402
from _needs_fix_plan import bind_plan_helpers  # noqa: E402
from _needs_fix_preflight import bind_preflight_helpers  # noqa: E402
from _needs_fix_reuse import bind_reuse_helpers  # noqa: E402
from _needs_fix_rounds import bind_round_helpers  # noqa: E402
from _risk_profile_floor import derive_delivery_profile_floor  # noqa: E402
from _util import ci_dir, repo_root, run_cmd, split_csv, write_json, write_text  # noqa: E402

OUT_RE = re.compile(r"\bout=([^\r\n]+)")
DELIVERY_PROFILE_CHOICES = tuple(sorted(known_delivery_profiles()))
FAST_SHIP_SMALL_DIFF_MAX_CHANGED_PATHS = 4
REVIEWER_ANCHOR_PREFIXES = (
    ".taskmaster/tasks/",
    "docs/architecture/overlays/",
    "docs/adr/",
    "game.core/",
    "game.godot/",
    "game.core.tests/",
    "tests.godot/",
    "scripts/sc/templates/llm_review/",
)
REVIEWER_ANCHOR_EXACT = {
    "workflow.md",
    "workflow.example.md",
    "scripts/sc/llm_review_needs_fix_fast.py",
    "scripts/sc/run_review_pipeline.py",
}
_STRICT_RAW_TASK_ID_RE = re.compile(r"^[1-9][0-9]*(\.[1-9][0-9]*)?$", re.ASCII)


class _LiveModuleProxy:
    def __init__(self, namespace: dict[str, Any]) -> None:
        self._ns = namespace

    def __getattr__(self, name: str) -> Any:
        return self._ns[name]


_NF_PROXY = _LiveModuleProxy(globals())
globals().update(bind_inspect_helpers(_NF_PROXY))
globals().update(bind_reuse_helpers(_NF_PROXY))
globals().update(bind_plan_helpers(_NF_PROXY))
globals().update(bind_budget_helpers(_NF_PROXY))
globals().update(bind_outcome_helpers(_NF_PROXY))
globals().update(bind_preflight_helpers(_NF_PROXY))
globals().update(bind_round_helpers(_NF_PROXY))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Fast stop-loss workflow for llm_review Needs Fix.")
    ap.add_argument("--task-id", required=True, help="Task id (for task-scoped runs).")
    ap.add_argument("--delivery-profile", default=None, choices=DELIVERY_PROFILE_CHOICES, help="Delivery profile (default: env DELIVERY_PROFILE or fast-ship).")
    ap.add_argument("--security-profile", default=None, help="Security profile (default follows delivery profile).")
    ap.add_argument(
        "--fix-through",
        default="P1",
        choices=["P1", "P2", "P3"],
        help="Active must-fix severity threshold; findings at or above it cannot be parked as residual debt.",
    )
    ap.add_argument("--agents", default=None, help="Comma-separated llm_review agents. Default follows delivery profile.")
    ap.add_argument("--review-template", default="scripts/sc/templates/llm_review/bmad-godot-review-template.txt")
    ap.add_argument("--base", default="origin/main", help="Git base for diff-mode full.")
    ap.add_argument("--diff-mode", default=None, help="llm_review diff mode (full/summary/none). Default follows delivery profile.")
    ap.add_argument(
        "--llm-backend",
        default=None,
        choices=KNOWN_LLM_BACKENDS,
        help="llm_review backend transport. Default: env SC_LLM_BACKEND or codex-cli.",
    )
    ap.add_argument("--max-rounds", type=int, default=None, help="Maximum llm_review rounds (>=1). Default follows delivery profile.")
    rerun_group = ap.add_mutually_exclusive_group()
    rerun_group.add_argument(
        "--rerun-failing-only",
        dest="rerun_failing_only",
        action="store_true",
        help="From round 2, rerun only agents that were Needs Fix in previous round.",
    )
    rerun_group.add_argument(
        "--no-rerun-failing-only",
        dest="rerun_failing_only",
        action="store_false",
        help="Always rerun the full reviewer set across rounds.",
    )
    ap.set_defaults(rerun_failing_only=None)
    ap.add_argument("--time-budget-min", type=int, default=None, help="Hard time budget in minutes. Default follows delivery profile.")
    ap.add_argument("--llm-timeout-sec", type=int, default=None, help="llm_review --timeout-sec. Default follows delivery profile.")
    ap.add_argument("--agent-timeout-sec", type=int, default=None, help="llm_review --agent-timeout-sec. Default follows delivery profile.")
    ap.add_argument("--step-timeout-sec", type=int, default=None, help="Outer timeout for each subprocess step. Default follows delivery profile.")
    ap.add_argument("--min-llm-budget-min", type=int, default=None, help="Fail fast when remaining budget is below this floor before a new LLM round. Default follows delivery profile.")
    ap.add_argument("--final-pass", action="store_true", help="Force full deterministic closure and complete applicable lenses/surfaces with the single model reviewer; disable narrow reuse shortcuts.")
    ap.add_argument("--skip-sc-test", action="store_true", help="Skip sc-test in deterministic pipeline stage.")
    ap.add_argument("--python", default="py", help="Python launcher command (Windows default: py).")
    return ap


def _collect_explicit_flags(parsed_args: argparse.Namespace) -> dict[str, bool]:
    return {
        "security_profile": bool(str(getattr(parsed_args, "security_profile", "") or "").strip()),
        "agents": bool(str(getattr(parsed_args, "agents", "") or "").strip()),
        "diff_mode": bool(str(getattr(parsed_args, "diff_mode", "") or "").strip()),
        "max_rounds": getattr(parsed_args, "max_rounds", None) is not None,
        "rerun_failing_only": getattr(parsed_args, "rerun_failing_only", None) is not None,
        "time_budget_min": getattr(parsed_args, "time_budget_min", None) is not None,
        "llm_timeout_sec": getattr(parsed_args, "llm_timeout_sec", None) is not None,
        "agent_timeout_sec": getattr(parsed_args, "agent_timeout_sec", None) is not None,
        "step_timeout_sec": getattr(parsed_args, "step_timeout_sec", None) is not None,
        "min_llm_budget_min": getattr(parsed_args, "min_llm_budget_min", None) is not None,
    }


def _resolve_prior_pipeline_run_dir(root: Path, task_id: str, ch6_recovery: Any) -> Path | None:
    ci_root = root / "logs" / "ci"
    if ci_root.is_dir():
        candidates = sorted(
            (p for p in ci_root.glob(f"*/sc-review-pipeline-task-{task_id}/latest.json") if p.is_file()),
            key=lambda p: p.stat().st_mtime_ns,
            reverse=True,
        )
        for latest_path in candidates:
            try:
                latest_doc = json.loads(latest_path.read_text(encoding="utf-8"))
            except (OSError, ValueError, json.JSONDecodeError):
                continue
            raw_out = str(latest_doc.get("latest_out_dir") or "").strip() if isinstance(latest_doc, dict) else ""
            if raw_out:
                cand = Path(raw_out)
                resolved = cand.resolve() if cand.is_absolute() else (root / cand).resolve()
                if resolved.is_dir():
                    return resolved
    durable = ch6_recovery.scan_durable_recovery_signals(root, task_id)
    latest_durable = str(durable.get("latest_durable_run_dir") or "").strip()
    if latest_durable:
        cand = Path(latest_durable)
        resolved = cand.resolve() if cand.is_absolute() else (root / cand).resolve()
        if resolved.is_dir():
            return resolved
    return None


def _enforce_b_route_entry_gates(
    *,
    args: argparse.Namespace,
    raw_tid: str,
    ch6_gate: Any,
    ch6_recovery: Any,
) -> tuple[int | None, Path | None, bool]:
    gate_res = ch6_gate.enforce_internal_script_gate(
        repo_root(),
        raw_tid,
        consumer="llm_review_needs_fix_fast",
    )
    if not gate_res.get("ok"):
        print(ch6_gate.format_gate_block_message("sc-needs-fix-fast", gate_res))
        return 2, None, False
    prior_run_dir = _resolve_prior_pipeline_run_dir(repo_root(), raw_tid, ch6_recovery)
    rec_res = ch6_recovery.evaluate_chapter6_recovery(
        repo_root(),
        raw_tid,
        run_dir=prior_run_dir,
        operation="resume",
        recommendation_only=False,
        consumer="llm_review_needs_fix_fast",
        enforce_durable_stop_loss=True,
    )
    if not rec_res.get("legacy_a_passthrough") and not rec_res.get("ok"):
        print(ch6_recovery.format_recovery_block_message("sc-needs-fix-fast", rec_res))
        return 2, prior_run_dir, False
    b_route_active = not bool(gate_res.get("legacy_a_passthrough"))
    if b_route_active:
        import _b_route_defect_routing as _defect_routing

        defect_res = _defect_routing.evaluate_defect_routing(
            repo_root(),
            raw_tid,
            run_dir=prior_run_dir,
            recovery_result=rec_res,
            fix_through=str(args.fix_through or "P1"),
        )
        if not defect_res.get("local_repair_allowed"):
            print(
                "[sc-needs-fix-fast] BLOCKED by b-route-defect-routing: "
                f"reason_code={defect_res.get('reason_code')} "
                f"return_stage={defect_res.get('return_stage')} "
                f"reason={defect_res.get('reason')}"
            )
            return 2, prior_run_dir, b_route_active
    return None, prior_run_dir, b_route_active


def main() -> int:
    parsed_args = build_parser().parse_args()
    explicit_flags = _collect_explicit_flags(parsed_args)
    args = apply_delivery_profile_defaults(parsed_args)
    if args.max_rounds < 1:
        print("[needs-fix-fast] ERROR: --max-rounds must be >= 1")
        return 2

    import _b_route_chapter6_gate as _ch6_gate
    import _b_route_chapter6_recovery as _ch6_recovery

    raw_arg_tid = str(args.task_id)
    if _STRICT_RAW_TASK_ID_RE.fullmatch(raw_arg_tid) is None:
        print("[needs-fix-fast] ERROR: --task-id must be an ASCII positive integer.")
        return 2
    raw_tid = raw_arg_tid.split(".", 1)[0]
    gate_rc, prior_run_dir, b_route_active = _enforce_b_route_entry_gates(
        args=args, raw_tid=raw_tid, ch6_gate=_ch6_gate, ch6_recovery=_ch6_recovery
    )
    if gate_rc is not None:
        return gate_rc

    agents = resolve_configured_agents(args.agents)
    if not agents:
        print("[needs-fix-fast] ERROR: --agents resolved to empty list")
        return 2

    script_start = time.monotonic()
    out_dir = ci_dir(f"sc-needs-fix-fast-task-{args.task_id}")
    write_text(out_dir / "run_id.txt", uuid.uuid4().hex + "\n")
    rec_cm = (
        _ch6_recovery.guarded_chapter6_recovery(
            repo_root(), raw_tid, run_dir=prior_run_dir, out_dir=out_dir,
            operation="resume", consumer="llm_review_needs_fix_fast", enforce_durable_stop_loss=False,
        )
        if b_route_active
        else nullcontext(None)
    )
    try:
        with rec_cm as rec_handle:
            return _execute_needs_fix_fast_under_recovery(
                args=args, explicit_flags=explicit_flags, agents=agents,
                script_start=script_start, out_dir=out_dir,
                b_route_active=b_route_active, rec_handle=rec_handle,
            )
    except _ch6_recovery.Chapter6RecoveryBlockedError as exc:
        res = exc.recovery_result
        if isinstance(res.get("gate_result"), dict) and not res["gate_result"].get("ok"):
            print(_ch6_gate.format_gate_block_message("sc-needs-fix-fast", res["gate_result"]))
        print(_ch6_recovery.format_recovery_block_message("sc-needs-fix-fast", res))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
