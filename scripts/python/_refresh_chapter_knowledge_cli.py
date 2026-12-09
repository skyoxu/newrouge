"""Parse the Chapter knowledge refresh CLI."""

from __future__ import annotations


def main(m, argv: list[str] | None, description: str | None) -> int:
    parser = m.argparse.ArgumentParser(description=description)
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--source", choices=sorted(m.REGISTERED_SOURCES), required=True)
    parser.add_argument("--trigger-run-id", required=True)
    parser.add_argument("--refresh-local", action="store_true")
    parser.add_argument("--write-planning-artifacts", action="store_true")
    parser.add_argument("--publish-if-eligible", action="store_true")
    parser.add_argument("--triplet-status", choices=["passed", "blocked", "unknown"], default="unknown")
    parser.add_argument("--source-manifest", default="logs/ci/task-generation/source-manifest.v1.json")
    parser.add_argument("--ledger", default="logs/ci/task-generation/source-blocks.v1.json")
    parser.add_argument("--semantics", default="logs/ci/task-generation/semantic-requirements.v1.json")
    parser.add_argument("--capabilities", default="logs/ci/task-generation/capabilities.v1.json")
    parser.add_argument("--edges", default="logs/ci/task-generation/topology-edges.v1.json")
    parser.add_argument("--candidates", default="logs/ci/task-generation/task-candidates.enriched.json")
    parser.add_argument("--report", default="logs/ci/task-generation/semantic-conservation-report.json")
    parser.add_argument("--coverage", default=m.DEFAULT_COVERAGE_PATH.as_posix())
    parser.add_argument(
        "--triplet-attestation",
        default=m.DEFAULT_TRIPLET_ATTESTATION_PATH.as_posix(),
    )
    parser.add_argument("--reconciliation", default=m.DEFAULT_CH5_RECONCILIATION_PATH.as_posix())
    parser.add_argument("--readiness", default=m.DEFAULT_CH5_READINESS_PATH.as_posix())
    args = parser.parse_args(argv)
    root = m.Path(args.repo_root).resolve()
    try:
        summary = m.run(
            root,
            source=args.source,
            trigger_run_id=args.trigger_run_id,
            refresh_local=args.refresh_local,
            write_planning=args.write_planning_artifacts,
            publish_if_eligible=args.publish_if_eligible,
            triplet_status=args.triplet_status,
            source_manifest_path=root / args.source_manifest,
            ledger_path=root / args.ledger,
            semantics_path=root / args.semantics,
            capabilities_path=root / args.capabilities,
            edges_path=root / args.edges,
            candidates_path=root / args.candidates,
            report_path=root / args.report,
            coverage_path=root / args.coverage,
            triplet_attestation_path=root / args.triplet_attestation,
            reconciliation_path=root / args.reconciliation,
            readiness_path=root / args.readiness,
        )
    except ValueError as exc:
        print(m.json.dumps({
            "schema_version": "chapter-knowledge-refresh-summary.v1",
            "source": args.source,
            "trigger_run_id": args.trigger_run_id,
            "local_refresh_status": "failed",
            "publication_status": "deferred",
            "publication_reason": str(exc),
        }, ensure_ascii=False))
        return 2
    print(m.json.dumps(summary, ensure_ascii=False))
    if summary["local_refresh_status"] == "failed" or summary["publication_status"] == "failed":
        return 2
    return 0
