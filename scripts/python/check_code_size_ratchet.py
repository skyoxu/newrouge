#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Three-level deterministic code-size and audit-closure ratchet gate."""

from __future__ import annotations

import argparse
import ast
import datetime as dt
import json
import sys
import warnings
from pathlib import Path
from typing import Any

DEFAULT_FILE_CAP = 400
DEFAULT_FUNCTION_CAP = 80
DEFAULT_BASELINE_REL = "docs/workflows/code-size-ratchet.json"
SCAN_ROOTS = ("scripts/python", "scripts/sc")
RUNNER_SEEDS: dict[str, tuple[str, ...]] = {
    "openai_runner": ("_b_route_source_audit.py", "_b_route_sources.py", "openai_isolated_model_runner.py"),
    "codex_runner": ("_b_route_source_audit.py", "_b_route_sources.py", "codex_isolated_model_runner.py"),
    "gemini_runner": ("_b_route_source_audit.py", "_b_route_sources.py", "gemini_isolated_model_runner.py"),
    "planning_input": ("_b_route_planning_input.py",),
}


def _iter_python_files(root: Path) -> list[Path]:
    found: list[Path] = []
    for rel_dir in SCAN_ROOTS:
        base = root / rel_dir
        if not base.is_dir():
            continue
        for path in base.rglob("*.py"):
            if "__pycache__" not in path.parts and path.is_file():
                found.append(path)
    found.sort(key=lambda p: p.relative_to(root).as_posix())
    return found


def _collect_functions(tree: ast.AST) -> dict[str, int]:
    spans: dict[str, int] = {}

    def walk_scope(body: list[ast.stmt], prefix: str, inside_fn: bool) -> None:
        seen: dict[str, int] = {}

        def visit(nodes: list[ast.AST]) -> None:
            for node in nodes:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    base = f"{prefix}.<locals>.{node.name}" if inside_fn else (
                        f"{prefix}.{node.name}" if prefix else node.name
                    )
                    count = seen.get(base, 0) + 1
                    seen[base] = count
                    qual = base if count == 1 else f"{base}#{count}"
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        spans[qual] = (node.end_lineno or node.lineno) - node.lineno + 1
                        walk_scope(node.body, qual, True)
                    else:
                        walk_scope(node.body, qual, False)
                else:
                    visit(list(ast.iter_child_nodes(node)))

        visit(list(body))

    if isinstance(tree, ast.Module):
        walk_scope(tree.body, "", False)
    return spans


def _import_targets(rel: str, tree: ast.AST, known_files: set[str]) -> list[str]:
    parent_dir = rel.rsplit("/", 1)[0] if "/" in rel else ""
    targets: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names, level = [a.name for a in node.names], 0
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            names = [mod, *[f"{mod}.{a.name}" if mod else a.name for a in node.names if a.name != "*"]]
            level = node.level
        else:
            continue
        if level:
            parts_dir = parent_dir.split("/") if parent_dir else []
            keep = max(0, len(parts_dir) - (level - 1))
            bases: tuple[str, ...] = ("/".join(parts_dir[:keep]),)
        else:
            bases = (parent_dir, "scripts/python", "scripts/sc", "")
        for name in names:
            parts = [p for p in name.split(".") if p]
            if not parts:
                continue
            for base in bases:
                cur = base
                for part in parts:
                    cur = f"{cur}/{part}" if cur else part
                    init_rel, mod_rel = f"{cur}/__init__.py", f"{cur}.py"
                    if init_rel in known_files:
                        targets.append(init_rel)
                    if mod_rel in known_files:
                        targets.append(mod_rel)
    return targets


def _extra_root_python_files(root: Path) -> set[str]:
    extra: set[str] = set()
    for p in root.glob("*.py"):
        if p.is_file():
            extra.add(p.name)
    scripts_init = root / "scripts" / "__init__.py"
    if scripts_init.is_file():
        extra.add("scripts/__init__.py")
    return extra


