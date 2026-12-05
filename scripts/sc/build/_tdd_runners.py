#!/usr/bin/env python3
"""Test execution, context analysis, green gate, and refactor check helpers for tdd.py."""

from __future__ import annotations

import contextlib
import json
import re
import uuid
from pathlib import Path
from typing import Any, Iterator


def default_task_test_path(task_id: str, *, tdd_mod: Any) -> Path:
    return tdd_mod.repo_root() / "Game.Core.Tests" / "Tasks" / f"Task{task_id}RedTests.cs"


def ensure_red_test_exists(
    task_id: str,
    title: str,
    *,
    allow_create: bool,
    out_dir: Path,
    tdd_mod: Any,
) -> Path | None:
    target = tdd_mod.default_task_test_path(task_id)
    if target.exists():
        return target
    if not allow_create:
        return None

    target.parent.mkdir(parents=True, exist_ok=True)
    class_name = f"Task{task_id}RedTests"
    safe_title = " ".join(str(title).split())
    content = (
        "using FluentAssertions;\n"
        "using Xunit;\n\n"
        "namespace Game.Core.Tests.Tasks;\n\n"
        f"public class {class_name}\n"
        "{\n"
        "    [Fact]\n"
        "    public void Red_IsFailingUntilTaskIsImplemented()\n"
        "    {\n"
        "        // This test is intentionally failing to start a TDD cycle.\n"
        f'        true.Should().BeFalse("Task {task_id} not implemented yet: {safe_title}");\n'
        "    }\n"
        "}\n"
    )
    target.write_text(content, encoding="utf-8")
    tdd_mod.write_text(out_dir / "generated-red-test.txt", str(target))
    return target


def run_dotnet_test_filtered(
    task_id: str,
    *,
    solution: str,
    configuration: str,
    out_dir: Path,
    tdd_mod: Any,
) -> dict[str, Any]:
    filter_expr = f"FullyQualifiedName~Game.Core.Tests.Tasks.Task{task_id}"
    report_dir = out_dir / "direct-red" / uuid.uuid4().hex
    report_dir.mkdir(parents=True, exist_ok=False)
    trx_path = report_dir / "direct-red.trx"
    cmd = [
        "dotnet", "test", solution, "-c", configuration, "--filter", filter_expr,
        "--results-directory", str(report_dir), "--logger", f"trx;LogFileName={trx_path.name}",
    ]
    rc, out = tdd_mod.run_cmd(cmd, cwd=tdd_mod.repo_root(), timeout_sec=900)
    log_path = out_dir / "dotnet-test-filtered.log"
    tdd_mod.write_text(log_path, out)
    return {
        "name": "dotnet-test-filtered",
        "cmd": cmd,
        "rc": rc,
        "log": str(log_path),
        "filter": filter_expr,
        "trx_path": str(trx_path),
    }


def collect_task_test_refs(triplet: Any) -> list[str]:
    refs: list[str] = []
    for view in (getattr(triplet, "back", None), getattr(triplet, "gameplay", None)):
        if not isinstance(view, dict):
            continue
        test_refs = view.get("test_refs")
        if not isinstance(test_refs, list):
            continue
        for ref in test_refs:
            ref_s = str(ref or "").strip()
            if ref_s and ref_s.lower().endswith(".cs"):
                refs.append(ref_s.replace("\\", "/"))
    seen: set[str] = set()
    uniq: list[str] = []
    for item in refs:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            uniq.append(item)
    return uniq


def class_token_from_test_ref(test_ref: str) -> str | None:
    name = Path(test_ref).stem.strip()
    if not name or re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) is None:
        return None
    return name


def build_green_filter_expr(*, task_id: str, triplet: Any) -> tuple[str, list[str]]:
    refs = collect_task_test_refs(triplet)
    tokens = [tok for ref in refs if (tok := class_token_from_test_ref(ref))]
    if not tokens:
        tokens = [f"Task{task_id}"]
    return "|".join(f"FullyQualifiedName~{token}" for token in tokens), refs


