"""Parse and dispatch the Chapter 5 evidence CLI."""

from __future__ import annotations

from pathlib import Path


def _reconcile_cli(m, root, args, manifest, ledger, snapshot, semantics):
    task_id = m._canonical_task_id(args.task_id)
    out = root / (args.out or (m.DEFAULT_RECONCILIATION_DIR / f"task-{task_id}.json").as_posix())
    readiness_out = root / (args.readiness_out or (m.DEFAULT_READINESS_DIR / f"task-{task_id}.json").as_posix())
    decisions = root / args.decisions if args.decisions else None
    reconciliation, readiness = m.reconcile(
        root,
        task_id=task_id,
        snapshot_path=snapshot,
        semantics_path=semantics,
        decisions_path=decisions,
        out_path=out,
        readiness_path=readiness_out,
        manifest_path=manifest,
        ledger_path=ledger,
    )
    changed_task_views: list[str] = []
    if args.apply_task_corrections:
        decisions_payload = m._load_json(decisions, {}) if decisions and decisions.is_file() else {}
        changed_task_views = m.apply_task_corrections(
            root, task_id, reconciliation, readiness, decisions_payload
        )
        if changed_task_views:
            # Task corrections change the guarded input surface. Reconcile again so
            # readiness/fingerprint attest the post-correction Task state.
            reconciliation, readiness = m.reconcile(
                root,
                task_id=task_id,
                snapshot_path=snapshot,
                semantics_path=semantics,
                decisions_path=decisions,
                out_path=out,
                readiness_path=readiness_out,
                manifest_path=manifest,
                ledger_path=ledger,
            )
    print(m.json.dumps({
        "status": readiness["readiness"],
        "closure_allowed": readiness["closure_allowed"],
        "reconciliation": out.relative_to(root).as_posix(),
        "readiness": readiness_out.relative_to(root).as_posix(),
        "summary": reconciliation["summary"],
        "changed_task_views": changed_task_views,
    }, ensure_ascii=False))
    return 0 if readiness["closure_allowed"] else 3


def _paths(m, root: Path, args: argparse.Namespace) -> tuple[Path, Path, Path, Path, Path]:
    manifest = root / str(args.source_manifest)
    ledger = root / str(args.source_ledger)
    candidate = root / str(args.candidate)
    snapshot = root / str(args.snapshot)
    semantics = root / str(getattr(args, "semantics", m.DEFAULT_CH3_SEMANTICS.as_posix()))
    return manifest, ledger, candidate, snapshot, semantics


def build_parser(m, description: str | None) -> argparse.ArgumentParser:
    parser = m.argparse.ArgumentParser(description=description)
    parser.add_argument("--repo-root", default=".")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_source_args(p: argparse.ArgumentParser) -> None:
        p.add_argument("--source-manifest", default=m.DEFAULT_SOURCE_MANIFEST.as_posix())
        p.add_argument("--source-ledger", default=m.DEFAULT_SOURCE_LEDGER.as_posix())
        p.add_argument("--candidate", default=m.DEFAULT_EXTRACTION_CANDIDATE.as_posix())
        p.add_argument("--snapshot", default=m.DEFAULT_EXTRACTION_SNAPSHOT.as_posix())
        p.add_argument("--parser-revision", default=m.PARSER_REVISION)
        p.add_argument("--extractor-revision", default=m.EXTRACTOR_REVISION)

    prepare = sub.add_parser("prepare", help="prepare independent Extraction B from the complete authoritative source scope")
    add_source_args(prepare)

    compile_cmd = sub.add_parser("compile", help="validate a reviewed Extraction B candidate and write the revision-bound snapshot")
    add_source_args(compile_cmd)

    reconcile_cmd = sub.add_parser("reconcile", help="run global orphan audit and task-scoped bidirectional reconciliation")
    add_source_args(reconcile_cmd)
    reconcile_cmd.add_argument("--semantics", default=m.DEFAULT_CH3_SEMANTICS.as_posix())
    reconcile_cmd.add_argument("--task-id", required=True)
    reconcile_cmd.add_argument("--decisions", default="")
    reconcile_cmd.add_argument("--out", default="")
    reconcile_cmd.add_argument("--readiness-out", default="")
    reconcile_cmd.add_argument("--apply-task-corrections", action="store_true")

    check_cmd = sub.add_parser("check-readiness", help="fail closed unless Chapter 5 allows the task to enter Chapter 6")
    check_cmd.add_argument("--task-id", required=True)

    return parser


def main(m, argv: list[str] | None) -> int:
    args = m.build_parser().parse_args(argv)
    root = m.Path(args.repo_root).resolve()
    if args.command in {"prepare", "compile", "reconcile"}:
        manifest, ledger, candidate, snapshot, semantics = m._paths(root, args)
    if args.command == "prepare":
        result = m.prepare_extraction_b(
            root,
            manifest_path=manifest,
            ledger_path=ledger,
            candidate_path=candidate,
            snapshot_path=snapshot,
            parser_revision=args.parser_revision,
            extractor_revision=args.extractor_revision,
        )
        print(m.json.dumps(result, ensure_ascii=False))
        return 0 if result["status"] in {"cache_hit", "review_required"} else 2
    if args.command == "compile":
        result = m.compile_extraction_b(
            root,
            manifest_path=manifest,
            ledger_path=ledger,
            candidate_path=candidate,
            snapshot_path=snapshot,
            parser_revision=args.parser_revision,
            extractor_revision=args.extractor_revision,
        )
        print(m.json.dumps(result, ensure_ascii=False))
        return 0 if result.get("status") == "complete" else 2
    if args.command == "reconcile":
        return _reconcile_cli(m, root, args, manifest, ledger, snapshot, semantics)
    ok, payload, reason = m.load_task_readiness(root, args.task_id)
    print(m.json.dumps({
        "task_id": m._canonical_task_id(args.task_id),
        "status": "ready" if ok else "blocked",
        "reason": reason,
        "readiness": payload.get("readiness"),
        "closure_allowed": payload.get("closure_allowed", False),
    }, ensure_ascii=False))
    return 0 if ok else 3