def _logical_owner(rel: str, anchor_owners: set[str]) -> str:
    parent, name = rel.rsplit("/", 1) if "/" in rel else ("", rel)
    if not (name.startswith("_") and name.endswith(".py")):
        return rel
    parts = name[1:-3].split("_")
    for idx in range(len(parts) - 1, 0, -1):
        prefix = "_".join(parts[:idx])
        for cand in (
            f"{parent}/{prefix}.py" if parent else f"{prefix}.py",
            f"{parent}/_{prefix}.py" if parent else f"_{prefix}.py",
        ):
            if cand != rel and cand in anchor_owners:
                return _logical_owner(cand, anchor_owners - {rel})
    return rel


def compute_closures(root: Path, trees: dict[str, ast.AST]) -> tuple[dict[str, int], dict[str, list[str]], list[str]]:
    known = set(trees) | _extra_root_python_files(root)
    edges: dict[str, list[str]] = {}
    counts: dict[str, int] = {}
    closure_files: dict[str, list[str]] = {}
    union_files: set[str] = set()
    for key, seed_names in RUNNER_SEEDS.items():
        queue = [f"scripts/python/{n}" for n in seed_names if f"scripts/python/{n}" in known]
        seen: set[str] = set()
        while queue:
            rel = queue.pop()
            if rel in seen:
                continue
            seen.add(rel)
            if rel not in edges:
                tree = trees.get(rel)
                if tree is None:
                    with warnings.catch_warnings():
                        warnings.simplefilter("ignore", SyntaxWarning)
                        tree = ast.parse((root / rel).read_text(encoding="utf-8"), filename=rel)
                    trees[rel] = tree
                edges[rel] = _import_targets(rel, tree, known)
            queue.extend(edges[rel])
        closure_files[key] = sorted(seen)
        counts[key] = len(seen)
        union_files.update(seen)
    counts["union"] = len(union_files)
    logical_owners = sorted({_logical_owner(rel, union_files) for rel in union_files})
    return counts, closure_files, logical_owners


def scan_repo(root: Path, *, skip_closure: bool = False) -> dict[str, Any]:
    file_lines: dict[str, int] = {}
    func_lines: dict[str, int] = {}
    trees: dict[str, ast.AST] = {}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", SyntaxWarning)
        for path in _iter_python_files(root):
            rel = path.relative_to(root).as_posix()
            text = path.read_text(encoding="utf-8")
            file_lines[rel] = len(text.splitlines())
            tree = ast.parse(text, filename=rel)
            trees[rel] = tree
            for qual, span in _collect_functions(tree).items():
                func_lines[f"{rel}::{qual}"] = span
    closures, closure_files, logical_owners = ({}, {}, []) if skip_closure else compute_closures(root, trees)
    return {
        "file_lines": file_lines, "func_lines": func_lines,
        "closures": closures, "closure_files": closure_files, "logical_owners": logical_owners,
    }


def evaluate_ratchet(
    scan: dict[str, Any], baseline: dict[str, Any], *, skip_closure: bool = False
) -> list[dict[str, Any]]:
    file_cap = int(baseline.get("file_line_cap", DEFAULT_FILE_CAP))
    func_cap = int(baseline.get("function_line_cap", DEFAULT_FUNCTION_CAP))
    over_files = baseline.get("oversized_files", {})
    over_funcs = baseline.get("oversized_functions", {})
    closure_max = baseline.get("tool_identity_closure_max", {})
    violations: list[dict[str, Any]] = []
    for rel, lines in sorted(scan["file_lines"].items()):
        if rel in over_files:
            allowed = int(over_files[rel])
            if lines > allowed:
                violations.append({"code": "file_ratchet_exceeded", "target": rel, "actual": lines, "allowed": allowed})
        elif lines > file_cap:
            violations.append({"code": "new_or_unregistered_file_too_large", "target": rel, "actual": lines, "allowed": file_cap})
    for key, span in sorted(scan["func_lines"].items()):
        if key in over_funcs:
            allowed = int(over_funcs[key])
            if span > allowed:
                violations.append({"code": "function_ratchet_exceeded", "target": key, "actual": span, "allowed": allowed})
        elif span > func_cap:
            violations.append({"code": "new_or_unregistered_function_too_long", "target": key, "actual": span, "allowed": func_cap})
    if not skip_closure:
        for key, count in sorted(scan["closures"].items()):
            if key in closure_max and count > int(closure_max[key]):
                violations.append({"code": "tool_identity_closure_grew", "target": key, "actual": count, "allowed": int(closure_max[key])})
        if "tool_identity_logical_owners" in baseline:
            allowed_owners = set(baseline["tool_identity_logical_owners"])
            for seed_key, members in sorted(scan.get("closure_files", {}).items()):
                for rel in members:
                    owner = _logical_owner(rel, allowed_owners)
                    if owner not in allowed_owners:
                        violations.append({
                            "code": "tool_identity_unexpected_owner", "target": f"{seed_key}:{rel}",
                            "actual": owner, "allowed": "registered_logical_owner",
                        })
    return violations