def run_sc_analyze_task_context(*, task_id: str, out_dir: Path, tdd_mod: Any) -> dict[str, Any]:
    cmd = [
        "py", "-3", "scripts/sc/analyze.py", "--task-id", str(task_id),
        "--focus", "all", "--depth", "quick", "--format", "json",
    ]
    rc, out = tdd_mod.run_cmd(cmd, cwd=tdd_mod.repo_root(), timeout_sec=900)
    log_path = out_dir / "sc-analyze.log"
    tdd_mod.write_text(log_path, out)
    return {"name": "sc-analyze", "cmd": cmd, "rc": rc, "log": str(log_path), "status": "ok" if rc == 0 else "fail"}


def validate_task_context_required_fields(
    *,
    task_id: str,
    stage: str,
    out_dir: Path,
    tdd_mod: Any,
) -> dict[str, Any]:
    ctx_path = tdd_mod.repo_root() / "logs" / "ci" / tdd_mod.today_str() / "sc-analyze" / f"task_context.{task_id}.json"
    cmd = [
        "py", "-3", "scripts/python/validate_task_context_required_fields.py",
        "--task-id", str(task_id), "--stage", str(stage),
        "--context", str(ctx_path), "--out", str(out_dir / "task-context-required.json"),
    ]
    rc, out = tdd_mod.run_cmd(cmd, cwd=tdd_mod.repo_root(), timeout_sec=60)
    log_path = out_dir / "validate-task-context-required.log"
    tdd_mod.write_text(log_path, out)
    return {
        "name": "validate_task_context_required_fields",
        "cmd": cmd,
        "rc": rc,
        "log": str(log_path),
        "status": "ok" if rc == 0 else "fail",
    }


@contextlib.contextmanager
def _scoped_coverage_env(
    environ: Any,
    *,
    enabled: bool,
    lines_min: int,
    branches_min: int,
) -> Iterator[None]:
    keys = ("COVERAGE_LINES_MIN", "COVERAGE_BRANCHES_MIN", "COVERAGE_GATE_MODE")
    prev = {key: environ.get(key) for key in keys}
    if enabled:
        environ["COVERAGE_LINES_MIN"] = str(max(0, int(lines_min)))
        environ["COVERAGE_BRANCHES_MIN"] = str(max(0, int(branches_min)))
        environ["COVERAGE_GATE_MODE"] = "hard"
    else:
        environ.pop("COVERAGE_LINES_MIN", None)
        environ.pop("COVERAGE_BRANCHES_MIN", None)
        environ["COVERAGE_GATE_MODE"] = "soft"
    try:
        yield
    finally:
        for key, value in prev.items():
            if value is None:
                environ.pop(key, None)
            else:
                environ[key] = value


def run_green_gate(
    *,
    task_id: str,
    triplet: Any,
    solution: str,
    configuration: str,
    out_dir: Path,
    coverage_gate: bool,
    coverage_lines_min: int,
    coverage_branches_min: int,
    green_scope: str,
    tdd_mod: Any,
) -> dict[str, Any]:
    environ = tdd_mod.os.environ
    coverage_gate_enabled = (green_scope == "all") and bool(coverage_gate)
    cmd = ["py", "-3", "scripts/python/run_dotnet.py", "--solution", solution, "--configuration", configuration]
    filter_expr = ""
    filter_refs: list[str] = []
    if green_scope == "task":
        filter_expr, filter_refs = tdd_mod._build_green_filter_expr(task_id=task_id, triplet=triplet)
        cmd.extend(["--filter", filter_expr])

    try:
        inner_timeout_ms = int(environ.get("DOTNET_TEST_TIMEOUT_MS", "1800000") or "1800000")
    except ValueError:
        inner_timeout_ms = 1_800_000
    inner_timeout_ms = max(60_000, inner_timeout_ms)
    outer_timeout_sec = max(1_800, int(inner_timeout_ms / 1000) + 120)

    with _scoped_coverage_env(
        environ,
        enabled=coverage_gate_enabled,
        lines_min=coverage_lines_min,
        branches_min=coverage_branches_min,
    ):
        rc, out = tdd_mod.run_cmd(cmd, cwd=tdd_mod.repo_root(), timeout_sec=outer_timeout_sec)

    log_path = out_dir / "run_dotnet.log"
    tdd_mod.write_text(log_path, out)
    return {
        "name": "run_dotnet",
        "cmd": cmd,
        "rc": rc,
        "log": str(log_path),
        "stdout": out,
        "inner_timeout_ms": inner_timeout_ms,
        "outer_timeout_sec": outer_timeout_sec,
        "scope": green_scope,
        "coverage_gate_enabled": coverage_gate_enabled,
        "filter": filter_expr,
        "test_refs": filter_refs,
    }


