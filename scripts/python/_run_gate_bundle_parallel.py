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
_SOLO_SHARD_SELECTORS: tuple[str, ...] = (
    "scripts.python.tests.test_b_route_completed_reuse.CompletedCoordinatorTests."
    "test_current_wire_reopen_replacement_and_historical_reuse_keep_original_receipts",
)
_EXPAND_TO_TESTS: frozenset[str] = frozenset({
    "scripts.python.tests.test_b_route_completed_reuse",
    "scripts.python.tests.test_b_route_compact_v2_coordinator",
    "scripts.python.tests.test_b_route_compensation",
    "scripts.python.tests.test_b_route_loop4_runtime",
    "scripts.python.tests.test_b_route_loop5_runtime",
    "scripts.python.tests.test_b_route_3b_70k_segmented",
    "scripts.python.tests.test_b_route_segmented_candidates",
    "scripts.python.tests.test_b_route_source_audit",
    "scripts.python.tests.test_b_route_task_compilation",
    "scripts.python.tests.test_b_route_migration_closeout",
    "scripts.python.tests.test_b_route_task_preview",
    "scripts.python.tests.test_b_route_a_revocation",
    "scripts.python.tests.test_b_route_stage5_obligations",
    "scripts.python.tests.test_b_route_chapter6_gate",
    "scripts.python.tests.test_b_route_e2e_fault_matrix",
    "scripts.python.tests.test_b_route_audit_partial_reuse",
    "scripts.python.tests.test_b_route_inventory",
    "scripts.python.tests.test_b_route_compensation_multiview_owner",
    "scripts.python.tests.test_b_route_preflight",
    "scripts.python.tests.test_b_route_commit_recovery",
    "scripts.python.tests.test_b_route_planning_runtime.CompleteWireTests",
    "scripts.python.tests.test_b_route_planning_runtime.CompactWireTests",
    "scripts.python.tests.test_b_route_planning_runtime.ReviewFixTests",
})
_SERIAL_TAIL_SELECTORS: frozenset[str] = frozenset({
    "scripts.python.tests.test_codex_app_server_stdio",
    "scripts.python.tests.test_inherited_pipe_cleanup",
    "scripts.python.tests.test_mvg_capability_worker",
})
HEAVY_SELECTOR_KEYS: tuple[str, ...] = (
    "test_b_route_completed_reuse", "CompleteWireTests",
    "test_b_route_loop5_runtime", "test_b_route_segmented_candidates",
    "test_b_route_source_audit", "test_b_route_audit_partial_reuse",
    "test_b_route_task_compilation", "test_b_route_compact_v2_coordinator",
    "test_b_route_compensation", "test_b_route_loop4_runtime",
    "test_b_route_3b_70k_segmented", "test_b_route_migration_closeout",
    "test_b_route_inventory", "test_b_route_compensation_multiview_owner",
    "test_b_route_task_preview", "test_b_route_a_revocation",
    "test_b_route_stage5_obligations", "test_b_route_chapter6_gate",
    "test_b_route_e2e_fault_matrix", "test_b_route_preflight",
    "test_b_route_commit_recovery", "ReviewFixTests", "CompactWireTests",
    "test_b_route_default_switch", "test_b_route_reward_incremental_binding",
)
_HEAVY_RANK: dict[str, int] = {key: idx for idx, key in enumerate(HEAVY_SELECTOR_KEYS)}
_TEMP_ENV_KEYS: tuple[str, ...] = ("TEMP", "TMP", "ADOPTION_TEST_TEMP", "FROZEN_READER_TEST_TEMP")
_TESTCASE_BASES: frozenset[str] = frozenset({"TestCase", "IsolatedAsyncioTestCase"})
_AstCache = dict[Path, tuple[dict[str, ast.ClassDef], dict[str, tuple[Path, str]], set[str]]]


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


def _selector_heavy_rank(selector: str) -> int:
    default_rank = len(HEAVY_SELECTOR_KEYS)
    ranks = [_HEAVY_RANK[part] for part in selector.split(".") if part in _HEAVY_RANK]
    return min(ranks) if ranks else default_rank


