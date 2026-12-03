#!/usr/bin/env python3
"""Read-only Story 5.11 compensation counterexamples and honest migration closeout CLI (`dev_cli.py b-route-migration-closeout`).

Exercises governed policy-switch and binding compensation counterexamples in isolated temporary
workspaces (AC-1, AC-2, AC-3) and reconciles honest live migration closeout across Stories
4.9, 4.10, and 5.1-5.10 against committed `docs/planning/b-route/migration-closeout.v1.json`
(AC-4, AC-5) without ever mutating live repository authority files, Taskmaster triplets,
policy/catalog/origins, or Knowledge publish pointers.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import json

import _b_route_codec as codec
import _b_route_migration_closeout as closeout
import _b_route_observability as observability


FORBIDDEN_FLAGS: tuple[str, ...] = (
    "--apply",
    "--rollback-live",
    "--force-epic-done",
    "--retire-a",
    "--write",
    "--commit",
    "--publish",
    "--mutate-tasks",
    "--create-tasks",
    "--create-readiness",
    "--draft",
    "--allow-unready",
    "--force",
)


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise codec.CodecError(codec.Diagnostic(
            codec.ReasonCode.INVALID_ARGUMENT,
            codec.Stage.TARGET,
            None,
            "valid Story 5.11 b-route-migration-closeout CLI options",
            message,
            None,
        ))


def register_arguments(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.add_argument(
        "--root",
        default=".",
        help="Explicit repository root directory (defaults to current directory)",
    )
    parser.add_argument(
        "--verify-committed",
        action="store_true",
        help="Explicitly verify committed docs/planning/b-route/migration-closeout.v1.json deterministic parity (enabled by default in read-only mode)",
    )
    parser.add_argument(
        "--fast",
        "--no-isolated-probes",
        dest="no_isolated_probes",
        action="store_true",
        help="Run fast read-only live reconciliation and committed summary verification without isolated AC-1..AC-3 probes",
    )
    parser.add_argument(
        "--write-summary",
        action="store_true",
        help="Explicitly generate/update deterministic docs/planning/b-route/migration-closeout.v1.json (default CLI run is 100% read-only)",
    )
    parser.add_argument(
        "--report",
        default=None,
        help="Optional non-existing repository-relative non-reserved logs/**/*.json report output path",
    )
    return parser


def build_parser() -> argparse.ArgumentParser:
    return register_arguments(_Parser(
        description="Read-only Story 5.11 compensation counterexamples and honest migration closeout CLI.",
        allow_abbrev=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    ))


def _emit(payload: dict) -> None:
    print(json.dumps(payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")))


def _failure(diagnostic: dict) -> dict:
    return {
        "schema_version": closeout.SCHEMA_VERSION,
        "ok": False,
        "reason_code": diagnostic["reason_code"],
        "story_key": closeout.STORY_KEY,
        "story_5_10_status": "blocked",
        "epic_5_overall_completed": False,
        "epic_5_sprint_status_required": "in-progress",
        "diagnostics": [diagnostic],
        "invariants": dict(closeout.STATIC_INVARIANTS),
        **closeout.FLAGS,
    }


def main(argv: list[str] | None = None) -> int:
    """Read-only Story 5.11 migration closeout and compensation counterexample CLI."""
    sys.dont_write_bytecode = True
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        for token in argv:
            head = token.split("=", 1)[0]
            if head in FORBIDDEN_FLAGS or head.startswith("--skip-"):
                raise codec.CodecError(codec.Diagnostic(
                    codec.ReasonCode.INVALID_ARGUMENT,
                    codec.Stage.TARGET,
                    head,
                    "read-only Story 5.11 b-route-migration-closeout option without forbidden mutation/bypass/skip flags",
                    head,
                    None,
                ))

        args = build_parser().parse_args(argv)
        root_path = observability._validate_root(args.root)

        if args.report is not None:
            closeout.validate_closeout_report_path(root_path, args.report)

        if args.write_summary:
            if args.verify_committed:
                raise codec.CodecError(codec.Diagnostic(
                    codec.ReasonCode.INVALID_ARGUMENT,
                    codec.Stage.TARGET,
                    "--write-summary",
                    "--write-summary cannot be combined with --verify-committed",
                    "write_summary_with_verify_committed",
                    None,
                ))
            pre = closeout.verify_migration_closeout(
                root_path,
                run_isolated_probes=not bool(args.no_isolated_probes),
                verify_committed_summary=False,
            )
            if not pre.get("ok"):
                result = pre
            else:
                summary_path, _summary = closeout.write_migration_closeout_summary(root_path)
                result = closeout.verify_migration_closeout(
                    root_path,
                    run_isolated_probes=not bool(args.no_isolated_probes),
                    verify_committed_summary=True,
                )
                result["invariants"]["read_only_live_verification"] = False
                result["summary_written"] = True
                result["summary_written_path"] = summary_path.relative_to(root_path).as_posix()
        else:
            result = closeout.verify_migration_closeout(
                root_path,
                run_isolated_probes=not bool(args.no_isolated_probes),
                verify_committed_summary=True,
            )

        if args.report is not None:
            closeout.write_closeout_report(root_path, args.report, result)

        _emit(result)
        return 0 if result.get("ok") else 2
    except codec.CodecError as err:
        _emit(_failure(err.diagnostic.to_dict()))
        return 2
    except Exception as exc:  # pragma: no cover - fail closed
        diag = codec.Diagnostic(
            codec.ReasonCode.IDENTITY_UNPROVABLE,
            codec.Stage.BUNDLE,
            None,
            "valid Story 5.11 b-route-migration-closeout execution",
            f"{type(exc).__name__}: {exc}",
            None,
        ).to_dict()
        _emit(_failure(diag))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