def _check_task_test_refs_step(out_dir: Path, task_id: str, tdd_mod: Any) -> dict[str, Any]:
    root = tdd_mod.repo_root()
    test_refs_script = root / "scripts" / "python" / "validate_task_test_refs.py"
    test_refs_log = out_dir / "validate_task_test_refs.log"
    if not test_refs_script.exists():
        tdd_mod.write_text(
            test_refs_log,
            "FAIL: missing scripts/python/validate_task_test_refs.py\nFix:\n  - git pull (or restore the file)\n",
        )
        return {
            "name": "validate_task_test_refs",
            "cmd": ["py", "-3", "scripts/python/validate_task_test_refs.py"],
            "rc": 1,
            "log": str(test_refs_log),
            "status": "fail",
            "reason": "missing:validate_task_test_refs.py",
        }
    cmd = [
        "py", "-3", "scripts/python/validate_task_test_refs.py",
        "--task-id", str(task_id), "--out", str(out_dir / "task-test-refs.json"), "--require-non-empty",
    ]
    rc, out = tdd_mod.run_cmd(cmd, cwd=root, timeout_sec=60)
    tdd_mod.write_text(test_refs_log, out)
    return {"name": "validate_task_test_refs", "cmd": cmd, "rc": rc, "log": str(test_refs_log), "status": "ok" if rc == 0 else "fail"}


def _run_acceptance_step(
    name: str,
    script_name: str,
    out_json: Path,
    log_path: Path,
    task_id: str,
    tdd_mod: Any,
) -> dict[str, Any]:
    cmd = [
        "py", "-3", f"scripts/python/{script_name}",
        "--task-id", str(task_id), "--stage", "refactor", "--out", str(out_json),
    ]
    rc, out = tdd_mod.run_cmd(cmd, cwd=tdd_mod.repo_root(), timeout_sec=60)
    tdd_mod.write_text(log_path, out)
    return {"name": name, "cmd": cmd, "rc": rc, "log": str(log_path), "status": "ok" if rc == 0 else "fail"}


