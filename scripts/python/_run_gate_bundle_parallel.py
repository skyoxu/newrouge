#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Parallel and sharded runner for b_route_runtime_deterministic selectors."""

from __future__ import annotations

import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import suppress
import os
from pathlib import Path
from queue import Queue
import shutil
import subprocess
import tempfile
import time

_REPO_ROOT = Path(__file__).resolve().parents[2]
_EXPAND_TO_TESTS: frozenset[str] = frozenset({
    "scripts.python.tests.test_b_route_completed_reuse",
    "scripts.python.tests.test_b_route_compact_v2_coordinator",
    "scripts.python.tests.test_b_route_compensation",
    "scripts.python.tests.test_b_route_loop4_runtime",
    "scripts.python.tests.test_b_route_3b_70k_segmented",
})
_SERIAL_TAIL_SELECTORS: frozenset[str] = frozenset({
    "scripts.python.tests.test_codex_app_server_stdio",
    "scripts.python.tests.test_inherited_pipe_cleanup",
    "scripts.python.tests.test_mvg_capability_worker",
})
HEAVY_SELECTOR_KEYS: tuple[str, ...] = (
    "test_b_route_completed_reuse", "test_b_route_compact_v2_coordinator",
    "test_b_route_compensation", "test_b_route_loop4_runtime",
    "test_b_route_3b_70k_segmented", "test_b_route_migration_closeout",
    "test_b_route_task_compilation", "test_b_route_task_preview",
    "test_b_route_a_revocation", "test_b_route_stage5_obligations",
    "test_b_route_chapter6_gate", "test_b_route_e2e_fault_matrix",
    "test_b_route_source_audit", "test_b_route_audit_partial_reuse",
    "test_b_route_preflight", "test_b_route_default_switch",
    "test_b_route_reward_incremental_binding", "ReviewFixTests",
    "CompleteWireTests", "CompactWireTests",
    "test_b_route_loop5_runtime", "test_b_route_segmented_candidates",
)
_HEAVY_RANK: dict[str, int] = {key: idx for idx, key in enumerate(HEAVY_SELECTOR_KEYS)}
_TEMP_ENV_KEYS: tuple[str, ...] = ("TEMP", "TMP", "ADOPTION_TEST_TEMP", "FROZEN_READER_TEST_TEMP")


def extract_unittest_selectors(cmd: list[str]) -> tuple[str, list[str]]:
    if not cmd:
        raise ValueError("Empty unittest command")
    for idx in range(len(cmd) - 1):
        if cmd[idx] == "-m" and cmd[idx + 1] == "unittest":
            selectors = list(cmd[idx + 2 :])
            if selectors and selectors[-1] == "-v":
                selectors.pop()
            return cmd[0], selectors
    raise ValueError(f"Expected '-m unittest' in command: {cmd!r}")


def order_selectors(selectors: list[str]) -> list[str]:
    default_rank = len(HEAVY_SELECTOR_KEYS)
    indexed = list(enumerate(selectors))
    indexed.sort(key=lambda item: (_HEAVY_RANK.get(item[1].rsplit(".", 1)[-1], default_rank), item[0]))
    return [selector for _, selector in indexed]


def parse_shard(shard: str) -> tuple[int, int] | None:
    raw = (shard or "").strip()
    if not raw:
        return None
    parts = raw.split("/")
    if len(parts) != 2 or not all(part.strip().isdigit() for part in parts):
        raise ValueError(f"Malformed shard specification: {shard!r}")
    index, total = int(parts[0].strip()), int(parts[1].strip())
    if total < 1 or index < 1 or index > total:
        raise ValueError(f"Shard index out of range: {shard!r}")
    return index, total


def select_shard_selectors(selectors: list[str], shard: str) -> list[str]:
    ordered = order_selectors(selectors)
    parsed = parse_shard(shard)
    if parsed is None:
        return ordered
    index, total = parsed
    return [sel for pos, sel in enumerate(ordered) if pos % total == index - 1]


def partition_serial_tail(selectors: list[str]) -> tuple[list[str], list[str]]:
    parallel_items = [sel for sel in selectors if sel not in _SERIAL_TAIL_SELECTORS]
    serial_items = [sel for sel in selectors if sel in _SERIAL_TAIL_SELECTORS]
    return parallel_items, serial_items


def expand_selectors(selectors: list[str], *, repo_root: Path | None = None) -> list[str]:
    root = repo_root or _REPO_ROOT
    expanded: list[str] = []
    for selector in selectors:
        source = root.joinpath(*selector.split(".")).with_suffix(".py") if selector in _EXPAND_TO_TESTS else None
        if source is None or not source.is_file():
            expanded.append(selector)
            continue
        tree = ast.parse(source.read_text(encoding="utf-8"))
        methods = [
            (-((child.end_lineno or child.lineno) - child.lineno), idx, f"{selector}.{node.name}.{child.name}")
            for node in tree.body if isinstance(node, ast.ClassDef)
            for idx, child in enumerate(node.body)
            if isinstance(child, ast.FunctionDef) and child.name.startswith("test_")
        ]
        expanded.extend(item[2] for item in sorted(methods)) if methods else expanded.append(selector)
    return expanded