def order_selectors(selectors: list[str]) -> list[str]:
    indexed = list(enumerate(selectors))
    indexed.sort(key=lambda item: (_selector_heavy_rank(item[1]), item[0]))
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


def _snake_column(pos: int, total: int) -> int:
    row, offset = divmod(pos, total)
    return offset if row % 2 == 0 else total - 1 - offset


def select_shard_selectors(selectors: list[str], shard: str) -> list[str]:
    ordered = order_selectors(selectors)
    parsed = parse_shard(shard)
    if parsed is None:
        return ordered
    index, total = parsed
    return [sel for pos, sel in enumerate(ordered) if _snake_column(pos, total) == index - 1]


def partition_serial_tail(selectors: list[str]) -> tuple[list[str], list[str]]:
    parallel_items = [sel for sel in selectors if sel not in _SERIAL_TAIL_SELECTORS]
    serial_items = [sel for sel in selectors if sel in _SERIAL_TAIL_SELECTORS]
    return parallel_items, serial_items


def _resolve_selector_source(selector: str, root: Path) -> tuple[Path | None, str | None]:
    module_path = root.joinpath(*selector.split(".")).with_suffix(".py")
    if module_path.is_file():
        return module_path, None
    if "." in selector:
        mod_selector, class_name = selector.rsplit(".", 1)
        class_module_path = root.joinpath(*mod_selector.split(".")).with_suffix(".py")
        if class_module_path.is_file():
            return class_module_path, class_name
    return None, None


def _parse_module_classes(source: Path, root: Path, cache: _AstCache) -> tuple[dict[str, ast.ClassDef], dict[str, tuple[Path, str]], set[str]]:
    resolved = source.resolve()
    if resolved in cache:
        return cache[resolved]
    tree = ast.parse(resolved.read_text(encoding="utf-8"))
    local_classes = {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}
    imported_classes: dict[str, tuple[Path, str]] = {}
    deleted: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Delete):
            deleted.update(target.id for target in node.targets if isinstance(target, ast.Name))
        elif isinstance(node, ast.ImportFrom) and node.module:
            target = resolved.parent.joinpath(*node.module.split(".")).with_suffix(".py")
            if not target.is_file():
                target = root.joinpath(*node.module.split(".")).with_suffix(".py")
            if target.is_file():
                for alias in node.names:
                    if alias.name != "*":
                        imported_classes[alias.asname or alias.name] = (target.resolve(), alias.name)
    cache[resolved] = (local_classes, imported_classes, deleted)
    return local_classes, imported_classes, deleted


def _base_name(expr: ast.expr) -> str | None:
    return expr.id if isinstance(expr, ast.Name) else (expr.attr if isinstance(expr, ast.Attribute) else None)


def _is_testcase_class(
    source: Path, class_name: str, root: Path, cache: _AstCache, visiting: set[tuple[Path, str]],
) -> bool:
    key = (source.resolve(), class_name)
    if key in visiting:
        return False
    visiting.add(key)
    local_classes, imported_classes, _ = _parse_module_classes(source, root, cache)
    node = local_classes.get(class_name)
    if node is None:
        return False
    for base in node.bases:
        bname = _base_name(base)
        if bname in _TESTCASE_BASES:
            return True
        if bname in local_classes and _is_testcase_class(source, bname, root, cache, visiting):
            return True
        if bname in imported_classes and _is_testcase_class(*imported_classes[bname], root, cache, visiting):
            return True
    return False


def _assign_span(child: ast.Assign, local_classes: dict[str, ast.ClassDef]) -> int:
    if isinstance(child.value, ast.Attribute) and isinstance(child.value.value, ast.Name):
        ref_cls = local_classes.get(child.value.value.id)
        if ref_cls is not None:
            for ref in ref_cls.body:
                if isinstance(ref, (ast.FunctionDef, ast.AsyncFunctionDef)) and ref.name == child.value.attr:
                    return (ref.end_lineno or ref.lineno) - ref.lineno
    return (child.end_lineno or child.lineno) - child.lineno


