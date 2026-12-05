#!/usr/bin/env python3
"""
sc-build tdd: TDD gatekeeper (non-generative).

This script does NOT synthesize business logic. It enforces a repeatable
red/green/refactor loop with logs under logs/ci/<date>/.

Usage (Windows):
  py -3 scripts/sc/build/tdd.py --stage green
  py -3 scripts/sc/build/tdd.py --stage red --generate-red-test
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _bootstrap_imports() -> None:
    for candidate in (
        Path(__file__).resolve().parent,
        Path(__file__).resolve().parents[1],
        Path(__file__).resolve().parents[2] / "python",
    ):
        text = str(candidate)
        if text not in sys.path:
            sys.path.insert(0, text)


_bootstrap_imports()

from _acceptance_testgen_red import evaluate_direct_dotnet_red  # noqa: E402
from _acceptance_verification_surface import collect_acceptance_verification  # noqa: E402
import _b_route_chapter6_gate as _ch6_gate  # noqa: E402
from _delivery_profile import (  # noqa: E402
    default_security_profile_for_delivery,
    known_delivery_profiles,
    profile_test_defaults,
    resolve_delivery_profile,
)
from _security_profile import resolve_security_profile  # noqa: E402
from _taskmaster import resolve_triplet  # noqa: E402
from _tdd_prereq import bind_prereq_helpers  # noqa: E402
from _tdd_runners import bind_runner_helpers  # noqa: E402
from _tdd_shared import (  # noqa: E402
    assert_no_new_contract_files,
    check_no_task_red_test_skeletons,
    snapshot_contract_files,
    write_coverage_hotspots,
)
from _tdd_stages import execute_green_stage, execute_red_stage, execute_refactor_stage  # noqa: E402
from _util import ci_dir, repo_root, run_cmd, today_str, write_json, write_text  # noqa: E402
from solution_target import resolve_test_solution_arg  # noqa: E402

DELIVERY_PROFILE_CHOICES = tuple(sorted(known_delivery_profiles()))
_STRICT_RAW_TASK_ID_RE = re.compile(r"^[1-9][0-9]*(\.[1-9][0-9]*)?$", re.ASCII)


class _LiveModuleProxy:
    def __init__(self, namespace: dict[str, Any]) -> None:
        self._ns = namespace

    def __getattr__(self, name: str) -> Any:
        return self._ns[name]


_TDD_PROXY = _LiveModuleProxy(globals())
globals().update(bind_prereq_helpers(_TDD_PROXY))
globals().update(bind_runner_helpers(_TDD_PROXY))


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _finalize_summary(summary: dict[str, Any], *, start_monotonic: float) -> dict[str, Any]:
    summary["finished_at"] = _utc_now_iso()
    summary["elapsed_sec"] = round(max(0.0, time.monotonic() - start_monotonic), 3)
    return summary


def resolve_tdd_runtime(
    *,
    delivery_profile: str | None,
    security_profile: str | None,
    no_coverage_gate: bool,
) -> dict[str, Any]:
    resolved_delivery_profile = resolve_delivery_profile(delivery_profile)
    resolved_security_profile = resolve_security_profile(
        security_profile or default_security_profile_for_delivery(resolved_delivery_profile)
    )
    test_defaults = profile_test_defaults(resolved_delivery_profile)
    return {
        "delivery_profile": resolved_delivery_profile,
        "security_profile": resolved_security_profile,
        "coverage_gate": bool(test_defaults.get("coverage_gate", True)) and not bool(no_coverage_gate),
        "coverage_lines_min": max(0, int(test_defaults.get("coverage_lines_min", 90) or 0)),
        "coverage_branches_min": max(0, int(test_defaults.get("coverage_branches_min", 85) or 0)),
    }


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="sc-build tdd gatekeeper")
    ap.add_argument("--stage", choices=["red", "green", "refactor"], default="green")
    ap.add_argument("--task-id", default=None, help="task id; defaults to first status=in-progress in tasks.json")
    ap.add_argument(
        "--solution",
        default="auto",
        help="test solution target; default auto prefers a solution that contains test projects",
    )
    ap.add_argument("--configuration", default="Debug")
    ap.add_argument(
        "--delivery-profile",
        default=None,
        choices=DELIVERY_PROFILE_CHOICES,
        help="Delivery profile (default: env DELIVERY_PROFILE or fast-ship).",
    )
    ap.add_argument(
        "--security-profile",
        default=None,
        choices=["strict", "host-safe"],
        help="Security profile override (default derives from delivery profile).",
    )
    ap.add_argument(
        "--green-scope",
        choices=["task", "all"],
        default="task",
        help="green stage test scope: task-scoped (default) or all tests",
    )
    ap.add_argument("--generate-red-test", action="store_true", help="create a failing test skeleton if missing")
    ap.add_argument("--no-coverage-gate", action="store_true", help="do not enforce default coverage thresholds")
    ap.add_argument(
        "--allow-contract-changes",
        action="store_true",
        help="allow creating new files under Game.Core/Contracts during this TDD stage",
    )
    return ap


def _check_b_route_tdd_gate(task_id: str, *, step_name: str, expected_digest: str | None = None) -> dict[str, Any]:
    gate_res = _ch6_gate.enforce_internal_script_gate(
        repo_root(),
        task_id,
        consumer=f"sc-build-tdd:{step_name}",
    )
    if not gate_res.get("ok"):
        raise _ch6_gate.Chapter6GateBlockedError(gate_res)
    if expected_digest and gate_res.get("input_set_digest") and gate_res.get("input_set_digest") != expected_digest:
        drift_res = _ch6_gate.evaluate_chapter6_gate(
            repo_root(),
            task_id,
            expected_input_set_digest=expected_digest,
            consumer=f"sc-build-tdd:{step_name}",
        )
        raise _ch6_gate.Chapter6GateBlockedError(drift_res)
    return gate_res


def _is_false_green_step(step: dict[str, Any] | None) -> bool:
    """Reject planned, empty, or skipped outcomes from claiming green/refactor pass."""
    if not isinstance(step, dict) or not step:
        return True
    status = str(step.get("status") or "").strip().lower()
    reason = str(step.get("reason") or "").strip().lower()
    return status in {"planned", "skipped", ""} or "planned" in reason


def _validate_entry_b_route_gate(task_id_arg: str | None) -> int | None:
    if task_id_arg is not None:
        raw_arg = str(task_id_arg)
        if _STRICT_RAW_TASK_ID_RE.fullmatch(raw_arg) is None:
            print("[sc-build-tdd] ERROR: --task-id must be an ASCII positive integer.")
            return 2
        try:
            _check_b_route_tdd_gate(raw_arg.split(".", 1)[0], step_name="entry")
        except _ch6_gate.Chapter6GateBlockedError as exc:
            print(_ch6_gate.format_gate_block_message("sc-build-tdd", exc.gate_result))
            return 2
        return None

    presence = _ch6_gate.detect_b_route_presence(repo_root(), None)
    if (
        presence.get("has_b_traces")
        or presence.get("capability_apply_pending")
        or presence.get("pending_journals")
        or presence.get("na_labels")
    ):
        print("[sc-build-tdd] BLOCKED by b-route-chapter6-gate: --task-id is required on B-route repositories.")
        return 2
    return None


def main() -> int:
    start_monotonic = time.monotonic()
    args = build_parser().parse_args()
    entry_rc = _validate_entry_b_route_gate(args.task_id)
    if entry_rc is not None:
        return entry_rc

    runtime = resolve_tdd_runtime(
        delivery_profile=args.delivery_profile,
        security_profile=args.security_profile,
        no_coverage_gate=bool(args.no_coverage_gate),
    )
    os.environ["DELIVERY_PROFILE"] = str(runtime["delivery_profile"])
    os.environ["SECURITY_PROFILE"] = str(runtime["security_profile"])
    out_dir = ci_dir("sc-build-tdd")
    before_contracts = snapshot_contract_files()

    summary: dict[str, Any] = {
        "cmd": "sc-build-tdd",
        "stage": args.stage,
        "delivery_profile": str(runtime["delivery_profile"]),
        "security_profile": str(runtime["security_profile"]),
        "allow_contract_changes": bool(args.allow_contract_changes),
        "status": "fail",
        "runtime_verified": False,
        "default_b_enabled": False,
        "started_at": _utc_now_iso(),
        "steps": [],
        "solution": resolve_test_solution_arg(args.solution, root=repo_root()),
    }
    triplet = resolve_triplet(task_id=args.task_id)
    try:
        entry_gate = _check_b_route_tdd_gate(str(triplet.task_id), step_name="resolved_triplet")
    except _ch6_gate.Chapter6GateBlockedError as exc:
        print(_ch6_gate.format_gate_block_message("sc-build-tdd", exc.gate_result))
        return 2

    expected_digest = entry_gate.get("input_set_digest")
    summary["b_route_gate"] = entry_gate
    summary["task"] = {
        "task_id": triplet.task_id,
        "title": triplet.master.get("title"),
        "status": triplet.master.get("status"),
        "adrRefs": triplet.adr_refs(),
        "archRefs": triplet.arch_refs(),
        "overlay": triplet.overlay(),
        "taskdoc": triplet.taskdoc_path,
    }
    if args.stage == "red":
        return execute_red_stage(
            args, triplet=triplet, resolved_solution=summary["solution"], out_dir=out_dir, summary=summary,
            expected_digest=expected_digest, start_monotonic=start_monotonic, before_contracts=before_contracts, tdd_mod=_TDD_PROXY,
        )
    if args.stage == "green":
        return execute_green_stage(
            args, triplet=triplet, runtime=runtime, resolved_solution=summary["solution"], out_dir=out_dir, summary=summary,
            expected_digest=expected_digest, start_monotonic=start_monotonic, before_contracts=before_contracts, tdd_mod=_TDD_PROXY,
        )
    if args.stage == "refactor":
        return execute_refactor_stage(
            args, triplet=triplet, out_dir=out_dir, summary=summary, expected_digest=expected_digest,
            start_monotonic=start_monotonic, before_contracts=before_contracts, tdd_mod=_TDD_PROXY,
        )
    write_json(out_dir / "summary.json", _finalize_summary(summary, start_monotonic=start_monotonic))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