def resolve_child_python(cmd_python: str, environment: dict[str, str]) -> str:
    base_python = (environment.get("BR_BASE_PYTHON") or "").strip()
    if base_python and Path(base_python).is_file():
        return base_python
    return cmd_python


def resolve_short_temp_root(environment: dict[str, str]) -> tuple[Path, bool]:
    if os.name == "nt" and Path("C:/").exists():
        short_root = Path("C:/t")
        try:
            short_root.mkdir(parents=True, exist_ok=True)
            return short_root, True
        except OSError:
            pass
    fallback = Path(environment.get("BR_TEST_TEMP") or environment.get("TEMP") or tempfile.gettempdir())
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback, False


def _run_one_selector(
    python_exe: str, selector: str, idx: int, slots: Queue[int], base_temp: Path, environment: dict[str, str],
) -> tuple[int, str, int, float, str]:
    slot = slots.get()
    worker_temp = base_temp / f"{os.getpid() % 997:03d}w{slot}"
    shutil.rmtree(worker_temp, ignore_errors=True)
    worker_temp.mkdir(parents=True, exist_ok=True)
    child_env = dict(environment)
    child_env.pop("BR_RUNTIME_WORKERS", None)
    child_env.pop("BR_RUNTIME_SHARD", None)
    temp_str = str(worker_temp)
    for key in _TEMP_ENV_KEYS:
        child_env[key] = temp_str
    started = time.monotonic()
    try:
        proc = subprocess.run(
            [python_exe, "-B", "-m", "unittest", selector, "-v"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="ignore", check=False, env=child_env,
        )
        return idx, selector, proc.returncode, time.monotonic() - started, proc.stdout or ""
    finally:
        shutil.rmtree(worker_temp, ignore_errors=True)
        slots.put(slot)


def _report_result(result: tuple[int, str, int, float, str], done: int, total: int, tag: str = "") -> None:
    _, selector, rc, elapsed, _ = result
    status = "PASS" if rc == 0 else f"FAIL(rc={rc})"
    prefix = f"[b-route-parallel]{tag}"
    print(f"{prefix} {done}/{total} {status} ({elapsed:.1f}s) {selector}", flush=True)


def run_b_route_parallel(
    cmd: list[str], log_path: Path, environment: dict[str, str], workers: int, shard: str,
) -> tuple[int, str]:
    cmd_python, raw_selectors = extract_unittest_selectors(cmd)
    python_exe = resolve_child_python(cmd_python, environment)
    selected = select_shard_selectors(raw_selectors, shard)
    raw_parallel, serial_items = partition_serial_tail(selected)
    parallel_items = expand_selectors(raw_parallel) if int(workers) > 1 else list(raw_parallel)
    total = len(parallel_items) + len(serial_items)
    max_workers = max(1, min(int(workers), 8, max(1, len(parallel_items))))
    base_temp, using_short_root = resolve_short_temp_root(environment)
    slots: Queue[int] = Queue()
    for slot in range(max_workers):
        slots.put(slot)

    results: list[tuple[int, str, int, float, str]] = []
    done = 0
    try:
        if parallel_items:
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [
                    executor.submit(_run_one_selector, python_exe, sel, idx, slots, base_temp, environment)
                    for idx, sel in enumerate(parallel_items)
                ]
                for future in as_completed(futures):
                    result = future.result()
                    results.append(result)
                    done += 1
                    _report_result(result, done, total)
        for offset, sel in enumerate(serial_items):
            result = _run_one_selector(python_exe, sel, len(parallel_items) + offset, slots, base_temp, environment)
            results.append(result)
            done += 1
            _report_result(result, done, total, tag="[serial-tail]")
    finally:
        if using_short_root:
            with suppress(OSError):
                base_temp.rmdir()

    results.sort(key=lambda item: item[0])
    failed_items = [item for item in results if item[2] != 0]
    header = (
        f"[b-route-parallel] summary shard={shard or 'all'} workers={max_workers} "
        f"serial_tail={len(serial_items)} total={total} passed={total - len(failed_items)} failed={len(failed_items)}\n"
    )
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text(
        "".join([header, *(f"=== {sel} rc={rc} elapsed={el:.2f}s ===\n{out}\n" for _, sel, rc, el, out in results)]),
        encoding="utf-8",
    )
    summary_parts = [header, *(f"--- FAILED {sel} (rc={rc}, {el:.1f}s) ---\n{out}\n" for _, sel, rc, el, out in failed_items)]
    return (0 if not failed_items else 1), "".join(summary_parts)