def run_refactor_checks(out_dir: Path, *, task_id: str, tdd_mod: Any) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = [
        tdd_mod.check_no_task_red_test_skeletons(out_dir),
        _check_task_test_refs_step(out_dir, task_id, tdd_mod),
        _run_acceptance_step(
            "validate_acceptance_refs",
            "validate_acceptance_refs.py",
            out_dir / "acceptance-refs.json",
            out_dir / "validate_acceptance_refs.log",
            task_id,
            tdd_mod,
        ),
        _run_acceptance_step(
            "validate_acceptance_anchors",
            "validate_acceptance_anchors.py",
            out_dir / "acceptance-anchors.json",
            out_dir / "validate_acceptance_anchors.log",
            task_id,
            tdd_mod,
        ),
    ]
    candidates = [
        ("check_test_naming", ["py", "-3", "scripts/python/check_test_naming.py", "--task-id", str(task_id), "--style", "should_when"], "scripts/python/check_test_naming.py"),
        ("check_tasks_all_refs", ["py", "-3", "scripts/python/check_tasks_all_refs.py"], "scripts/python/check_tasks_all_refs.py"),
        ("validate_contracts", ["py", "-3", "scripts/python/validate_contracts.py"], "scripts/python/validate_contracts.py"),
    ]
    root = tdd_mod.repo_root()
    for name, cmd, requires in candidates:
        log_path = out_dir / f"{name}.log"
        if not (root / requires).exists():
            tdd_mod.write_text(log_path, f"SKIP missing: {requires}\n")
            steps.append({"name": name, "cmd": cmd, "rc": 0, "log": str(log_path), "status": "skipped", "reason": f"missing:{requires}"})
            continue
        rc, out = tdd_mod.run_cmd(cmd, cwd=root, timeout_sec=900)
        tdd_mod.write_text(log_path, out)
        steps.append({"name": name, "cmd": cmd, "rc": rc, "log": str(log_path), "status": "ok" if rc == 0 else "fail"})
    return steps


def _print_top_json_errors(json_path: Path, *, label: str, max_items: int = 12) -> None:
    if not json_path.exists():
        return
    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return
    errs = payload.get("errors")
    if not isinstance(errs, list) or not errs:
        return
    print(f"{label}:")
    for err in [str(x) for x in errs[:max_items]]:
        print(f"  - {err}")
    if len(errs) > max_items:
        print(f"  ... ({len(errs) - max_items} more)")


def print_refactor_failure_report(out_dir: Path, steps: list[dict[str, Any]]) -> None:
    failed = [s for s in steps if s.get("rc") != 0]
    print(f"SC_BUILD_TDD status=fail out={out_dir} failed_steps={len(failed)}")
    _print_top_json_errors(out_dir / "acceptance-refs.json", label="ACCEPTANCE_REFS_TOP_ERRORS")
    _print_top_json_errors(out_dir / "task-test-refs.json", label="TASK_TEST_REFS_TOP_ERRORS")
    print("Fix hints:")
    print(f"  - Check logs: {out_dir}")
    print("  - Ensure every acceptance item has 'Refs:' and referenced files exist")
    print("  - Ensure refs are included in test_refs (or run update_task_test_refs_from_acceptance_refs.py)")


def bind_runner_helpers(tdd_mod: Any) -> dict[str, Any]:
    return {
        "default_task_test_path": lambda task_id: default_task_test_path(task_id, tdd_mod=tdd_mod),
        "ensure_red_test_exists": lambda task_id, title, *, allow_create, out_dir: ensure_red_test_exists(
            task_id, title, allow_create=allow_create, out_dir=out_dir, tdd_mod=tdd_mod
        ),
        "run_dotnet_test_filtered": lambda task_id, *, solution, configuration, out_dir: run_dotnet_test_filtered(
            task_id, solution=solution, configuration=configuration, out_dir=out_dir, tdd_mod=tdd_mod
        ),
        "_collect_task_test_refs": collect_task_test_refs,
        "_class_token_from_test_ref": class_token_from_test_ref,
        "_build_green_filter_expr": build_green_filter_expr,
        "run_sc_analyze_task_context": lambda *, task_id, out_dir: run_sc_analyze_task_context(
            task_id=task_id, out_dir=out_dir, tdd_mod=tdd_mod
        ),
        "validate_task_context_required_fields": lambda *, task_id, stage, out_dir: validate_task_context_required_fields(
            task_id=task_id, stage=stage, out_dir=out_dir, tdd_mod=tdd_mod
        ),
        "run_green_gate": lambda **kwargs: run_green_gate(**kwargs, tdd_mod=tdd_mod),
        "run_refactor_checks": lambda out_dir, *, task_id: run_refactor_checks(
            out_dir, task_id=task_id, tdd_mod=tdd_mod
        ),
    }