def _build_baseline(scan: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "file_line_cap": DEFAULT_FILE_CAP,
        "function_line_cap": DEFAULT_FUNCTION_CAP,
        "oversized_files": {k: v for k, v in sorted(scan["file_lines"].items()) if v > DEFAULT_FILE_CAP},
        "oversized_functions": {k: v for k, v in sorted(scan["func_lines"].items()) if v > DEFAULT_FUNCTION_CAP},
        "tool_identity_closure_max": dict(sorted(scan["closures"].items())),
        "tool_identity_logical_owners": list(scan.get("logical_owners", [])),
    }


def _resolve_path(root: Path, raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (root / p)


def _baseline_required(root: Path, explicit: bool) -> bool:
    return explicit or (root / "scripts/python/_b_route_source_audit.py").is_file() or (
        root / ".taskmaster/tasks/tasks.json"
    ).is_file()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Enforce 3-level code-size and audit-closure ratchet.")
    parser.add_argument("--root", default=".", help="Repository root directory.")
    parser.add_argument("--baseline", default=None, help="Path to ratchet baseline JSON.")
    parser.add_argument("--out", default=None, help="Summary JSON output path.")
    parser.add_argument("--write-baseline", action="store_true", help="Write baseline JSON from current repo.")
    parser.add_argument("--skip-closure", action="store_true", help="Skip Level 3 tool_identity closure check.")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    baseline_path = _resolve_path(root, args.baseline or DEFAULT_BASELINE_REL)
    out_path = _resolve_path(root, args.out or f"logs/ci/{dt.date.today():%Y-%m-%d}/code-size-ratchet/summary.json")
    scan = scan_repo(root, skip_closure=args.skip_closure)
    closure_json = json.dumps(scan["closures"], sort_keys=True, separators=(",", ":"))
    if args.write_baseline:
        baseline_path.parent.mkdir(parents=True, exist_ok=True)
        baseline_path.write_text(json.dumps(_build_baseline(scan), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"CODE_SIZE_RATCHET status=ok files={len(scan['file_lines'])} violations=0 closure={closure_json}")
        return 0
    if not baseline_path.is_file():
        violations = (
            [{"code": "baseline_missing", "target": str(baseline_path), "actual": 0, "allowed": 1}]
            if _baseline_required(root, args.baseline is not None)
            else evaluate_ratchet(scan, {}, skip_closure=args.skip_closure)
        )
    else:
        violations = evaluate_ratchet(scan, json.loads(baseline_path.read_text(encoding="utf-8")), skip_closure=args.skip_closure)
    status = "ok" if not violations else "fail"
    summary = {
        "status": status, "files_scanned": len(scan["file_lines"]),
        "functions_scanned": len(scan["func_lines"]), "closures": scan["closures"],
        "violation_count": len(violations), "violations": violations,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"CODE_SIZE_RATCHET status={status} files={len(scan['file_lines'])} violations={len(violations)} closure={closure_json}")
    for item in violations[:20]:
        print(f"VIOLATION {item['code']} {item['target']} actual={item['actual']} allowed={item['allowed']}")
    return 0 if not violations else 1


if __name__ == "__main__":
    sys.exit(main())
