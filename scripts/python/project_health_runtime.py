#!/usr/bin/env python3
"""Run task-scoped Godot evidence checks without changing repository sources."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import uuid
import hashlib
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path

from project_health_knowledge import base_dir, read_json, write_json
from _project_health_runtime_snapshot import prepare_snapshot

import _project_health_runtime_selection as _selection
import _project_health_runtime_evidence as _evidence
import _project_health_runtime_verify as _verify_runtime
import _project_health_runtime_execution as _execution
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())
import _b_route_chapter6_gate as _ch6_gate
import _b_route_codec as _codec
import _b_route_entrypoint_parity as _b_route_parity
import _b_route_inventory as _inventory
import _b_route_records as _records

GODOT_REF = "Tests.Godot/"
CLEANUP_MARGIN_SECONDS = 30
REQUIRED_EVIDENCE_FIELDS = {
    "task_id", "source_revision", "test_refs", "scenes", "status",
    "started_at", "finished_at", "evidence_path",
}


class RuntimeGateBlockedError(ValueError):
    """Raised when live B-route unified execution gate blocks runtime verification pre-snapshot."""

    def __init__(self, gate_payload: dict):
        self.payload = dict(gate_payload)
        reason_code = self.payload.get("reason_code") or "conflict"
        return_stage = self.payload.get("return_stage") or "5"
        reason = self.payload.get("reason") or "b_route_gate_blocked"
        super().__init__(
            f"B-route runtime gate blocked (reason_code={reason_code}, return_stage={return_stage}): {reason}"
        )


def _references(value, sources: dict[str, str]) -> list[str]:
    return _selection._references(_M, value, sources)


def _task_id(value) -> str:
    return _selection._task_id(_M, value)


def _collect_live_godot_sources(root: Path) -> dict[str, str]:
    return _selection._collect_live_godot_sources(_M, root)


def _safe_live_json(root: Path, rel: str) -> Any:
    return _selection._safe_live_json(_M, root, rel)


def _discover_live_all_gameplay_gate_ids(root: Path) -> list[str] | None:
    """Discover live gameplay + B/blocked origin task IDs from disk BEFORE reading latest.json."""
    return _selection._discover_live_all_gameplay_gate_ids(_M, root)


def _gameplay_tasks(root: Path, state: dict | None = None, include_all: bool = False) -> list[dict]:
    return _selection._gameplay_tasks(_M, root, state, include_all)


def _write_evidence(root: Path, task: dict, revision: str, status: str, reason: str | None,
                    command: list[str], started: str, exit_code: int | None) -> dict:
    return _evidence._write_evidence(_M, root, task, revision, status, reason, command, started, exit_code)


def _report_counts(report: Path) -> dict:
    return _evidence._report_counts(_M, report)


def _run_task(root: Path, task: dict, godot_bin: str, timeout: int, revision: str) -> dict:
    return _evidence._run_task(_M, root, task, godot_bin, timeout, revision)


def _main_revision(root: Path) -> str | None:
    return _evidence._main_revision(_M, root)


def _scan_revision(root: Path) -> str | None:
    return _evidence._scan_revision(_M, root)


def _complete(result: dict) -> bool:
    return _evidence._complete(_M, result)


def _unverified_evidence(root: Path, task: dict, revision: str, reason: str) -> dict:
    return _evidence._unverified_evidence(_M, root, task, revision, reason)


def _runtime_inputs_match(root: Path, revision: str) -> tuple[bool, str | None]:
    return _evidence._runtime_inputs_match(_M, root, revision)


def _persist_result(root: Path, result: dict) -> None:
    return _evidence._persist_result(_M, root, result)


def _summary(results: list[dict], timed_out: bool) -> dict:
    return _evidence._summary(_M, results, timed_out)


def _enforce_runtime_gate(root: Path, task_ids: list[str], *, mode: str, consumer: str) -> dict:
    return _b_route_parity.enforce_runtime_task_gate(root, task_ids, mode=mode, consumer=consumer)


def _acquire_runtime_leases(root: Path, gate_result: dict, *, consumer: str):
    return _b_route_parity.acquire_runtime_scope_leases(root, gate_result, consumer=consumer)


def verify(root: Path, godot_bin: str, timeout: int, task_id: str | None = None,
           global_timeout: int = 3600, task_ids: list[str] | None = None,
           all_gameplay: bool = False, mode: str = 'main') -> dict:
    return _verify_runtime.verify(
        _M, root, godot_bin, timeout, task_id, global_timeout, task_ids, all_gameplay, mode,
    )


def _verify(root: Path, godot_bin: str, timeout: int, task_id: str | None,
            global_timeout: int, task_ids: list[str] | None, all_gameplay: bool, mode: str) -> dict:
    return _verify_runtime._verify(
        _M, root, godot_bin, timeout, task_id, global_timeout, task_ids, all_gameplay, mode,
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument("--godot-bin", required=True)
    parser.add_argument("--timeout-sec", type=int, default=600)
    parser.add_argument("--global-timeout-sec", type=int, default=3600)
    parser.add_argument("--task-id")
    parser.add_argument("--task-ids", help="Comma-separated gameplay task ids")
    parser.add_argument("--all-gameplay", action="store_true",
                        help="Audit every master-mapped tasks_gameplay row")
    parser.add_argument('--mode', choices=('main', 'workspace'), default='main')
    args = parser.parse_args(argv)
    try:
        if args.timeout_sec <= 0 or args.global_timeout_sec <= 0:
            raise ValueError("Timeout values must be positive")
        if sum(bool(value) for value in (args.task_id, args.task_ids, args.all_gameplay)) > 1:
            raise ValueError("Use only one task selection mode")
        task_ids = args.task_ids.split(",") if args.task_ids is not None else None
        print(json.dumps(verify(args.repo_root.resolve(), args.godot_bin, args.timeout_sec,
                                args.task_id, args.global_timeout_sec, task_ids,
                                args.all_gameplay, args.mode), ensure_ascii=True))
        return 0
    except RuntimeGateBlockedError as exc:
        print(json.dumps({"status": "failed", **exc.payload}, ensure_ascii=True))
        return 1
    except Exception as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}, ensure_ascii=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
