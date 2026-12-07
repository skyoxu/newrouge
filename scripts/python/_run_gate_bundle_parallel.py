#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Parallel and sharded runner for b_route_runtime_deterministic selectors."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

HEAVY_SELECTOR_KEYS: tuple[str, ...] = (
    "test_b_route_compact_v2_coordinator",
    "test_b_route_migration_closeout",
    "test_b_route_task_compilation",
    "test_b_route_task_preview",
    "test_b_route_a_revocation",
    "test_b_route_stage5_obligations",
    "test_b_route_chapter6_gate",
    "test_b_route_e2e_fault_matrix",
    "test_b_route_source_audit",
    "test_b_route_audit_partial_reuse",
    "test_b_route_preflight",
    "test_b_route_3b_70k_segmented",
    "test_b_route_default_switch",
    "test_b_route_reward_incremental_binding",
    "ReviewFixTests",
    "CompleteWireTests",
    "CompactWireTests",
    "test_b_route_loop4_runtime",
    "test_b_route_loop5_runtime",
    "test_b_route_completed_reuse",
    "test_b_route_compensation",
    "test_b_route_segmented_candidates",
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


def _run_one_selector(
    python_exe: str, selector: str, idx: int, base_temp: Path, environment: dict[str, str],
) -> tuple[int, str, int, float, str]:
    worker_temp = base_temp / f"br-w{idx}"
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


def run_b_route_parallel(
    cmd: list[str], log_path: Path, environment: dict[str, str], workers: int, shard: str,
) -> tuple[int, str]:
    python_exe, raw_selectors = extract_unittest_selectors(cmd)
    selected = select_shard_selectors(raw_selectors, shard)
    total = len(selected)
    max_workers = max(1, min(int(workers), 8, max(1, total)))
    base_temp = Path(environment.get("TEMP") or tempfile.gettempdir())
    base_temp.mkdir(parents=True, exist_ok=True)

    results: list[tuple[int, str, int, float, str]] = []
    done = 0
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(_run_one_selector, python_exe, selector, idx, base_temp, environment)
            for idx, selector in enumerate(selected)
        ]
        for future in as_completed(futures):
            result = future.result()
            results.append(result)
            done += 1
            _, selector, rc, elapsed, _ = result
            status = "PASS" if rc == 0 else f"FAIL(rc={rc})"
            print(f"[b-route-parallel] {done}/{total} {status} ({elapsed:.1f}s) {selector}", flush=True)

    results.sort(key=lambda item: item[0])
    failed_items = [item for item in results if item[2] != 0]
    passed = total - len(failed_items)
    header = (
        f"[b-route-parallel] summary shard={shard or 'all'} workers={max_workers} "
        f"total={total} passed={passed} failed={len(failed_items)}\n"
    )
    log_chunks = [header]
    for _, selector, rc, elapsed, out in results:
        log_chunks.append(f"=== {selector} rc={rc} elapsed={elapsed:.2f}s ===\n{out}\n")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("".join(log_chunks), encoding="utf-8")

    summary_parts = [header]
    for _, selector, rc, elapsed, out in failed_items:
        summary_parts.append(f"--- FAILED {selector} (rc={rc}, {elapsed:.1f}s) ---\n{out}\n")
    return (0 if not failed_items else 1), "".join(summary_parts)
