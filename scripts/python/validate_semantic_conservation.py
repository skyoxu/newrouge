#!/usr/bin/env python3
"""Validate Chapter 3 source, semantic, and task conservation gates."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
from typing import Any

import sys
_MODULE_DIR = str(Path(__file__).resolve().parent)
if _MODULE_DIR not in sys.path:
    sys.path.insert(0, _MODULE_DIR)

import _validate_semantic_conservation_storage as _storage
import _validate_semantic_conservation_projection as _projection
import _validate_semantic_conservation_closure as _closure
import _validate_semantic_conservation_validation as _validation
from _plan_mvg_runtime import _LiveModuleProxy
import _b_route_codec as codec

_M = _LiveModuleProxy()
_M.bind(globals())

VALID_KINDS = {
    "functional", "non_functional", "invariant", "failure", "scope", "metric",
    "constraint", "risk", "context", "rationale",
}
VALID_REQUIREMENT_STATUSES = {"active", "superseded", "removed", "unresolved"}
VALID_SOURCE_DISPOSITIONS = {
    "atomized", "context", "rationale", "duplicate", "superseded", "deferred",
    "out_of_scope", "adr_owned", "unresolved",
}
NON_TASK_SINK_TYPES = {"global_constraint", "quality_gate", "adr", "adr_owned", "deferred", "exclusion"}


def load_json(path: Path, default: Any = None) -> Any:
    return _storage.load_json(_M, path, default)


def write_json(path: Path, payload: Any) -> None:
    return _storage.write_json(_M, path, payload)


def sha256_file(path: Path) -> str:
    return _storage.sha256_file(_M, path)


def projection_checks(root: Path, ledger: dict[str, Any], semantics: dict[str, Any], *, hash_reader=None) -> dict[str, Any]:
    return _projection.projection_checks(_M, root, ledger, semantics, hash_reader=hash_reader)


def closure_checks(
    semantics: dict[str, Any],
    candidates: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    return _closure.closure_checks(_M, semantics, candidates)


def validate(
    root: Path,
    ledger: dict[str, Any],
    semantics: dict[str, Any],
    stage: str,
    candidates: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    return _validation.validate(_M, root, ledger, semantics, stage, candidates)


def merge_edges(base_edges: dict[str, Any] | None, task_edges: list[dict[str, Any]], source_revision: Any) -> dict[str, Any]:
    return _validation.merge_edges(_M, base_edges, task_edges, source_revision)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--stage", choices=["projection", "closure"], default="projection")
    parser.add_argument("--ledger", default="logs/ci/task-generation/source-blocks.v1.json")
    parser.add_argument("--semantics", default="logs/ci/task-generation/semantic-requirements.v1.json")
    parser.add_argument("--candidates", default="logs/ci/task-generation/task-candidates.enriched.json")
    parser.add_argument("--base-edges", default="logs/ci/task-generation/topology-edges.base.v1.json")
    parser.add_argument("--edges-out", default="logs/ci/task-generation/topology-edges.v1.json")
    parser.add_argument("--out", default="logs/ci/task-generation/semantic-conservation-report.json")
    args = parser.parse_args(argv)
    root = Path(args.repo_root).resolve()
    ledger = load_json(root / args.ledger, {})
    semantics = load_json(root / args.semantics, {})
    candidates = load_json(root / args.candidates, {"candidates": []}) if args.stage == "closure" else None
    report, task_edges = validate(root, ledger, semantics, args.stage, candidates)
    write_json(root / args.out, report)
    if args.stage == "closure":
        write_json(
            root / args.edges_out,
            merge_edges(
                load_json(root / args.base_edges, {"edges": []}),
                task_edges,
                ledger.get("source_revision"),
            ),
        )
    print(
        f"semantic_conservation={root / args.out} stage={args.stage} "
        f"status={report['status']} blocking={sum(report['blocking_counts'].values())}"
    )
    return 0 if report["status"] == "passed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
