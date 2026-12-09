"""Build and run the Chapter 7 backlog gap CLI."""

from __future__ import annotations

from pathlib import Path


def main(m, argv: list[str] | None) -> int:
    parser = m.argparse.ArgumentParser(description="Analyze BMAD design/epics against T1-T46 and route Chapter 7 backlog-gap decisions.")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--delivery-profile", default="fast-ship")
    parser.add_argument("--tasks-json-path", default=str(m.TASKS_JSON))
    parser.add_argument("--tasks-back-path", default=str(m.TASKS_BACK))
    parser.add_argument("--tasks-gameplay-path", default=str(m.TASKS_GAMEPLAY))
    parser.add_argument("--design-doc-path", required=True)
    parser.add_argument("--epics-doc-path", required=True)
    parser.add_argument("--duplicate-audit-path", required=True)
    parser.add_argument("--slice", action="append", default=[])
    parser.add_argument("--flow-id", default="")
    parser.add_argument("--chapter7-profile-path", default="")
    parser.add_argument("--ui-evidence", default="")
    parser.add_argument("--out-json", default="")
    parser.add_argument("--self-check", action="store_true")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    if args.self_check:
        payload = {
            "ts": m.dt.datetime.now(m.dt.timezone.utc).isoformat(),
            "action": "run-chapter7-backlog-gap",
            "status": "ok",
            "delivery_profile": args.delivery_profile,
            "input_contract": {
                "repo_root": str(repo_root.resolve()).replace("\\", "/"),
                "tasks_json_path": m._contract_path(repo_root, Path(args.tasks_json_path)),
                "tasks_back_path": m._contract_path(repo_root, Path(args.tasks_back_path)),
                "tasks_gameplay_path": m._contract_path(repo_root, Path(args.tasks_gameplay_path)),
                "design_doc_path": m._contract_path(repo_root, Path(args.design_doc_path)),
                "epics_doc_path": m._contract_path(repo_root, Path(args.epics_doc_path)),
                "duplicate_audit_path": m._contract_path(repo_root, Path(args.duplicate_audit_path)),
                "target_slices": list(args.slice or []),
                "target_flow_id": args.flow_id,
            },
            "planned_steps": ["load-inputs", "score-stories", "score-gap-signals", "emit-summary"],
        }
        print(m.json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    payload = m.analyze(
        repo_root=repo_root,
        tasks_json_path=Path(args.tasks_json_path),
        tasks_back_path=Path(args.tasks_back_path),
        tasks_gameplay_path=Path(args.tasks_gameplay_path),
        design_doc_path=Path(args.design_doc_path),
        epics_doc_path=Path(args.epics_doc_path),
        duplicate_audit_path=Path(args.duplicate_audit_path),
        delivery_profile=args.delivery_profile,
        slices=list(args.slice or []),
        flow_id=args.flow_id,
        chapter7_profile_path=Path(args.chapter7_profile_path) if args.chapter7_profile_path else None,
        ui_evidence=args.ui_evidence or None,
    )
    out = Path(args.out_json) if args.out_json else (
        repo_root / "logs" / "ci" / m._today() / "chapter7-backlog-gap" / "summary.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(m.json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(
        "CHAPTER7_BACKLOG_GAP "
        f"status={payload['status']} candidate_gaps={len(payload['candidate_task_gaps'])} out={str(out).replace('\\\\', '/')}"
    )
    return 0 if payload.get("status") == "ok" else 1
