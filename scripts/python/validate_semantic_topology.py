#!/usr/bin/env python3
"""Validate semantic-topology structure without creating task or semantic facts."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from _knowledge_catalog_builder import DirectorySnapshot, GitSnapshot
from _project_health_tasks import task_details
from _semantic_topology import TOPOLOGY_ARTIFACTS, load_topology_from_snapshot

TRACKED_TOPOLOGY_EVIDENCE = frozenset({"source_blocks", "requirements"})


def _classify_presence(
    present: dict[str, bool],
    *,
    require_available: bool,
    revision: str | None = None,
    authority_ref: str | None = None,
) -> tuple[int, dict[str, object]] | None:
    present_names = {name for name, exists in present.items() if exists}
    identity: dict[str, object] = {"kind": "checkout", "revision": revision}
    if authority_ref is not None:
        identity["authority_ref"] = authority_ref
    if not present_names:
        status = "blocked" if require_available else "legacy_unmapped"
        return (1 if require_available else 0), {
            "status": status,
            "reason": "topology artifacts are not present in this checkout",
            "identity": identity,
        }
    if present_names == TRACKED_TOPOLOGY_EVIDENCE:
        status = "blocked" if require_available else "legacy_unmapped"
        return (1 if require_available else 0), {
            "status": status,
            "reason": "local derived topology projections are not present in this checkout",
            "identity": identity,
        }
    if len(present_names) != len(TOPOLOGY_ARTIFACTS):
        missing = [path for name, path in TOPOLOGY_ARTIFACTS.items() if not present[name]]
        return 1, {
            "status": "blocked",
            "reason": "partial topology artifact set",
            "missing": missing,
        }
    return None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    parser.add_argument(
        "--authority-ref",
        default="HEAD",
        help="Git ref to validate when topology artifacts exist (default: current checkout HEAD).",
    )
    parser.add_argument("--require-available", action="store_true")
    parser.add_argument("--worktree", action="store_true", help="Validate current files, not committed Git artifacts")
    args = parser.parse_args(argv)
    root = args.repo_root.resolve()

    present = {
        name: (root / path).is_file()
        for name, path in TOPOLOGY_ARTIFACTS.items()
    }
    early = _classify_presence(present, require_available=args.require_available)
    if early is not None:
        code, payload = early
        print(json.dumps(payload, ensure_ascii=False))
        return code

    if args.worktree:
        ledger = json.loads((root / TOPOLOGY_ARTIFACTS["source_blocks"]).read_text(encoding="utf-8"))
        sources = sorted({row["source_path"] for row in ledger.get("blocks", [])})
        snapshot = DirectorySnapshot(root, ["docs/planning/semantic-topology", ".taskmaster/tasks", *sources])
    else:
        snapshot = GitSnapshot(root, args.authority_ref)
        git_present = {
            name: path in snapshot.paths
            for name, path in TOPOLOGY_ARTIFACTS.items()
        }
        git_early = _classify_presence(
            git_present,
            require_available=args.require_available,
            revision=snapshot.commit,
            authority_ref=snapshot.authority_ref,
        )
        if git_early is not None:
            code, payload = git_early
            print(json.dumps(payload, ensure_ascii=False))
            return code
    view = load_topology_from_snapshot(snapshot, task_details(snapshot), identity_kind="checkout")
    blocking = list(view.get("problems", []))
    status = "passed" if view.get("fresh") and not blocking else "blocked"
    print(json.dumps({
        "status": status,
        "identity": view.get("identity"),
        "summary": view.get("summary"),
        "problems": view.get("problems", []),
    }, ensure_ascii=False))
    return 0 if status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