def _collect_class_test_methods(
    source: Path, class_name: str, root: Path, cache: _AstCache, visiting: set[str],
) -> list[tuple[str, int]]:
    if class_name in visiting:
        return []
    visiting.add(class_name)
    local_classes, _, _ = _parse_module_classes(source, root, cache)
    node = local_classes.get(class_name)
    if node is None:
        return []
    methods: dict[str, int] = {}
    for child in node.body:
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name.startswith("test_"):
            methods[child.name] = (child.end_lineno or child.lineno) - child.lineno
        elif isinstance(child, ast.Assign):
            span = _assign_span(child, local_classes)
            for target in child.targets:
                if isinstance(target, ast.Name) and target.id.startswith("test_"):
                    methods[target.id] = span
    for base in node.bases:
        bname = _base_name(base)
        if bname in local_classes:
            for mname, mspan in _collect_class_test_methods(source, bname, root, cache, visiting):
                methods.setdefault(mname, mspan)
    return list(methods.items())


def expand_selectors(selectors: list[str], *, repo_root: Path | None = None) -> list[str]:
    root = repo_root or _REPO_ROOT
    cache: _AstCache = {}
    expanded: list[str] = []
    for selector in selectors:
        if selector not in _EXPAND_TO_TESTS:
            expanded.append(selector)
            continue
        source, class_filter = _resolve_selector_source(selector, root)
        if source is None:
            expanded.append(selector)
            continue
        local_classes, imported_classes, deleted = _parse_module_classes(source, root, cache)
        found: list[tuple[int, int, str]] = []
        if class_filter is not None:
            if class_filter in local_classes and class_filter not in deleted:
                for idx, (mname, span) in enumerate(_collect_class_test_methods(source, class_filter, root, cache, set())):
                    found.append((-span, idx, f"{selector}.{mname}"))
        else:
            seq = 0
            for cname in local_classes:
                if cname in deleted or not _is_testcase_class(source, cname, root, cache, set()):
                    continue
                for mname, span in _collect_class_test_methods(source, cname, root, cache, set()):
                    found.append((-span, seq, f"{selector}.{cname}.{mname}"))
                    seq += 1
            for bound_name, (imp_path, imp_name) in imported_classes.items():
                if bound_name in deleted or bound_name in local_classes:
                    continue
                if not _is_testcase_class(imp_path, imp_name, root, cache, set()):
                    continue
                for mname, span in _collect_class_test_methods(imp_path, imp_name, root, cache, set()):
                    found.append((-span, seq, f"{selector}.{bound_name}.{mname}"))
                    seq += 1
        expanded.extend(item[2] for item in sorted(found)) if found else expanded.append(selector)
    return expanded


def plan_shard_work(
    raw_selectors: list[str], *, workers: int, shard: str, repo_root: Path | None = None,
) -> tuple[list[str], list[str]]:
    parsed = parse_shard(shard)
    raw_parallel, raw_serial = partition_serial_tail(raw_selectors)
    should_expand = bool(parsed is not None or int(workers) > 1)
    ordered_parallel = order_selectors(raw_parallel)
    expanded_parallel = expand_selectors(ordered_parallel, repo_root=repo_root) if should_expand else ordered_parallel
    if parsed is not None:
        index, total = parsed
        expanded_set = set(expanded_parallel)
        present_solo = [sel for sel in _SOLO_SHARD_SELECTORS if sel in expanded_set]
        solo_count = len(present_solo)
        if solo_count and total > solo_count:
            if index <= solo_count:
                return [present_solo[index - 1]], []
            solo_set = set(present_solo)
            remaining = [sel for sel in expanded_parallel if sel not in solo_set]
            sub_shard = f"{index - solo_count}/{total - solo_count}"
            return select_shard_selectors(remaining, sub_shard), select_shard_selectors(raw_serial, sub_shard)
    return select_shard_selectors(expanded_parallel, shard), select_shard_selectors(raw_serial, shard)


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
    parallel_items, serial_items = plan_shard_work(raw_selectors, workers=workers, shard=shard)
    total = len(parallel_items) + len(serial_items)
    max_workers = max(1, min(int(workers), 8, max(1, len(parallel_items))))
    print(
        f"[b-route-parallel] start shard={shard or 'all'} workers={max_workers} "
        f"total={total} parallel={len(parallel_items)} serial_tail={len(serial_items)}",
        flush=True,
    )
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
